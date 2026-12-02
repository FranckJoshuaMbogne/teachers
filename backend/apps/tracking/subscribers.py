"""Notifications du suivi des séances (début, fin, contestation, cours en ligne)."""
from django.utils import timezone

from apps.core.events import subscribe
from apps.notifications.services import notify
from apps.scheduling.models import Session
from apps.support.services import notify_staff

from . import services as t


def _session(pk):
    return Session.objects.filter(pk=pk).select_related(
        "assignment__learner__parent__user", "assignment__learner__user", "assignment__tutor__user",
        "assignment__subject").first()


def _hm(dt):
    return timezone.localtime(dt).strftime("%H:%M").replace(":", " h ")


@subscribe(t.SESSION_STARTED)
def started(p):
    s = _session(p["session_id"])
    if not s:
        return
    a = s.assignment
    extra = " (validation différée : saisi hors ligne)" if s.deferred_validation else ""
    notify(a.learner.parent.user, t.SESSION_STARTED, "Cours commencé",
           f"Le cours de {a.learner.first_name} en {a.subject.name} a commencé à {_hm(s.actual_start)}{extra}. "
           f"Tuteur : {s.effective_tutor.user.get_full_name()}.", url="/parent/calendrier", critical=True)


@subscribe(t.SESSION_COMPLETED)
def completed(p):
    s = _session(p["session_id"])
    if not s:
        return
    a = s.assignment
    m = s.duration_minutes or 0
    notify(a.learner.parent.user, t.SESSION_COMPLETED, "Cours terminé",
           f"Le cours de {a.learner.first_name} est terminé à {_hm(s.actual_end)}. Durée enregistrée : "
           f"{m // 60} h {m % 60:02d}. Le compte rendu est disponible : confirmez ou signalez un problème sous 24 h.",
           url=f"/parent/seance/{s.pk}", critical=True)
    notify(a.learner.user, t.SESSION_COMPLETED, "Compte rendu disponible",
           "Retrouve les devoirs et les conseils de ton tuteur.", url=f"/eleve/seance/{s.pk}")


@subscribe(t.SESSION_DISPUTED)
def disputed(p):
    s = _session(p["session_id"])
    if s:
        notify(s.effective_tutor.user, t.SESSION_DISPUTED, "Séance contestée",
               f"La famille de {s.assignment.learner.first_name} conteste la séance du {s.local_label()}. "
               "Le service Teachers va vous contacter.", url="/tuteur", critical=True)


@subscribe(t.ONLINE_REQUESTED)
def online_requested(p):
    s = _session(p["session_id"])
    if s:
        notify_staff("Cours en ligne demandé",
                     f"{s.assignment.learner.first_name} · {s.assignment.subject.name} {s.local_label()}. "
                     f"Motif : {s.online_reason}. Créez le Google Meet (Fireflies invité) et collez le lien.",
                     url=f"/admin/scheduling/session/{s.pk}/change/")
        notify(s.effective_tutor.user, t.ONLINE_REQUESTED, "Cours en ligne",
               f"La séance du {s.local_label()} avec {s.assignment.learner.first_name} se fera en ligne. "
               "Le lien arrive bientôt.", url="/tuteur", critical=True)


@subscribe(t.ONLINE_LINK_READY)
def online_link(p):
    s = _session(p["session_id"])
    if not s:
        return
    for u, url in ((s.effective_tutor.user, "/tuteur"), (s.assignment.learner.user, "/eleve"),
                   (s.assignment.learner.parent.user, "/parent/calendrier")):
        notify(u, t.ONLINE_LINK_READY, "Lien du cours en ligne",
               f"Le lien Google Meet du {s.local_label()} est disponible dans l'application.", url=url, critical=True)
