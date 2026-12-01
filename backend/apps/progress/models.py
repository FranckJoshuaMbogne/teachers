"""M16 Suivi pédagogique : rapport mensuel envoyé aux parents."""
from django.db import models


class MonthlyReport(models.Model):
    learner = models.ForeignKey("profiles.Learner", on_delete=models.CASCADE, related_name="monthly_reports")
    period = models.DateField("mois")
    content = models.JSONField(default=dict)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period"]
        unique_together = [("learner", "period")]
        verbose_name = "rapport mensuel"
        verbose_name_plural = "rapports mensuels"
