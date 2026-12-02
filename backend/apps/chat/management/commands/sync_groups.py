from django.core.management.base import BaseCommand

from apps.chat.services import sync_all


class Command(BaseCommand):
    help = "Inscrit les tuteurs validés aux groupes de leurs matières et quartiers."

    def handle(self, *args, **options):
        self.stdout.write(f"{sync_all()} inscription(s) ajoutée(s).")
