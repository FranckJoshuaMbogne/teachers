"""Vérifie la configuration IA : un seul petit appel, sans donnée d'élève."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.ai.gateway import AIUnavailable, complete


class Command(BaseCommand):
    help = "Teste la connexion à l'IA (fournisseur, clé, modèle) avec un message court."

    def handle(self, *args, **options):
        key = settings.ANTHROPIC_API_KEY if settings.AI_PROVIDER == "anthropic" else settings.AI_API_KEY
        self.stdout.write(f"Fournisseur : {settings.AI_PROVIDER} · modèle : {settings.AI_MODEL} · "
                          f"clé : {'présente (' + key[:10] + '…)' if key else 'absente'}")
        if settings.AI_PROVIDER == "fake":
            raise CommandError("AI_PROVIDER=fake : l'IA répond avec les textes de secours. "
                               "Mettez AI_PROVIDER=groq et AI_API_KEY=… dans .env.")
        try:
            res = complete(user=None, feature_code="direction", max_tokens=40,
                           system="Réponds en une courte phrase, en français.",
                           messages=[{"role": "user", "content": "Dis bonjour à l'équipe Teachers."}])
        except AIUnavailable as exc:
            from apps.ai.models import AIUsage

            last = AIUsage.objects.filter(ok=False).first()
            detail = f"\nDétail : {last.error}" if last and last.error else ""
            raise CommandError(f"Échec : {exc}{detail}") from exc
        self.stdout.write(self.style.SUCCESS(f"OK ({res.input_tokens} + {res.output_tokens} tokens) : {res.text}"))
