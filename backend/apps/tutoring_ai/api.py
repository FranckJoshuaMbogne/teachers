from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import learner_or_student, parent_only, tutor_only
from apps.referential.models import Level, Subject
from apps.scheduling.models import Session

from . import services
from .models import StudyQuestion

router = Router(tags=["tutoring-ai"])


class AskIn(Schema):
    question: str
    subject_id: int | None = None
    chapter: str = ""
    via_voice: bool = False


class StudyOut(Schema):
    id: int
    subject: str | None
    chapter: str
    question: str
    answer: str
    created_at: str


class StatusOut(Schema):
    enabled: bool
    subjects: list[dict]


def _out(q: StudyQuestion) -> dict:
    return {"id": q.pk, "subject": q.subject.name if q.subject else None, "chapter": q.chapter,
            "question": q.question, "answer": q.answer, "created_at": q.created_at.isoformat()}


@router.get("/study/status", response=StatusOut, auth=learner_or_student)
def study_status(request):
    u = request.user
    if u.role == "learner":
        lr = u.learner_profile
        return {"enabled": services.consent_enabled(lr),
                "subjects": [{"id": s.pk, "name": s.label(lr.subsystem.code)} for s in lr.subjects.order_by("name")]}
    return {"enabled": True, "subjects": [{"id": s.pk, "name": s.name} for s in Subject.objects.order_by("name")]}


@router.get("/study", response=list[StudyOut], auth=learner_or_student)
def study_history(request):
    qs = StudyQuestion.objects.filter(user=request.user).select_related("subject")[:30]
    return [_out(q) for q in reversed(list(qs))]


@router.post("/study", response=StudyOut, auth=learner_or_student)
def study_ask(request, data: AskIn):
    subject = Subject.objects.filter(pk=data.subject_id).first() if data.subject_id else None
    return _out(services.ask(user=request.user, question=data.question, subject=subject, chapter=data.chapter,
                             via_voice=data.via_voice))


class ConsentIn(Schema):
    enabled: bool


@router.get("/parent/learners/{learner_id}/consent", response=ConsentIn, auth=parent_only)
def get_consent(request, learner_id: int):
    lr = request.user.parent_profile.learners.filter(pk=learner_id).first()
    if lr is None:
        raise HttpError(404, "Enfant introuvable.")
    return {"enabled": services.consent_enabled(lr)}


@router.put("/parent/learners/{learner_id}/consent", response=ConsentIn, auth=parent_only)
def put_consent(request, learner_id: int, data: ConsentIn):
    lr = request.user.parent_profile.learners.filter(pk=learner_id).first()
    if lr is None:
        raise HttpError(404, "Enfant introuvable.")
    return {"enabled": services.set_consent(parent_user=request.user, learner=lr, enabled=data.enabled).enabled}


class DraftIn(Schema):
    notes: str


class DraftOut(Schema):
    chapters: str
    exercises: str
    homework: str
    participation: int
    recommendation: str
    source: str


@router.post("/copilot/sessions/{session_id}/draft-report", response=DraftOut, auth=tutor_only)
def draft(request, session_id: int, data: DraftIn):
    s = Session.objects.filter(pk=session_id).select_related("assignment__tutor", "assignment__learner__level",
                                                              "assignment__subject").first()
    if s is None:
        raise HttpError(404, "Séance introuvable.")
    return services.draft_report(tutor_user=request.user, session=s, notes=data.notes)


class ExercisesIn(Schema):
    subject_id: int
    level_id: int | None = None
    chapter: str
    count: int = 5
    difficulty: str = "moyen"


@router.post("/copilot/exercises", response=dict, auth=tutor_only)
def gen_exercises(request, data: ExercisesIn):
    subject = Subject.objects.filter(pk=data.subject_id).first()
    if subject is None:
        raise HttpError(400, "Matière inconnue.")
    level = Level.objects.filter(pk=data.level_id).first() if data.level_id else None
    if data.difficulty not in ("facile", "moyen", "difficile"):
        raise HttpError(400, "Difficulté : facile, moyen ou difficile.")
    return services.exercises(tutor_user=request.user, subject=subject, level=level, chapter=data.chapter,
                              count=data.count, difficulty=data.difficulty)
