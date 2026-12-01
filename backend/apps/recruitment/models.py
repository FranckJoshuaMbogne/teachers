"""M10 Recrutement & vérification des tuteurs.

Le statut du tuteur (candidat / validé / refusé) vit dans profiles.TutorProfile ;
ce module garde le dossier qui justifie la décision.
"""
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.utils.functional import LazyObject


class PrivateStorage(LazyObject):
    """Stockage hors du dossier public : les pièces ne sont servies que par une vue admin."""

    def _setup(self):
        self._wrapped = FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


private_storage = PrivateStorage()


def get_private_storage():
    """Référence stable pour les migrations (le chemin dépend de l'environnement et ne doit pas y être figé)."""
    return private_storage


def document_path(instance, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return f"tutors/{instance.tutor_id}/{uuid.uuid4().hex}{ext}"


class TutorVetting(models.Model):
    class Diploma(models.TextChoices):
        BAC = "bac", "Baccalauréat / GCE A Level"
        BTS = "bts", "BTS / HND"
        LICENCE = "licence", "Licence / Bachelor"
        MASTER = "master", "Master"
        DOCTORAT = "doctorat", "Doctorat"
        TEACHER = "teacher", "Diplôme d'enseignant (ENS, ENIEG, ENIET…)"
        OTHER = "other", "Autre"

    tutor = models.OneToOneField("profiles.TutorProfile", on_delete=models.CASCADE, related_name="vetting")
    highest_diploma = models.CharField("diplôme le plus élevé", max_length=16, choices=Diploma.choices)
    field_of_study = models.CharField("domaine d'études", max_length=120, blank=True)
    experience_years = models.PositiveSmallIntegerField("années d'expérience", default=0)
    current_occupation = models.CharField("occupation actuelle", max_length=120, blank=True)
    motivation = models.TextField(blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField("motif du refus", blank=True)
    probation_until = models.DateField("fin de période probatoire", null=True, blank=True)

    class Meta:
        verbose_name = "dossier de recrutement"

    def __str__(self) -> str:
        return f"Dossier {self.tutor}"


class TutorDocument(models.Model):
    class Kind(models.TextChoices):
        ID_CARD = "id_card", "Pièce d'identité (CNI, passeport)"
        DIPLOMA = "diploma", "Diplôme ou attestation"
        CV = "cv", "CV"
        CRIMINAL_RECORD = "criminal_record", "Extrait de casier judiciaire"
        OTHER = "other", "Autre"

    class Status(models.TextChoices):
        PENDING = "pending", "À vérifier"
        ACCEPTED = "accepted", "Accepté"
        REJECTED = "rejected", "Refusé"

    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.CASCADE, related_name="documents")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    file = models.FileField(storage=get_private_storage, upload_to=document_path)
    original_name = models.CharField(max_length=200)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    review_note = models.CharField("note", max_length=200, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-uploaded_at"]
        verbose_name = "pièce justificative"
        verbose_name_plural = "pièces justificatives"

    def __str__(self) -> str:
        return f"{self.get_kind_display()} · {self.tutor}"


class TutorSkill(models.Model):
    """Matière et cycle déclarés par le tuteur, puis validés par l'équipe pédagogique."""

    class Cycle(models.TextChoices):
        PRIMARY = "primary", "Primaire"
        LOWER_SECONDARY = "lower_secondary", "Premier cycle"
        UPPER_SECONDARY = "upper_secondary", "Second cycle"

    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.CASCADE, related_name="skills")
    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT, verbose_name="matière")
    cycle = models.CharField(max_length=20, choices=Cycle.choices)
    validated = models.BooleanField("validée", default=False)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        unique_together = [("tutor", "subject", "cycle")]
        verbose_name = "compétence"

    def __str__(self) -> str:
        return f"{self.subject} · {self.get_cycle_display()}"


class TutorReview(models.Model):
    """Entretien ou test de compétence mené par l'équipe."""

    class Kind(models.TextChoices):
        INTERVIEW = "interview", "Entretien"
        SKILL_TEST = "skill_test", "Test de compétence"
        REFERENCE = "reference", "Vérification de références"

    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.CASCADE, related_name="reviews")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    score = models.PositiveSmallIntegerField("note /20", null=True, blank=True)
    passed = models.BooleanField("concluant", default=False)
    notes = models.TextField(blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "évaluation"

    def __str__(self) -> str:
        return f"{self.get_kind_display()} · {self.tutor}"
