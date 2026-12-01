"""M17 Évaluations à domicile : programmées et notées par le tuteur, par chapitre."""
from django.db import models


class HomeAssessment(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Programmée"
        GRADED = "graded", "Notée"
        CANCELLED = "cancelled", "Annulée"

    assignment = models.ForeignKey("matching.Assignment", on_delete=models.PROTECT, related_name="assessments")
    scheduled_for = models.DateTimeField("date de l'évaluation")
    chapters = models.JSONField("chapitres évalués", default=list)
    instructions = models.TextField("consignes", blank=True)
    max_score = models.PositiveSmallIntegerField("barème", default=20)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    score = models.DecimalField("note", max_digits=5, decimal_places=2, null=True, blank=True)
    chapter_scores = models.JSONField("réussite par chapitre (%)", default=dict, blank=True)
    comment = models.TextField("appréciation", blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scheduled_for"]
        verbose_name = "évaluation à domicile"
        verbose_name_plural = "évaluations à domicile"

    def __str__(self) -> str:
        return f"{self.assignment.subject} · {self.assignment.learner.first_name} · {self.scheduled_for:%d/%m}"

    @property
    def score_pct(self) -> int | None:
        return round(float(self.score) * 100 / self.max_score) if self.score is not None else None
