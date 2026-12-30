# MealPlanner

Planifica las comidas de la semana. La lista de la compra sale sola del menú,
descontando lo que ya hay en casa, y con lo que hay en casa te sugiere platos.

- **Semana:** el menú de la casa, compartido entre quienes viven en ella.
- **Recetas:** los ingredientes se escriben o se pegan, uno por línea.
- **Compra:** siempre al día, por pasillos, con precios de Mercadona y un presupuesto semanal.
- **Almacén:** entra lo que se compra y sale lo que se cocina.

Django REST en la raíz y React (Vite) en `meal_frontend/`.

## Ponerlo en marcha

Hacen falta Python 3.12 o posterior y Node 20 o posterior.

```bash
python -m venv venv
venv/Scripts/activate            # En Linux o Mac: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # Con DEBUG=True basta para trabajar en local
python manage.py migrate
python manage.py runserver
```

En otra terminal:

```bash
cd meal_frontend
npm install
npm run dev
```

La aplicación queda en http://localhost:5173.

## Pruebas

```bash
python manage.py test
cd meal_frontend && npm test && npm run lint
```

## Sin cobertura

La lista de la compra se abre y se tacha sin conexión, y se guarda al recuperarla.
La parte que abre la aplicación sin red solo va en la versión compilada, y los
navegadores la exigen con HTTPS o en `localhost`. Para probarla en el ordenador:

```bash
cd meal_frontend && npm run build && npm run preview
```

Abre http://localhost:4173, entra en Compra y para los dos servidores.

## Dos personas a la vez

Mientras se mira la lista, la interfaz pregunta cada 3 segundos si ha cambiado algo
(`shopping-lists/<id>/novedades/`). Manda una huella de lo que tiene y, si coincide,
la respuesta viene vacía. No hacen falta WebSockets ni otro servicio. Quien abre el
enlace compartido también se entera, cada 5 segundos.

Lo que toca la compra o el almacén empieza con `almacen.bloquear(grupo)` y vuelve a
leer lo que va a cambiar: dos personas pueden tachar lo mismo en el mismo instante.

## Precios

`python manage.py actualizar_precios` copia el catálogo de Mercadona a la base de
datos. No es una API pública y su `robots.txt` pide a los programas automáticos
que no entren en ella: es para uso personal y para lanzarla de vez en cuando.

Hay dos formas de contar, y no dan lo mismo a propósito:

- **Lo que cuesta un plato** es la parte que se gasta: de una botella de aceite, la
  cucharada. Sirve para comparar recetas.
- **Lo que cuesta la compra** son envases enteros, que es lo que se paga. Es lo que
  se compara con el presupuesto semanal.

Lo ya gastado se apunta al tachar, a precio de catálogo. Lo que diga un ticket, o
lo que alguien ponga que ha pagado, ocupa su lugar.

## Dónde está cada cosa

| | |
|---|---|
| `planner/compra.py` | Qué hay que comprar |
| `planner/almacen.py` | Qué hay en casa, qué se gasta y qué se sugiere |
| `planner/semana.py` | Mover, repetir y completar la semana |
| `planner/ticket.py` | Leer el ticket digital de Mercadona |
| `precios/catalogo.py` | Qué producto corresponde a cada ingrediente |
| `precios/coste.py` | Lo que cuesta cocinar una receta |
| `planner/tandas.py` | Cocinar una vez y comer varias: qué se cocina y qué son sobras |
| `planner/gastos.py` | Lo gastado cada semana en la compra |
| `recipes/medidas.py` | Pasar de piezas y cucharadas a gramos |
| `meal_frontend/src/features/shopping_list/cola.js` | Lo que se tacha sin cobertura, hasta que se puede guardar |
| `meal_frontend/src/sw.js` | Abrir la aplicación sin conexión |
| `meal_frontend/src/index.css` | Colores y estilos, en claro y en oscuro |
