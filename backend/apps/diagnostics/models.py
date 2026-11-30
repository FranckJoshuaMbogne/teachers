"""M12 Diagnostic & positionnement.

Deux sources alimentent le profil de l'élève :
  1. le formulaire rempli par le parent (notes récentes, difficultés, objectifs, disponibilités) ;
  2. le test de niveau passé par l'élève, à partir de questions validées par l'équipe pédagogique.
Les scores sont indicatifs : ce n'est ni un examen ni une certification.
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Diagnostic(models.Model):
    class Objective(models.TextChoices):
        RAISE_AVERAGE = "raise_average", "Remonter la moyenne"
        BASICS = "basics", "Consolider les bases"
        EXAM = "exam", "Préparer un examen"
        METHOD = "method", "Gagner en méthode et en autonomie"
        EXCELLENCE = "excellence", "Viser l'excellence"

    learner = models.ForeignKey("profiles.Learner", on_delete=models.CASCADE, related_name="diagnostics")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    objectives = models.JSONField(default=list)
    exam = models.ForeignKey("referential.Exam", null=True, blank=True, on_delete=models.PROTECT)
    availability = models.JSONField("disponibilités", default=dict,
                                    help_text='{"days": ["mon", …], "slots": ["afternoon", "evening", …]}')
    sessions_per_week = models.PositiveSmallIntegerField("séances souhaitées / semaine", default=2)
    previous_support = models.TextField("cours déjà suivis", blank=True)
    notes = models.TextField("autres informations", blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "diagnostic (formulaire parent)"
        verbose_name_plural = "diagnostics (formulaires parents)"

    def __str__(self) -> str:
        return f"Diagnostic {self.learner} du {self.created_at:%d/%m/%Y}"


class DiagnosticSubject(models.Model):
    class Feeling(models.IntegerChoices):
        WEAK = 1, "En difficulté"
        AVERAGE = 2, "Moyen"
        GOOD = 3, "À l'aise"

    diagnostic = models.ForeignKey(Diagnostic, on_delete=models.CASCADE, related_name="subjects")
    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT)
    recent_average = models.DecimalField("moyenne récente /20", max_digits=4, decimal_places=2, null=True, blank=True,
                                         validators=[MinValueValidator(0), MaxValueValidator(20)])
    feeling = models.PositiveSmallIntegerField("ressenti", choices=Feeling.choices, default=Feeling.AVERAGE)
    difficult_chapters = models.TextField("chapitres difficiles", blank=True)

    class Meta:
        unique_together = [("diagnostic", "subject")]


class Question(models.Model):
    """Question à choix multiple de la banque, utilisable seulement une fois validée."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Brouillon"
        VALIDATED = "validated", "Validée"
        RETIRED = "retired", "Retirée"

    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT, verbose_name="matière")
    levels = models.ManyToManyField("referential.Level", verbose_name="classes")
    chapter = models.CharField("chapitre / compétence", max_length=120)
    statement = models.TextField("énoncé")
    choices = models.JSONField("propositions", help_text='Liste de 2 à 6 propositions, ex. ["2", "4", "6"].')
    correct_index = models.PositiveSmallIntegerField("index de la bonne réponse (0 = première)")
    explanation = models.TextField("explication", blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    validated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["subject", "chapter", "pk"]
        verbose_name = "question"

    def __str__(self) -> str:
        return f"[{self.subject}] {self.chapter} — {self.statement[:60]}"

    def clean(self):
        from django.core.exceptions import ValidationError

        if not isinstance(self.choices, list) or not 2 <= len(self.choices) <= 6:
            raise ValidationError({"choices": "Entre 2 et 6 propositions."})
        if self.correct_index >= len(self.choices):
            raise ValidationError({"correct_index": "L'index ne correspond à aucune proposition."})


class PlacementTest(models.Model):
    class Status(models.TextChoices):
        STARTED = "started", "En cours"
        COMPLETED = "completed", "Terminé"

    class Confidence(models.TextChoices):
        LOW = "low", "Faible"
        MEDIUM = "medium", "Moyen"
        HIGH = "high", "Élevé"

    learner = models.ForeignKey("profiles.Learner", on_delete=models.CASCADE, related_name="placement_tests")
    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.STARTED)
    question_ids = models.JSONField(default=list)
    answers = models.JSONField(default=dict)
    score_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    chapter_scores = models.JSONField(default=dict)
    confidence = models.CharField(max_length=8, choices=Confidence.choices, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "test de niveau"
        verbose_name_plural = "tests de niveau"

    def __str__(self) -> str:
        return f"Test {self.subject} · {self.learner}"
