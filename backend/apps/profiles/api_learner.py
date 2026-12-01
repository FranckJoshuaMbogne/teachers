"""Espace élève (lot 1) : identité, classe, matières, tuteurs, numéro du service."""
from ninja import Router, Schema

from apps.accounts.auth import learner_only
from apps.core.models import SiteSetting

router = Router(tags=["learner"], auth=learner_only)


class TutorBySubject(Schema):
    subject: str
    tutor: str


class LearnerMeOut(Schema):
    first_name: str
    last_name: str
    matricule: str
    level: str
    series: str | None
    subjects: list[str]
    tutors: list[TutorBySubject]
    service_phone: str


@router.get("/me", response=LearnerMeOut)
def learner_me(request):
    lr = request.user.learner_profile
    ss = lr.subsystem.code
    tutors = [{"subject": a.subject.label(ss), "tutor": a.tutor.user.get_full_name()}
              for a in lr.assignments.filter(active=True).select_related("subject", "tutor__user")]
    return {"first_name": lr.first_name, "last_name": lr.last_name, "matricule": request.user.matricule,
            "level": lr.level.name, "series": lr.series.code if lr.series else None,
            "subjects": [s.label(ss) for s in lr.subjects.all()], "tutors": tutors,
            "service_phone": SiteSetting.load().service_phone}


class ThemeOut(Schema):
    state: str  # live (cours en cours), today (cours plus tard aujourd'hui), none
    subject: str | None
    color: str | None
    color_ink: str | None
    starts_at: str | None


@router.get("/theme", response=ThemeOut)
def learner_theme(request):
    """Ambiance de l'espace élève : la matière en cours, sinon celle du prochain cours du jour."""
    from django.utils import timezone

    from apps.scheduling.models import Session

    lr = request.user.learner_profile
    qs = Session.objects.filter(assignment__learner=lr).select_related("assignment__subject")
    now = timezone.now()
    s = qs.filter(status=Session.Status.STARTED).order_by("-actual_start").first()
    state = "live"
    if s is None:
        state = "today"
        local_today = timezone.localdate()
        s = qs.filter(status=Session.Status.PLANNED, scheduled_end__gte=now,
                      scheduled_start__date=local_today).order_by("scheduled_start").first()
        if s is None:
            # Plus de cours aujourd'hui : on garde la couleur du dernier cours de la journée.
            s = qs.filter(status__in=("completed", "confirmed"), scheduled_start__date=local_today) \
                .order_by("-scheduled_start").first()
    if s is None:
        return {"state": "none", "subject": None, "color": None, "color_ink": None, "starts_at": None}
    sub = s.assignment.subject
    return {"state": state, "subject": sub.label(lr.subsystem.code), "color": sub.color, "color_ink": sub.color_ink,
            "starts_at": s.scheduled_start.isoformat()}
