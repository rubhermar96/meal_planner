"""
Vuelca el catálogo del supermercado a la base de datos local.

    python manage.py actualizar_precios

Pensada para lanzarla a mano de vez en cuando, no cada noche: el robots.txt de la
tienda pide a los programas automáticos que no entren en /api. Hace unas 200
peticiones y tarda unos minutos.
"""

from django.core.management.base import BaseCommand, CommandError

from precios.models import Proveedor
from precios.proveedores import ErrorDeProveedor
from precios.servicio import sincronizar_catalogo, vincular_ingredientes_con_tipos


class Command(BaseCommand):
    help = "Actualiza el catálogo de productos y precios del supermercado."

    def add_arguments(self, parser):
        parser.add_argument(
            '--proveedor',
            default=Proveedor.MERCADONA,
            choices=[clave for clave, _ in Proveedor.choices],
            help="De qué cadena se actualiza el catálogo.",
        )

    def handle(self, *args, **opciones):
        proveedor = opciones['proveedor']
        self.stdout.write(f"Actualizando el catálogo de {proveedor}...")

        try:
            resumen = sincronizar_catalogo(proveedor, registrar=self.stdout.write)
        except ErrorDeProveedor as e:
            # Falla la orden, pero la aplicación sigue con los precios anteriores.
            raise CommandError(str(e)) from e

        # Con el catálogo al día, los ingredientes que aún no tenían tipo
        # genérico pueden encontrarlo ahora.
        vinculados = vincular_ingredientes_con_tipos()

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {resumen['creados']} productos nuevos, "
            f"{resumen['actualizados']} actualizados, "
            f"{resumen.get('retirados', 0)} que ya no se venden, "
            f"{resumen.get('tipos', 0)} tipos. "
            f"{vinculados} ingredientes enlazados con su tipo."
        ))
        if resumen.get('fallidas'):
            # Con código de error, para que quien la lance se entere.
            raise CommandError(
                f"{resumen['fallidas']} secciones no han respondido. Lo demás está guardado: "
                "vuelve a lanzarla más tarde para completarlas."
            )
