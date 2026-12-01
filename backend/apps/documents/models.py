"""M18 Documentation & épreuves : PDF déposés par les tuteurs pour leurs élèves."""
from django.conf import settings
from django.db import models

from apps.recruitment.models import get_private_storage


class Document(models.Model):
    class Kind(models.TextChoices):
        EXAM = "exam", "Épreuve / sujet"
        SHEET = "sheet", "Fiche de cours"
        CORRECTION = "correction", "Corrigé"
        EXERCISES = "exercises", "Exercices"

    class Library(models.TextChoices):
        PRIVATE = "private", "Mes élèves seulement"
        PENDING = "pending", "Proposé à la bibliothèque"
        APPROVED = "approved", "Dans la bibliothèque"
        REFUSED = "refused", "Refusé pour la bibliothèque"

    uploaded_by = models.ForeignKey("profiles.TutorProfile", on_delete=models.PROTECT, related_name="documents_uploaded")
    title = models.CharField("titre", max_length=150)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT, verbose_name="matière")
    level = models.ForeignKey("referential.Level", on_delete=models.PROTECT, verbose_name="classe")
    chapter = models.CharField("chapitre", max_length=120, blank=True)
    file = models.FileField(storage=get_private_storage, upload_to="documents/")
    size_bytes = models.PositiveIntegerField(default=0)
    learners = models.ManyToManyField("profiles.Learner", blank=True, related_name="documents",
                                      verbose_name="élèves destinataires")
    available_from = models.DateTimeField("visible à partir du", null=True, blank=True,
                                          help_text="Pour un corrigé : publié seulement après cette date.")
    library = models.CharField("bibliothèque", max_length=10, choices=Library.choices, default=Library.PRIVATE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "document"

    def __str__(self) -> str:
        return self.title


class DocumentView(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="views")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    first_opened_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("document", "user")]
