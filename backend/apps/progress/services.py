"""Courbes de progression et rapport mensuel."""
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Avg
from django.utils import timezone

from apps.assessments.models import HomeAssessment
from apps.diagnostics.models import PlacementTest
from apps.notifications.services import notify
from apps.profiles.models import Learner
from apps.scheduling.models import Session

from .models import MonthlyReport

TZ = ZoneInfo(settings.TIME_ZONE)
DONE = (Session.Status.COMPLETED, Session.Status.CONFIRMED)


def series(learner: Learner) -> list[dict]:
    """Points (date, %) par matière : tests de niveau et évaluations à domicile."""
    out = []
    for subject in learner.subjects.all().order_by("name"):
        pts = [{"date": t.completed_at.date().isoformat(), "pct": t.score_pct, "source": "test"}
               for t in learner.placement_tests.filter(subject=subject, status="completed")]
        pts += [{"date": a.graded_at.date().isoformat(), "pct": a.score_pct, "source": "evaluation"}
                for a in HomeAssessment.objects.filter(assignment__learner=learner, assignment__subject=subject,
                                                       status="graded")]
        out.append({"subject_id": subject.pk, "subject": subject.label(learner.subsystem.code),
                    "points": sorted(pts, key=lambda p: p["date"])})
    return out


def month_stats(learner: Learner, period: date) -> dict:
    start = datetime.combine(period, time.min, tzinfo=TZ)
    end = datetime.combine(date(period.year + (period.month == 12), period.month % 12 + 1, 1), time.min, tzinfo=TZ)
    done = Session.objects.filter(assignment__learner=learner, status__in=DONE, scheduled_start__gte=start,
                                  scheduled_start__lt=end).select_related("report", "assignment__subject")
    minutes = sum(s.duration_minutes or 0 for s in done)
    participation = done.aggregate(a=Avg("report__participation"))["a"]
    cancelled = Session.objects.filter(assignment__learner=learner, status="cancelled", scheduled_start__gte=start,
                                       scheduled_start__lt=end).count()
    grades = [{"subject": a.assignment.subject.name, "score": float(a.score), "max": a.max_score}
              for a in HomeAssessment.objects.filter(assignment__learner=learner, status="graded",
                                                     graded_at__gte=start, graded_at__lt=end)]
    last = done.order_by("-scheduled_start").first()
    return {"sessions": done.count(), "hours": round(minutes / 60, 1), "cancelled": cancelled,
            "participation": round(participation, 1) if participation else None, "grades": grades,
            "last_recommendation": getattr(getattr(last, "report", None), "recommendation", "") if last else ""}


def send_monthly_reports(today: date | None = None) -> int:
    """Le 1er de chaque mois : bilan du mois écoulé pour chaque enfant suivi."""
    today = today or timezone.localdate()
    if today.day != 1:
        return 0
    prev = date(today.year - (today.month == 1), (today.month - 2) % 12 + 1, 1)
    sent = 0
    for lr in Learner.objects.filter(assignments__active=True).distinct().select_related("parent__user"):
        if MonthlyReport.objects.filter(learner=lr, period=prev).exists():
            continue
        stats = month_stats(lr, prev)
        if not stats["sessions"]:
            continue
        MonthlyReport.objects.create(learner=lr, period=prev, content=stats)
        grades = ", ".join(f"{g['subject']} {g['score']:g}/{g['max']}" for g in stats["grades"]) or "aucune"
        notify(lr.parent.user, "MONTHLY_REPORT", f"Bilan du mois de {lr.first_name}",
               f"{stats['sessions']} séance(s), {stats['hours']} h de cours, participation moyenne "
               f"{stats['participation'] or '—'}/5. Évaluations : {grades}. {stats['last_recommendation']}".strip(),
               url=f"/parent/enfant/{lr.pk}/progression")
        sent += 1
    return sent
