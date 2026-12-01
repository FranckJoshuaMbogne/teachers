import json
import random
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.ai.gateway import AIUnavailable, complete
from apps.diagnostics.models import Question
from apps.notifications.services import notify
from apps.profiles.models import Learner

from .models import Contest, ContestAlert, ContestFollow, MockAttempt, MockExam, PrepPlan

GRACE_SECONDS = 60
FINAL_YEAR_EXAMS = ("bac", "gce-a")


class ContestError(Exception):
    pass


# --- M30 Concours ----------------------------------------------------------------

def visible_contests():
    return Contest.objects.filter(published=True).filter(
        Q(exam_date__isnull=True) | Q(exam_date__gte=timezone.localdate() - timedelta(days=7)))


def follow(user, contest: Contest) -> ContestFollow:
    if not contest.published:
        raise ContestError("Concours introuvable.")
    return ContestFollow.objects.get_or_create(user=user, contest=contest)[0]


def unfollow(user, contest: Contest) -> None:
    ContestFollow.objects.filter(user=user, contest=contest).delete()


def audience(contest: Contest):
    """Qui prévenir à la publication : élèves en classe d'examen final (et leurs parents) pour l'après-Bac,
    étudiants pour les autres concours."""
    users = set()
    if contest.track == Contest.Track.AFTER_BAC:
        from apps.referential.models import Exam

        levels = Exam.objects.filter(code__in=FINAL_YEAR_EXAMS).values("level")
        for lr in Learner.objects.filter(level__in=levels, user__is_active=True).select_related("user", "parent__user"):
            users.update({lr.user, lr.parent.user})
    else:
        users.update(User.objects.filter(role="student", is_active=True))
    return users


def announce(contest: Contest) -> int:
    """Publication d'un concours : notification « lancement » à l'audience concernée."""
    when = f" — épreuve le {contest.exam_date:%d/%m/%Y}" if contest.exam_date else ""
    n = 0
    for user in audience(contest):
        notify(user, "CONTEST_PUBLISHED", f"Concours : {contest.name}",
               f"{contest.organizer}{when}. Suivez-le pour recevoir les rappels et un plan de préparation.",
               url=f"/concours/{contest.pk}")
        n += 1
    return n


def dates_changed(contest: Contest) -> None:
    for f in contest.follows.select_related("user"):
        notify(f.user, "CONTEST_UPDATED", f"Dates mises à jour : {contest.name}",
               "Le calendrier du concours a changé. Vérifiez les nouvelles dates.", url=f"/concours/{contest.pk}",
               critical=True)


ALERTS = (
    ("registration_opens", 0, "Inscriptions ouvertes", "Les inscriptions sont ouvertes."),
    ("registration_closes", 7, "Inscriptions : J-7", "Plus qu'une semaine pour s'inscrire."),
    ("registration_closes", 1, "Inscriptions : dernier jour demain", "Clôture des inscriptions demain."),
    ("exam_date", 30, "Épreuve dans un mois", "L'épreuve a lieu dans 30 jours. Suivez votre plan."),
    ("exam_date", 7, "Épreuve : J-7", "Dernière semaine : tests blancs et révisions."),
    ("exam_date", 1, "Épreuve demain", "Préparez votre convocation et votre pièce d'identité. Bon courage !"),
    ("results_date", 0, "Résultats attendus aujourd'hui", "Les résultats doivent être publiés aujourd'hui."),
)


def send_alerts(today: date | None = None) -> int:
    today = today or timezone.localdate()
    sent = 0
    for f in ContestFollow.objects.filter(contest__published=True).select_related("contest", "user"):
        c = f.contest
        for field, days_before, title, body in ALERTS:
            d = getattr(c, field)
            if d is None or d - timedelta(days=days_before) != today:
                continue
            key = f"{field}-{days_before}-{d.isoformat()}"
            _, created = ContestAlert.objects.get_or_create(follow=f, key=key)
            if created:
                notify(f.user, "CONTEST_ALERT", f"{c.name} · {title}", body, url=f"/concours/{c.pk}",
                       critical=field != "results_date")
                sent += 1
    return sent


# --- M31 Tests blancs ------------------------------------------------------------

def mock_questions(mock: MockExam):
    qs = Question.objects.filter(subject=mock.subject, status=Question.Status.VALIDATED)
    return qs.filter(levels=mock.level).distinct() if mock.level_id else qs


def start_mock(user, mock: MockExam) -> MockAttempt:
    if not mock.published:
        raise ContestError("Test introuvable.")
    ongoing = MockAttempt.objects.filter(user=user, mock=mock, status=MockAttempt.Status.STARTED).first()
    if ongoing and ongoing.deadline + timedelta(seconds=GRACE_SECONDS) > timezone.now():
        return ongoing
    if ongoing:
        finish(ongoing, expired=True)
    ids = list(mock_questions(mock).values_list("pk", flat=True))
    if len(ids) < 5:
        raise ContestError("Ce test blanc n'a pas encore assez de questions.")
    picked = random.sample(ids, min(mock.question_count, len(ids)))
    return MockAttempt.objects.create(mock=mock, user=user, question_ids=picked,
                                      deadline=timezone.now() + timedelta(minutes=mock.duration_minutes))


def save_answers(attempt: MockAttempt, answers: dict[str, int]) -> MockAttempt:
    if attempt.status != MockAttempt.Status.STARTED:
        raise ContestError("Ce test est terminé.")
    if timezone.now() > attempt.deadline + timedelta(seconds=GRACE_SECONDS):
        finish(attempt, expired=True)
        raise ContestError("Temps écoulé : vos réponses déjà enregistrées ont été corrigées.")
    valid = {str(i) for i in attempt.question_ids}
    attempt.answers.update({k: int(v) for k, v in answers.items() if k in valid})
    attempt.save(update_fields=["answers"])
    return attempt


@transaction.atomic
def finish(attempt: MockAttempt, expired: bool = False) -> MockAttempt:
    if attempt.status != MockAttempt.Status.STARTED:
        return attempt
    questions = {q.pk: q for q in Question.objects.filter(pk__in=attempt.question_ids)}
    per_chapter: dict[str, list[int]] = {}
    good = 0
    for qid in attempt.question_ids:
        q = questions.get(qid)
        if q is None:
            continue
        ok = attempt.answers.get(str(qid)) == q.correct_index
        good += ok
        per_chapter.setdefault(q.chapter, []).append(int(ok))
    total = len(attempt.question_ids) or 1
    attempt.score_pct = round(good * 100 / total)
    attempt.chapter_scores = {ch: round(sum(v) * 100 / len(v)) for ch, v in per_chapter.items()}
    attempt.status = MockAttempt.Status.EXPIRED if expired else MockAttempt.Status.SUBMITTED
    attempt.submitted_at = timezone.now()
    attempt.save()
    return attempt


def submit_mock(attempt: MockAttempt, answers: dict[str, int]) -> MockAttempt:
    late = timezone.now() > attempt.deadline + timedelta(seconds=GRACE_SECONDS)
    if not late and attempt.status == MockAttempt.Status.STARTED:
        save_answers(attempt, answers)
    return finish(attempt, expired=late)


def expire_overdue() -> int:
    n = 0
    limit = timezone.now() - timedelta(seconds=GRACE_SECONDS)
    for a in MockAttempt.objects.filter(status=MockAttempt.Status.STARTED, deadline__lt=limit):
        finish(a, expired=True)
        n += 1
    return n


# --- M42 Plan de préparation -------------------------------------------------------

def _weights(contest: Contest, learner: Learner | None) -> list[tuple[str, float]]:
    subjects = list(contest.subjects.all()) or []
    scores: dict[int, int | None] = {}
    if learner:
        from apps.diagnostics.services import learner_profile

        scores = {r["subject_id"]: r["score_pct"] for r in learner_profile(learner)}
    out = []
    for s in subjects:
        score = scores.get(s.pk)
        # Plus le niveau est bas, plus la matière reçoit de temps (entre 1 et 2).
        out.append((s.name, 1 + (1 - (score if score is not None else 50) / 100)))
    return out or [("Culture générale et méthode", 1.0)]


def rules_plan(contest: Contest, learner: Learner | None, hours_per_week: int, today: date) -> tuple[list, str]:
    exam = contest.exam_date or today + timedelta(weeks=8)
    n_weeks = max(1, min(26, (exam - today).days // 7))
    weights = _weights(contest, learner)
    total = sum(w for _, w in weights)
    has_mocks = contest.mocks.filter(published=True).exists()
    monday = today - timedelta(days=today.weekday())
    weeks = []
    for i in range(n_weeks):
        start = monday + timedelta(weeks=i)
        final = i >= n_weeks - 2
        if final:
            focus = [name for name, _ in weights]
            tasks = ["Tests blancs dans les conditions de l'épreuve", "Revoir les erreurs des tests précédents",
                     "Fiches de synthèse", "Préparer les documents d'inscription et la convocation"]
        else:
            ranked = sorted(weights, key=lambda x: -x[1])
            focus = [ranked[(i + k) % len(ranked)][0] for k in range(min(2, len(ranked)))]
            tasks = [f"{name} : {max(1, round(hours_per_week * w / total))} h" for name, w in weights if name in focus]
            tasks += ["Annales : traiter un sujet des années passées"]
            if has_mocks and i % 2 == 1:
                tasks.append("Un test blanc chronométré sur Teachers")
        weeks.append({"week": i + 1, "start": start.isoformat(), "focus": focus, "tasks": tasks})
    advice = (f"{n_weeks} semaine(s) avant l'épreuve, environ {hours_per_week} h par semaine. "
              "Commencez par les matières où le niveau est le plus faible, gardez les deux dernières semaines "
              "pour les tests blancs. Vérifiez toujours les dates sur la source officielle.")
    return weeks, advice


def _valid_ai_weeks(raw, n_weeks: int) -> list | None:
    if not isinstance(raw, list) or not 1 <= len(raw) <= max(n_weeks, 1):
        return None
    for w in raw:
        if not (isinstance(w, dict) and isinstance(w.get("focus"), list) and isinstance(w.get("tasks"), list)):
            return None
        if not all(isinstance(t, str) and len(t) < 200 for t in w["tasks"] + w["focus"]):
            return None
    return raw


def generate_plan(*, user, contest: Contest, learner: Learner | None = None, hours_per_week: int = 6) -> PrepPlan:
    if not contest.published:
        raise ContestError("Concours introuvable.")
    if not 2 <= hours_per_week <= 40:
        raise ContestError("Entre 2 et 40 heures par semaine.")
    today = timezone.localdate()
    weeks, advice = rules_plan(contest, learner, hours_per_week, today)
    source = PrepPlan.Source.RULES
    weights = _weights(contest, learner)
    system = (
        "Tu es le conseiller pédagogique de Teachers, service de cours à domicile au Cameroun. "
        "Tu construis un plan de préparation à un concours, réaliste pour un élève camerounais, en français simple. "
        "Réponds UNIQUEMENT avec un objet JSON : {\"advice\": str, \"weeks\": [{\"week\": int, \"focus\": [str], "
        "\"tasks\": [str]}]}. Une entrée par semaine, tâches concrètes et courtes (moins de 120 caractères). "
        "N'invente aucune date ni règle officielle du concours."
    )
    prompt = json.dumps({
        "concours": contest.name, "organisateur": contest.organizer, "matieres_et_priorite": weights,
        "semaines_disponibles": len(weeks), "heures_par_semaine": hours_per_week,
        "description": contest.description[:1500],
    }, ensure_ascii=False)
    try:
        res = complete(user=user, feature_code="prep_plan", system=system,
                       messages=[{"role": "user", "content": prompt}])
        text = res.text.strip()
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
        ai_weeks = _valid_ai_weeks(data.get("weeks"), len(weeks))
        if ai_weeks:
            for i, w in enumerate(ai_weeks):
                w["week"], w["start"] = i + 1, weeks[min(i, len(weeks) - 1)]["start"]
            weeks, advice, source = ai_weeks, str(data.get("advice", advice))[:1500], PrepPlan.Source.AI
    except (AIUnavailable, ValueError, KeyError, AttributeError):
        pass
    follow(user, contest)
    return PrepPlan.objects.create(user=user, learner=learner, contest=contest, hours_per_week=hours_per_week,
                                   weeks=weeks, advice=advice, source=source)


def current_week(plan: PrepPlan, today: date | None = None) -> dict | None:
    today = today or timezone.localdate()
    for w in plan.weeks:
        start = date.fromisoformat(w["start"])
        if start <= today < start + timedelta(days=7):
            return w
    return None


def weekly_plan_reminders(today: date | None = None) -> int:
    """Chaque lundi : objectifs de la semaine pour chaque plan actif (le plus récent par concours)."""
    today = today or timezone.localdate()
    if today.weekday() != 0:
        return 0
    sent, seen = 0, set()
    for plan in PrepPlan.objects.select_related("contest", "user", "learner__parent__user"):
        if (plan.user_id, plan.contest_id) in seen:
            continue
        seen.add((plan.user_id, plan.contest_id))
        w = current_week(plan, today)
        if not w or plan.last_reminded_week >= w["week"]:
            continue
        body = " · ".join(w["tasks"][:4])
        notify(plan.user, "PREP_PLAN_WEEK", f"{plan.contest.name} : semaine {w['week']}", body,
               url=f"/concours/{plan.contest_id}")
        if plan.learner and plan.learner.user_id != plan.user_id:
            notify(plan.learner.user, "PREP_PLAN_WEEK", f"{plan.contest.name} : semaine {w['week']}", body,
                   url=f"/concours/{plan.contest_id}")
        plan.last_reminded_week = w["week"]
        plan.save(update_fields=["last_reminded_week"])
        sent += 1
    return sent
