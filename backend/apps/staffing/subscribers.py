from apps.core import events
from apps.core.events import subscribe
from apps.notifications.services import notify


@subscribe(events.SESSION_SUBSTITUTED)
def substituted(p):
    from apps.scheduling.models import Session

    sessions = list(Session.objects.filter(pk__in=p["session_ids"]).select_related(
        "assignment__learner__parent__user", "assignment__learner__parent__neighborhood", "assignment__learner__user",
        "assignment__tutor__user", "assignment__subject", "substitute__user").order_by("scheduled_start"))
    if not sessions:
        return
    s0 = sessions[0]
    a, sub = s0.assignment, s0.substitute
    if sub is None:
        return
    when = s0.local_label() if len(sessions) == 1 else f"{len(sessions)} séances à partir du {s0.local_label()}"
    hood = a.learner.parent.neighborhood.name if a.learner.parent.neighborhood else "à préciser"
    notify(a.learner.parent.user, "SESSION_SUBSTITUTED", f"Remplaçant pour {a.learner.first_name}",
           f"{sub.user.get_full_name()} assurera le cours de {a.subject.name} ({when}).", url="/parent/calendrier",
           critical=True)
    notify(a.learner.user, "SESSION_SUBSTITUTED", "Changement de tuteur pour un cours",
           f"{sub.user.get_full_name()} te fera cours en {a.subject.name} ({when}).", url="/eleve")
    notify(sub.user, "SESSION_SUBSTITUTED", "Remplacement confié",
           f"{a.learner.first_name} · {a.subject.name} · {a.learner.level.name} · quartier {hood} ({when}).",
           url="/tuteur", critical=True)
    notify(a.tutor.user, "SESSION_SUBSTITUTED", "Vous êtes remplacé",
           f"{sub.user.get_full_name()} assure {a.learner.first_name} · {a.subject.name} ({when}).", url="/tuteur")


@subscribe(events.TUTOR_CHANGED)
def tutor_changed(p):
    from apps.matching.models import Assignment

    old = Assignment.objects.filter(pk=p["old_id"]).select_related("tutor__user").first()
    new = Assignment.objects.filter(pk=p["new_id"]).select_related(
        "learner__parent__user", "learner__user", "learner__level", "learner__parent__neighborhood", "tutor__user",
        "subject").first()
    if not (old and new):
        return
    a = new
    hood = a.learner.parent.neighborhood.name if a.learner.parent.neighborhood else "à préciser"
    notify(a.learner.parent.user, "TUTOR_CHANGED", f"Nouveau tuteur pour {a.learner.first_name}",
           f"À partir du {p['effective']}, {a.tutor.user.get_full_name()} accompagnera {a.learner.first_name} en "
           f"{a.subject.name}. Les horaires ne changent pas.", url="/parent", critical=True)
    notify(a.learner.user, "TUTOR_CHANGED", "Nouveau tuteur",
           f"{a.tutor.user.get_full_name()} sera ton tuteur en {a.subject.name}.", url="/eleve")
    notify(a.tutor.user, "TUTOR_CHANGED", "Nouvel élève",
           f"{a.learner.first_name} · {a.subject.name} · {a.learner.level.name} · quartier {hood}, à partir du "
           f"{p['effective']}. Les créneaux sont dans votre planning.", url="/tuteur", critical=True)
    notify(old.tutor.user, "TUTOR_CHANGED", "Fin de suivi",
           f"Le suivi de {a.learner.first_name} en {a.subject.name} est confié à un autre tuteur à partir du "
           f"{p['effective']}.", url="/tuteur")
