"""Registre des objets créés par le mode démo : ils sont supprimés exactement, et eux seuls, au retour en réel."""
from django.contrib.contenttypes.models import ContentType
from django.db import models


class DemoRecord(models.Model):
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["content_type", "object_id"])]
        verbose_name = "objet de démonstration"
        verbose_name_plural = "objets de démonstration"


class DemoState(models.Model):
    """Singleton : état du mode démo et identifiants à montrer."""

    enabled = models.BooleanField(default=False)
    enabled_at = models.DateTimeField(null=True, blank=True)
    seed = models.PositiveIntegerField(default=0)
    summary = models.JSONField(default=dict, blank=True)

    @classmethod
    def load(cls) -> "DemoState":
        return cls.objects.get_or_create(pk=1)[0]
