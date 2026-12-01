from datetime import date

from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import any_user
from apps.diagnostics.models import Question

from . import services
from .models import Contest, MockAttempt, MockExam, PrepPlan

router = Router(tags=["contests"])


class MockOut(Schema):
    id: int
    title: str
    subject: str
    question_count: int
    duration_minutes: int
    best_score: int | None


class PlanOut(Schema):
    id: int
    contest_id: int
    learner: str | None
    hours_per_week: int
    source: str
    advice: str
    weeks: list[dict]
    current_week: int | None
    created_at: str


class ContestOut(Schema):
    id: int
    name: str
    organizer: str
    track: str
    track_label: str
    city: str
    description: str
    subjects: list[str]
    registration_opens: date | None
    registration_closes: date | None
    exam_date: date | None
    results_date: date | None
    days_to_exam: int | None
    fees_xaf: int | None
    seats: int | None
    source_url: str
    followed: bool


class ContestDetailOut(ContestOut):
    mocks: list[MockOut]
    plans: list[PlanOut]


def _contest(c: Contest, user) -> dict:
    today = timezone.localdate()
    return {"id": c.pk, "name": c.name, "organizer": c.organizer, "track": c.track,
            "track_label": c.get_track_display(), "city": c.city, "description": c.description,
            "subjects": [s.name for s in c.subjects.all()], "registration_opens": c.registration_opens,
            "registration_closes": c.registration_closes, "exam_date": c.exam_date, "results_date": c.results_date,
            "days_to_exam": (c.exam_date - today).days if c.exam_date else None, "fees_xaf": c.fees_xaf,
            "seats": c.seats, "source_url": c.source_url, "followed": c.follows.filter(user=user).exists()}


def _plan(p: PrepPlan) -> dict:
    w = services.current_week(p)
    return {"id": p.pk, "contest_id": p.contest_id, "learner": p.learner.first_name if p.learner else None,
            "hours_per_week": p.hours_per_week, "source": p.source, "advice": p.advice, "weeks": p.weeks,
            "current_week": w["week"] if w else None, "created_at": p.created_at.isoformat()}


def _get(contest_id: int) -> Contest:
    c = services.visible_contests().filter(pk=contest_id).first()
    if c is None:
        raise HttpError(404, "Concours introuvable.")
    return c


def _plans_for(user, contest: Contest):
    qs = PrepPlan.objects.filter(contest=contest).select_related("learner")
    if user.role == "learner":
        return qs.filter(learner__user=user)
    return qs.filter(user=user)


@router.get("", response=list[ContestOut], auth=any_user)
def list_contests(request, track: str | None = None):
    qs = services.visible_contests().prefetch_related("subjects")
    if track:
        qs = qs.filter(track=track)
    return [_contest(c, request.user) for c in qs]


@router.get("/{contest_id}", response=ContestDetailOut, auth=any_user)
def detail(request, contest_id: int):
    c = _get(contest_id)
    mocks = []
    for m in c.mocks.filter(published=True).select_related("subject"):
        best = m.attempts.filter(user=request.user).exclude(status="started").order_by("-score_pct").first()
        mocks.append({"id": m.pk, "title": m.title, "subject": m.subject.name, "question_count": m.question_count,
                      "duration_minutes": m.duration_minutes, "best_score": best.score_pct if best else None})
    return {**_contest(c, request.user), "mocks": mocks,
            "plans": [_plan(p) for p in _plans_for(request.user, c)[:5]]}


@router.post("/{contest_id}/follow", response=ContestOut, auth=any_user)
def follow(request, contest_id: int):
    c = _get(contest_id)
    services.follow(request.user, c)
    return _contest(c, request.user)


@router.post("/{contest_id}/unfollow", response=ContestOut, auth=any_user)
def unfollow(request, contest_id: int):
    c = _get(contest_id)
    services.unfollow(request.user, c)
    return _contest(c, request.user)


class PlanIn(Schema):
    hours_per_week: int = 6
    learner_id: int | None = None


@router.post("/{contest_id}/plan", response=PlanOut, auth=any_user)
def make_plan(request, contest_id: int, data: PlanIn):
    c = _get(contest_id)
    user, learner = request.user, None
    if user.role == "parent":
        learner = user.parent_profile.learners.filter(pk=data.learner_id).first()
        if learner is None:
            raise HttpError(400, "Choisissez l'enfant concerné.")
    elif user.role == "learner":
        learner = user.learner_profile
    elif user.role != "student":
        raise HttpError(403, "Réservé aux familles et aux étudiants.")
    return _plan(services.generate_plan(user=user, contest=c, learner=learner, hours_per_week=data.hours_per_week))


# --- Tests blancs ---------------------------------------------------------------

class QuestionOut(Schema):
    id: int
    chapter: str
    statement: str
    choices: list[str]


class AttemptOut(Schema):
    id: int
    mock: str
    status: str
    deadline: str
    seconds_left: int
    questions: list[QuestionOut]
    answers: dict[str, int]
    score_pct: int | None
    chapter_scores: dict[str, int]
    corrections: list[dict]


def _attempt(a: MockAttempt) -> dict:
    qs = {q.pk: q for q in Question.objects.filter(pk__in=a.question_ids)}
    ordered = [qs[i] for i in a.question_ids if i in qs]
    done = a.status != MockAttempt.Status.STARTED
    return {"id": a.pk, "mock": a.mock.title, "status": a.status, "deadline": a.deadline.isoformat(),
            "seconds_left": max(0, int((a.deadline - timezone.now()).total_seconds())),
            "questions": [{"id": q.pk, "chapter": q.chapter, "statement": q.statement, "choices": q.choices}
                          for q in ordered],
            "answers": a.answers, "score_pct": a.score_pct, "chapter_scores": a.chapter_scores,
            "corrections": [{"id": q.pk, "correct_index": q.correct_index, "explanation": q.explanation}
                            for q in ordered] if done else []}


def _my_attempt(request, attempt_id: int) -> MockAttempt:
    a = MockAttempt.objects.filter(pk=attempt_id, user=request.user).select_related("mock").first()
    if a is None:
        raise HttpError(404, "Test introuvable.")
    return a


@router.post("/mocks/{mock_id}/start", response=AttemptOut, auth=any_user)
def start_mock(request, mock_id: int):
    if request.user.role not in ("learner", "student"):
        raise HttpError(403, "Les tests blancs se passent depuis l'espace élève ou étudiant.")
    m = MockExam.objects.filter(pk=mock_id, published=True).first()
    if m is None:
        raise HttpError(404, "Test introuvable.")
    return _attempt(services.start_mock(request.user, m))


class AnswersIn(Schema):
    answers: dict[str, int]


@router.put("/attempts/{attempt_id}/answers", response=AttemptOut, auth=any_user)
def save(request, attempt_id: int, data: AnswersIn):
    return _attempt(services.save_answers(_my_attempt(request, attempt_id), data.answers))


@router.post("/attempts/{attempt_id}/submit", response=AttemptOut, auth=any_user)
def submit(request, attempt_id: int, data: AnswersIn):
    return _attempt(services.submit_mock(_my_attempt(request, attempt_id), data.answers))
