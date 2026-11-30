"""M00 Noyau : réglages globaux, feature flags et boîte d'envoi d'événements."""
from django.db import models


class SiteSetting(models.Model):
    """Réglages modifiables par l'admin sans toucher au code (une seule ligne)."""

    service_name = models.CharField("nom du service", max_length=80, default="Service Teachers")
    service_phone = models.CharField(
        "numéro du service (urgences)",
        max_length=20,
        default="",
        blank=True,
        help_text="Seul numéro affiché aux parents et aux élèves. Jamais celui d'un tuteur.",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "réglages du service"
        verbose_name_plural = "réglages du service"

    def __str__(self) -> str:
        return self.service_name

    @classmethod
    def load(cls) -> "SiteSetting":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class FeatureFlag(models.Model):
    """Active ou coupe une fonctionnalité (ex. campus, cours en ligne) sans déploiement."""

    key = models.SlugField("clé", unique=True)
    enabled = models.BooleanField("activé", default=False)
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "feature flag"
        verbose_name_plural = "feature flags"

    def __str__(self) -> str:
        return f"{self.key} ({'on' if self.enabled else 'off'})"


class OutboxEvent(models.Model):
    """Événement métier enregistré dans la même transaction que l'action qui l'émet.

    Les modules ne s'appellent pas entre eux : ils publient un événement, les autres
    s'y abonnent (voir apps.core.events).
    """

    event_type = models.CharField(max_length=64, db_index=True)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "événement"

    def __str__(self) -> str:
        return f"{self.event_type} #{self.pk}"
