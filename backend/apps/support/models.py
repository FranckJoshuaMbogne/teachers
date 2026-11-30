"""M21 Support & litiges : incidents, contestations de séance, questions de paiement."""
from django.conf import settings
from django.db import models


class Ticket(models.Model):
    class Category(models.TextChoices):
        DISPUTE = "dispute", "Contestation de séance"
        INCIDENT = "incident", "Incident pendant un cours"
        PAYMENT = "payment", "Paiement"
        OTHER = "other", "Autre"

    class Status(models.TextChoices):
        OPEN = "open", "Ouvert"
        IN_PROGRESS = "in_progress", "En cours"
        RESOLVED = "resolved", "Résolu"

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tickets")
    session = models.ForeignKey("scheduling.Session", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="tickets")
    category = models.CharField(max_length=12, choices=Category.choices)
    subject = models.CharField("objet", max_length=120)
    description = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN, db_index=True)
    resolution = models.TextField(blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "ticket"

    def __str__(self) -> str:
        return f"#{self.pk} {self.subject}"
