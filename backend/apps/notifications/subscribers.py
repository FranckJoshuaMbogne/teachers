"""Traduit les événements métier en notifications (texte en français, sans donnée sensible)."""
from apps.accounts.models import User
from apps.core import events
from apps.core.events import subscribe

from .services import notify


def _user(pk):
    return User.objects.filter(pk=pk).first()


@subscribe(events.PARENT_REGISTERED)
def parent_registered(p):
    notify(_user(p["parent_user_id"]), events.PARENT_REGISTERED, "Bienvenue sur Teachers",
           "Votre compte est créé. Inscrivez vos enfants et remplissez leur diagnostic : "
           "nous validons votre compte puis vous proposons un tuteur.", url="/parent")


@subscribe(events.PARENT_VALIDATED)
def parent_validated(p):
    notify(_user(p["parent_user_id"]), events.PARENT_VALIDATED, "Compte validé",
           "Votre compte est validé. Nous recherchons le tuteur le plus adapté pour vos enfants.", url="/parent")


@subscribe(events.PARENT_SUSPENDED)
def parent_suspended(p):
    parent = _user(p["parent_user_id"])
    if parent and parent.email and parent.email_verified:
        # Le compte est bloqué : seul l'e-mail peut encore le joindre.
        notify(parent, events.PARENT_SUSPENDED, "Accès suspendu",
               "L'accès à Teachers est suspendu pour votre famille. Contactez le service Teachers.", critical=True)
    tutors = User.objects.filter(tutor_profile__assignments__learner__user_id__in=p["learner_user_ids"],
                                 tutor_profile__assignments__active=True).distinct()
    for t in tutors:
        notify(t, events.PARENT_SUSPENDED, "Séances suspendues",
               "Une famille que vous suivez est suspendue par l'administration : ses séances sont en pause.",
               url="/tuteur", critical=True)


@subscribe(events.PARENT_REACTIVATED)
def parent_reactivated(p):
    notify(_user(p["parent_user_id"]), events.PARENT_REACTIVATED, "Accès rétabli",
           "L'accès à Teachers est rétabli pour votre famille.", url="/parent", critical=True)


@subscribe(events.LEARNER_CREATED)
def learner_created(p):
    from apps.profiles.models import Learner

    lr = Learner.objects.filter(pk=p["learner_id"]).first()
    if lr:
        notify(lr.parent.user, events.LEARNER_CREATED, f"{lr.first_name} est inscrit(e)",
               "Prochaine étape : le diagnostic, pour que le tuteur parte du bon niveau.",
               url=f"/parent/enfant/{lr.pk}/diagnostic")


@subscribe(events.PIN_RESET)
def pin_reset(p):
    user = _user(p["user_id"])
    if user and user.role == User.Role.LEARNER:
        notify(user.learner_profile.parent.user, events.PIN_RESET, "Nouveau PIN",
               f"Le PIN de {user.first_name} a été réinitialisé. L'ancien ne fonctionne plus.", url="/parent",
               critical=True)


@subscribe(events.DOCUMENT_REVIEWED)
def document_reviewed(p):
    from apps.recruitment.models import TutorDocument

    doc = TutorDocument.objects.filter(pk=p["document_id"]).select_related("tutor__user").first()
    if doc:
        verdict = "acceptée" if doc.status == "accepted" else "refusée"
        notify(doc.tutor.user, events.DOCUMENT_REVIEWED, f"Pièce {verdict}",
               f"{doc.get_kind_display()} : {verdict}. {doc.review_note}".strip(), url="/tuteur")


@subscribe(events.TUTOR_APPROVED)
def tutor_approved(p):
    from apps.profiles.models import TutorProfile

    t = TutorProfile.objects.filter(pk=p["tutor_id"]).first()
    if t:
        notify(t.user, events.TUTOR_APPROVED, "Candidature validée",
               "Bienvenue dans l'équipe Teachers. Renseignez vos disponibilités pour recevoir vos premiers élèves.",
               url="/tuteur")


@subscribe(events.TUTOR_REJECTED)
def tutor_rejected(p):
    from apps.profiles.models import TutorProfile

    t = TutorProfile.objects.filter(pk=p["tutor_id"]).first()
    if t:
        notify(t.user, events.TUTOR_REJECTED, "Candidature non retenue",
               "Votre candidature n'a pas été retenue. Le motif est indiqué dans votre espace.", url="/tuteur")


@subscribe(events.ASSIGNMENT_CREATED)
def assignment_created(p):
    from apps.matching.models import Assignment

    a = Assignment.objects.filter(pk=p["assignment_id"]).select_related(
        "learner__parent__user", "tutor__user", "subject", "learner__subsystem").first()
    if a is None:
        return
    subject = a.subject.label(a.learner.subsystem.code)
    notify(a.learner.parent.user, events.ASSIGNMENT_CREATED, "Tuteur affecté",
           f"{a.tutor.user.get_full_name()} accompagnera {a.learner.first_name} en {subject}. "
           "Le planning des séances suit.", url="/parent", critical=True)
    notify(a.learner.user, events.ASSIGNMENT_CREATED, "Ton tuteur est trouvé",
           f"{a.tutor.user.get_full_name()} sera ton tuteur en {subject}.", url="/eleve")
    notify(a.tutor.user, events.ASSIGNMENT_CREATED, "Nouvel élève",
           f"{a.learner.first_name} ({a.learner.level.name}) en {subject}, quartier "
           f"{a.learner.parent.neighborhood.name if a.learner.parent.neighborhood else 'à préciser'}.",
           url="/tuteur", critical=True)


@subscribe(events.SCHEDULE_CREATED)
def schedule_created(p):
    from apps.scheduling.models import WeeklySlot

    slot = WeeklySlot.objects.filter(pk=p["slot_id"]).select_related(
        "assignment__learner__parent__user", "assignment__tutor__user", "assignment__subject").first()
    if slot is None:
        return
    a = slot.assignment
    text = f"{a.subject.name} chaque {slot.get_weekday_display().lower()} à {slot.start_time:%H:%M}"
    notify(a.learner.parent.user, events.SCHEDULE_CREATED, "Planning confirmé",
           f"{a.learner.first_name} : {text}.", url="/parent/calendrier", critical=True)
    notify(a.tutor.user, events.SCHEDULE_CREATED, "Planning confirmé",
           f"{a.learner.first_name} : {text}.", url="/tuteur", critical=True)
    notify(a.learner.user, events.SCHEDULE_CREATED, "Tes cours sont programmés", f"{text}.", url="/eleve")


def _session_parties(session):
    a = session.assignment
    return a.learner.parent.user, session.effective_tutor.user, a.learner.user


@subscribe(events.SESSION_CANCELLED)
def session_cancelled(p):
    from apps.scheduling.models import Session

    s = Session.objects.filter(pk=p["session_id"]).select_related(
        "assignment__learner__parent__user", "assignment__tutor__user", "assignment__learner__user",
        "assignment__subject").first()
    if s is None:
        return
    parent, tutor, learner = _session_parties(s)
    when = s.local_label()
    by = "le tuteur" if s.cancelled_by_id == tutor.pk else "la famille" if s.cancelled_by_id == parent.pk \
        else "l'administration"
    for u in (parent, tutor):
        if u.pk != s.cancelled_by_id:
            notify(u, events.SESSION_CANCELLED, "Séance annulée",
                   f"{s.assignment.subject.name} du {when} annulée par {by}. Motif : {s.cancel_reason}",
                   url="/parent/calendrier" if u == parent else "/tuteur", critical=True)
    notify(learner, events.SESSION_CANCELLED, "Cours annulé", f"{s.assignment.subject.name} du {when} est annulé.",
           url="/eleve")


@subscribe(events.SESSION_RESCHEDULED)
def session_rescheduled(p):
    from apps.scheduling.models import Session

    s = Session.objects.filter(pk=p["session_id"]).select_related(
        "assignment__learner__parent__user", "assignment__tutor__user", "assignment__learner__user",
        "assignment__subject").first()
    if s is None:
        return
    parent, _, learner = _session_parties(s)
    text = f"{s.assignment.subject.name} déplacé au {s.local_label()}."
    notify(parent, events.SESSION_RESCHEDULED, "Séance déplacée", text, url="/parent/calendrier", critical=True)
    notify(learner, events.SESSION_RESCHEDULED, "Cours déplacé", text, url="/eleve")
