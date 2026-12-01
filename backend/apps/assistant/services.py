import re
import unicodedata

from django.db.models import Q
from django.utils import timezone

from apps.ai.gateway import AIUnavailable, complete
from apps.chat import services as chat

from .models import AssistantMessage, KnowledgeArticle

ESCALATE_MARK = "[ESCALADE]"
HUMAN_WORDS = ("humain", "directeur", "directrice", "quelqu'un de l'equipe", "parler a la direction",
               "un responsable", "une personne")
STOP = set("le la les un une des de du et a au aux en pour par sur dans est que qui quoi comment je tu il on "
           "mon ma mes ce cet cette ne pas plus se sa son ses vous nous ou".split())


class AssistantError(Exception):
    pass


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c)).replace("’", "'")


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']{3,}", _norm(text)) if w not in STOP}


def retrieve(question: str, limit: int = 4) -> list[KnowledgeArticle]:
    q = _words(question)
    scored = []
    for a in KnowledgeArticle.objects.filter(active=True).filter(Q(audience="tutor") | Q(audience="all")):
        kw = {_norm(k.strip()) for k in a.keywords.split(",") if k.strip()}
        score = 3 * len(q & kw) + 2 * len(q & _words(a.title)) + len(q & _words(a.body))
        if score:
            scored.append((score, a))
    return [a for _, a in sorted(scored, key=lambda x: -x[0])[:limit]]


def tutor_context(user) -> str:
    """Contexte du tuteur, sans aucune donnée de contact des familles."""
    from apps.billing.services import overdue_families_for
    from apps.finance.services import tutor_balance
    from apps.scheduling.models import Session

    t = user.tutor_profile
    upcoming = Session.objects.filter(assignment__tutor=t, status="planned",
                                      scheduled_start__gte=timezone.now()).count()
    learners = t.assignments.filter(active=True).values("learner").distinct().count()
    return (f"Tuteur : {user.first_name}. Statut du compte : {t.get_validation_status_display()}. "
            f"Élèves suivis : {learners}. Séances à venir : {upcoming}. "
            f"Solde à verser : {tutor_balance(t)} FCFA. Part par défaut : {t.default_share_percent} %. "
            f"Familles en retard de paiement : {len(overdue_families_for(t))}.")


def escalate(user, question: str) -> str:
    thread = chat.thread_for(user.tutor_profile)
    chat.send_direct(sender=user, thread=thread, body=f"[Transmis par l'assistant] {question}"[:2000])
    return ("J'ai transmis votre question à la direction. Vous recevrez la réponse dans « Messages ». "
            "En cas d'urgence, appelez le numéro de service.")


def ask(user, question: str, via_voice: bool = False) -> AssistantMessage:
    if user.role != "tutor":
        raise AssistantError("Réservé aux tuteurs.")
    question = (question or "").strip()
    if not question:
        raise AssistantError("Posez votre question.")
    if len(question) > 1500:
        raise AssistantError("Question trop longue (1 500 caractères maximum).")
    AssistantMessage.objects.create(user=user, role="user", body=question, via_voice=via_voice)

    if any(w in _norm(question) for w in HUMAN_WORDS):
        return AssistantMessage.objects.create(user=user, role="assistant", body=escalate(user, question),
                                               escalated=True)

    articles = retrieve(question)
    kb = "\n\n".join(f"### {a.title}\n{a.body}" for a in articles) or "(aucun article pertinent)"
    fallback = (f"{articles[0].body}" if articles else ESCALATE_MARK)
    history = list(AssistantMessage.objects.filter(user=user).order_by("-created_at")[1:7])[::-1]
    messages = [{"role": m.role, "content": m.body} for m in history if m.body] + [
        {"role": "user", "content": question}]
    # L'API exige que la conversation commence par l'utilisateur.
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    system = (
        "Tu es l'assistant de la direction de Teachers, service de cours à domicile au Cameroun (Douala, Yaoundé). "
        "Tu réponds aux tuteurs en français simple, en 5 phrases maximum, UNIQUEMENT à partir de la base de "
        "connaissances et du contexte ci-dessous. Si la réponse n'y est pas, si la question demande une décision "
        f"(argent, sanction, exception, litige) ou si le tuteur est en difficulté, réponds exactement {ESCALATE_MARK}. "
        "Ne promets jamais d'argent ni d'exception. Ne donne jamais de numéro de parent.\n\n"
        f"## Contexte du tuteur\n{tutor_context(user)}\n\n## Base de connaissances\n{kb}\n"
        f"<fallback>{fallback}</fallback>"
    )
    try:
        answer = complete(user=user, feature_code="direction", system=system, messages=messages,
                          names=[user.first_name, user.last_name]).text.strip()
    except AIUnavailable:
        answer = fallback
    if not answer or ESCALATE_MARK in answer:
        return AssistantMessage.objects.create(user=user, role="assistant", body=escalate(user, question),
                                               escalated=True)
    return AssistantMessage.objects.create(user=user, role="assistant", body=answer[:3000],
                                           sources=[a.title for a in articles])
