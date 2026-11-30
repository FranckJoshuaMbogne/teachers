"""Cycle de vie d'une séance (cahier des charges §6).

planifiée → démarrée (code de l'élève, heure serveur) → terminée (compte rendu)
          → confirmée (par le parent, ou d'office après 24 h) ou contestée (ticket).
"""
import hmac
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.accounts.models import User
from apps.audit import services as audit
from apps.core import events
from apps.scheduling.models import Session
from apps.support import services as support
from apps.support.models import Ticket

from .models import SessionReport

SESSION_STARTED = "SESSION_STARTED"
SESSION_COMPLETED = "SESSION_COMPLETED"
SESSION_DISPUTED = "SESSION_DISPUTED"
ONLINE_REQUESTED = "ONLINE_REQUESTED"
ONLINE_LINK_READY = "ONLINE_LINK_READY"


class TrackingError(Exception):
    pass


def _is_tutor(user: User, s: Session) -> bool:
    return user.role == User.Role.TUTOR and s.assignment.tutor.user_id == user.pk


def _is_parent(user: User, s: Session) -> bool:
    return user.role == User.Role.PARENT and s.assignment.learner.parent.user_id == user.pk


def _paused(s: Session) -> bool:
    return s.assignment.learner.parent.user.status != "active"


def _clean_device_time(device_time: datetime | None) -> datetime | None:
    if device_time is None:
        return None
    if timezone.is_naive(device_time):
        device_time = timezone.make_aware(device_time)
    return device_time


def start(*, tutor: User, session: Session, code: str = "", device_time: datetime | None = None,
          offline: bool = False, request=None) -> Session:
    s = Session.objects.select_related("assignment__tutor", "assignment__learner__parent__user").get(pk=session.pk)
    if not _is_tutor(tutor, s):
        raise TrackingError("Séance introuvable.")
    if _paused(s):
        raise TrackingError("Les séances de cette famille sont suspendues par l'administration.")
    if s.status != Session.Status.PLANNED:
        raise TrackingError("Cette séance n'est pas en attente de démarrage.")
    now = timezone.now()
    window = timedelta(minutes=settings.SESSION_START_WINDOW_MINUTES)
    device_time = _clean_device_time(device_time)
    reference = device_time if offline and device_time else now
    if not (s.scheduled_start - window <= reference <= s.scheduled_end):
        raise TrackingError("Le cours ne peut démarrer qu'entre 30 min avant l'heure prévue et sa fin prévue.")
    if s.mode == Session.Mode.HOME:
        if s.start_attempts >= settings.SESSION_CODE_MAX_ATTEMPTS:
            raise TrackingError("Trop de codes faux. Le parent peut valider depuis son espace ou appeler le service.")
        if not hmac.compare_digest((code or "").strip(), s.start_code):
            # Compté hors transaction : l'échec doit rester enregistré.
            Session.objects.filter(pk=s.pk).update(start_attempts=F("start_attempts") + 1)
            raise TrackingError("Code incorrect. Demandez à l'élève le code affiché dans son espace.")
    if offline and (device_time is None or device_time > now or now - device_time > timedelta(hours=6)):
        raise TrackingError("Heure du téléphone incohérente pour une synchronisation hors ligne.")

    with transaction.atomic():
        s = Session.objects.select_for_update().get(pk=s.pk)
        if s.status != Session.Status.PLANNED:
            raise TrackingError("Cette séance a déjà démarré.")
        s.start_method = "code_eleve" if s.mode == Session.Mode.HOME else "en_ligne"
        if offline:
            # Saisie hors ligne : on garde l'heure du téléphone, signalée « validation différée ».
            s.actual_start, s.deferred_validation = device_time, True
        else:
            s.actual_start = now
        s.device_start_time = device_time
        s.status = Session.Status.STARTED
        s.save()
        audit.log("session_started", actor=tutor, target=s, request=request,
                  metadata={"method": s.start_method, "deferred": s.deferred_validation})
        events.publish(SESSION_STARTED, {"session_id": s.pk})
    return s


@transaction.atomic
def parent_validate_start(*, parent: User, session: Session, request=None) -> Session:
    """Secours : le parent valide lui-même le début (cours à domicile sans code, ou cours en ligne)."""
    s = Session.objects.select_for_update().get(pk=session.pk)
    if not _is_parent(parent, s):
        raise TrackingError("Séance introuvable.")
    if s.status == Session.Status.STARTED and s.mode == Session.Mode.ONLINE:
        s.parent_confirmed_start = True
        s.save(update_fields=["parent_confirmed_start"])
        return s
    if s.status != Session.Status.PLANNED:
        raise TrackingError("Cette séance n'est pas en attente de démarrage.")
    now = timezone.now()
    if not (s.scheduled_start - timedelta(minutes=settings.SESSION_START_WINDOW_MINUTES) <= now <= s.scheduled_end):
        raise TrackingError("Le cours ne peut démarrer qu'autour de l'heure prévue.")
    s.status, s.actual_start, s.start_method, s.parent_confirmed_start = Session.Status.STARTED, now, "parent", True
    s.save()
    audit.log("session_started", actor=parent, target=s, request=request, metadata={"method": "parent"})
    events.publish(SESSION_STARTED, {"session_id": s.pk})
    return s


REPORT_FIELDS = ("chapters", "exercises", "participation", "homework", "recommendation")


@transaction.atomic
def finish(*, tutor: User, session: Session, report: dict, device_time: datetime | None = None,
           offline: bool = False, request=None) -> Session:
    s = Session.objects.select_for_update().get(pk=session.pk)
    if not _is_tutor(tutor, s):
        raise TrackingError("Séance introuvable.")
    if s.status != Session.Status.STARTED:
        raise TrackingError("La séance n'a pas démarré.")
    if len((report.get("chapters") or "").strip()) < 3 or len((report.get("exercises") or "").strip()) < 3:
        raise TrackingError("Le compte rendu doit indiquer les notions abordées et les exercices réalisés.")
    if report.get("participation") not in (1, 2, 3, 4, 5):
        raise TrackingError("Indiquez la participation de l'élève (1 à 5).")
    now = timezone.now()
    device_time = _clean_device_time(device_time)
    if offline:
        if device_time is None or device_time > now or device_time <= s.actual_start:
            raise TrackingError("Heure du téléphone incohérente pour une synchronisation hors ligne.")
        s.actual_end, s.deferred_validation = device_time, True
    else:
        s.actual_end = now
    s.device_end_time = device_time
    if s.actual_end - s.actual_start < timedelta(minutes=5):
        raise TrackingError("Séance de moins de 5 minutes : contactez le service si c'est une erreur.")
    SessionReport.objects.create(session=s, **{k: report.get(k) or "" for k in REPORT_FIELDS if k != "participation"},
                                 participation=report["participation"])
    s.status = Session.Status.COMPLETED
    s.confirm_deadline = now + timedelta(hours=settings.SESSION_DISPUTE_HOURS)
    s.save()
    audit.log("session_completed", actor=tutor, target=s, request=request,
              metadata={"minutes": s.duration_minutes, "deferred": s.deferred_validation})
    events.publish(SESSION_COMPLETED, {"session_id": s.pk})
    return s


@transaction.atomic
def confirm(*, parent: User, session: Session) -> Session:
    s = Session.objects.select_for_update().get(pk=session.pk)
    if not _is_parent(parent, s):
        raise TrackingError("Séance introuvable.")
    if s.status != Session.Status.COMPLETED:
        raise TrackingError("Cette séance n'attend pas de confirmation.")
    s.status, s.confirmed_at = Session.Status.CONFIRMED, timezone.now()
    s.save(update_fields=["status", "confirmed_at"])
    return s


@transaction.atomic
def dispute(*, parent: User, session: Session, reason: str, request=None) -> Ticket:
    s = Session.objects.select_for_update().get(pk=session.pk)
    if not _is_parent(parent, s):
        raise TrackingError("Séance introuvable.")
    if s.status != Session.Status.COMPLETED or (s.confirm_deadline and timezone.now() > s.confirm_deadline):
        raise TrackingError("Le délai de contestation (24 h après le compte rendu) est dépassé.")
    if len(reason.strip()) < 10:
        raise TrackingError("Décrivez le problème (durée, retard, absence…).")
    s.status = Session.Status.DISPUTED
    s.save(update_fields=["status"])
    ticket = support.open_ticket(user=parent, category=Ticket.Category.DISPUTE, session=s,
                                 subject=f"Contestation : {s.assignment.subject.name} {s.local_label()}",
                                 description=reason)
    audit.log("session_disputed", actor=parent, target=s, reason=reason, request=request)
    events.publish(SESSION_DISPUTED, {"session_id": s.pk})
    return ticket


def report_incident(*, user: User, session: Session, description: str) -> Ticket:
    if not (_is_parent(user, session) or _is_tutor(user, session)):
        raise TrackingError("Séance introuvable.")
    if len(description.strip()) < 10:
        raise TrackingError("Décrivez l'incident en quelques mots.")
    return support.open_ticket(user=user, category=Ticket.Category.INCIDENT, session=session,
                               subject=f"Incident : {session.assignment.subject.name} {session.local_label()}",
                               description=description)


@transaction.atomic
def request_online(*, parent: User, session: Session, reason: str) -> Session:
    """Cours en ligne de secours : seul le parent le demande, en cas d'empêchement grave."""
    s = Session.objects.select_for_update().get(pk=session.pk)
    if not _is_parent(parent, s):
        raise TrackingError("Séance introuvable.")
    if s.status != Session.Status.PLANNED or s.scheduled_start <= timezone.now():
        raise TrackingError("Seule une séance à venir peut passer en ligne.")
    if len(reason.strip()) < 10:
        raise TrackingError("Indiquez l'empêchement en quelques mots.")
    s.mode, s.online_reason = Session.Mode.ONLINE, reason.strip()[:300]
    s.save(update_fields=["mode", "online_reason"])
    from apps.audit.models import ConsentRecord

    ConsentRecord.objects.create(parent=parent, learner=s.assignment.learner,
                                 kind=ConsentRecord.Kind.ONLINE_RECORDING)
    events.publish(ONLINE_REQUESTED, {"session_id": s.pk})
    return s


@transaction.atomic
def set_meeting_url(*, actor: User, session: Session, url: str) -> Session:
    if not url.startswith("https://meet.google.com/"):
        raise TrackingError("Collez un lien Google Meet (https://meet.google.com/…).")
    session.meeting_url = url
    session.save(update_fields=["meeting_url"])
    events.publish(ONLINE_LINK_READY, {"session_id": session.pk})
    return session


@transaction.atomic
def admin_close(*, actor: User, session: Session, actual_end: datetime, reason: str) -> Session:
    """Clôture par l'administration quand le tuteur a oublié de terminer : heure et motif obligatoires."""
    if session.status != Session.Status.STARTED:
        raise TrackingError("Seule une séance en cours peut être clôturée.")
    if not reason.strip():
        raise TrackingError("Le motif est obligatoire.")
    if actual_end <= session.actual_start or actual_end > timezone.now():
        raise TrackingError("Heure de fin incohérente.")
    session.actual_end, session.closed_by_admin_reason = actual_end, reason.strip()[:300]
    session.status = Session.Status.COMPLETED
    session.confirm_deadline = timezone.now() + timedelta(hours=settings.SESSION_DISPUTE_HOURS)
    session.save()
    audit.log("session_closed_by_admin", actor=actor, target=session, reason=reason,
              metadata={"end": actual_end.isoformat()})
    events.publish(SESSION_COMPLETED, {"session_id": session.pk})
    return session


def watch(now: datetime | None = None) -> dict:
    """Tâche périodique : retards, oublis de clôture, confirmations d'office."""
    from apps.notifications.services import notify

    now = now or timezone.now()
    grace = timedelta(minutes=settings.SESSION_LATE_GRACE_MINUTES)
    counts = {"late": 0, "end_reminders": 0, "auto_confirmed": 0}
    late = Session.objects.filter(status=Session.Status.PLANNED, late_alert_sent=False,
                                  scheduled_start__lte=now - grace, scheduled_end__gt=now).select_related(
        "assignment__learner__parent__user", "assignment__tutor__user", "assignment__subject")
    for s in late:
        if _paused(s):
            continue
        a = s.assignment
        notify(a.learner.parent.user, "TUTOR_LATE", "Cours pas encore démarré",
               f"Le cours de {a.learner.first_name} ({a.subject.name}) prévu à "
               f"{timezone.localtime(s.scheduled_start):%H:%M} n'a pas démarré. Le service Teachers est prévenu.",
               url="/parent/calendrier", critical=True)
        notify(a.tutor.user, "TUTOR_LATE", "Séance non démarrée",
               f"{a.learner.first_name} vous attend depuis {timezone.localtime(s.scheduled_start):%H:%M}.",
               url="/tuteur", critical=True)
        support.notify_staff("Tuteur en retard", f"{a.tutor.user.get_full_name()} · {a.learner.first_name} · "
                                                 f"{a.subject.name} {s.local_label()}",
                             url=f"/admin/scheduling/session/{s.pk}/change/")
        s.late_alert_sent = True
        s.save(update_fields=["late_alert_sent"])
        counts["late"] += 1
    forgot = Session.objects.filter(status=Session.Status.STARTED, end_reminder_sent=False,
                                    scheduled_end__lte=now - timedelta(minutes=60)).select_related(
        "assignment__tutor__user", "assignment__learner")
    for s in forgot:
        notify(s.assignment.tutor.user, "SESSION_NOT_CLOSED", "Séance non terminée",
               f"Terminez la séance de {s.assignment.learner.first_name} et envoyez le compte rendu.",
               url="/tuteur", critical=True)
        s.end_reminder_sent = True
        s.save(update_fields=["end_reminder_sent"])
        counts["end_reminders"] += 1
    counts["auto_confirmed"] = Session.objects.filter(status=Session.Status.COMPLETED,
                                                      confirm_deadline__lte=now).update(
        status=Session.Status.CONFIRMED, confirmed_at=now)
    return counts
