from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog.models import Offer
from apps.referential.models import Exam

P, L, U = "primary", "lower_secondary", "upper_secondary"

# Offres de départ, sans prix : l'admin saisit les tarifs indicatifs dans le back-office.
OFFERS = [
    ("domicile-mensuel", "Cours à domicile", "home_monthly",
     "Un tuteur vérifié chez vous, chaque semaine, avec suivi de chaque séance.", [P, L, U], None, [1, 2, 3, 4], None),
    ("remise-a-niveau", "Remise à niveau", "catch_up",
     "Reprendre les bases d'une matière après un diagnostic.", [P, L, U], None, [2, 3], 8),
    ("stage-vacances", "Stage de vacances", "holiday",
     "Révisions intensives pendant les vacances pour préparer la rentrée.", [P, L, U], None, [3, 5], 4),
]
EXAM_PREP = [("cep", [P]), ("bepc", [L]), ("probatoire", [U]), ("bac", [U]),
             ("fslc", [P]), ("gce-o", [U]), ("gce-a", [U])]


class Command(BaseCommand):
    help = "Crée les offres de départ du catalogue (idempotent, ne touche pas aux prix)."

    @transaction.atomic
    def handle(self, *args, **options):
        for order, (code, name, kind, summary, cycles, exam, spw, weeks) in enumerate(OFFERS, start=1):
            Offer.objects.update_or_create(code=code, defaults={
                "name": name, "kind": kind, "summary": summary, "cycles": cycles, "exam": exam,
                "sessions_per_week_options": spw, "duration_weeks": weeks, "order": order})
        for order, (exam_code, cycles) in enumerate(EXAM_PREP, start=10):
            exam = Exam.objects.filter(code=exam_code).first()
            if exam is None:
                continue
            Offer.objects.update_or_create(code=f"prepa-{exam_code}", defaults={
                "name": f"Préparation {exam.name}", "kind": "exam_prep", "exam": exam, "cycles": cycles,
                "summary": f"Programme ciblé sur les épreuves du {exam.name}, avec sujets d'entraînement.",
                "sessions_per_week_options": [2, 3, 4], "duration_weeks": 12, "order": order})
        self.stdout.write(self.style.SUCCESS(f"Catalogue : {Offer.objects.count()} offres."))
