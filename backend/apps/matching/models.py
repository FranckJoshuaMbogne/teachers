"""M13 Matching & affectation.

Le moteur classe les tuteurs éligibles pour un élève et une matière, avec une
explication. L'admin choisit et affecte : le parent ne voit que le tuteur retenu.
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
    monthly_amount_xaf = models.PositiveIntegerField(
        "montant mensuel (FCFA)", default=0,
        help_text="Fixé par l'admin pour cette matière ; la facture du parent additionne ses affectations.")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField("motif de fin", max_length=200, blank=True)
    match_score = models.PositiveSmallIntegerField("score au moment de l'affectation", null=True, blank=True)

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


class MatchingSettings(models.Model):
    """Pondérations du score (cahier des charges §5.3), modifiables sans toucher au code."""

    w_subject = models.PositiveSmallIntegerField("matière / niveau", default=30)
    w_experience = models.PositiveSmallIntegerField("expérience et évaluations de recrutement", default=20)
    w_reviews = models.PositiveSmallIntegerField("résultats et avis", default=15)
    w_proximity = models.PositiveSmallIntegerField("proximité", default=15)
    w_availability = models.PositiveSmallIntegerField("disponibilités", default=10)
    w_load = models.PositiveSmallIntegerField("charge actuelle (répartir les élèves)", default=10)

    class Meta:
        verbose_name = "réglages du matching"
        verbose_name_plural = "réglages du matching"

    def __str__(self) -> str:
        return "Pondérations du matching"

    @classmethod
    def load(cls) -> "MatchingSettings":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
