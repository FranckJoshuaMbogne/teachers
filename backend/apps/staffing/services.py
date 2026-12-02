"""Emplois du temps, absences, remplacements (un jour, une période) et changement définitif de tuteur."""
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit import services as audit
from apps.core import events
from apps.matching import engine
from apps.matching.models import Assignment
from apps.notifications.services import notify
from apps.profiles.models import TutorProfile
from apps.recruitment.models import TutorSkill
from apps.scheduling.models import LOCAL_TZ, Session, WeeklySlot
from apps.scheduling.services import SchedulingError, cancel_session, check_slot, generate_for_slot
from apps.support.services import notify_staff

from .models import LearnerAbsence, Replacement, TutorAbsence


class StaffingError(Exception):
    pass


def _day_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return (datetime.combine(start, time.min, tzinfo=LOCAL_TZ),
            datetime.combine(end + timedelta(days=1), time.min, tzinfo=LOCAL_TZ))


def _check_range(start: date, end: date, max_days: int = 120) -> None:
    if end < start:
        raise StaffingError("La date de fin doit être après la date de début.")
    if (end - start).days > max_days:
        raise StaffingError(f"Période trop longue ({max_days} jours maximum).")


def replacement_on(assignment, day: date):
    return Replacement.objects.filter(assignment=assignment, active=True, start_date__lte=day,
                                      end_date__gte=day).select_related("substitute").first()


def _tutor_sessions(tutor):
    """Séances assurées par ce tuteur (comme titulaire non remplacé ou comme remplaçant)."""
    return Session.objects.filter(Q(assignment__tutor=tutor, substitute__isnull=True) | Q(substitute=tutor))


# --- Absences des tuteurs ---------------------------------------------------------

def request_absence(*, tutor_user, start: date, end: date, kind: str, reason: str = "") -> TutorAbsence:
    tutor = tutor_user.tutor_profile
    _check_range(start, end, 90)
    if start < timezone.localdate():
        raise StaffingError("Une absence se déclare à l'avance (ou pour aujourd'hui).")
    if kind not in TutorAbsence.Kind.values:
        raise StaffingError("Motif inconnu.")
    if TutorAbsence.objects.filter(tutor=tutor, status__in=("requested", "approved"), start_date__lte=end,
                                   end_date__gte=start).exists():
        raise StaffingError("Une absence est déjà déclarée sur ces dates.")
    ab = TutorAbsence.objects.create(tutor=tutor, start_date=start, end_date=end, kind=kind, reason=reason.strip()[:500])
    n = impacted_sessions(ab).count()
    notify_staff("Demande d'absence", f"{tutor} · {start:%d/%m} → {end:%d/%m} · {n} séance(s) concernée(s)",
                 url=f"/admin/staffing/tutorabsence/{ab.pk}/change/")
    return ab


def cancel_absence(*, tutor_user, absence: TutorAbsence) -> TutorAbsence:
    if absence.tutor.user_id != tutor_user.pk or absence.status != "requested":
        raise StaffingError("Seule une demande en attente peut être annulée.")
    absence.status = TutorAbsence.Status.CANCELLED
    absence.save(update_fields=["status"])
    return absence


def impacted_sessions(absence: TutorAbsence):
    begin, end = _day_bounds(absence.start_date, absence.end_date)
    return _tutor_sessions(absence.tutor).filter(status="planned", scheduled_start__gte=max(begin, timezone.now()),
                                                 scheduled_start__lt=end).select_related(
        "assignment__learner__parent__neighborhood", "assignment__subject", "substitute__user").order_by("scheduled_start")


def decide_absence(*, actor, absence: TutorAbsence, approve: bool, note: str = "") -> TutorAbsence:
    if absence.status != "requested":
        raise StaffingError("Cette demande a déjà été traitée.")
    absence.status = TutorAbsence.Status.APPROVED if approve else TutorAbsence.Status.REJECTED
    absence.decided_by, absence.decided_at, absence.decision_note = actor, timezone.now(), note.strip()[:300]
    absence.save()
    audit.log("tutor_absence_" + ("approved" if approve else "rejected"), actor=actor, target=absence.tutor.user,
              reason=note)
    notify(absence.tutor.user, "ABSENCE_DECIDED", "Absence acceptée" if approve else "Absence refusée",
           (f"Du {absence.start_date:%d/%m} au {absence.end_date:%d/%m}. "
            + ("La direction organise vos remplacements." if approve else note or "Contactez la direction.")),
           url="/tuteur/absences", critical=True)
    return absence


# --- Remplaçants -------------------------------------------------------------------

def substitute_candidates(assignment: Assignment, sessions=None, limit: int = 8) -> list:
    """Tuteurs validés, compétents dans la matière, disponibles (sans séance au même moment), du mieux classé au moins bon."""
    ranked = [c for c in engine.recommend(assignment.learner, [assignment.subject], limit=50)
              if c.tutor.pk != assignment.tutor_id]
    if not ranked:  # repli : compétence validée, même ville
        qs = TutorProfile.objects.filter(validation_status="validated", user__status="active",
                                         skills__subject=assignment.subject, skills__validated=True).exclude(
            pk=assignment.tutor_id).distinct()
        city = assignment.learner.parent.city_id
        ranked = [type("C", (), {"tutor": t, "score": 0, "reasons": []})() for t in
                  sorted(qs, key=lambda t: t.city_id != city)]
    out = []
    for c in ranked:
        if sessions and any(_has_clash(c.tutor, s) for s in sessions):
            continue
        out.append(c)
        if len(out) >= limit:
            break
    return out


def _has_clash(tutor, s: Session) -> bool:
    return _tutor_sessions(tutor).filter(status__in=("planned", "started"), scheduled_start__lt=s.scheduled_end,
                                         scheduled_end__gt=s.scheduled_start).exclude(pk=s.pk).exists()


def _check_substitute(substitute: TutorProfile, assignment: Assignment) -> None:
    if substitute.pk == assignment.tutor_id:
        raise StaffingError("Le remplaçant doit être un autre tuteur.")
    if substitute.validation_status != "validated" or substitute.user.status != "active":
        raise StaffingError("Le remplaçant doit être un tuteur validé et actif.")
    if not TutorSkill.objects.filter(tutor=substitute, subject=assignment.subject, validated=True).exists():
        raise StaffingError(f"{substitute} n'a pas de compétence validée en {assignment.subject.name}.")


@transaction.atomic
def substitute_session(*, actor, session: Session, substitute: TutorProfile | None, note: str) -> Session:
    """Remplacement pour une séance (un jour). substitute=None : retour au titulaire."""
    if session.status != "planned":
        raise StaffingError("Seule une séance planifiée peut être confiée à un remplaçant.")
    if substitute is not None:
        _check_substitute(substitute, session.assignment)
        if _has_clash(substitute, session):
            raise StaffingError(f"{substitute} a déjà une séance à ce moment-là.")
    session.substitute = substitute
    session.substitution_note = note.strip()[:200] if substitute else ""
    session.save(update_fields=["substitute", "substitution_note"])
    audit.log("session_substituted", actor=actor, target=session, reason=note,
              metadata={"substitute": substitute.pk if substitute else None})
    if substitute:
        events.publish(events.SESSION_SUBSTITUTED, {"session_ids": [session.pk], "note": note})
    return session


@transaction.atomic
def create_replacement(*, actor, assignment: Assignment, substitute: TutorProfile, start: date, end: date,
                       reason: str, absence: TutorAbsence | None = None) -> Replacement:
    """Remplacement sur une période (un jour, une semaine, un mois…) : séances existantes et futures."""
    _check_range(start, end)
    _check_substitute(substitute, assignment)
    if not reason.strip():
        raise StaffingError("Indiquez le motif du remplacement.")
    if Replacement.objects.filter(assignment=assignment, active=True, start_date__lte=end, end_date__gte=start).exists():
        raise StaffingError("Un remplacement existe déjà sur ces dates pour ce cours.")
    begin, stop = _day_bounds(start, end)
    sessions = list(Session.objects.filter(assignment=assignment, status="planned", scheduled_start__gte=begin,
                                           scheduled_start__lt=stop))
    clashes = [s for s in sessions if _has_clash(substitute, s)]
    if clashes:
        raise StaffingError(f"{substitute} est déjà pris le {clashes[0].local_label()}.")
    rep = Replacement.objects.create(assignment=assignment, substitute=substitute, start_date=start, end_date=end,
                                     reason=reason.strip()[:200], absence=absence, created_by=actor)
    Session.objects.filter(pk__in=[s.pk for s in sessions]).update(substitute=substitute,
                                                                   substitution_note=rep.reason)
    audit.log("replacement_created", actor=actor, target=assignment, reason=reason,
              metadata={"substitute": substitute.pk, "start": str(start), "end": str(end)})
    events.publish(events.SESSION_SUBSTITUTED, {"session_ids": [s.pk for s in sessions], "note": rep.reason,
                                                "replacement_id": rep.pk})
    return rep


@transaction.atomic
def end_replacement(*, actor, replacement: Replacement) -> Replacement:
    replacement.active = False
    replacement.save(update_fields=["active"])
    begin, stop = _day_bounds(max(replacement.start_date, timezone.localdate()), replacement.end_date)
    Session.objects.filter(assignment=replacement.assignment, substitute=replacement.substitute, status="planned",
                           scheduled_start__gte=max(begin, timezone.now()), scheduled_start__lt=stop).update(
        substitute=None, substitution_note="")
    audit.log("replacement_ended", actor=actor, target=replacement.assignment)
    return replacement


def cancel_for_absence(*, actor, sessions, reason: str) -> int:
    n = 0
    for s in sessions:
        try:
            cancel_session(actor=actor, session=s, reason=reason)
            n += 1
        except SchedulingError:
            pass
    return n


# --- Changement définitif de tuteur -------------------------------------------------

@transaction.atomic
def change_tutor(*, actor, assignment: Assignment, new_tutor: TutorProfile, effective: date, reason: str) -> Assignment:
    """Le nouveau tuteur reprend l'affectation (mêmes créneaux, même montant) à partir de la date choisie."""
    if not assignment.active:
        raise StaffingError("Cette affectation n'est plus active.")
    if not reason.strip():
        raise StaffingError("Indiquez le motif du changement.")
    if effective < timezone.localdate():
        raise StaffingError("La date d'effet ne peut pas être passée.")
    _check_substitute(new_tutor, assignment)
    with transaction.atomic():
        # L'ancienne affectation est close d'abord : une seule affectation active par élève et matière.
        old_slots = list(WeeklySlot.objects.filter(assignment=assignment, active=True))
        for sl in old_slots:
            sl.ends_on, sl.active = effective - timedelta(days=1), False
            sl.save(update_fields=["ends_on", "active"])
        assignment.active, assignment.ended_at = False, timezone.now()
        assignment.end_reason = f"Changement de tuteur : {reason.strip()}"[:200]
        assignment.save(update_fields=["active", "ended_at", "end_reason"])
        new = Assignment.objects.create(
            learner=assignment.learner, tutor=new_tutor, subject=assignment.subject,
            share_percent=new_tutor.default_share_percent, monthly_amount_xaf=assignment.monthly_amount_xaf,
            created_by=actor, match_score=None)
        # Créneaux repris tels quels ; s'ils ne conviennent pas au nouveau tuteur, tout est annulé avec le motif.
        for sl in old_slots:
            copy = WeeklySlot(assignment=new, weekday=sl.weekday, start_time=sl.start_time,
                              duration_minutes=sl.duration_minutes, starts_on=effective, created_by=actor)
            try:
                check_slot(copy)
            except SchedulingError as exc:
                raise StaffingError(
                    f"Créneau du {sl.get_weekday_display().lower()} à {sl.start_time:%H:%M} : {exc}") from exc
            copy.save()
        _move_sessions(assignment, new, effective)
    for sl in new.slots.all():
        generate_for_slot(sl)
    Replacement.objects.filter(assignment=assignment, active=True, end_date__gte=effective).update(active=False)
    audit.log("tutor_changed", actor=actor, target=assignment, reason=reason,
              metadata={"new_assignment": new.pk, "effective": str(effective)})
    events.publish(events.TUTOR_CHANGED, {"old_id": assignment.pk, "new_id": new.pk, "effective": str(effective)})
    return new


def _move_sessions(assignment, new, effective):
    begin = datetime.combine(effective, time.min, tzinfo=LOCAL_TZ)
    moved = Session.objects.filter(assignment=assignment, status="planned", scheduled_start__gte=begin)
    for s in moved:
        new_slot = next((c for c in new.slots.all() if c.weekday == s.slot.weekday and c.start_time == s.slot.start_time),
                        None) if s.slot_id else None
        s.assignment, s.slot, s.substitute, s.substitution_note = new, new_slot, None, ""
        s.save(update_fields=["assignment", "slot", "substitute", "substitution_note"])


# --- Absences des élèves (déclarées par le parent) -----------------------------------

def declare_learner_absence(*, parent_user, learner, start: date, end: date, reason: str) -> LearnerAbsence:
    if learner.parent.user_id != parent_user.pk:
        raise StaffingError("Enfant introuvable.")
    _check_range(start, end, 60)
    if start < timezone.localdate():
        raise StaffingError("Une absence se déclare pour aujourd'hui ou plus tard.")
    if len(reason.strip()) < 5:
        raise StaffingError("Indiquez le motif de l'absence.")
    begin, stop = _day_bounds(start, end)
    sessions = Session.objects.filter(assignment__learner=learner, status="planned",
                                      scheduled_start__gte=max(begin, timezone.now()), scheduled_start__lt=stop)
    n = cancel_for_absence(actor=parent_user, sessions=list(sessions), reason=f"Absence de l'élève : {reason.strip()}")
    return LearnerAbsence.objects.create(learner=learner, start_date=start, end_date=end, reason=reason.strip()[:200],
                                         declared_by=parent_user, cancelled_sessions=n)


# --- Emploi du temps --------------------------------------------------------------

def week_sessions(monday: date, *, tutor=None, learner=None, city=None):
    begin, stop = _day_bounds(monday, monday + timedelta(days=6))
    qs = Session.objects.filter(scheduled_start__gte=begin, scheduled_start__lt=stop).select_related(
        "assignment__learner__parent__neighborhood", "assignment__tutor__user", "assignment__subject",
        "substitute__user")
    if tutor:
        qs = qs.filter(Q(assignment__tutor=tutor) | Q(substitute=tutor))
    if learner:
        qs = qs.filter(assignment__learner=learner)
    if city:
        qs = qs.filter(assignment__learner__parent__city=city)
    return qs.order_by("scheduled_start")
