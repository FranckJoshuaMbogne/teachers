"""M44 Assistant IA Direction : répond aux tuteurs à partir de la base de connaissances, escalade sinon."""
from django.conf import settings
from django.db import models


class KnowledgeArticle(models.Model):
    class Audience(models.TextChoices):
        TUTOR = "tutor", "Tuteurs"
        ALL = "all", "Tout le monde"

    title = models.CharField("question / sujet", max_length=150)
    body = models.TextField("réponse officielle")
    keywords = models.CharField("mots-clés", max_length=250, blank=True, help_text="Séparés par des virgules.")
    audience = models.CharField(max_length=6, choices=Audience.choices, default=Audience.TUTOR)
    active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        verbose_name = "article de la base de connaissances"
        verbose_name_plural = "base de connaissances"

    def __str__(self) -> str:
        return self.title


class AssistantMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "Tuteur"
        ASSISTANT = "assistant", "Assistant"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assistant_messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    body = models.TextField()
    escalated = models.BooleanField("transmis à la direction", default=False)
    via_voice = models.BooleanField(default=False)
    sources = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "message à l'assistant"
        verbose_name_plural = "conversations avec l'assistant"
