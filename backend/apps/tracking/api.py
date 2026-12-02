from datetime import datetime, time, timedelta

from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import any_user, learner_only, parent_only, tutor_only
from apps.accounts.models import User
from apps.scheduling.models import LOCAL_TZ, Session

from . import services

router = Router(tags=["tracking"])


class CodeOut(Schema):
    session_id: int
    subject: str
    learner: str
    start: str
    code: str


class StartIn(Schema):
    code: str = ""
    device_time: datetime | None = None
    offline: bool = False


class FinishIn(Schema):
    chapters: str
    exercises: str
    participation: int
    homework: str = ""
    recommendation: str = ""
    device_time: datetime | None = None
    offline: bool = False


class ReasonIn(Schema):
    reason: str


class ReportOut(Schema):
    chapters: str
    exercises: str
    participation: int
    homework: str
    recommendation: str
    submitted_at: str


class DetailOut(Schema):
    id: int
    subject: str
    learner: str
    tutor: str
    status: str
    status_label: str
    mode: str
    meeting_url: str
    scheduled_start: str
    actual_start: str | None
    actual_end: str | None
    duration_minutes: int | None
    deferred_validation: bool
    confirm_deadline: str | None
    report: ReportOut | None
    can_confirm: bool


def _iso(dt):
    return timezone.localtime(dt, LOCAL_TZ).isoformat() if dt else None


def _session_for(user: User, session_id: int) -> Session:
    s = Session.objects.select_related("assignment__learner__parent__user", "assignment__learner__user",
                                       "assignment__tutor__user", "assignment__subject",
                                       "assignment__learner__subsystem").filter(pk=session_id).first()
    a = s.assignment if s else None
    if s is None or not (
        (user.role == User.Role.PARENT and a.learner.parent.user_id == user.pk)
        or (user.role == User.Role.LEARNER and a.learner.user_id == user.pk)
        or (user.role == User.Role.TUTOR and (a.tutor.user_id == user.pk or s.is_taught_by(user)))
    ):
        raise HttpError(404, "Séance introuvable.")
    return s


def detail_out(s: Session, user: User) -> dict:
    a = s.assignment
    r = getattr(s, "report", None)
    return {
        "id": s.pk, "subject": a.subject.label(a.learner.subsystem.code), "learner": a.learner.first_name,
        "tutor": s.effective_tutor.user.get_full_name(), "status": s.status, "status_label": s.get_status_display(),
        "mode": s.mode, "meeting_url": s.meeting_url, "scheduled_start": _iso(s.scheduled_start),
        "actual_start": _iso(s.actual_start), "actual_end": _iso(s.actual_end),
        "duration_minutes": s.duration_minutes, "deferred_validation": s.deferred_validation,
        "confirm_deadline": _iso(s.confirm_deadline),
        "report": None if r is None else {
            "chapters": r.chapters, "exercises": r.exercises, "participation": r.participation,
            "homework": r.homework, "recommendation": r.recommendation, "submitted_at": _iso(r.submitted_at)},
        "can_confirm": user.role == User.Role.PARENT and s.status == Session.Status.COMPLETED,
    }


def _today_codes(qs) -> list[dict]:
    today = timezone.localdate()
    begin = datetime.combine(today, time.min, tzinfo=LOCAL_TZ)
    qs = qs.filter(status=Session.Status.PLANNED, mode=Session.Mode.HOME, scheduled_start__gte=begin,
                   scheduled_start__lt=begin + timedelta(days=1)).select_related(
        "assignment__subject", "assignment__learner__subsystem")
    return [{"session_id": s.pk, "subject": s.assignment.subject.label(s.assignment.learner.subsystem.code),
             "learner": s.assignment.learner.first_name, "start": _iso(s.scheduled_start), "code": s.start_code}
            for s in qs.order_by("scheduled_start")]


@router.get("/codes", response=list[CodeOut], auth=learner_only)
def learner_codes(request):
    """Le code du jour : l'élève le donne au tuteur à son arrivée. Le tuteur ne le voit jamais."""
    return _today_codes(Session.objects.filter(assignment__learner__user=request.user))


@router.get("/parent/codes", response=list[CodeOut], auth=parent_only)
def parent_codes(request):
    return _today_codes(Session.objects.filter(assignment__learner__parent__user=request.user))


@router.get("/sessions/{session_id}", response=DetailOut, auth=any_user)
def session_detail(request, session_id: int):
    return detail_out(_session_for(request.user, session_id), request.user)


@router.post("/sessions/{session_id}/start", response=DetailOut, auth=tutor_only)
def start(request, session_id: int, data: StartIn):
    s = services.start(tutor=request.user, session=_session_for(request.user, session_id), code=data.code,
                       device_time=data.device_time, offline=data.offline, request=request)
    return detail_out(s, request.user)


@router.post("/sessions/{session_id}/parent-start", response=DetailOut, auth=parent_only)
def parent_start(request, session_id: int):
    s = services.parent_validate_start(parent=request.user, session=_session_for(request.user, session_id),
                                       request=request)
    return detail_out(s, request.user)


@router.post("/sessions/{session_id}/finish", response=DetailOut, auth=tutor_only)
def finish(request, session_id: int, data: FinishIn):
    report = data.dict(exclude={"device_time", "offline"})
    s = services.finish(tutor=request.user, session=_session_for(request.user, session_id), report=report,
                        device_time=data.device_time, offline=data.offline, request=request)
    return detail_out(s, request.user)


@router.post("/sessions/{session_id}/confirm", response=DetailOut, auth=parent_only)
def confirm(request, session_id: int):
    s = services.confirm(parent=request.user, session=_session_for(request.user, session_id))
    return detail_out(s, request.user)


@router.post("/sessions/{session_id}/dispute", response=DetailOut, auth=parent_only)
def dispute(request, session_id: int, data: ReasonIn):
    s = _session_for(request.user, session_id)
    services.dispute(parent=request.user, session=s, reason=data.reason, request=request)
    s.refresh_from_db()
    return detail_out(s, request.user)


@router.post("/sessions/{session_id}/incident", response=dict, auth=any_user)
def incident(request, session_id: int, data: ReasonIn):
    t = services.report_incident(user=request.user, session=_session_for(request.user, session_id),
                                 description=data.reason)
    return {"detail": f"Signalement #{t.pk} envoyé au service Teachers."}


@router.post("/sessions/{session_id}/online", response=DetailOut, auth=parent_only)
def request_online(request, session_id: int, data: ReasonIn):
    s = services.request_online(parent=request.user, session=_session_for(request.user, session_id),
                                reason=data.reason)
    return detail_out(s, request.user)
