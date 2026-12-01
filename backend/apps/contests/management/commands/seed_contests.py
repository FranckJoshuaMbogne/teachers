"""Concours de départ, NON publiés : l'admin complète dates, frais et source officielle puis publie."""
from django.core.management.base import BaseCommand

from apps.contests.models import Contest
from apps.referential.models import Subject

CONTESTS = [
    ("École Nationale Supérieure Polytechnique de Yaoundé — 1re année", "ENSP Yaoundé", "after_bac", "Yaoundé",
     ["maths", "physique", "chimie", "francais", "anglais"]),
    ("École Nationale Supérieure Polytechnique de Douala — 1re année", "ENSPD Douala", "after_bac", "Douala",
     ["maths", "physique", "chimie"]),
    ("Faculté de Médecine et des Sciences Biomédicales — 1re année", "FMSB Yaoundé", "after_bac", "Yaoundé",
     ["svt", "chimie", "physique", "francais", "anglais"]),
    ("Faculté de Médecine et des Sciences Pharmaceutiques de Douala", "FMSP Douala", "after_bac", "Douala",
     ["svt", "chimie", "physique"]),
    ("École Normale Supérieure de Yaoundé — 1er cycle", "ENS Yaoundé", "after_bac", "Yaoundé",
     ["maths", "physique", "francais", "anglais"]),
    ("ENSET de Douala — 1er cycle", "ENSET Douala", "after_bac", "Douala",
     ["maths", "physique", "genie-electrique", "genie-mecanique"]),
    ("ESSEC de Douala — 1re année", "ESSEC Douala", "after_bac", "Douala",
     ["maths", "economie", "francais", "anglais"]),
    ("École Militaire Interarmées — Officiers", "EMIA Yaoundé", "after_licence", "Yaoundé",
     ["maths", "francais", "anglais"]),
    ("École Nationale d'Administration et de Magistrature", "ENAM", "after_licence", "Yaoundé",
     ["francais", "anglais", "economie"]),
    ("Institut des Relations Internationales du Cameroun", "IRIC", "after_licence", "Yaoundé",
     ["francais", "anglais", "economie"]),
]


class Command(BaseCommand):
    help = "Crée la liste de départ des concours (non publiés, sans dates)."

    def handle(self, *args, **options):
        created = 0
        for name, org, track, city, subjects in CONTESTS:
            c, new = Contest.objects.get_or_create(name=name, defaults={
                "organizer": org, "track": track, "city": city,
                "description": "Compléter les dates, les frais et la source officielle avant publication."})
            if new:
                c.subjects.set(Subject.objects.filter(code__in=subjects))
                created += 1
        self.stdout.write(f"Concours : {created} créé(s), à compléter puis publier depuis l'admin.")
