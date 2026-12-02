from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.demo import services


class Command(BaseCommand):
    help = "Mode démo : « demo on » crée un jeu de données fictif complet, « demo off » le supprime entièrement."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["on", "off", "status"])
        parser.add_argument("--seed", type=int, default=2026)

    def handle(self, action, seed, **options):
        try:
            if action == "status":
                self.stdout.write("Démo active." if services.is_enabled() else "Mode réel.")
            elif action == "on":
                admin = User.objects.filter(is_superuser=True).first()
                if admin is None:
                    raise CommandError("Créez d'abord l'administrateur (createsuperuser).")
                s = services.enable(actor=admin, seed=seed)
                self.stdout.write(self.style.SUCCESS(f"Démo activée : {s['objects']} objets créés."))
                for role, acc in s["accounts"].items():
                    self.stdout.write(f"  {role} : {acc}")
            else:
                self.stdout.write(self.style.SUCCESS(f"Retour en réel : {services.disable()} objets de démo supprimés."))
        except services.DemoError as exc:
            raise CommandError(str(exc)) from exc
