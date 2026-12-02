from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import any_user, learner_only, parent_only
from apps.accounts.models import User
from apps.matching.models import Assignment
from apps.profiles.models import Learner
from apps.referential.models import Subject

from . import services
from .models import Diagnostic, PlacementTest, Question

router = Router(tags=["diagnostics"])


class SubjectRowIn(Schema):
    subject_id: int
    recent_average: float | None = None
    feeling: int = 2
    difficult_chapters: str = ""


class FormIn(Schema):
    objectives: list[str]
    exam_id: int | None = None
    days: list[str] = []
    slots: list[str] = []
    sessions_per_week: int = 2
    previous_support: str = ""
    notes: str = ""
    subjects: list[SubjectRowIn]


class ProfileRow(Schema):
    subject_id: int
    subject: str
    score_pct: int | None
    source: str | None
    confidence: str | None
    strengths: list[str]
    to_reinforce: list[str]
    recommendation: str
    updated_at: str | None


class FormSummary(Schema):
    created_at: str
    objectives: list[str]
    sessions_per_week: int
    days: list[str]
    slots: list[str]
    exam: str | None


class LearnerDiagnosticOut(Schema):
    learner_id: int
    first_name: str
    latest_form: FormSummary | None
    profile: list[ProfileRow]


class ObjectiveOut(Schema):
    code: str
    label: str


class TestQuestionOut(Schema):
    id: int
    chapter: str
    statement: str
    choices: list[str]


class TestOut(Schema):
    test_id: int
    subject: str
    questions: list[TestQuestionOut]


class AnswersIn(Schema):
    answers: dict[str, int]


class TestResultOut(Schema):
    subject: str
    score_pct: int
    confidence: str
    chapter_scores: dict[str, int]
    recommendation: str


class AvailableTestOut(Schema):
    subject_id: int
    subject: str
    last_score_pct: int | None
    in_progress: bool
    available: bool = True


def _learner_for(user: User, learner_id: int) -> Learner:
    """Le parent voit ses enfants ; le tuteur, les élèves qu'il suit ; l'élève, lui-même."""
    learner = Learner.objects.select_related("parent__user", "subsystem", "level").filter(pk=learner_id).first()
    allowed = learner is not None and (
        (user.role == User.Role.PARENT and learner.parent.user_id == user.pk)
        or (user.role == User.Role.LEARNER and learner.user_id == user.pk)
        or (user.role == User.Role.TUTOR and Assignment.objects.filter(
            learner=learner, tutor__user=user, active=True).exists())
    )
    if not allowed:
        raise HttpError(404, "Élève introuvable.")
    return learner


def _diagnostic_out(learner: Learner) -> dict:
    form = learner.diagnostics.select_related("exam").first()
    return {
        "learner_id": learner.pk, "first_name": learner.first_name,
        "latest_form": None if form is None else {
            "created_at": form.created_at.isoformat(), "objectives": form.objectives,
            "sessions_per_week": form.sessions_per_week, "days": form.availability.get("days", []),
            "slots": form.availability.get("slots", []), "exam": form.exam.name if form.exam else None,
        },
        "profile": services.learner_profile(learner),
    }


@router.get("/objectives", response=list[ObjectiveOut], auth=None)
def objectives(request):
    return [{"code": v, "label": lbl} for v, lbl in Diagnostic.Objective.choices]


@router.get("/learners/{learner_id}", response=LearnerDiagnosticOut, auth=any_user)
def learner_diagnostic(request, learner_id: int):
    return _diagnostic_out(_learner_for(request.user, learner_id))


@router.post("/learners/{learner_id}", response={201: LearnerDiagnosticOut}, auth=parent_only)
def submit_form(request, learner_id: int, data: FormIn):
    learner = _learner_for(request.user, learner_id)
    services.submit_form(parent_user=request.user, learner=learner, data=data.dict())
    return Status(201, _diagnostic_out(learner))


@router.get("/me", response=LearnerDiagnosticOut, auth=learner_only)
def my_profile(request):
    return _diagnostic_out(request.user.learner_profile)


@router.get("/tests", response=list[AvailableTestOut], auth=learner_only)
def available_tests(request):
    learner = request.user.learner_profile
    # Toutes les matières de l'élève : celles sans test encore prêt sont signalées « bientôt » plutôt que cachées.
    ready = {s.pk for s in services.subjects_with_tests(learner)}
    out = []
    for s in learner.subjects.all():
        last = learner.placement_tests.filter(subject=s, status=PlacementTest.Status.COMPLETED).first()
        out.append({"subject_id": s.pk, "subject": s.label(learner.subsystem.code),
                    "last_score_pct": last.score_pct if last else None, "available": s.pk in ready,
                    "in_progress": learner.placement_tests.filter(subject=s, status="started").exists()})
    out.sort(key=lambda r: (not r["available"], r["last_score_pct"] is not None))
    return out


@router.post("/tests/{subject_id}/start", response=TestOut, auth=learner_only)
def start_test(request, subject_id: int):
    learner = request.user.learner_profile
    subject = Subject.objects.filter(pk=subject_id).first()
    if subject is None:
        raise HttpError(404, "Matière introuvable.")
    test = services.start_test(learner=learner, subject=subject)
    by_id = {q.pk: q for q in Question.objects.filter(pk__in=test.question_ids)}
    # La bonne réponse n'est jamais envoyée au téléphone.
    questions = [{"id": q.pk, "chapter": q.chapter, "statement": q.statement, "choices": q.choices}
                 for qid in test.question_ids if (q := by_id.get(qid))]
    return {"test_id": test.pk, "subject": subject.label(learner.subsystem.code), "questions": questions}


@router.post("/tests/run/{test_id}/submit", response=TestResultOut, auth=learner_only)
def submit_test(request, test_id: int, data: AnswersIn):
    learner = request.user.learner_profile
    test = services.submit_test(learner=learner, test_id=test_id, answers=data.answers)
    weak = sorted((c for c, v in test.chapter_scores.items() if v < services.WEAK), key=lambda c: test.chapter_scores[c])
    return {"subject": test.subject.label(learner.subsystem.code), "score_pct": test.score_pct,
            "confidence": test.confidence, "chapter_scores": test.chapter_scores,
            "recommendation": services.recommendation(test.score_pct, weak)}
