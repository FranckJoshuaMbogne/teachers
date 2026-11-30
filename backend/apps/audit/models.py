"""M05 Audit & conformité : journal des actions sensibles et consentements."""
from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Ligne de journal immuable. Ne contient jamais de secret (PIN, mot de passe, code)."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    actor_label = models.CharField("acteur", max_length=150, blank=True)
    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField("type de cible", max_length=64, blank=True)
    target_id = models.CharField("id de cible", max_length=64, blank=True)
    target_label = models.CharField("cible", max_length=150, blank=True)
    reason = models.TextField("motif", blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    correlation_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor_label} {self.action} {self.target_label}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Le journal d'audit est en écriture seule.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Le journal d'audit ne se supprime pas.")


class ConsentRecord(models.Model):
    """Consentement donné par un parent (ex. création du profil d'un mineur)."""

    class Kind(models.TextChoices):
        MINOR_PROFILE = "minor_profile", "Création et traitement du profil de l'enfant"
        ONLINE_RECORDING = "online_recording", "Enregistrement des cours en ligne"
        GEOLOCATION = "geolocation", "Géolocalisation ponctuelle"

    created_at = models.DateTimeField(auto_now_add=True)
    parent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consents")
    learner = models.ForeignKey(
        "profiles.Learner", null=True, blank=True, on_delete=models.CASCADE, related_name="consents"
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    granted = models.BooleanField(default=True)
    text_version = models.CharField(max_length=20, default="2026-11")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "consentement"
