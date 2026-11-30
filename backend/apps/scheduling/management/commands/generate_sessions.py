from django.core.management.base import BaseCommand

from apps.scheduling.services import generate_all


class Command(BaseCommand):
    help = "Génère les séances des prochains jours à partir des créneaux hebdomadaires (fait aussi par Celery beat)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=None)

    def handle(self, *args, **options):
        self.stdout.write(f"{generate_all(options['days'])} séance(s) créée(s).")
