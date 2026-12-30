"""
Leer el ticket digital de Mercadona (el PDF que mandan por correo).

El ticket trae la descripción abreviada, la cantidad y el precio; ni código de
barras ni categoría. Por eso hay dos pasos: leer() saca las líneas y reconocer()
propone qué es cada una, para que alguien le eche un vistazo antes de guardarlo.

El PDF no se guarda: lleva el número de la tarjeta y la tienda.
"""

import hashlib
import re
from collections import Counter, namedtuple
from datetime import datetime, timedelta
from io import BytesIO

from django.db import transaction
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from precios.catalogo import (
    categoria_por_catalogo, donde_se_guarda, parecido_de_ticket, sirve_para,
)
from recipes.categorias import CATEGORIA_POR_DEFECTO, sugerir_categoria
from recipes.models import Ingredient
from recipes.texto import clave, palabras
from . import almacen, gastos
from .models import NombreDeTicket, PantryItem, ShoppingList, Ticket
from .semana import lunes_de

MAXIMO_BYTES = 3 * 1024 * 1024
MAXIMO_PAGINAS = 10

# `kilos` solo en lo que se vende a peso; en lo demás es None.
LineaDeTicket = namedtuple('LineaDeTicket', 'texto unidades kilos precio importe')
TicketLeido = namedtuple('TicketLeido', 'fecha lineas total cuadra huella')

_IMPORTE = r'(-?\d+,\d{2})'
_FECHA = re.compile(r'(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2})')
_TOTAL = re.compile(r'^TOTAL\s*\(\S*\)\s+' + _IMPORTE)
# El símbolo del euro no siempre sobrevive a la extracción del PDF.
_A_PESO = re.compile(r'^(\d+,\d{3})\s*kg\s+(\d+,\d{2})\s*\S?/kg\s+' + _IMPORTE + '$', re.I)
_CON_PRECIO = re.compile(r'^(\d+)\s+(.+?)\s{2,}(?:' + _IMPORTE + r'\s{2,})?' + _IMPORTE + '$')
_SIN_PRECIO = re.compile(r'^(\d+)\s+(\D.*)$')


class TicketIlegible(Exception):
    """El fichero no es un ticket digital de Mercadona o no se entiende."""


def _numero(texto):
    return float(texto.replace(',', '.'))


def texto_del_pdf(contenido):
    try:
        lector = PdfReader(BytesIO(contenido))
        if len(lector.pages) > MAXIMO_PAGINAS:
            raise TicketIlegible("Ese PDF es demasiado largo para ser un ticket.")
        # "layout" conserva las columnas, que es lo que separa la descripción
        # ("PAN CENTENO 51 %") del precio.
        return '\n'.join(p.extract_text(extraction_mode='layout') for p in lector.pages)
    except TicketIlegible:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError, OSError) as e:
        raise TicketIlegible("No se ha podido abrir ese PDF.") from e


def leer(texto):
    """TicketLeido con las líneas de productos de un ticket."""
    lineas = [l.strip() for l in texto.splitlines() if l.strip()]
    inicio = next((i for i, l in enumerate(lineas) if re.search(r'Descripci[oó]n.*Importe', l)), None)
    fecha = next((m for m in map(_FECHA.search, lineas[:inicio or 0]) if m), None)
    if inicio is None or fecha is None:
        raise TicketIlegible(
            "No parece un ticket digital de Mercadona. Tiene que ser el PDF que llega por correo."
        )

    encontradas, total = [], None
    descripcion, unidades = '', 1     # De un producto a peso: el precio va debajo
    for linea in lineas[inicio + 1:]:
        if m := _TOTAL.match(linea):
            total = _numero(m[1])
            break
        if m := _A_PESO.match(linea):
            if descripcion:
                encontradas.append(LineaDeTicket(
                    descripcion, unidades, _numero(m[1]), _numero(m[2]), _numero(m[3])))
            descripcion = ''
        elif m := _CON_PRECIO.match(linea):
            cuantas, importe = int(m[1]), _numero(m[4])
            encontradas.append(LineaDeTicket(
                m[2].strip(), cuantas, None, _numero(m[3]) if m[3] else importe, importe))
            descripcion = ''
        elif m := _SIN_PRECIO.match(linea):
            unidades, descripcion = int(m[1]), m[2].strip()
        else:
            # El pescado va sin número delante, debajo del nombre de la sección.
            unidades, descripcion = 1, linea

    productos = [l for l in encontradas if l.texto != 'PARKING' and l.importe > 0]
    if total is None or not productos:
        raise TicketIlegible("El ticket no tiene productos, o ha cambiado de formato.")

    return TicketLeido(
        fecha=datetime.strptime(fecha[1], '%d/%m/%Y').date(),
        lineas=productos,
        total=total,
        # Si no suma lo mismo que pone, algo se ha leído mal y hay que avisar.
        cuadra=abs(sum(l.importe for l in encontradas) - total) < 0.01,
        huella=hashlib.sha256('\n'.join(lineas).encode()).hexdigest(),
    )


# --- ¿Qué es cada cosa? ----------------------------------------------------

_TAMANOS = [
    (re.compile(r'\b(\d+(?:[.,]\d+)?)\s*KG\b'), 1000, 'gramos'),
    (re.compile(r'\b(\d+)\s*(?:GRS?|G)\b'), 1, 'gramos'),
    (re.compile(r'\b(\d+(?:[.,]\d+)?)\s*L\b'), 1000, 'mililitros'),
    (re.compile(r'\b(\d+)\s*ML\b'), 1, 'mililitros'),
    (re.compile(r'\b(\d+)\s*UDS?\b'), 1, 'unidades'),
    (re.compile(r'\bX\s?(\d+)\b'), 1, 'unidades'),
    (re.compile(r'\bP(?:ACK)?[ -]?(\d+)\b'), 1, 'unidades'),
    (re.compile(r'^(\d+)\s+\D'), 1, 'unidades'),          # 24 HUEVOS FRESCOS
]


def _cantidad_del_texto(linea):
    for patron, factor, unidad in _TAMANOS:
        if m := patron.search(linea.texto):
            return _numero(m[1]) * factor * linea.unidades, unidad
    return linea.unidades, 'unidades'


def _nombres_de_casa(grupo):
    """{clave: (nombre, pasillo)} de lo que este grupo ya llama de alguna manera."""
    conocidos = {}
    for i in Ingredient.objects.filter(user__in=grupo.members.all()):
        conocidos[clave(i.name)] = (i.name, i.category)
    for i in PantryItem.objects.filter(group=grupo):
        conocidos[i.clave] = (i.name, i.category)
    return conocidos


_MARCAS = re.compile(r'\s*\b(Hacendado|Bosque Verde|Deliplus|Compy)\b', re.I)


def _nombrar(linea, producto, conocidos):
    """
    Cómo llamar a esa línea: igual que en las recetas, si se puede.

    "LENTEJA PARDINA" tiene que sumar a "Lentejas"; con otro nombre, el potaje
    seguiría diciendo que faltan.
    """
    nombre = _MARCAS.sub('', producto.nombre).strip() if producto else linea.texto.capitalize()
    pasillo = categoria_por_catalogo(producto) if producto else sugerir_categoria(nombre)

    mejor = None
    for clave_, (suyo, su_pasillo) in conocidos.items():
        if clave_ == clave(nombre) or sirve_para(suyo, su_pasillo, producto, nombre):
            # El más concreto: "leche entera" antes que "leche".
            if mejor is None or len(clave_) > len(mejor[0]):
                mejor = (clave_, suyo, su_pasillo)
    return (mejor[1], mejor[2]) if mejor else (nombre, pasillo)


def reconocer(leido, grupo):
    """Propuesta para cada línea del ticket: qué es, cuánto trae y si guardarlo."""
    aprendidos = {n.texto: n for n in NombreDeTicket.objects.filter(group=grupo)}
    conocidos = _nombres_de_casa(grupo)
    en_lista = _lineas_de_la_lista(grupo, leido.fecha)

    propuesta = []
    for linea in leido.lineas:
        producto = parecido_de_ticket(linea.texto, linea.precio, a_peso=linea.kilos is not None)
        aprendido = aprendidos.get(linea.texto)
        if aprendido:
            nombre = aprendido.name
            pasillo = conocidos.get(clave(nombre), (None, None))[1] or (
                categoria_por_catalogo(producto) if producto else sugerir_categoria(nombre))
        else:
            nombre, pasillo = _nombrar(linea, producto, conocidos)

        if linea.kilos is not None:
            cantidad, unidad = round(linea.kilos * 1000), 'gramos'
        elif producto and producto.contenido:
            cantidad, unidad = producto.lo_que_trae(linea.unidades)
        else:
            cantidad, unidad = _cantidad_del_texto(linea)

        pasillo = pasillo or CATEGORIA_POR_DEFECTO
        if producto:
            pasillo = donde_se_guarda(producto, pasillo)
            incluir = producto.es_comida
        else:
            incluir = pasillo != CATEGORIA_POR_DEFECTO
        if aprendido:
            incluir = not aprendido.ignorar

        item = en_lista.get(clave(nombre))
        propuesta.append({
            'texto': linea.texto,
            'name': nombre[:100],
            'category': pasillo,
            'quantity': cantidad,
            'unit': unidad,
            'importe': linea.importe,
            # La lejía no se cocina, y lo que no se sabe qué es tampoco ayuda: van
            # sin marcar, por si alguien los quiere.
            'incluir': incluir,
            'reconocido': bool(aprendido or producto),
            # Ya entró en casa al tacharlo en la lista: no hay que sumarlo otra vez.
            'ya_estaba': bool(item and item.is_purchased and item.stored_unit),
        })
    return propuesta


def _lineas_de_la_lista(grupo, fecha):
    """
    {clave: línea} de la lista de la semana del ticket. De la siguiente, solo lo
    tachado: quien compra el sábado lo del lunes ya lo ha metido en casa.
    """
    def lineas(dia, **filtro):
        lista = (
            ShoppingList.objects.filter(group=grupo, start_date__lte=dia, end_date__gte=dia)
            .order_by('-created_at').first()
        )
        return {clave(i.name): i for i in lista.items.filter(**filtro).select_related('shopping_list')} if lista else {}

    return {
        **lineas(fecha),
        **lineas(fecha + timedelta(days=7), is_purchased=True, stored_unit__gt=''),
    }


def _semana_del_ticket(fecha, tachadas):
    """El lunes de la semana para la que era la compra: la de la mayoría de lo tachado."""
    semanas = Counter(lunes_de(i.shopping_list.start_date) for i in tachadas)
    return semanas.most_common(1)[0][0] if semanas else lunes_de(fecha)


@transaction.atomic
def guardar(grupo, fecha, total, huella, lineas):
    """
    Mete en el almacén las líneas revisadas, tacha las que estaban en la lista y
    apunta lo que se pagó.

    Devuelve cuántas han entrado y cuántas ya estaban.
    """
    almacen.bloquear(grupo)
    en_lista = _lineas_de_la_lista(grupo, fecha)
    entradas = repetidas = 0
    de_la_lista = []

    for linea in lineas:
        nombre = ' '.join(linea['name'].split())
        if palabras(linea['texto']):
            NombreDeTicket.objects.update_or_create(
                group=grupo, texto=linea['texto'][:100],
                defaults={'name': nombre, 'ignorar': not linea['incluir']},
            )
        if not linea['incluir']:
            continue

        item = en_lista.get(clave(nombre))
        if item and item.is_purchased and item.stored_unit:
            repetidas += 1
            de_la_lista.append(item)
            continue

        entrada = almacen.guardar(
            grupo, nombre, linea['quantity'], linea['unit'], linea['category'], comprado=fecha)
        entradas += 1
        if item:
            item.is_purchased, item.at_home = True, False
            item.stored_quantity, item.stored_unit = entrada
            item.save()

    leido, nuevo = Ticket.objects.get_or_create(
        group=grupo, huella=huella, defaults={'date': fecha, 'total': total})
    if nuevo:
        gastos.al_leer_ticket(leido, de_la_lista, _semana_del_ticket(fecha, de_la_lista))
    return entradas, repetidas
