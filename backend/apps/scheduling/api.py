from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import any_user, tutor_only
from apps.accounts.models import User

from . import services
from .models import LOCAL_TZ, Session, TutorAvailability

router = Router(tags=["scheduling"])


class SessionOut(Schema):
    id: int
    start: str
    end: str
    status: str
    status_label: str
    mode: str
    meeting_url: str
    actual_start: str | None
    actual_end: str | None
    duration_minutes: int | None
    can_start: bool
    can_finish: bool
    can_confirm: bool
    can_go_online: bool
    subject: str
    learner: str
    tutor: str
    cancel_reason: str
    rescheduled: bool
    paused: bool
    can_cancel: bool
    can_reschedule: bool
    substitute: str | None = None
    is_substitute: bool = False


class CancelIn(Schema):
    reason: str


class RescheduleIn(Schema):
    start: datetime


class RangeIO(Schema):
    weekday: int
    start_time: time
    end_time: time


def _sessions_for(user: User):
    qs = Session.objects.select_related("assignment__learner__parent__user", "assignment__learner__subsystem",
                                        "assignment__tutor__user", "assignment__subject", "substitute__user")
    if user.role == User.Role.PARENT:
        return qs.filter(assignment__learner__parent__user=user)
    if user.role == User.Role.LEARNER:
        return qs.filter(assignment__learner__user=user)
    if user.role == User.Role.TUTOR:
        # Ses séances (y compris celles assurées par un remplaçant) et celles qu'il remplace.
        return qs.filter(Q(assignment__tutor__user=user) | Q(substitute__user=user))
    return qs.none()


def _out(s: Session, user: User) -> dict:
    a = s.assignment
    now = timezone.now()
    future = s.status == Session.Status.PLANNED and s.scheduled_start > now
    paused = a.learner.parent.user.status != "active"
    startable = (s.status == Session.Status.PLANNED and not paused
                 and s.scheduled_start - timedelta(minutes=settings.SESSION_START_WINDOW_MINUTES) <= now <= s.scheduled_end)
    local = lambda dt: timezone.localtime(dt, LOCAL_TZ).isoformat() if dt else None  # noqa: E731
    return {
        "id": s.pk, "start": timezone.localtime(s.scheduled_start, LOCAL_TZ).isoformat(),
        "end": timezone.localtime(s.scheduled_end, LOCAL_TZ).isoformat(), "status": s.status,
        "status_label": s.get_status_display(), "mode": s.mode, "meeting_url": s.meeting_url,
        "actual_start": local(s.actual_start), "actual_end": local(s.actual_end),
        "duration_minutes": s.duration_minutes,
        "can_start": startable and (user.role == User.Role.PARENT or s.is_taught_by(user)),
        "can_finish": s.status == Session.Status.STARTED and s.is_taught_by(user),
        "can_confirm": s.status == Session.Status.COMPLETED and user.role == User.Role.PARENT,
        "can_go_online": future and not paused and s.mode == Session.Mode.HOME and user.role == User.Role.PARENT,
        "subject": a.subject.label(a.learner.subsystem.code), "learner": a.learner.first_name,
        "tutor": s.effective_tutor.user.get_full_name(),  # jamais le numéro
        "substitute": s.substitute.user.get_full_name() if s.substitute_id else None,
        "is_substitute": bool(s.substitute_id) and s.substitute.user_id == user.pk,
        "cancel_reason": s.cancel_reason if s.status == Session.Status.CANCELLED else "",
        "rescheduled": s.rescheduled_from is not None, "paused": paused,
        "can_cancel": future and not paused and (user.role == User.Role.PARENT or s.is_taught_by(user)),
        "can_reschedule": future and not paused and s.is_taught_by(user),
    }


@router.get("/calendar", response=list[SessionOut], auth=any_user)
def calendar(request, start: date | None = None, days: int = 14):
    first = start or timezone.localdate()
    begin = datetime.combine(first, time.min, tzinfo=LOCAL_TZ)
    end = begin + timedelta(days=max(1, min(days, 62)))
    qs = _sessions_for(request.user).filter(scheduled_start__gte=begin, scheduled_start__lt=end)
    return [_out(s, request.user) for s in qs.order_by("scheduled_start")]


@router.get("/next", response=SessionOut | None, auth=any_user)
def next_session(request):
    s = _sessions_for(request.user).filter(status=Session.Status.PLANNED,
                                           scheduled_end__gt=timezone.now()).order_by("scheduled_start").first()
    return _out(s, request.user) if s else None


def _own_session(user: User, session_id: int) -> Session:
    s = _sessions_for(user).filter(pk=session_id).first()
    if s is None:
        raise HttpError(404, "Séance introuvable.")
    return s


@router.post("/sessions/{session_id}/cancel", response=SessionOut, auth=any_user)
def cancel(request, session_id: int, data: CancelIn):
    if request.user.role == User.Role.LEARNER:
        raise HttpError(403, "Demande à ton parent d'annuler le cours.")
    s = services.cancel_session(actor=request.user, session=_own_session(request.user, session_id),
                                reason=data.reason, request=request)
    return _out(s, request.user)


@router.post("/sessions/{session_id}/reschedule", response=SessionOut, auth=tutor_only)
def reschedule(request, session_id: int, data: RescheduleIn):
    s = services.reschedule_session(actor=request.user, session=_own_session(request.user, session_id),
                                    new_start=data.start, request=request)
    return _out(s, request.user)


@router.get("/availability", response=list[RangeIO], auth=tutor_only)
def get_availability(request):
    return TutorAvailability.objects.filter(tutor=request.user.tutor_profile)


@router.put("/availability", response=list[RangeIO], auth=tutor_only)
def put_availability(request, data: list[RangeIO]):
    return services.set_availability(tutor=request.user.tutor_profile, ranges=[r.dict() for r in data])
