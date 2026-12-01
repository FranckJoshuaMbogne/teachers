from datetime import datetime

from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import any_user, tutor_only
from apps.matching.models import Assignment

from . import services
from .models import HomeAssessment

router = Router(tags=["assessments"])


class ScheduleIn(Schema):
    assignment_id: int
    scheduled_for: datetime
    chapters: list[str]
    instructions: str = ""
    max_score: int = 20


class GradeIn(Schema):
    score: float
    chapter_scores: dict[str, int]
    comment: str = ""


class AssessmentOut(Schema):
    id: int
    subject: str
    learner: str
    scheduled_for: str
    chapters: list[str]
    instructions: str
    max_score: int
    status: str
    score: float | None
    score_pct: int | None
    chapter_scores: dict[str, int]
    comment: str


def _out(a: HomeAssessment) -> dict:
    return {"id": a.pk, "subject": a.assignment.subject.name, "learner": a.assignment.learner.first_name,
            "scheduled_for": a.scheduled_for.isoformat(), "chapters": a.chapters, "instructions": a.instructions,
            "max_score": a.max_score, "status": a.status, "score": float(a.score) if a.score is not None else None,
            "score_pct": a.score_pct, "chapter_scores": a.chapter_scores, "comment": a.comment}


def _visible(user):
    qs = HomeAssessment.objects.select_related("assignment__subject", "assignment__learner")
    if user.role == "tutor":
        return qs.filter(assignment__tutor__user=user)
    if user.role == "parent":
        return qs.filter(assignment__learner__parent__user=user)
    if user.role == "learner":
        return qs.filter(assignment__learner__user=user)
    return qs.none()


@router.get("", response=list[AssessmentOut], auth=any_user)
def list_assessments(request):
    return [_out(a) for a in _visible(request.user).exclude(status="cancelled")[:100]]


@router.post("", response={201: AssessmentOut}, auth=tutor_only)
def create(request, data: ScheduleIn):
    a = Assignment.objects.filter(pk=data.assignment_id).select_related("tutor", "learner", "subject").first()
    if a is None:
        raise HttpError(404, "Élève introuvable.")
    return Status(201, _out(services.schedule(tutor_user=request.user, assignment=a, scheduled_for=data.scheduled_for,
                                               chapters=data.chapters, instructions=data.instructions,
                                               max_score=data.max_score)))


@router.post("/{assessment_id}/grade", response=AssessmentOut, auth=tutor_only)
def grade(request, assessment_id: int, data: GradeIn):
    a = _visible(request.user).filter(pk=assessment_id).first()
    if a is None:
        raise HttpError(404, "Évaluation introuvable.")
    return _out(services.grade(tutor_user=request.user, assessment=a, score=data.score,
                               chapter_scores=data.chapter_scores, comment=data.comment))


class TutorAssignmentOut(Schema):
    id: int
    learner_id: int
    learner: str
    subject_id: int
    subject: str
    level_id: int
    level: str


@router.get("/tutor/assignments", response=list[TutorAssignmentOut], auth=tutor_only)
def tutor_assignments(request):
    """Élèves suivis par le tuteur (pour programmer une évaluation ou cibler un document)."""
    qs = Assignment.objects.filter(tutor__user=request.user, active=True).select_related(
        "learner__level", "subject").order_by("learner__first_name")
    return [{"id": a.pk, "learner_id": a.learner_id, "learner": f"{a.learner.first_name} {a.learner.last_name}",
             "subject_id": a.subject_id, "subject": a.subject.name, "level_id": a.learner.level_id,
             "level": a.learner.level.name} for a in qs]
