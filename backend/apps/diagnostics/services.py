import random
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.profiles.models import Learner
from apps.referential.models import Exam, Subject

from .models import Diagnostic, DiagnosticSubject, PlacementTest, Question

TEST_MAX_QUESTIONS = 15
TEST_MIN_QUESTIONS = 5
STRONG, WEAK = 75, 50


class DiagnosticError(Exception):
    pass


# --- Formulaire parent -----------------------------------------------------

VALID_DAYS = {"mon", "tue", "wed", "thu", "fri", "sat", "sun"}
VALID_SLOTS = {"morning", "afternoon", "evening"}


@transaction.atomic
def submit_form(*, parent_user, learner: Learner, data: dict) -> Diagnostic:
    if learner.parent.user_id != parent_user.pk:
        raise DiagnosticError("Élève introuvable.")
    objectives = [o for o in data.get("objectives", []) if o in Diagnostic.Objective.values]
    if not objectives:
        raise DiagnosticError("Choisissez au moins un objectif.")
    subjects = data.get("subjects") or []
    if not subjects:
        raise DiagnosticError("Renseignez au moins une matière.")
    availability = {
        "days": [d for d in data.get("days", []) if d in VALID_DAYS],
        "slots": [s for s in data.get("slots", []) if s in VALID_SLOTS],
    }
    exam = None
    if data.get("exam_id"):
        exam = Exam.objects.filter(pk=data["exam_id"], subsystem=learner.subsystem).first()
    diag = Diagnostic.objects.create(
        learner=learner, created_by=parent_user, objectives=objectives, exam=exam, availability=availability,
        sessions_per_week=max(1, min(int(data.get("sessions_per_week", 2)), 7)),
        previous_support=data.get("previous_support", "")[:2000], notes=data.get("notes", "")[:2000],
    )
    allowed = {s.pk: s for s in Subject.objects.filter(subsystems=learner.subsystem, active=True)}
    for row in subjects:
        subject = allowed.get(row["subject_id"])
        if subject is None:
            continue
        avg = row.get("recent_average")
        if avg is not None and not 0 <= float(avg) <= 20:
            raise DiagnosticError("Les moyennes sont sur 20.")
        DiagnosticSubject.objects.update_or_create(diagnostic=diag, subject=subject, defaults={
            "recent_average": Decimal(str(avg)) if avg is not None else None,
            "feeling": row.get("feeling", 2) if row.get("feeling") in (1, 2, 3) else 2,
            "difficult_chapters": row.get("difficult_chapters", "")[:1000],
        })
    return diag


# --- Banque de questions ---------------------------------------------------

def available_questions(learner: Learner, subject: Subject):
    return Question.objects.filter(subject=subject, levels=learner.level, status=Question.Status.VALIDATED)


def subjects_with_tests(learner: Learner) -> list[Subject]:
    return [s for s in learner.subjects.all() if available_questions(learner, s).count() >= TEST_MIN_QUESTIONS]


def validate_questions(*, actor, questions) -> int:
    count = 0
    for q in questions:
        q.full_clean()
        q.status = Question.Status.VALIDATED
        q.validated_by = actor
        q.save(update_fields=["status", "validated_by"])
        audit.log(audit.QUESTION_VALIDATED, actor=actor, target=q)
        count += 1
    return count


# --- Test de niveau --------------------------------------------------------

@transaction.atomic
def start_test(*, learner: Learner, subject: Subject) -> PlacementTest:
    if not learner.subjects.filter(pk=subject.pk).exists():
        raise DiagnosticError("Cette matière ne fait pas partie de tes matières.")
    ongoing = learner.placement_tests.filter(subject=subject, status=PlacementTest.Status.STARTED).first()
    if ongoing:
        return ongoing
    ids = list(available_questions(learner, subject).values_list("pk", flat=True))
    if len(ids) < TEST_MIN_QUESTIONS:
        raise DiagnosticError("Le test de cette matière n'est pas encore disponible.")
    chosen = random.sample(ids, min(len(ids), TEST_MAX_QUESTIONS))
    return PlacementTest.objects.create(learner=learner, subject=subject, question_ids=chosen)


def confidence_for(answered: int) -> str:
    if answered >= 12:
        return PlacementTest.Confidence.HIGH
    if answered >= 8:
        return PlacementTest.Confidence.MEDIUM
    return PlacementTest.Confidence.LOW


@transaction.atomic
def submit_test(*, learner: Learner, test_id: int, answers: dict[str, int]) -> PlacementTest:
    test = PlacementTest.objects.select_for_update().filter(pk=test_id, learner=learner).first()
    if test is None:
        raise DiagnosticError("Test introuvable.")
    if test.status == PlacementTest.Status.COMPLETED:
        raise DiagnosticError("Ce test est déjà terminé.")
    questions = {q.pk: q for q in Question.objects.filter(pk__in=test.question_ids)}
    chapters: dict[str, list[int]] = {}
    clean_answers, correct, answered = {}, 0, 0
    for qid in test.question_ids:
        q = questions.get(qid)
        if q is None:
            continue
        given = answers.get(str(qid))
        ok = isinstance(given, int) and given == q.correct_index
        if isinstance(given, int):
            answered += 1
            clean_answers[str(qid)] = given
        correct += ok
        chapters.setdefault(q.chapter, [0, 0])
        chapters[q.chapter][0] += ok
        chapters[q.chapter][1] += 1
    total = len(questions) or 1
    test.answers = clean_answers
    test.score_pct = round(100 * correct / total)
    test.chapter_scores = {ch: round(100 * c / n) for ch, (c, n) in chapters.items()}
    test.confidence = confidence_for(answered)
    test.status = PlacementTest.Status.COMPLETED
    test.completed_at = timezone.now()
    test.save()
    return test


# --- Profil de l'élève -----------------------------------------------------

def recommendation(score: int | None, weak_chapters: list[str]) -> str:
    if score is None:
        return "Passer le test de niveau pour affiner le diagnostic."
    if score < WEAK:
        focus = f" en priorité : {', '.join(weak_chapters[:3])}" if weak_chapters else ""
        return f"Reprendre les bases{focus}. Rythme conseillé : 3 séances par semaine."
    if score < STRONG:
        focus = f", surtout {', '.join(weak_chapters[:3])}" if weak_chapters else ""
        return f"Consolider les acquis{focus}. Rythme conseillé : 2 séances par semaine."
    return "Bon niveau : approfondir et s'entraîner sur des sujets d'examen."


def learner_profile(learner: Learner) -> list[dict]:
    """Score actuel par matière (test le plus récent, sinon moyenne déclarée par le parent)."""
    latest_form = learner.diagnostics.prefetch_related("subjects").first()
    form_rows = {r.subject_id: r for r in latest_form.subjects.all()} if latest_form else {}
    rows = []
    for subject in learner.subjects.all().order_by("name"):
        test = learner.placement_tests.filter(subject=subject, status=PlacementTest.Status.COMPLETED).first()
        form = form_rows.get(subject.pk)
        from apps.assessments.models import HomeAssessment

        evaluation = HomeAssessment.objects.filter(assignment__learner=learner, assignment__subject=subject,
                                                   status="graded").order_by("-graded_at").first()
        if evaluation and (not test or evaluation.graded_at > test.completed_at):
            score, source, confidence = evaluation.score_pct, "evaluation", PlacementTest.Confidence.MEDIUM
            strong = sorted(ch for ch, v in evaluation.chapter_scores.items() if v >= STRONG)
            weak = sorted((ch for ch, v in evaluation.chapter_scores.items() if v < WEAK),
                          key=lambda c: evaluation.chapter_scores[c])
            date = evaluation.graded_at
        elif test:
            score, source, confidence = test.score_pct, "test", test.confidence
            strong = sorted(ch for ch, v in test.chapter_scores.items() if v >= STRONG)
            weak = sorted((ch for ch, v in test.chapter_scores.items() if v < WEAK), key=lambda c: test.chapter_scores[c])
            date = test.completed_at
        elif form and form.recent_average is not None:
            score, source, confidence = round(float(form.recent_average) * 5), "form", PlacementTest.Confidence.LOW
            strong, weak = [], [c.strip() for c in form.difficult_chapters.split(",") if c.strip()]
            date = latest_form.created_at
        else:
            score, source, confidence, strong, weak, date = None, None, None, [], [], None
        rows.append({
            "subject_id": subject.pk, "subject": subject.label(learner.subsystem.code), "score_pct": score,
            "source": source, "confidence": confidence, "strengths": strong, "to_reinforce": weak,
            "recommendation": recommendation(score, weak), "updated_at": date.isoformat() if date else None,
        })
    return rows
