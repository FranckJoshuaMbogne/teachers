"""M40 Passerelle IA : interrupteurs par fonction, quotas, journal d'usage."""
from django.conf import settings
from django.db import models


class AIFeature(models.Model):
    """Une fonction IA activable par l'admin (interrupteur + quota par personne et par jour)."""

    code = models.SlugField(primary_key=True, max_length=40)
    label = models.CharField("fonction", max_length=120)
    enabled = models.BooleanField("activée", default=True)
    daily_quota = models.PositiveIntegerField("appels max par personne et par jour", default=20)
    max_output_tokens = models.PositiveIntegerField("longueur max des réponses (tokens)", default=800)

    class Meta:
        verbose_name = "fonction IA"
        verbose_name_plural = "fonctions IA"

    def __str__(self) -> str:
        return self.label


class AIUsage(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    feature = models.CharField(max_length=40, db_index=True)
    provider = models.CharField(max_length=20)
    model = models.CharField(max_length=60, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    latency_ms = models.PositiveIntegerField(default=0)
    ok = models.BooleanField(default=True)
    error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "appel IA"
        verbose_name_plural = "journal IA"
