"""Données de démonstration pour tester les 4 espaces sur un poste de développement.

Refusé si DEBUG est désactivé (production), sauf --force. Relançable : réinitialise les PIN et mots de passe démo.
"""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.accounts import services as accounts
from apps.accounts.models import User
from apps.billing.models import PaymentMethod
from apps.matching.models import Assignment
from apps.profiles.models import Learner, ParentProfile, TutorProfile
from apps.profiles.services import create_learner, create_tutor
from apps.recruitment.models import TutorSkill, TutorVetting
from apps.referential.models import Level, Neighborhood, Subject, Subsystem
from apps.scheduling.models import Session
from apps.tracking.models import SessionReport

PARENT_PHONE, PARENT_PASSWORD = "+237699112233", "Demo-Teachers-2026"
STUDENT_PHONE = "+237655443322"
LEARNER_PIN = "2580"
TUTORS = [("+237677000111", "Paul", "Ndongo", "maths", "1357"), ("+237677000222", "Anne", "Ebode", "physique", "2468")]


class Command(BaseCommand):
    help = "Crée un parent, un enfant, deux tuteurs, un étudiant et des séances de démonstration."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Autoriser même si DEBUG est désactivé.")

    def handle(self, *args, force=False, **options):
        if not settings.DEBUG and not force:
            raise CommandError("DEBUG est désactivé : pas de données de démo en production (ou --force).")
        if not Subject.objects.exists():
            call_command("seed_referential")
        for cmd in ("seed_catalog", "seed_contests", "seed_knowledge"):
            call_command(cmd, verbosity=0)
        admin = User.objects.filter(is_superuser=True).first()
        if admin is None:
            raise CommandError("Créez d'abord l'administrateur : python manage.py createsuperuser")

        hood = Neighborhood.objects.get(name="Bonamoussadi")
        # Parent
        parent = User.objects.filter(phone=PARENT_PHONE).first() or User.objects.create_user(
            username=PARENT_PHONE, phone=PARENT_PHONE, email="parent.demo@example.cm", role=User.Role.PARENT,
            first_name="Mireille", last_name="Mendomo")
        parent.set_password(PARENT_PASSWORD)
        parent.email_verified = True
        parent.save()
        ParentProfile.objects.update_or_create(user=parent, defaults={
            "neighborhood": hood, "city": hood.city, "address_details": "Derrière la pharmacie (démo)",
            "validation_status": "validated"})

        # Enfant
        maths, physique = Subject.objects.get(code="maths"), Subject.objects.get(code="physique")
        learner = Learner.objects.filter(parent__user=parent, first_name="Léa").first()
        if learner is None:
            learner = create_learner(parent_user=parent, data={
                "first_name": "Léa", "last_name": "Mendomo", "sex": "F", "birth_year": 2009,
                "subsystem": Subsystem.objects.get(code="FR"), "level": Level.objects.get(subsystem__code="FR", code="TLE"),
                "subjects": [maths, physique], "tutoring_mode": "per_subject", "consent": True}).learner
        accounts.set_pin(learner.user, LEARNER_PIN)
        learner.user.save()

        # Tuteurs, affectations et séances
        now = timezone.localtime()
        lines = []
        for i, (phone, first, last, code, pin) in enumerate(TUTORS):
            subject = Subject.objects.get(code=code)
            tutor = TutorProfile.objects.filter(user__phone=phone).first()
            if tutor is None:
                tutor, _ = create_tutor(actor=admin, phone=phone, first_name=first, last_name=last)
                TutorVetting.objects.get_or_create(tutor=tutor, defaults={"highest_diploma": "master", "experience_years": 4})
                TutorSkill.objects.get_or_create(tutor=tutor, subject=subject, cycle="upper_secondary",
                                                 defaults={"validated": True})
            tutor.validation_status, tutor.city = "validated", hood.city
            tutor.save()
            tutor.neighborhoods.add(hood)
            accounts.set_pin(tutor.user, pin)
            tutor.user.email, tutor.user.email_verified = f"{first.lower()}.demo@example.cm", True
            tutor.user.save()
            a, _ = Assignment.objects.get_or_create(learner=learner, tutor=tutor, subject=subject, active=True,
                                                    defaults={"created_by": admin, "monthly_amount_xaf": 40000})
            if not Session.objects.filter(assignment=a).exists():
                # Une séance passée confirmée, une aujourd'hui (dans 2 h, ou demain si trop tard), deux à venir.
                for days, hour, status in ((-7, 16, "confirmed"), (0, None, "planned"), (3, 16, "planned"), (7, 16, "planned")):
                    if hour is None:
                        start = (now + timedelta(hours=2 + i)).replace(minute=0, second=0, microsecond=0)
                    else:
                        start = timezone.make_aware(datetime.combine(now.date() + timedelta(days=days + i), time(hour)))
                    s = Session.objects.create(assignment=a, occurrence_date=start.date(), scheduled_start=start,
                                               scheduled_end=start + timedelta(minutes=90), status=status)
                    if status == "confirmed":
                        s.actual_start, s.actual_end = start, start + timedelta(minutes=90)
                        s.save()
                        SessionReport.objects.create(session=s, chapters="Introduction au chapitre", exercises="Ex 1 à 4",
                                                     participation=4, homework="Ex 5", recommendation="Revoir le cours")
            lines.append(f"  Tuteur {first} ({subject.name}) : téléphone {phone[4:]} · PIN {pin}")

        # Étudiant
        student = User.objects.filter(phone=STUDENT_PHONE).first() or User.objects.create_user(
            username=STUDENT_PHONE, phone=STUDENT_PHONE, email="etudiant.demo@example.cm", role=User.Role.STUDENT,
            first_name="Aïcha", last_name="Bello")
        student.set_password(PARENT_PASSWORD)
        student.email_verified = True
        student.save()
        from apps.campus.models import StudentProfile

        StudentProfile.objects.update_or_create(user=student, defaults={
            "university": "Université de Douala", "program": "Sciences économiques", "year": "m1", "city": hood.city})

        if not PaymentMethod.objects.exists():
            for kind, label, number in (("orange_money", "Orange Money", "690000000"), ("mtn_momo", "MTN MoMo", "670000000")):
                PaymentMethod.objects.create(kind=kind, label=label, account_number=number,
                                             beneficiary_name="TEACHERS (DÉMO)",
                                             instructions="Composez le code de votre opérateur\nChoisissez « Transfert »\n"
                                                          "Saisissez le numéro et le montant\nFaites une capture d'écran")

        self.stdout.write(self.style.SUCCESS("Données de démo prêtes :"))
        self.stdout.write(f"  Parent : téléphone {PARENT_PHONE[4:]} · mot de passe {PARENT_PASSWORD}")
        self.stdout.write(f"  Élève Léa : matricule {learner.user.matricule} · PIN {LEARNER_PIN}")
        for line in lines:
            self.stdout.write(line)
        self.stdout.write(f"  Étudiante : téléphone {STUDENT_PHONE[4:]} · mot de passe {PARENT_PASSWORD}")
