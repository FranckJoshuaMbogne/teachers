import json
import re
from datetime import timedelta

from django.utils import timezone

from apps.ai.gateway import AIUnavailable, complete
from apps.diagnostics.models import Question
from apps.matching.models import Assignment
from apps.notifications.services import notify

from .models import LearnerAIConsent, StudyQuestion

FLAG_THRESHOLD = 3  # questions sur la même notion en 7 jours → le tuteur est prévenu


class TutoringAIError(Exception):
    pass


# --- M41 Assistant élève ------------------------------------------------------------

def consent_enabled(learner) -> bool:
    c = LearnerAIConsent.objects.filter(learner=learner).first()
    return bool(c and c.enabled)


def set_consent(*, parent_user, learner, enabled: bool) -> LearnerAIConsent:
    if learner.parent.user_id != parent_user.pk:
        raise TutoringAIError("Enfant introuvable.")
    c, _ = LearnerAIConsent.objects.get_or_create(learner=learner)
    c.enabled, c.changed_by = enabled, parent_user
    c.save()
    if enabled:
        notify(learner.user, "AI_ENABLED", "Ton assistant est activé",
               "Tu peux poser tes questions de cours à l'assistant. Il t'aide à trouver, il ne fait pas tes devoirs.",
               url="/eleve/assistant")
    return c


SOCRATIC = (
    "Tu es l'assistant d'étude de Teachers (Cameroun). Tu aides {who} ({level}) en {subject}. "
    "Méthode : tu ne donnes JAMAIS directement la réponse finale d'un exercice ou d'un devoir. Tu poses une question "
    "à la fois, tu donnes un indice, tu rappelles la règle ou la formule utile, tu fais vérifier le résultat. "
    "Si l'élève est bloqué après plusieurs indices, montre la méthode sur un exemple DIFFÉRENT. "
    "Phrases courtes, vocabulaire du programme camerounais ({subsystem}). Réponds en {lang}. "
    "Refuse poliment tout sujet hors des études et toute demande de données personnelles. "
    "Si la question dépasse le programme ou si l'élève semble en détresse, conseille d'en parler à son tuteur "
    "ou à ses parents.\n<fallback>{fallback}</fallback>"
)


def ask(*, user, question: str, subject=None, chapter: str = "", via_voice: bool = False) -> StudyQuestion:
    question = (question or "").strip()
    if not question:
        raise TutoringAIError("Écris ta question.")
    if len(question) > 1500:
        raise TutoringAIError("Question trop longue (1 500 caractères maximum).")
    learner = getattr(user, "learner_profile", None) if user.role == "learner" else None
    if user.role == "learner":
        if not consent_enabled(learner):
            raise TutoringAIError("L'assistant n'est pas encore activé : demande à ton parent de l'activer.")
        if subject is not None and not learner.subjects.filter(pk=subject.pk).exists():
            raise TutoringAIError("Choisis une de tes matières.")
        who, level = f"un élève, {learner.first_name}", learner.level.name
        subsystem = "sous-système anglophone" if learner.subsystem.code == "EN" else "sous-système francophone"
        lang = "anglais" if learner.subsystem.code == "EN" else "français"
        names = [learner.first_name, learner.last_name]
    elif user.role == "student":
        p = user.student_profile
        who, level = "un étudiant", p.get_year_display() if p.year else "université"
        subsystem, lang, names = "enseignement supérieur", "français", [user.first_name, user.last_name]
    else:
        raise TutoringAIError("Réservé aux élèves et aux étudiants.")

    subject_name = subject.name if subject else "toutes matières"
    fallback = ("Je ne peux pas t'aider pour le moment. Relis ton cours sur cette notion, essaie un exemple simple, "
                "et note ta question pour ta prochaine séance avec ton tuteur.")
    system = SOCRATIC.format(who=who, level=level, subject=subject_name, subsystem=subsystem, lang=lang,
                             fallback=fallback)
    history = StudyQuestion.objects.filter(user=user, subject=subject).order_by("-created_at")[:3]
    messages = []
    for h in reversed(list(history)):
        if h.answer:
            messages += [{"role": "user", "content": h.question}, {"role": "assistant", "content": h.answer}]
    content = f"[Notion : {chapter}] {question}" if chapter else question
    messages.append({"role": "user", "content": content})
    try:
        answer = complete(user=user, feature_code="learner_tutor", system=system, messages=messages, names=names).text
    except AIUnavailable as exc:
        if "Limite" in str(exc) or "désactivée" in str(exc):
            raise TutoringAIError(str(exc)) from exc
        answer = fallback
    q = StudyQuestion.objects.create(user=user, learner=learner, subject=subject, chapter=chapter.strip()[:120],
                                     question=question, answer=answer.strip()[:4000], via_voice=via_voice)
    if learner and subject and q.chapter:
        _maybe_flag(learner, subject, q.chapter)
    return q


def _maybe_flag(learner, subject, chapter: str) -> None:
    since = timezone.now() - timedelta(days=7)
    same = StudyQuestion.objects.filter(learner=learner, subject=subject, chapter__iexact=chapter, created_at__gte=since)
    if same.count() < FLAG_THRESHOLD or same.filter(flagged_to_tutor=True).exists():
        return
    a = Assignment.objects.filter(learner=learner, subject=subject, active=True).select_related("tutor__user").first()
    if a is None:
        return
    notify(a.tutor.user, "AI_NOTION_FLAG", f"{learner.first_name} bloque sur « {chapter} »",
           f"{same.count()} questions à l'assistant cette semaine en {subject.name}. À revoir à la prochaine séance.",
           url="/tuteur")
    same.update(flagged_to_tutor=True)


# --- M43 Copilote du tuteur ---------------------------------------------------------

def _fallback_report(notes: str, weak: list[str]) -> dict:
    lines = [l.strip(" -•*") for l in notes.splitlines() if l.strip()]
    pick = lambda *keys: "; ".join(l for l in lines if any(k in l.lower() for k in keys))  # noqa: E731
    exercises = pick("ex", "problème", "application")
    homework = pick("devoir", "maison", "à faire", "pour la prochaine")
    chapters = "; ".join(l for l in lines if l not in exercises and l not in homework)[:500] or (lines[0] if lines else "")
    return {"chapters": chapters, "exercises": exercises, "homework": homework, "participation": 3,
            "recommendation": f"Revoir : {', '.join(weak[:2])}." if weak else ""}


def draft_report(*, tutor_user, session, notes: str) -> dict:
    """Propose un compte rendu à partir des notes brutes ; le tuteur relit et corrige avant d'envoyer."""
    if session.assignment.tutor.user_id != tutor_user.pk:
        raise TutoringAIError("Séance introuvable.")
    notes = (notes or "").strip()
    if len(notes) < 10:
        raise TutoringAIError("Écrivez quelques notes sur la séance (au moins une phrase).")
    from apps.diagnostics.services import learner_profile

    lr = session.assignment.learner
    weak = next((r["to_reinforce"] for r in learner_profile(lr) if r["subject_id"] == session.assignment.subject_id), [])
    fallback = _fallback_report(notes, weak)
    system = (
        "Tu aides un tuteur de Teachers à rédiger le compte rendu d'une séance pour les parents. À partir de ses notes, "
        "réponds UNIQUEMENT avec un JSON : {\"chapters\": str, \"exercises\": str, \"homework\": str, "
        "\"participation\": int 1-5, \"recommendation\": str}. Phrases courtes et factuelles, ton bienveillant, "
        "rien d'inventé : un champ sans information reste vide. Participation 3 si les notes n'en disent rien."
        f"\n<fallback>{json.dumps(fallback, ensure_ascii=False)}</fallback>"
    )
    prompt = (f"Matière : {session.assignment.subject.name}. Classe : {lr.level.name}. "
              f"Notions à renforcer connues : {', '.join(weak) or 'aucune'}.\nNotes du tuteur :\n{notes[:3000]}")
    try:
        text = complete(user=tutor_user, feature_code="tutor_copilot", system=system,
                        messages=[{"role": "user", "content": prompt}],
                        names=[lr.first_name, lr.last_name, tutor_user.first_name]).text
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
        out = {k: str(data.get(k, ""))[:1000] for k in ("chapters", "exercises", "homework", "recommendation")}
        p = int(data.get("participation", 3))
        out["participation"] = p if 1 <= p <= 5 else 3
        out["source"] = "ai"
        return out
    except (AIUnavailable, ValueError, TypeError):
        return {**fallback, "source": "rules"}


def exercises(*, tutor_user, subject, level, chapter: str, count: int = 5, difficulty: str = "moyen") -> dict:
    if not Assignment.objects.filter(tutor__user=tutor_user, subject=subject, active=True).exists():
        raise TutoringAIError("Choisissez une matière que vous enseignez.")
    if not 1 <= count <= 15:
        raise TutoringAIError("Entre 1 et 15 exercices.")
    chapter = (chapter or "").strip()[:120]
    if not chapter:
        raise TutoringAIError("Indiquez la notion.")
    bank = Question.objects.filter(subject=subject, status="validated", chapter__icontains=chapter)
    if level:
        bank = bank.filter(levels=level)
    bank_text = "\n\n".join(
        f"{i + 1}. {q.statement}\n" + "\n".join(f"   {chr(65 + j)}) {c}" for j, c in enumerate(q.choices))
        + f"\n   Réponse : {chr(65 + q.correct_index)}" for i, q in enumerate(bank.distinct()[:count]))
    fallback = bank_text or "Aucun exercice dans la banque pour cette notion. Réessayez plus tard."
    system = (
        "Tu es un professeur expérimenté du programme camerounais. Rédige des exercices progressifs, avec un corrigé "
        "bref à la fin, numérotés, sans mise en page compliquée (texte simple, formules lisibles). "
        f"\n<fallback>{fallback}</fallback>"
    )
    prompt = (f"{count} exercice(s) de niveau {difficulty} en {subject.name}, classe {level.name if level else '—'}, "
              f"notion : {chapter}.")
    try:
        text = complete(user=tutor_user, feature_code="tutor_copilot", system=system,
                        messages=[{"role": "user", "content": prompt}]).text
        source = "ai" if text.strip() != fallback.strip() else "bank"
    except AIUnavailable:
        text, source = fallback, "bank"
    return {"text": text.strip(), "source": source}
