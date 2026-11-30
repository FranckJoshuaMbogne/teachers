"""M13 Matching & affectation — squelette du lot 1.

Seule l'affectation (qui suit quel élève, dans quelle matière) existe pour l'instant :
elle sert au contrôle d'accès (un tuteur ne gère que ses élèves). Le moteur de
recommandation arrive au lot 3.
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Assignment(models.Model):
    learner = models.ForeignKey("profiles.Learner", on_delete=models.CASCADE, related_name="assignments")
    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.PROTECT, related_name="assignments")
    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT, verbose_name="matière")
    share_percent = models.DecimalField(
        "part du tuteur pour ce parent (%)", max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Vide = pourcentage par défaut du tuteur.",
    )
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "affectation"
        constraints = [
            models.UniqueConstraint(
                fields=["learner", "subject"], condition=models.Q(active=True), name="one_active_tutor_per_subject"
            )
        ]

    def __str__(self) -> str:
        return f"{self.learner} · {self.subject} → {self.tutor}"

    @property
    def effective_share_percent(self):
        return self.share_percent if self.share_percent is not None else self.tutor.default_share_percent
