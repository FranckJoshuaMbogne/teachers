"""Absences (tuteurs, élèves), remplacements temporaires et changements de tuteur."""
from django.conf import settings
from django.db import models


class TutorAbsence(models.Model):
    class Kind(models.TextChoices):
        ILLNESS = "illness", "Maladie"
        FAMILY = "family", "Raison familiale"
        EXAM = "exam", "Examen / concours"
        TRAVEL = "travel", "Voyage"
        OTHER = "other", "Autre"

    class Status(models.TextChoices):
        REQUESTED = "requested", "Demandée"
        APPROVED = "approved", "Acceptée"
        REJECTED = "rejected", "Refusée"
        CANCELLED = "cancelled", "Annulée par le tuteur"

    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.CASCADE, related_name="absences")
    start_date = models.DateField("du")
    end_date = models.DateField("au")
    kind = models.CharField("motif", max_length=10, choices=Kind.choices)
    reason = models.TextField("détail", blank=True, max_length=500)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField("note de la direction", max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "absence de tuteur"
        verbose_name_plural = "absences des tuteurs"

    def __str__(self) -> str:
        return f"{self.tutor} · {self.start_date:%d/%m} → {self.end_date:%d/%m}"


class Replacement(models.Model):
    """Un remplaçant assure les séances d'une affectation sur une période (un jour, un mois…)."""

    assignment = models.ForeignKey("matching.Assignment", on_delete=models.CASCADE, related_name="replacements")
    substitute = models.ForeignKey("profiles.TutorProfile", on_delete=models.PROTECT, related_name="replacements",
                                   verbose_name="remplaçant")
    start_date = models.DateField("du")
    end_date = models.DateField("au")
    reason = models.CharField("motif", max_length=200)
    absence = models.ForeignKey(TutorAbsence, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="replacements")
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "remplacement temporaire"
        verbose_name_plural = "remplacements temporaires"

    def __str__(self) -> str:
        return f"{self.substitute} remplace {self.assignment.tutor} ({self.start_date:%d/%m} → {self.end_date:%d/%m})"


class LearnerAbsence(models.Model):
    learner = models.ForeignKey("profiles.Learner", on_delete=models.CASCADE, related_name="absences")
    start_date = models.DateField("du")
    end_date = models.DateField("au")
    reason = models.CharField("motif", max_length=200)
    declared_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    cancelled_sessions = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]
        verbose_name = "absence d'élève"
        verbose_name_plural = "absences des élèves"
