from django.core.management.base import BaseCommand

from apps.billing.tasks import daily_billing


class Command(BaseCommand):
    help = "Factures du mois, rappels (25, fin de mois, 5) et amendes. Lancé chaque jour par Celery beat."

    def handle(self, *args, **options):
        self.stdout.write(str(daily_billing()))
