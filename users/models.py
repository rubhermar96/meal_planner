from django.db import models, transaction
from django.db.models import Q
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.utils import timezone

# La que se crea al registrarse, para poder planificar desde el primer momento.
NOMBRE_INICIAL = 'Mi cocina'


class PlanningGroup(models.Model):
    """
    Representa un grupo de personas (familia, compañeros) que comparten
    un plan de comidas.
    """
    name = models.CharField(max_length=100, verbose_name="Nombre del Grupo")
    
    # Relación: Un grupo tiene varios usuarios, y un usuario puede estar en varios grupos.
    members = models.ManyToManyField(User, related_name='planning_groups')

    # Para cuántos se cocina normalmente: es lo que se pone al planificar un
    # plato, para no tener que corregirlo cada vez.
    default_servings = models.PositiveSmallIntegerField(
        default=2, validators=[MinValueValidator(1)], verbose_name="Personas habituales",
    )
    
    # Lo que se quiere gastar en la compra de una semana. Vacío: sin presupuesto.
    weekly_budget = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(1)], verbose_name="Presupuesto semanal",
    )

    # Nota: aquí hubo un planning_config (JSON con los días que se planifican)
    # que nunca se llegó a leer ni a escribir. Cuando se implementen las franjas
    # configurables por grupo conviene modelarlas de forma explícita.

    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def sin_estrenar(self):
        """La casa que se creó sola al registrarse y en la que no se ha hecho nada."""
        return (
            self.name == NOMBRE_INICIAL and self.members.count() == 1
            and not self.plans.exists() and not self.pantry.exists() and not self.gastos.exists()
            and not self.shoppinglist_set.filter(items__isnull=False).exists()
        )

    def __str__(self):
        return self.name


class GroupInvitation(models.Model):
    """
    Invitación a un grupo pendiente de respuesta.

    Antes "invitar" metía a la persona en el grupo directamente, sin avisarla ni
    darle opción: cualquiera que supiera tu nombre de usuario podía hacer que te
    aparecieran sus comidas planificadas.
    """
    PENDIENTE = 'PENDING'
    ACEPTADA = 'ACCEPTED'
    RECHAZADA = 'REJECTED'
    ESTADOS = [
        (PENDIENTE, 'Pendiente'),
        (ACEPTADA, 'Aceptada'),
        (RECHAZADA, 'Rechazada'),
    ]

    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='invitations')
    invited_user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='received_invitations'
    )
    invited_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name='sent_invitations'
    )
    status = models.CharField(max_length=10, choices=ESTADOS, default=PENDIENTE)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            # Se puede volver a invitar a quien rechazó, pero no acumular
            # invitaciones pendientes al mismo grupo.
            models.UniqueConstraint(
                fields=['group', 'invited_user'],
                condition=Q(status='PENDING'),
                name='una_invitacion_pendiente_por_grupo',
            ),
        ]

    @transaction.atomic
    def aceptar(self):
        # Quien se registra para unirse a una casa no quiere tener además otra vacía.
        for casa in self.invited_user.planning_groups.exclude(pk=self.group_id):
            if casa.sin_estrenar:
                casa.delete()
        self.group.members.add(self.invited_user)
        self.status = self.ACEPTADA
        self.responded_at = timezone.now()
        self.save(update_fields=['status', 'responded_at'])

    def rechazar(self):
        self.status = self.RECHAZADA
        self.responded_at = timezone.now()
        self.save(update_fields=['status', 'responded_at'])

    def __str__(self):
        return f"{self.invited_user} -> {self.group} ({self.get_status_display()})"