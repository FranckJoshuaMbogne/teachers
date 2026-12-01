from django.db import transaction
from django.utils import timezone

from apps.notifications.services import notify

from .models import HomeAssessment


class AssessmentError(Exception):
    pass


@transaction.atomic
def schedule(*, tutor_user, assignment, scheduled_for, chapters: list[str], instructions: str = "",
             max_score: int = 20) -> HomeAssessment:
    if assignment.tutor.user_id != tutor_user.pk or not assignment.active:
        raise AssessmentError("Élève introuvable.")
    chapters = [c.strip()[:120] for c in chapters if c.strip()]
    if not chapters:
        raise AssessmentError("Indiquez au moins un chapitre évalué.")
    if scheduled_for <= timezone.now():
        raise AssessmentError("L'évaluation doit être programmée dans le futur.")
    if not 5 <= max_score <= 100:
        raise AssessmentError("Barème entre 5 et 100.")
    a = HomeAssessment.objects.create(assignment=assignment, scheduled_for=scheduled_for, chapters=chapters,
                                      instructions=instructions.strip()[:2000], max_score=max_score)
    when = timezone.localtime(scheduled_for).strftime("%d/%m à %H:%M")
    lr = assignment.learner
    transaction.on_commit(lambda: [
        notify(lr.user, "ASSESSMENT_SCHEDULED", "Évaluation programmée",
               f"{assignment.subject.name} le {when} : {', '.join(chapters)}. Révise bien !", url="/eleve"),
        notify(lr.parent.user, "ASSESSMENT_SCHEDULED", f"Évaluation de {lr.first_name}",
               f"{assignment.subject.name} le {when} : {', '.join(chapters)}.", url="/parent")])
    return a


@transaction.atomic
def grade(*, tutor_user, assessment: HomeAssessment, score: float, chapter_scores: dict, comment: str):
    a = assessment
    if a.assignment.tutor.user_id != tutor_user.pk:
        raise AssessmentError("Évaluation introuvable.")
    if a.status != HomeAssessment.Status.PLANNED:
        raise AssessmentError("Cette évaluation est déjà notée.")
    if not 0 <= score <= a.max_score:
        raise AssessmentError(f"La note doit être entre 0 et {a.max_score}.")
    clean = {}
    for ch in a.chapters:
        v = chapter_scores.get(ch)
        if v is None or not 0 <= int(v) <= 100:
            raise AssessmentError(f"Indiquez la réussite (0 à 100 %) pour « {ch} ».")
        clean[ch] = int(v)
    a.score, a.chapter_scores, a.comment = score, clean, comment.strip()[:2000]
    a.status, a.graded_at = HomeAssessment.Status.GRADED, timezone.now()
    a.save()
    lr = a.assignment.learner
    transaction.on_commit(lambda: notify(
        lr.parent.user, "ASSESSMENT_GRADED", f"Résultat de {lr.first_name}",
        f"{a.assignment.subject.name} : {score:g}/{a.max_score}. {a.comment}".strip(), url="/parent", critical=True))
    return a
