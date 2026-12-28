from django.db.models import Q
from django.db.models.signals import pre_delete
from django.dispatch import receiver

from recipes.models import Meal
from .models import DailyPlan


@receiver(pre_delete, sender=Meal)
def conservar_el_nombre_del_plato(sender, instance, **kwargs):
    """
    Al borrar una receta, los días que la tenían conservan su nombre.

    Es una señal y no un delete() en el modelo porque las recetas también se
    borran en cascada, al eliminar la cuenta de quien las escribió.
    """
    DailyPlan.objects.filter(Q(custom_name__isnull=True) | Q(custom_name=''), meal=instance).update(
        custom_name=instance.name
    )
