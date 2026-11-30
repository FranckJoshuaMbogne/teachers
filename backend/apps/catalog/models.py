"""M11 Catalogue & offres.

Les tarifs sont indicatifs : le montant mensuel réel d'un parent est fixé par
l'admin à la validation du compte (module paiements, lot 4).
"""
from django.db import models


class Offer(models.Model):
    class Universe(models.TextChoices):
        SCHOOL = "school", "Éducation scolaire"
        CAMPUS = "campus", "Campus universitaire"

    class Kind(models.TextChoices):
        HOME_MONTHLY = "home_monthly", "Cours à domicile (mensuel)"
        CATCH_UP = "catch_up", "Remise à niveau"
        EXAM_PREP = "exam_prep", "Préparation d'examen"
        HOLIDAY = "holiday", "Stage de vacances"

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField("nom", max_length=120)
    universe = models.CharField(max_length=10, choices=Universe.choices, default=Universe.SCHOOL)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    summary = models.CharField("résumé", max_length=200)
    description = models.TextField(blank=True)
    cycles = models.JSONField("cycles concernés", default=list)
    exam = models.ForeignKey("referential.Exam", null=True, blank=True, on_delete=models.PROTECT)
    session_minutes = models.PositiveSmallIntegerField("durée d'une séance (min)", default=90)
    sessions_per_week_options = models.JSONField("séances par semaine possibles", default=list)
    duration_weeks = models.PositiveSmallIntegerField("durée (semaines)", null=True, blank=True,
                                                      help_text="Vide = sans fin (abonnement mensuel).")
    order = models.PositiveSmallIntegerField(default=0)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["universe", "order", "name"]
        verbose_name = "offre"

    def __str__(self) -> str:
        return self.name


class OfferPrice(models.Model):
    """Tarif indicatif mensuel (FCFA) par cycle, rythme et, si besoin, ville."""

    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="prices")
    city = models.ForeignKey("referential.City", null=True, blank=True, on_delete=models.CASCADE,
                             help_text="Vide = toutes les villes.")
    cycle = models.CharField(max_length=20, choices=[
        ("primary", "Primaire"), ("lower_secondary", "Premier cycle"), ("upper_secondary", "Second cycle")])
    sessions_per_week = models.PositiveSmallIntegerField("séances / semaine")
    monthly_price_xaf = models.PositiveIntegerField("prix mensuel indicatif (FCFA)")

    class Meta:
        ordering = ["offer", "cycle", "sessions_per_week"]
        unique_together = [("offer", "city", "cycle", "sessions_per_week")]
        verbose_name = "tarif indicatif"

    def __str__(self) -> str:
        return f"{self.offer} · {self.get_cycle_display()} · {self.sessions_per_week}/sem."
