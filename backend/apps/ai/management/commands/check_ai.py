"""Vérifie la configuration IA : un seul petit appel, sans donnée d'élève."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.ai.gateway import AIUnavailable, complete


class Command(BaseCommand):
    help = "Teste la connexion à l'IA (fournisseur, clé, modèle) avec un message court."

    def handle(self, *args, **options):
        key = settings.ANTHROPIC_API_KEY
        self.stdout.write(f"Fournisseur : {settings.AI_PROVIDER} · modèle : {settings.AI_MODEL} · "
                          f"clé : {'présente (' + key[:10] + '…)' if key else 'absente'}")
        if settings.AI_PROVIDER != "anthropic":
            raise CommandError("AI_PROVIDER n'est pas « anthropic » : l'IA répond avec les textes de secours.")
        try:
            res = complete(user=None, feature_code="direction", max_tokens=40,
                           system="Réponds en une courte phrase, en français.",
                           messages=[{"role": "user", "content": "Dis bonjour à l'équipe Teachers."}])
        except AIUnavailable as exc:
            raise CommandError(f"Échec : {exc} (voir Admin › Journal IA pour le détail).") from exc
        self.stdout.write(self.style.SUCCESS(f"OK ({res.input_tokens} + {res.output_tokens} tokens) : {res.text}"))
