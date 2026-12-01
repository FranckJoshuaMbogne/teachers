"""M41 Assistant élève (accord parental) et M43 Copilote du tuteur."""
from django.conf import settings
from django.db import models


class LearnerAIConsent(models.Model):
    """Accord du parent pour que son enfant utilise l'assistant IA."""

    learner = models.OneToOneField("profiles.Learner", on_delete=models.CASCADE, related_name="ai_consent")
    enabled = models.BooleanField(default=False)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "accord parental (assistant IA)"
        verbose_name_plural = "accords parentaux (assistant IA)"


class StudyQuestion(models.Model):
    """Question posée à l'assistant par un élève ou un étudiant."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_questions")
    learner = models.ForeignKey("profiles.Learner", null=True, blank=True, on_delete=models.CASCADE,
                                related_name="study_questions")
    subject = models.ForeignKey("referential.Subject", null=True, blank=True, on_delete=models.SET_NULL)
    chapter = models.CharField("notion", max_length=120, blank=True)
    question = models.TextField()
    answer = models.TextField(blank=True)
    via_voice = models.BooleanField(default=False)
    flagged_to_tutor = models.BooleanField("signalé au tuteur", default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "question à l'assistant élève"
        verbose_name_plural = "questions à l'assistant élève"
