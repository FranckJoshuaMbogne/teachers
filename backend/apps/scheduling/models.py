"""M14 Disponibilités, créneaux et calendrier.

- Le tuteur déclare ses disponibilités hebdomadaires.
- L'admin fixe, pour chaque affectation, un ou plusieurs créneaux hebdomadaires.
- Les séances sont générées à l'avance à partir des créneaux (horizon réglable).
Le suivi en direct d'une séance (code de l'élève, début/fin, compte rendu) arrive au lot 4.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.utils import timezone

WEEKDAYS = [(0, "Lundi"), (1, "Mardi"), (2, "Mercredi"), (3, "Jeudi"), (4, "Vendredi"), (5, "Samedi"), (6, "Dimanche")]
LOCAL_TZ = ZoneInfo(settings.TIME_ZONE)


class TutorAvailability(models.Model):
    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.CASCADE, related_name="availabilities")
    weekday = models.PositiveSmallIntegerField("jour", choices=WEEKDAYS)
    start_time = models.TimeField("début")
    end_time = models.TimeField("fin")

    class Meta:
        ordering = ["tutor", "weekday", "start_time"]
        verbose_name = "disponibilité"

    def __str__(self) -> str:
        return f"{self.get_weekday_display()} {self.start_time:%H:%M}–{self.end_time:%H:%M}"


class WeeklySlot(models.Model):
    assignment = models.ForeignKey("matching.Assignment", on_delete=models.CASCADE, related_name="slots",
                                   verbose_name="affectation")
    weekday = models.PositiveSmallIntegerField("jour", choices=WEEKDAYS)
    start_time = models.TimeField("heure de début")
    duration_minutes = models.PositiveSmallIntegerField("durée (min)", default=90)
    starts_on = models.DateField("à partir du")
    ends_on = models.DateField("jusqu'au", null=True, blank=True)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        verbose_name = "créneau hebdomadaire"
        verbose_name_plural = "créneaux hebdomadaires"

    def __str__(self) -> str:
        return f"{self.assignment} · {self.get_weekday_display()} {self.start_time:%H:%M}"

    @property
    def end_time(self):
        return (datetime.combine(datetime.today(), self.start_time) + timedelta(minutes=self.duration_minutes)).time()

    def clean(self):
        from django.core.exceptions import ValidationError

        from .services import SchedulingError, check_slot

        try:
            check_slot(self)
        except SchedulingError as exc:
            raise ValidationError(str(exc)) from exc


class Session(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planifiée"
        CANCELLED = "cancelled", "Annulée"

    assignment = models.ForeignKey("matching.Assignment", on_delete=models.PROTECT, related_name="sessions")
    slot = models.ForeignKey(WeeklySlot, null=True, blank=True, on_delete=models.SET_NULL, related_name="sessions")
    occurrence_date = models.DateField("date prévue au planning")
    scheduled_start = models.DateTimeField("début prévu", db_index=True)
    scheduled_end = models.DateTimeField("fin prévue")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNED, db_index=True)
    cancel_reason = models.CharField("motif d'annulation", max_length=300, blank=True)
    cancelled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    cancelled_at = models.DateTimeField(null=True, blank=True)
    late_cancellation = models.BooleanField("annulation tardive", default=False)
    rescheduled_from = models.DateTimeField("début initial (si déplacée)", null=True, blank=True)
    reminder_24h_sent = models.BooleanField(default=False)
    reminder_1h_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["scheduled_start"]
        verbose_name = "séance"
        constraints = [
            models.UniqueConstraint(fields=["slot", "occurrence_date"], name="one_session_per_slot_occurrence")
        ]

    def __str__(self) -> str:
        return f"{self.assignment.subject} · {self.local_label()}"

    def local_label(self) -> str:
        start = timezone.localtime(self.scheduled_start, LOCAL_TZ)
        days = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
        months = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
        return f"{days[start.weekday()]} {start.day} {months[start.month - 1]} à {start:%H:%M}"
