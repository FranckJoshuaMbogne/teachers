"""M30 Concours, M31 Tests blancs chronométrés, M42 Plans de préparation."""
from django.conf import settings
from django.db import models


class Contest(models.Model):
    class Track(models.TextChoices):
        AFTER_BAC = "after_bac", "Après le Bac / GCE A Level"
        AFTER_LICENCE = "after_licence", "Après la Licence"
        CIVIL_SERVICE = "civil_service", "Fonction publique"
        OTHER = "other", "Autre"

    name = models.CharField("concours", max_length=150)
    organizer = models.CharField("organisateur / école", max_length=150)
    track = models.CharField("niveau d'accès", max_length=15, choices=Track.choices)
    city = models.CharField("ville(s) d'épreuve", max_length=120, blank=True)
    description = models.TextField(blank=True)
    subjects = models.ManyToManyField("referential.Subject", blank=True, verbose_name="matières de l'épreuve")
    registration_opens = models.DateField("ouverture des inscriptions", null=True, blank=True)
    registration_closes = models.DateField("clôture des inscriptions", null=True, blank=True)
    exam_date = models.DateField("date de l'épreuve", null=True, blank=True)
    results_date = models.DateField("résultats", null=True, blank=True)
    fees_xaf = models.PositiveIntegerField("frais d'inscription (FCFA)", null=True, blank=True)
    seats = models.PositiveIntegerField("places", null=True, blank=True)
    source_url = models.URLField("source officielle", blank=True,
                                 help_text="Communiqué ou arrêté qui fait foi. Toujours vérifier avant publication.")
    published = models.BooleanField("publié", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["exam_date", "name"]
        verbose_name = "concours"
        verbose_name_plural = "concours"

    def __str__(self) -> str:
        return self.name


class ContestFollow(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contest_follows")
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE, related_name="follows")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "contest")]


class ContestAlert(models.Model):
    """Trace des alertes envoyées pour ne jamais les doubler."""

    follow = models.ForeignKey(ContestFollow, on_delete=models.CASCADE, related_name="alerts")
    key = models.CharField(max_length=40)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("follow", "key")]


class MockExam(models.Model):
    """Test blanc chronométré, tiré de la banque de questions validées."""

    title = models.CharField("titre", max_length=150)
    contest = models.ForeignKey(Contest, null=True, blank=True, on_delete=models.SET_NULL, related_name="mocks")
    exam = models.ForeignKey("referential.Exam", null=True, blank=True, on_delete=models.SET_NULL,
                             verbose_name="examen officiel")
    subject = models.ForeignKey("referential.Subject", on_delete=models.PROTECT, verbose_name="matière")
    level = models.ForeignKey("referential.Level", null=True, blank=True, on_delete=models.PROTECT,
                              verbose_name="classe des questions")
    question_count = models.PositiveSmallIntegerField("nombre de questions", default=20)
    duration_minutes = models.PositiveSmallIntegerField("durée (min)", default=30)
    published = models.BooleanField("publié", default=True)

    class Meta:
        verbose_name = "test blanc"
        verbose_name_plural = "tests blancs"

    def __str__(self) -> str:
        return self.title


class MockAttempt(models.Model):
    class Status(models.TextChoices):
        STARTED = "started", "En cours"
        SUBMITTED = "submitted", "Rendu"
        EXPIRED = "expired", "Temps écoulé"

    mock = models.ForeignKey(MockExam, on_delete=models.CASCADE, related_name="attempts")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mock_attempts")
    question_ids = models.JSONField(default=list)
    answers = models.JSONField(default=dict)
    started_at = models.DateTimeField(auto_now_add=True)
    deadline = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.STARTED)
    score_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    chapter_scores = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]


class PrepPlan(models.Model):
    """Plan de préparation hebdomadaire pour un concours."""

    class Source(models.TextChoices):
        AI = "ai", "IA"
        RULES = "rules", "Règles (IA indisponible)"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="prep_plans")
    learner = models.ForeignKey("profiles.Learner", null=True, blank=True, on_delete=models.CASCADE,
                                related_name="prep_plans")
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE, related_name="plans")
    hours_per_week = models.PositiveSmallIntegerField(default=6)
    weeks = models.JSONField(default=list, help_text='[{"week": 1, "start": "2026-12-07", "focus": [...], "tasks": [...]}]')
    advice = models.TextField(blank=True)
    source = models.CharField(max_length=6, choices=Source.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    last_reminded_week = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "plan de préparation"
        verbose_name_plural = "plans de préparation"
