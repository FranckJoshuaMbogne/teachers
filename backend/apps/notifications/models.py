"""M04 Notifications : centre de notifications dans l'application, push et e-mail.

Chaque notification est d'abord enregistrée (visible dans l'app), puis chaque canal
d'envoi a sa propre ligne de suivi (en attente, envoyée, échec, ignorée).
"""
from django.conf import settings
from django.db import models


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    event_type = models.CharField(max_length=64, db_index=True)
    title = models.CharField(max_length=120)
    body = models.TextField()
    url = models.CharField("lien dans l'application", max_length=200, blank=True)
    critical = models.BooleanField("alerte de service", default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "notification"

    def __str__(self) -> str:
        return f"{self.user} · {self.title}"


class Delivery(models.Model):
    class Channel(models.TextChoices):
        PUSH = "push", "Push"
        EMAIL = "email", "E-mail"

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        SENT = "sent", "Envoyée"
        FAILED = "failed", "Échec"
        SKIPPED = "skipped", "Non envoyée"

    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=8, choices=Channel.choices)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    detail = models.CharField(max_length=300, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("notification", "channel")]
        verbose_name = "envoi"

    def __str__(self) -> str:
        return f"{self.get_channel_display()} · {self.get_status_display()}"


class PushSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    user_agent = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_success_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "abonnement push"

    def __str__(self) -> str:
        return f"{self.user} · {self.user_agent[:40]}"


class NotificationPreference(models.Model):
    """Les alertes de service (début/fin de cours, suspension…) partent toujours ; le reste suit ces choix."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_pref")
    push_enabled = models.BooleanField(default=True)
    email_enabled = models.BooleanField(default=True)
    reminders_enabled = models.BooleanField("rappels de séance", default=True)

    class Meta:
        verbose_name = "préférences de notification"

    @classmethod
    def for_user(cls, user) -> "NotificationPreference":
        pref, _ = cls.objects.get_or_create(user=user)
        return pref
