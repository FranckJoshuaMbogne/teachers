import random
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.profiles.models import Learner
from apps.referential.models import Exam, Level, Subject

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


# --- Banque de questions : couverture et brouillons générés par l'IA -----------------

def coverage() -> list[dict]:
    """Couples matière × classe demandés par des élèves actifs, avec l'état de la banque."""
    from collections import Counter

    from django.db.models import Count, Q

    demand = Counter()
    for lr in Learner.objects.filter(user__status="active").select_related("level").prefetch_related("subjects"):
        for s in lr.subjects.all():
            demand[(s.pk, lr.level_id)] += 1
    if not demand:
        return []
    subjects = {s.pk: s for s in Subject.objects.filter(pk__in={k[0] for k in demand})}
    levels = {lv.pk: lv for lv in Level.objects.filter(pk__in={k[1] for k in demand}).select_related("subsystem")}
    rows = []
    for (sid, lid), n in demand.items():
        qs = Question.objects.filter(subject_id=sid, levels=lid).aggregate(
            validated=Count("id", filter=Q(status=Question.Status.VALIDATED)),
            drafts=Count("id", filter=Q(status=Question.Status.DRAFT)))
        rows.append({"subject": subjects[sid], "level": levels[lid], "learners": n, **qs,
                     "ready": qs["validated"] >= TEST_MIN_QUESTIONS})
    rows.sort(key=lambda r: (r["ready"], -r["learners"], r["subject"].name))
    return rows


def _parse_questions(text: str) -> list[dict]:
    import json
    import re

    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return []
    out = []
    for d in data if isinstance(data, list) else []:
        try:
            choices = [str(c).strip()[:200] for c in d["choices"]]
            idx = int(d["correct_index"])
            st = str(d["statement"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if st and 2 <= len(choices) <= 6 and 0 <= idx < len(choices) and len(set(choices)) == len(choices):
            out.append({"statement": st[:1500], "choices": choices, "correct_index": idx,
                        "chapter": str(d.get("chapter") or "Général").strip()[:120],
                        "explanation": str(d.get("explanation") or "").strip()[:800]})
    return out


def generate_draft_questions(*, actor, subject: Subject, level: Level, count: int = 10) -> int:
    """Questions QCM proposées par l'IA, enregistrées en BROUILLON : un humain les relit et les valide."""
    from apps.ai.gateway import AIUnavailable, complete

    if not 3 <= count <= 15:
        raise DiagnosticError("Entre 3 et 15 questions à la fois.")
    existing = list(Question.objects.filter(subject=subject, levels=level).values_list("statement", flat=True)[:40])
    system = (
        "Tu es un professeur expérimenté du système éducatif camerounais (francophone et anglophone). "
        "Tu rédiges des QCM de test de niveau, fidèles au programme officiel de la classe indiquée, "
        "de difficulté progressive (bases → maîtrise), une seule bonne réponse, 4 propositions plausibles. "
        "Réponds UNIQUEMENT par un tableau JSON, sans texte autour : "
        '[{"chapter": "...", "statement": "...", "choices": ["...", "...", "...", "..."], '
        '"correct_index": 0, "explanation": "..."}]. Varie la position de la bonne réponse. '
        "Formules en texte simple (x^2, racine(2)). Pas de question qui dépend d'une figure."
    )
    prompt = (f"{count} questions de {subject.label(level.subsystem.code)} pour la classe {level.name} "
              f"(sous-système {level.subsystem.code}). Couvre plusieurs chapitres du programme de cette classe.")
    if existing:
        prompt += "\nNe reprends pas ces questions déjà présentes :\n- " + "\n- ".join(s[:120] for s in existing)
    try:
        text = complete(user=actor, feature_code="question_bank", system=system,
                        messages=[{"role": "user", "content": prompt}]).text
    except AIUnavailable as exc:
        raise DiagnosticError(str(exc)) from exc
    items = _parse_questions(text)
    if not items:
        raise DiagnosticError("L'IA n'a pas renvoyé de questions exploitables. Réessayez.")
    for d in items[:count]:
        q = Question.objects.create(subject=subject, created_by=actor, status=Question.Status.DRAFT, **d)
        q.levels.add(level)
    audit.log("questions_generated", actor=actor, target=subject,
              metadata={"level": level.code, "count": min(len(items), count)})
    return min(len(items), count)
