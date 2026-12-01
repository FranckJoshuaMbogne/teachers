"""M20 Avis & réputation : seulement après une séance réellement confirmée."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    class Status(models.TextChoices):
        PUBLISHED = "published", "Publié"
        PENDING = "pending", "À modérer"
        HIDDEN = "hidden", "Masqué"

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviews_written")
    assignment = models.ForeignKey("matching.Assignment", on_delete=models.PROTECT, related_name="reviews")
    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.PROTECT, related_name="reviews_received")
    period = models.DateField("mois", help_text="Un avis par affectation et par mois.")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True, max_length=1000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PUBLISHED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        unique_together = [("assignment", "period")]
        verbose_name = "avis"
        verbose_name_plural = "avis"

    def __str__(self) -> str:
        return f"{self.rating}/5 · {self.tutor}"
