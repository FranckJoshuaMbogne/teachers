"""Point d'entrée unique vers l'IA.

Toutes les fonctions IA passent ici : interrupteur, quota, pseudonymisation des données personnelles,
appel au fournisseur, journalisation. Si l'IA est coupée ou en panne, `AIUnavailable` est levée et
chaque module prévoit sa solution de repli (règles, escalade vers un humain…).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from django.conf import settings
from django.utils import timezone

from .models import AIFeature, AIUsage

FEATURES = {
    "prep_plan": ("Plan de préparation aux concours", 5, 2500),
    "direction": ("Assistant Direction (tuteurs)", 30, 700),
    "learner_tutor": ("Assistant élève", 40, 600),
    "tutor_copilot": ("Copilote du tuteur", 30, 1200),
    "question_bank": ("Banque de questions (brouillons pour l'admin)", 60, 3500),
}


class AIUnavailable(Exception):
    """IA désactivée, quota atteint ou fournisseur en panne : utiliser le repli."""


@dataclass
class AIResult:
    text: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Pseudonymizer:
    """Remplace noms, téléphones et e-mails par des jetons avant envoi, puis les remet dans la réponse."""

    names: list[str] = field(default_factory=list)
    mapping: dict[str, str] = field(default_factory=dict)

    PHONE = re.compile(r"(?:\+?237[\s.-]?)?[26]\d{2}(?:[\s.-]?\d{2}){3}")
    EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

    def _token(self, kind: str, value: str) -> str:
        for tok, val in self.mapping.items():
            if val == value:
                return tok
        tok = f"[{kind}_{len(self.mapping) + 1}]"
        self.mapping[tok] = value
        return tok

    def mask(self, text: str) -> str:
        text = self.EMAIL.sub(lambda m: self._token("EMAIL", m.group()), text)
        text = self.PHONE.sub(lambda m: self._token("TEL", m.group()), text)
        for name in sorted({n for n in self.names if n and len(n) > 1}, key=len, reverse=True):
            text = re.sub(rf"\b{re.escape(name)}\b", lambda m: self._token("PERSONNE", m.group()), text)
        return text

    def unmask(self, text: str) -> str:
        for tok, val in self.mapping.items():
            if not tok.startswith("[TEL") and not tok.startswith("[EMAIL"):
                text = text.replace(tok, val)
        return text


def feature(code: str) -> AIFeature:
    label, quota, max_out = FEATURES[code]
    obj, _ = AIFeature.objects.get_or_create(code=code, defaults={
        "label": label, "daily_quota": quota, "max_output_tokens": max_out})
    return obj


def remaining_today(user, code: str) -> int:
    f = feature(code)
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    used = AIUsage.objects.filter(user=user, feature=code, created_at__gte=start, ok=True).count()
    return max(0, f.daily_quota - used)


# --- Fournisseurs --------------------------------------------------------------

def _fake(system: str, messages: list[dict], max_tokens: int) -> AIResult:
    """Réponse déterministe : renvoie le bloc « RÉPONSE PAR DÉFAUT » du prompt système s'il existe."""
    m = re.search(r"<fallback>(.*?)</fallback>", system, re.S)
    text = m.group(1).strip() if m else "Je n'ai pas assez d'informations pour répondre. Un membre de l'équipe va vous aider."
    return AIResult(text=text, provider="fake", input_tokens=len(system) // 4, output_tokens=len(text) // 4)


def _anthropic(system: str, messages: list[dict], max_tokens: int) -> AIResult:
    if not settings.ANTHROPIC_API_KEY:
        raise AIUnavailable("Clé API absente.")
    import anthropic  # import paresseux : dépendance facultative en développement

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=settings.AI_TIMEOUT_SECONDS)
    resp = client.messages.create(model=settings.AI_MODEL, max_tokens=max_tokens,
                                  system=re.sub(r"<fallback>.*?</fallback>", "", system, flags=re.S),
                                  messages=messages)
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    return AIResult(text=text, provider="anthropic", input_tokens=resp.usage.input_tokens,
                    output_tokens=resp.usage.output_tokens)


OPENAI_COMPAT_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "mistral": "https://api.mistral.ai/v1",
}


REASONING_MODELS = ("gpt-oss", "qwen3", "deepseek-r1", "qwq", "o1", "o3", "o4")


def _payload(system: str, messages: list[dict], max_tokens: int) -> dict:
    model = settings.AI_MODEL
    payload = {"model": model, "max_tokens": max_tokens, "temperature": 0.4,
               "messages": [{"role": "system", "content": re.sub(r"<fallback>.*?</fallback>", "", system, flags=re.S)},
                            *messages]}
    if any(tag in model.lower() for tag in REASONING_MODELS):
        # Modèles « qui réfléchissent » : la réflexion consomme des tokens avant la réponse.
        # On la limite, on la cache, et on laisse de la marge pour que la réponse ne soit pas vide.
        payload["max_tokens"] = max_tokens + 1024
        if settings.AI_PROVIDER == "groq":
            payload["reasoning_effort"] = "low"
            payload["include_reasoning"] = False
    return payload


def _openai_compat(system: str, messages: list[dict], max_tokens: int) -> AIResult:
    """Groq, Gemini, Mistral… : même format d'API (chat completions), offres gratuites pour démarrer."""
    import requests

    provider = settings.AI_PROVIDER
    base = (settings.AI_BASE_URL or OPENAI_COMPAT_URLS.get(provider, "")).rstrip("/")
    if not base or not settings.AI_API_KEY:
        raise AIUnavailable("Clé API ou adresse du fournisseur absente.")
    resp = requests.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {settings.AI_API_KEY}", "Content-Type": "application/json"},
        json=_payload(system, messages, max_tokens),
        timeout=settings.AI_TIMEOUT_SECONDS,
    )
    if resp.status_code == 429:
        raise AIUnavailable("Limite gratuite du fournisseur atteinte pour le moment. Réessayez plus tard.")
    if resp.status_code >= 400:
        raise RuntimeError(f"HTTP {resp.status_code} : {resp.text[:150]}")
    data = resp.json()
    text = (data["choices"][0]["message"].get("content") or "").strip()
    if not text:
        raise RuntimeError(f"Réponse vide du modèle {settings.AI_MODEL} (fin : {data['choices'][0].get('finish_reason')})")
    usage = data.get("usage") or {}
    return AIResult(text=text, provider=provider, input_tokens=usage.get("prompt_tokens", 0),
                    output_tokens=usage.get("completion_tokens", 0))


PROVIDERS = {"fake": _fake, "anthropic": _anthropic, "groq": _openai_compat, "gemini": _openai_compat,
             "mistral": _openai_compat, "openai_compat": _openai_compat}


def complete(*, user, feature_code: str, system: str, messages: list[dict], names: list[str] | None = None,
             max_tokens: int | None = None) -> AIResult:
    f = feature(feature_code)
    if not f.enabled:
        raise AIUnavailable("Cette fonction IA est désactivée.")
    if user is not None and remaining_today(user, feature_code) <= 0:
        raise AIUnavailable("Limite du jour atteinte. Réessayez demain.")
    pseudo = Pseudonymizer(names=names or [])
    safe_system = pseudo.mask(system)
    safe_messages = [{"role": m["role"], "content": pseudo.mask(m["content"])} for m in messages]
    provider = settings.AI_PROVIDER
    started = time.monotonic()
    try:
        result = PROVIDERS[provider](safe_system, safe_messages, min(max_tokens or f.max_output_tokens,
                                                                     f.max_output_tokens))
    except AIUnavailable as exc:
        AIUsage.objects.create(user=user, feature=feature_code, provider=provider, ok=False, error=str(exc)[:200])
        raise
    except Exception as exc:  # panne réseau, quota fournisseur…
        AIUsage.objects.create(user=user, feature=feature_code, provider=provider, ok=False,
                               error=f"{type(exc).__name__}: {exc}"[:200])
        raise AIUnavailable("L'assistant IA est momentanément indisponible.") from exc
    AIUsage.objects.create(user=user, feature=feature_code, provider=result.provider, model=settings.AI_MODEL,
                           input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                           latency_ms=int((time.monotonic() - started) * 1000))
    result.text = pseudo.unmask(result.text)
    return result
