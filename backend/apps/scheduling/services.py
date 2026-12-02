from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.audit import services as audit
from apps.core import events

from .models import LOCAL_TZ, Session, TutorAvailability, WeeklySlot


class SchedulingError(Exception):
    pass


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def _overlap(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return a_start < b_end and b_start < a_end


# --- Disponibilités du tuteur ----------------------------------------------

@transaction.atomic
def set_availability(*, tutor, ranges: list[dict]) -> list[TutorAvailability]:
    clean = []
    for r in ranges:
        wd, start, end = int(r["weekday"]), r["start_time"], r["end_time"]
        if not 0 <= wd <= 6 or start >= end:
            raise SchedulingError("Plage horaire invalide.")
        if start < time(6, 0) or end > time(22, 0):
            raise SchedulingError("Les cours ont lieu entre 6 h et 22 h.")
        for other in clean:
            if other.weekday == wd and _overlap(_minutes(start), _minutes(end), _minutes(other.start_time),
                                                _minutes(other.end_time)):
                raise SchedulingError("Deux plages se chevauchent le même jour.")
        clean.append(TutorAvailability(tutor=tutor, weekday=wd, start_time=start, end_time=end))
    TutorAvailability.objects.filter(tutor=tutor).delete()
    return TutorAvailability.objects.bulk_create(clean)


# --- Créneaux hebdomadaires ------------------------------------------------

def check_slot(slot: WeeklySlot) -> None:
    """Vérifie un créneau : affectation active, dans les disponibilités du tuteur, sans conflit."""
    a = slot.assignment
    if not a.active:
        raise SchedulingError("L'affectation n'est plus active.")
    if slot.duration_minutes < 30 or slot.duration_minutes > 240:
        raise SchedulingError("Durée entre 30 min et 4 h.")
    start, end = _minutes(slot.start_time), _minutes(slot.start_time) + slot.duration_minutes
    avail = TutorAvailability.objects.filter(tutor=a.tutor)
    if avail.exists() and not any(
        av.weekday == slot.weekday and _minutes(av.start_time) <= start and end <= _minutes(av.end_time)
        for av in avail
    ):
        raise SchedulingError("Hors des disponibilités déclarées par le tuteur.")
    others = WeeklySlot.objects.filter(active=True, weekday=slot.weekday).filter(
        Q(assignment__tutor=a.tutor) | Q(assignment__learner=a.learner)).exclude(pk=slot.pk)
    for o in others:
        if _overlap(start, end, _minutes(o.start_time), _minutes(o.start_time) + o.duration_minutes):
            who = "le tuteur" if o.assignment.tutor_id == a.tutor_id else "l'élève"
            raise SchedulingError(f"Conflit : {who} a déjà un cours le {o.get_weekday_display().lower()} "
                                  f"à {o.start_time:%H:%M}.")


@transaction.atomic
def create_slot(*, actor, assignment, weekday: int, start_time: time, duration_minutes: int = 90,
                starts_on: date | None = None, ends_on: date | None = None) -> WeeklySlot:
    slot = WeeklySlot(assignment=assignment, weekday=weekday, start_time=start_time,
                      duration_minutes=duration_minutes, starts_on=starts_on or timezone.localdate(),
                      ends_on=ends_on, created_by=actor)
    check_slot(slot)
    slot.save()
    generate_for_slot(slot)
    events.publish(events.SCHEDULE_CREATED, {"slot_id": slot.pk})
    return slot


def _aware(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=LOCAL_TZ)


def _family_paused(assignment) -> bool:
    return assignment.learner.parent.user.status != "active" or assignment.tutor.user.status != "active"


def generate_for_slot(slot: WeeklySlot, horizon_days: int | None = None) -> int:
    if not slot.active or not slot.assignment.active or _family_paused(slot.assignment):
        return 0
    horizon = horizon_days or settings.SCHEDULING_HORIZON_DAYS
    today = timezone.localdate()
    first = max(today, slot.starts_on)
    last = today + timedelta(days=horizon)
    if slot.ends_on:
        last = min(last, slot.ends_on)
    created = 0
    d = first + timedelta(days=(slot.weekday - first.weekday()) % 7)
    while d <= last:
        start = _aware(d, slot.start_time)
        if start > timezone.now():
            from apps.staffing.services import replacement_on

            rep = replacement_on(slot.assignment, d)
            _, made = Session.objects.get_or_create(slot=slot, occurrence_date=d, defaults={
                "assignment": slot.assignment, "scheduled_start": start,
                "scheduled_end": start + timedelta(minutes=slot.duration_minutes),
                "substitute": rep.substitute if rep else None,
                "substitution_note": rep.reason[:200] if rep else ""})
            created += made
        d += timedelta(days=7)
    return created


def generate_all(horizon_days: int | None = None) -> int:
    return sum(generate_for_slot(s, horizon_days) for s in
               WeeklySlot.objects.filter(active=True, assignment__active=True).select_related(
                   "assignment__learner__parent__user", "assignment__tutor__user"))


# --- Annulation et report --------------------------------------------------

def _role_on(session: Session, user: User) -> str | None:
    a = session.assignment
    if user.is_staff:
        return "admin"
    if user.role == User.Role.PARENT and a.learner.parent.user_id == user.pk:
        return "parent"
    if session.is_taught_by(user):
        return "tutor"
    return None


@transaction.atomic
def cancel_session(*, actor: User, session: Session, reason: str, request=None) -> Session:
    if _role_on(session, actor) is None:
        raise SchedulingError("Séance introuvable.")
    if session.status != Session.Status.PLANNED or session.scheduled_start <= timezone.now():
        raise SchedulingError("Seule une séance à venir peut être annulée.")
    if len(reason.strip()) < 5:
        raise SchedulingError("Indiquez le motif de l'annulation.")
    notice = timedelta(hours=settings.SCHEDULING_CANCEL_NOTICE_HOURS)
    session.status = Session.Status.CANCELLED
    session.cancel_reason = reason.strip()[:300]
    session.cancelled_by = actor
    session.cancelled_at = timezone.now()
    session.late_cancellation = session.scheduled_start - timezone.now() < notice
    session.save()
    audit.log("session_cancelled", actor=actor, target=session, reason=reason, request=request,
              metadata={"late": session.late_cancellation})
    events.publish(events.SESSION_CANCELLED, {"session_id": session.pk})
    return session


@transaction.atomic
def reschedule_session(*, actor: User, session: Session, new_start: datetime, request=None) -> Session:
    role = _role_on(session, actor)
    if role not in ("tutor", "admin"):
        raise SchedulingError("Seuls le tuteur et l'administration peuvent déplacer une séance.")
    if session.status != Session.Status.PLANNED:
        raise SchedulingError("Cette séance n'est plus planifiée.")
    if timezone.is_naive(new_start):
        new_start = new_start.replace(tzinfo=LOCAL_TZ)
    if new_start < timezone.now() + timedelta(hours=2):
        raise SchedulingError("Le nouvel horaire doit être au moins 2 h plus tard.")
    local = timezone.localtime(new_start, LOCAL_TZ)
    if not time(6, 0) <= local.time() <= time(21, 0):
        raise SchedulingError("Les cours ont lieu entre 6 h et 22 h.")
    duration = session.scheduled_end - session.scheduled_start
    new_end = new_start + duration
    a = session.assignment
    t = session.effective_tutor
    clash = Session.objects.filter(status=Session.Status.PLANNED, scheduled_start__lt=new_end,
                                   scheduled_end__gt=new_start).filter(
        Q(assignment__tutor=t, substitute__isnull=True) | Q(substitute=t)
        | Q(assignment__learner=a.learner)).exclude(pk=session.pk)
    if clash.exists():
        raise SchedulingError("Conflit avec une autre séance du tuteur ou de l'élève.")
    if session.rescheduled_from is None:
        session.rescheduled_from = session.scheduled_start
    session.scheduled_start, session.scheduled_end = new_start, new_end
    session.reminder_24h_sent = session.reminder_1h_sent = False
    session.save()
    audit.log("session_rescheduled", actor=actor, target=session, request=request,
              metadata={"from": session.rescheduled_from.isoformat(), "to": new_start.isoformat()})
    events.publish(events.SESSION_RESCHEDULED, {"session_id": session.pk})
    return session


# --- Rappels ---------------------------------------------------------------

def send_reminders(now: datetime | None = None) -> int:
    from apps.notifications.services import notify

    now = now or timezone.now()
    sent = 0
    base = Session.objects.filter(status=Session.Status.PLANNED, scheduled_start__gt=now).select_related(
        "assignment__learner__parent__user", "assignment__learner__user", "assignment__tutor__user",
        "assignment__subject")
    for s in base.filter(scheduled_start__lte=now + timedelta(hours=24), reminder_24h_sent=False):
        if _family_paused(s.assignment):
            continue
        a = s.assignment
        if s.scheduled_start - now > timedelta(hours=1):
            text = f"{a.subject.name} avec {s.effective_tutor.user.get_full_name()} {s.local_label()}."
            notify(a.learner.parent.user, "SESSION_REMINDER", f"Demain : cours de {a.learner.first_name}", text,
                   url="/parent/calendrier", reminder=True)
            notify(a.learner.user, "SESSION_REMINDER", "Cours demain", text, url="/eleve", reminder=True)
            notify(s.effective_tutor.user, "SESSION_REMINDER", "Séance demain",
                   f"{a.learner.first_name} · {a.subject.name} {s.local_label()}.", url="/tuteur", reminder=True)
            sent += 1
        s.reminder_24h_sent = True
        s.save(update_fields=["reminder_24h_sent"])
    for s in base.filter(scheduled_start__lte=now + timedelta(hours=1), reminder_1h_sent=False):
        if _family_paused(s.assignment):
            continue
        a = s.assignment
        notify(a.learner.parent.user, "SESSION_REMINDER", "Cours dans 1 heure",
               f"{a.learner.first_name} · {a.subject.name} {s.local_label()}.", url="/parent/calendrier",
               reminder=True)
        notify(s.effective_tutor.user, "SESSION_REMINDER", "Séance dans 1 heure",
               f"{a.learner.first_name} · {a.subject.name} {s.local_label()}.", url="/tuteur", reminder=True)
        s.reminder_1h_sent = True
        s.save(update_fields=["reminder_1h_sent"])
        sent += 1
    return sent


# --- Fin d'affectation -----------------------------------------------------

@events.subscribe(events.ASSIGNMENT_ENDED)
def _on_assignment_ended(payload):
    actor = User.objects.filter(pk=payload.get("actor_id")).first()
    WeeklySlot.objects.filter(assignment_id=payload["assignment_id"]).update(active=False)
    Session.objects.filter(assignment_id=payload["assignment_id"], status=Session.Status.PLANNED,
                           scheduled_start__gt=timezone.now()).update(
        status=Session.Status.CANCELLED, cancel_reason=f"Fin d'affectation : {payload.get('reason', '')}"[:300],
        cancelled_by=actor, cancelled_at=timezone.now())
