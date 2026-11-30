"""M15 Suivi des séances : compte rendu pédagogique (la séance elle-même vit dans scheduling.Session)."""
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class SessionReport(models.Model):
    session = models.OneToOneField("scheduling.Session", on_delete=models.CASCADE, related_name="report")
    chapters = models.TextField("notions et chapitres abordés")
    exercises = models.TextField("exercices réalisés")
    participation = models.PositiveSmallIntegerField(
        "participation de l'élève (1 à 5)", validators=[MinValueValidator(1), MaxValueValidator(5)])
    homework = models.TextField("devoirs à faire", blank=True)
    recommendation = models.TextField("recommandation pour la suite", blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "compte rendu"

    def __str__(self) -> str:
        return f"Compte rendu · {self.session}"
