from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.core import events
from apps.profiles.models import Learner, ParentProfile, TutorProfile
from apps.referential.models import Subject

from . import engine
from .models import Assignment


class MatchingError(Exception):
    pass


@transaction.atomic
def assign(*, actor, learner: Learner, tutor: TutorProfile, subjects: list[Subject], request=None) -> list[Assignment]:
    """Affecte un tuteur à un élève pour une ou plusieurs matières (mode tuteur unique)."""
    if learner.parent.validation_status != ParentProfile.Validation.VALIDATED:
        raise MatchingError("Validez d'abord le compte du parent (montant mensuel fixé) avant d'affecter un tuteur.")
    if learner.parent.user.status != "active":
        raise MatchingError("Le compte du parent est suspendu.")
    ranked = {c.tutor.pk: c for c in engine.recommend(learner, subjects, limit=100)}
    if tutor.pk not in ranked:
        raise MatchingError("Ce tuteur n'est pas éligible (compétence, zone, capacité ou disponibilités).")
    created = []
    for subject in subjects:
        a = Assignment.objects.create(learner=learner, tutor=tutor, subject=subject, created_by=actor,
                                      match_score=ranked[tutor.pk].score)
        audit.log("assignment_created", actor=actor, target=a, request=request,
                  metadata={"score": a.match_score, "reasons": ranked[tutor.pk].reasons})
        events.publish(events.ASSIGNMENT_CREATED, {"assignment_id": a.pk})
        created.append(a)
    return created


@transaction.atomic
def end_assignment(*, actor, assignment: Assignment, reason: str, request=None) -> None:
    """Met fin à une affectation (changement de tuteur…) : les séances à venir sont annulées."""
    if not reason.strip():
        raise MatchingError("Le motif est obligatoire.")
    assignment.active = False
    assignment.ended_at = timezone.now()
    assignment.end_reason = reason.strip()[:200]
    assignment.save(update_fields=["active", "ended_at", "end_reason"])
    audit.log("assignment_ended", actor=actor, target=assignment, reason=reason, request=request)
    events.publish(events.ASSIGNMENT_ENDED, {"assignment_id": assignment.pk, "actor_id": actor.pk,
                                             "reason": assignment.end_reason})
