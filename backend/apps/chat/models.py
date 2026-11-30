"""M24 Messagerie interne : fil direct tuteur ↔ admin et groupes de tuteurs.

Les groupes se créent tout seuls (une matière, un quartier) et sont gérés par l'admin.
Les parents et les élèves n'ont pas accès à cette messagerie.
"""
from django.conf import settings
from django.db import models


class ChatGroup(models.Model):
    class Kind(models.TextChoices):
        SUBJECT = "subject", "Matière"
        NEIGHBORHOOD = "neighborhood", "Quartier"

    kind = models.CharField(max_length=16, choices=Kind.choices)
    subject = models.OneToOneField("referential.Subject", null=True, blank=True, on_delete=models.CASCADE)
    neighborhood = models.OneToOneField("referential.Neighborhood", null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "name"]
        verbose_name = "groupe"

    def __str__(self) -> str:
        return self.name


class GroupMembership(models.Model):
    group = models.ForeignKey(ChatGroup, on_delete=models.CASCADE, related_name="memberships")
    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.CASCADE, related_name="group_memberships")
    joined_at = models.DateTimeField(auto_now_add=True)
    last_read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("group", "tutor")]
        verbose_name = "membre"


class DirectThread(models.Model):
    tutor = models.OneToOneField("profiles.TutorProfile", on_delete=models.CASCADE, related_name="direct_thread")
    tutor_last_read_at = models.DateTimeField(null=True, blank=True)
    admin_last_read_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "discussion tuteur ↔ admin"
        verbose_name_plural = "discussions tuteurs ↔ admin"

    def __str__(self) -> str:
        return f"Discussion avec {self.tutor}"


class Message(models.Model):
    thread = models.ForeignKey(DirectThread, null=True, blank=True, on_delete=models.CASCADE, related_name="messages")
    group = models.ForeignKey(ChatGroup, null=True, blank=True, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    body = models.TextField(max_length=2000)
    hidden = models.BooleanField("masqué par la modération", default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = "message"
        constraints = [models.CheckConstraint(
            condition=models.Q(thread__isnull=False, group__isnull=True) | models.Q(thread__isnull=True,
                                                                                  group__isnull=False),
            name="message_in_thread_or_group")]

    def __str__(self) -> str:
        return self.body[:60]
