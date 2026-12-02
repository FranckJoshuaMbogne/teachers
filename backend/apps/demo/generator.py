"""Jeu de données fictif et cohérent couvrant toute la plateforme (familles, tuteurs, séances, paiements…).

Tout est créé directement en base (aucune notification réelle n'est envoyée) et enregistré dans DemoRecord.
Numéros de téléphone réservés à la démo : +237 699 9X XX XX.
"""
import hashlib
import io
import random
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

DEMO_PASSWORD = "Demo-Teachers-2026"
FIRST_F = ["Mireille", "Aïcha", "Brenda", "Carine", "Danielle", "Estelle", "Flore", "Gisèle", "Hortense", "Joëlle",
           "Laure", "Marlyse", "Nadège", "Odile", "Prisca", "Rachel", "Sandrine", "Vanessa", "Yolande", "Clarisse"]
FIRST_M = ["Arnaud", "Boris", "Cédric", "Didier", "Emmanuel", "Franck", "Gaël", "Hervé", "Ibrahim", "Junior",
           "Kevin", "Landry", "Martial", "Nelson", "Olivier", "Patrick", "Serge", "Thierry", "Ulrich", "Wilfried"]
KIDS_F = ["Léa", "Grâce", "Ornella", "Merveille", "Inès", "Chloé", "Ruth", "Divine", "Précieuse", "Kelly", "Maëva", "Sarah"]
KIDS_M = ["Junior", "Ryan", "Daniel", "Yann", "Bryan", "Samuel", "Joël", "Ethan", "Loïc", "Steve", "Raoul", "Nathan"]
LAST = ["Mendomo", "Nkoulou", "Ebode", "Tchoupo", "Fotso", "Ngo Bayiha", "Mbarga", "Essomba", "Kamga", "Nana",
        "Abena", "Atangana", "Ndongo", "Biya Ngono", "Talla", "Djoumessi", "Owona", "Mvondo", "Eyenga", "Simo"]
CHAPTERS = {
    "maths": ["Fonctions", "Limites", "Dérivées", "Suites", "Probabilités", "Équations"],
    "physique": ["Mécanique", "Électricité", "Optique", "Énergie"],
    "chimie": ["Atomistique", "Acides et bases", "Chimie organique"],
    "svt": ["Génétique", "Immunologie", "Écologie", "Reproduction"],
    "anglais": ["Grammar", "Reading", "Essay writing"],
    "francais": ["Dissertation", "Grammaire", "Résumé de texte"],
    "philosophie": ["La conscience", "La liberté", "Le travail"],
    "informatique": ["Algorithmique", "Bases de données", "Réseaux"],
    "economie": ["Marché", "Monnaie", "Croissance"],
    "sciences-primaire": ["Le corps humain", "Les plantes"],
    "lecture-ecriture": ["Lecture", "Dictée"],
}
SUBJECTS_BY_CYCLE = {
    "primary": ["maths", "francais", "anglais", "sciences-primaire", "lecture-ecriture"],
    "lower_secondary": ["maths", "physique", "svt", "anglais", "francais", "informatique"],
    "upper_secondary": ["maths", "physique", "chimie", "svt", "anglais", "philosophie", "economie", "informatique"],
}
REVIEW_TEXTS = ["Très ponctuel et patient, mon fils a repris confiance.", "Explique bien, les notes remontent.",
                "Sérieux, compte rendu clair après chaque séance.", "Bon tuteur mais arrive parfois en retard.",
                "Ma fille adore ses séances, merci Teachers !", ""]


def _png(color: tuple[int, int, int], text: str) -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (360, 640), color)
    d = ImageDraw.Draw(img)
    d.rectangle((24, 120, 336, 360), fill=(255, 255, 255))
    d.text((40, 140), "Transfert réussi", fill=(0, 0, 0))
    d.text((40, 180), text, fill=(0, 0, 0))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _pdf(title: str, lines: list[str]) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 12, title.encode("latin-1", "replace").decode("latin-1"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for line in lines:
        pdf.multi_cell(0, 7, line.encode("latin-1", "replace").decode("latin-1"), new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


class Generator:
    def __init__(self, admin, seed: int = 2026):
        self.r = random.Random(seed)
        self.admin = admin
        self.now = timezone.now()
        self.today = timezone.localdate()
        self.phone_seq = 0
        self.summary: dict = {"accounts": {}}
        from django.contrib.auth.hashers import make_password

        self.hashes = {"password": make_password(DEMO_PASSWORD), "1357": make_password("1357"),
                       "2580": make_password("2580")}

    # --- outils ---------------------------------------------------------------
    def phone(self) -> str:
        self.phone_seq += 1
        return f"+23769990{self.phone_seq:04d}"

    def at(self, d: date, hour: int, minute: int = 0) -> datetime:
        return timezone.make_aware(datetime.combine(d, time(hour, minute)))

    def user(self, role, first, last, *, phone=None, email=True, verified=True):
        from apps.accounts.models import User

        phone = phone or self.phone()
        u = User(username=phone, phone=phone, role=role, first_name=first, last_name=last,
                 email=f"{first.lower()}.{self.phone_seq}@demo.teachers.cm" if email else "",
                 email_verified=verified)
        u.password = self.hashes["password"]  # même empreinte pour tous : génération rapide
        u.save()
        return u

    # --- génération ------------------------------------------------------------
    def run(self) -> dict:
        self.methods()
        self.tutors()
        self.families()
        self.sessions_and_reports()
        self.staffing()
        self.assessments_and_documents()
        self.billing()
        self.finance()
        self.reviews_tickets_chat()
        self.contests()
        self.students()
        self.ai_traces()
        return self.summary

    def methods(self):
        from apps.billing.models import PaymentMethod

        self.pm = list(PaymentMethod.objects.filter(active=True))
        if not self.pm:
            steps = "Composez #150# (Orange) ou *126# (MTN)\nChoisissez « Transfert d'argent »\n" \
                    "Saisissez le numéro et le montant\nFaites une capture de l'écran de confirmation"
            self.pm = [PaymentMethod.objects.create(kind=k, label=l, account_number=n, beneficiary_name="TEACHERS (DÉMO)",
                                                    instructions=steps, order=i)
                       for i, (k, l, n) in enumerate((("orange_money", "Orange Money", "699900001"),
                                                      ("mtn_momo", "MTN MoMo", "679900001"), ("wave", "Wave", "699900002")))]

    def tutors(self):
        from apps.accounts import services as accounts
        from apps.profiles.models import TutorProfile
        from apps.recruitment.models import TutorReview, TutorSkill, TutorVetting
        from apps.referential.models import City, Neighborhood, Subject
        from apps.scheduling.models import TutorAvailability

        self.tutor_list = []
        specs = [("maths", "physique"), ("maths", "chimie"), ("svt", "chimie"), ("anglais", "francais"),
                 ("physique", "informatique"), ("maths", "economie"), ("philosophie", "francais"),
                 ("sciences-primaire", "lecture-ecriture"), ("maths", "svt"), ("anglais", "informatique"),
                 ("chimie", "physique"), ("francais", "lecture-ecriture")]
        for i, subj in enumerate(specs):
            city = City.objects.get(name="Douala" if i < 8 else "Yaoundé")
            male = i % 2 == 0
            first = self.r.choice(FIRST_M if male else FIRST_F)
            u = self.user("tutor", first, self.r.choice(LAST))
            u.pin_hash = self.hashes["1357"]
            u.save()
            hoods = list(Neighborhood.objects.filter(city=city).order_by("?")[:4])
            t = TutorProfile.objects.create(user=u, city=city, validation_status="validated", validated_at=self.now,
                                            validated_by=self.admin, bio="Enseignant expérimenté (profil de démonstration).",
                                            default_share_percent=self.r.choice([65, 70, 70, 75]))
            t.neighborhoods.set(hoods)
            TutorVetting.objects.create(tutor=t, highest_diploma=self.r.choice(["licence", "master", "teacher"]),
                                        field_of_study=Subject.objects.get(code=subj[0]).name,
                                        experience_years=self.r.randint(2, 12), decided_at=self.now)
            for code in subj:
                for cycle in ("primary", "lower_secondary", "upper_secondary"):
                    TutorSkill.objects.create(tutor=t, subject=Subject.objects.get(code=code), cycle=cycle, validated=True,
                                              validated_by=self.admin)
            TutorReview.objects.create(tutor=t, kind="interview", score=self.r.randint(13, 19), passed=True,
                                       reviewer=self.admin, notes="Entretien concluant.")
            for wd in (0, 1, 2, 3, 4, 5):
                TutorAvailability.objects.create(tutor=t, weekday=wd, start_time=time(15), end_time=time(20))
            t.demo_subjects = subj
            self.tutor_list.append(t)
        # Candidats en attente
        for k in range(3):
            u = self.user("tutor", self.r.choice(FIRST_F), self.r.choice(LAST), verified=k != 0)
            t = TutorProfile.objects.create(user=u, city=City.objects.get(name="Douala"))
            TutorVetting.objects.create(tutor=t, highest_diploma="licence", experience_years=self.r.randint(0, 3),
                                        motivation="Je souhaite accompagner les élèves de mon quartier.")
            TutorSkill.objects.create(tutor=t, subject=Subject.objects.get(code="maths"), cycle="lower_secondary")
        t0 = self.tutor_list[0]
        self.summary["accounts"]["tutor"] = {"login": t0.user.phone[4:], "pin": "1357", "name": t0.user.get_full_name()}

    def families(self):
        from apps.accounts import services as accounts
        from apps.accounts.models import User
        from apps.matching.models import Assignment
        from apps.profiles.models import Learner, ParentProfile
        from apps.referential.models import Level, Neighborhood, Subject, Subsystem
        from apps.tutoring_ai.models import LearnerAIConsent

        self.assignments, self.learners, self.parents = [], [], []
        levels = list(Level.objects.select_related("subsystem"))
        for i in range(28):
            hood = Neighborhood.objects.filter(city__name="Douala" if i < 20 else "Yaoundé").order_by("?").first()
            pending = i >= 25
            pu = self.user("parent", self.r.choice(FIRST_F + FIRST_M), self.r.choice(LAST), verified=i % 6 != 5)
            pp = ParentProfile.objects.create(
                user=pu, city=hood.city, neighborhood=hood, address_details="Près de la chapelle (démo)",
                preferred_payment_methods=[self.r.choice(["orange_money", "mtn_momo", "wave"])],
                validation_status="pending" if pending else "validated",
                validated_at=None if pending else self.now - timedelta(days=self.r.randint(40, 120)),
                validated_by=None if pending else self.admin)
            self.parents.append(pp)
            for _ in range(1 if self.r.random() < .6 else 2):
                lvl = self.r.choice([l for l in levels if l.subsystem.code == ("EN" if self.r.random() < .2 else "FR")])
                sex = self.r.choice("FM")
                first = self.r.choice(KIDS_F if sex == "F" else KIDS_M)
                mat = accounts.generate_matricule()
                lu = User(username=mat, matricule=mat, role="learner", first_name=first, last_name=pu.last_name)
                lu.set_unusable_password()
                lu.pin_hash = self.hashes["2580"]
                lu.save()
                age = {"primary": 9, "lower_secondary": 13, "upper_secondary": 17}[lvl.cycle]
                lr = Learner.objects.create(user=lu, parent=pp, first_name=first, last_name=pu.last_name, sex=sex,
                                            birth_year=self.today.year - age - self.r.randint(0, 1),
                                            subsystem=lvl.subsystem, level=lvl,
                                            school=self.r.choice(["Lycée de Bonabéri", "Collège Libermann",
                                                                  "Lycée Joss", "Lycée Général Leclerc",
                                                                  "Collège Vogt", "École publique"]),
                                            tutoring_mode=self.r.choice(["single", "per_subject"]))
                codes = self.r.sample(SUBJECTS_BY_CYCLE[lvl.cycle], k=self.r.randint(1, 3))
                subjects = list(Subject.objects.filter(code__in=codes))
                lr.subjects.set(subjects)
                self.learners.append(lr)
                if self.r.random() < .4:
                    LearnerAIConsent.objects.create(learner=lr, enabled=True, changed_by=pu)
                if pending:
                    continue
                for s in subjects:
                    cands = [t for t in self.tutor_list if s.code in t.demo_subjects and t.city_id == hood.city_id] or \
                            [t for t in self.tutor_list if s.code in t.demo_subjects]
                    if not cands:
                        continue
                    t = self.r.choice(cands)
                    a = Assignment.objects.create(
                        learner=lr, tutor=t, subject=s, share_percent=t.default_share_percent,
                        monthly_amount_xaf=self.r.choice([25000, 30000, 35000, 40000, 45000, 50000]),
                        created_by=self.admin, match_score=self.r.randint(62, 95))
                    Assignment.objects.filter(pk=a.pk).update(created_at=self.now - timedelta(days=95))
                    self.assignments.append(a)
        p0 = self.parents[0]
        l0 = self.learners[0]
        self.summary["accounts"]["parent"] = {"login": p0.user.phone[4:], "password": DEMO_PASSWORD,
                                              "name": p0.user.get_full_name()}
        self.summary["accounts"]["learner"] = {"login": l0.user.matricule, "pin": "2580", "name": l0.first_name}

    def sessions_and_reports(self):
        from apps.scheduling.models import Session, WeeklySlot
        from apps.tracking.models import SessionReport

        self.sessions = []
        start_day = self.today - timedelta(weeks=12)
        for a in self.assignments:
            wd = self.r.randint(0, 5)
            hour = self.r.choice([15, 16, 17, 18])
            slot = WeeklySlot.objects.create(assignment=a, weekday=wd, start_time=time(hour), duration_minutes=90,
                                             starts_on=start_day, created_by=self.admin)
            d = start_day + timedelta(days=(wd - start_day.weekday()) % 7)
            chapters = CHAPTERS.get(a.subject.code, ["Révisions"])
            while d <= self.today + timedelta(days=14):
                st = self.at(d, hour)
                s = Session(assignment=a, slot=slot, occurrence_date=d, scheduled_start=st,
                            scheduled_end=st + timedelta(minutes=90))
                past = st + timedelta(minutes=90) < self.now
                if d == self.today and st <= self.now < st + timedelta(minutes=90):
                    s.status, s.actual_start, s.start_method = "started", st + timedelta(minutes=4), "code"
                elif past:
                    roll = self.r.random()
                    if roll < .07:
                        s.status, s.cancel_reason = "cancelled", self.r.choice(["Enfant malade", "Voyage", "Examen à l'école"])
                        s.cancelled_at, s.late_cancellation = st - timedelta(hours=self.r.choice([2, 30])), roll < .03
                    else:
                        late = self.r.choice([0, 0, 0, 5, 12])
                        s.actual_start = st + timedelta(minutes=late)
                        s.actual_end = s.actual_start + timedelta(minutes=self.r.choice([85, 90, 90, 95]))
                        s.start_method, s.parent_confirmed_start = "code", True
                        recent = (self.now - st).days < 2
                        s.status = "completed" if recent else ("disputed" if roll > .993 else "confirmed")
                        s.confirmed_at = None if recent else s.actual_end + timedelta(hours=self.r.randint(1, 20))
                        if self.r.random() < .04:
                            s.mode, s.online_reason = "online", "Parent en déplacement, enfant malade"
                            s.meeting_url = "https://meet.google.com/demo-tch-abc"
                s.save()
                if s.actual_end:
                    ch = self.r.choice(chapters)
                    SessionReport.objects.create(
                        session=s, chapters=f"{ch} : rappels de cours et méthode", participation=self.r.randint(2, 5),
                        exercises=f"Exercices {self.r.randint(1, 5)} à {self.r.randint(6, 12)} du manuel",
                        homework=self.r.choice(["Finir la série d'exercices", "Relire le cours", ""]),
                        recommendation=self.r.choice([f"Revoir {ch.lower()}", "Bonne progression, continuer",
                                                      "Travailler la rédaction", ""]))
                self.sessions.append(s)
                d += timedelta(days=7)
        # Toujours quelque chose à montrer : 2 cours en cours maintenant, et un cours plus tard pour le 1er élève.
        for a in self.assignments[1:3]:
            st = self.now - timedelta(minutes=25)
            self.sessions.append(Session.objects.create(
                assignment=a, occurrence_date=self.today, scheduled_start=st, scheduled_end=st + timedelta(minutes=90),
                status="started", actual_start=st + timedelta(minutes=3), start_method="code", parent_confirmed_start=True))
        if self.assignments:
            st = (self.now + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
            Session.objects.create(assignment=self.assignments[0], occurrence_date=timezone.localdate(st),
                                   scheduled_start=st, scheduled_end=st + timedelta(minutes=90))

    def staffing(self):
        """Une absence à traiter, une absence couverte par un remplaçant, une absence d'élève."""
        from apps.scheduling.models import Session
        from apps.staffing.models import LearnerAbsence, Replacement, TutorAbsence

        if len(self.assignments) < 4:
            return
        upcoming = lambda a: Session.objects.filter(assignment=a, status="planned",  # noqa: E731
                                                    scheduled_start__gt=self.now).order_by("scheduled_start")
        # 1. Demande en attente : le tableau de bord admin affiche « Absences de tuteurs à traiter ».
        a = self.assignments[3]
        first = upcoming(a).first()
        if first:
            d = timezone.localtime(first.scheduled_start).date()
            TutorAbsence.objects.create(tutor=a.tutor, start_date=d, end_date=d + timedelta(days=2), kind="illness",
                                        reason="Paludisme, certificat médical à suivre")
        # 2. Absence acceptée et remplaçant désigné : badges « Remplaçant » côté parent, élève et tuteurs.
        a = self.assignments[0]
        sub = next((t for t in self.tutor_list if t.pk != a.tutor_id
                    and t.skills.filter(subject=a.subject, validated=True).exists()), None)
        nxt = list(upcoming(a)[:2])
        if sub and nxt:
            d0, d1 = (timezone.localtime(x.scheduled_start).date() for x in (nxt[0], nxt[-1]))
            ab = TutorAbsence.objects.create(tutor=a.tutor, start_date=d0, end_date=d1, kind="exam",
                                             reason="Concours de l'ENS", status="approved", decided_by=self.admin,
                                             decided_at=self.now)
            Replacement.objects.create(assignment=a, substitute=sub, start_date=d0, end_date=d1, absence=ab,
                                       reason="Concours du tuteur titulaire", created_by=self.admin)
            for x in nxt:
                x.substitute, x.substitution_note = sub, "Concours du tuteur titulaire"
                x.save(update_fields=["substitute", "substitution_note"])
        # 3. Absence d'élève déclarée par le parent, séance annulée.
        a = self.assignments[2]
        nxt = upcoming(a).last()
        if nxt:
            d = timezone.localtime(nxt.scheduled_start).date()
            nxt.status, nxt.cancel_reason, nxt.cancelled_at = "cancelled", "Absence de l'élève : voyage familial", self.now
            nxt.save(update_fields=["status", "cancel_reason", "cancelled_at"])
            LearnerAbsence.objects.create(learner=a.learner, start_date=d, end_date=d, reason="Voyage familial",
                                          declared_by=a.learner.parent.user, cancelled_sessions=1)

    def assessments_and_documents(self):
        from apps.assessments.models import HomeAssessment
        from apps.diagnostics.models import PlacementTest
        from apps.documents.models import Document

        for a in self.assignments:
            chapters = CHAPTERS.get(a.subject.code, ["Révisions"])
            pct = self.r.randint(30, 60)
            if self.r.random() < .7:
                PlacementTest.objects.create(learner=a.learner, subject=a.subject, status="completed", question_ids=[],
                                             score_pct=pct, chapter_scores={c: max(0, min(100, pct + self.r.randint(-20, 20)))
                                                                            for c in chapters[:3]},
                                             confidence="medium", completed_at=self.now - timedelta(days=90))
            for k in range(3):
                pct = min(95, pct + self.r.randint(0, 15))
                when = self.now - timedelta(days=70 - k * 25)
                cs = {c: max(0, min(100, pct + self.r.randint(-15, 15))) for c in self.r.sample(chapters, k=min(2, len(chapters)))}
                HomeAssessment.objects.create(assignment=a, scheduled_for=when, chapters=list(cs), max_score=20,
                                              status="graded", score=round(pct / 5, 1), chapter_scores=cs, graded_at=when,
                                              comment=self.r.choice(["Progrès nets.", "Encore des erreurs d'inattention.", ""]))
            if self.r.random() < .5:
                HomeAssessment.objects.create(assignment=a, scheduled_for=self.now + timedelta(days=self.r.randint(2, 12)),
                                              chapters=self.r.sample(chapters, k=1), instructions="Calculatrice autorisée.")
            if self.r.random() < .45:
                ch = self.r.choice(chapters)
                content = _pdf(f"{a.subject.name} — {ch}", [f"Classe : {a.learner.level.name}",
                                                             "Document de démonstration Teachers.",
                                                             "Exercice 1 : ...", "Exercice 2 : ..."])
                doc = Document(uploaded_by=a.tutor, title=f"Épreuve de {a.subject.name.lower()} — {ch}",
                               kind=self.r.choice(["exam", "exercises", "sheet"]), subject=a.subject,
                               level=a.learner.level, chapter=ch, size_bytes=len(content),
                               library=self.r.choice(["private", "private", "pending", "approved"]))
                doc.file.save(f"demo-{a.pk}.pdf", ContentFile(content), save=False)
                doc.save()
                doc.learners.add(a.learner)

    def billing(self):
        from apps.billing.models import Invoice, InvoiceLine, PaymentProof
        from apps.billing.receipts import build_receipt
        from apps.finance.models import LedgerEntry

        by_parent: dict = {}
        for a in self.assignments:
            by_parent.setdefault(a.learner.parent_id, []).append(a)
        months = []
        m = self.today.replace(day=1)
        for _ in range(3):
            m = (m - timedelta(days=1)).replace(day=1)
            months.append(m)
        months.reverse()
        seq = 9000
        for pid, assigns in by_parent.items():
            parent = assigns[0].learner.parent
            for mi, period in enumerate(months):
                seq += 1
                base = sum(a.monthly_amount_xaf for a in assigns)
                nxt = (period + timedelta(days=32)).replace(day=1)
                inv = Invoice.objects.create(parent=parent, period=period, number=f"DEMO-{period:%Y-%m}-{seq}",
                                             base_amount=base, due_date=nxt.replace(day=settings.PAYMENT_DUE_DAY))
                for a in assigns:
                    InvoiceLine.objects.create(invoice=inv, assignment=a, amount=a.monthly_amount_xaf,
                                               label=f"{a.subject.name} — {a.learner.first_name} ({a.tutor.user.first_name})")
                last = mi == len(months) - 1
                roll = self.r.random()
                if mi == len(months) - 2 and roll < .12:  # mois précédent impayé : retard + amende
                    inv.penalty_amount = round(base * settings.PENALTY_RATE_PERCENT / 100)
                    inv.penalty_applied_at = self.now - timedelta(days=self.r.randint(5, 15))
                    inv.save()
                    continue
                if last and roll < .22:  # en retard / impayé
                    if roll < .08:
                        inv.penalty_amount = round(base * settings.PENALTY_RATE_PERCENT / 100)
                        inv.penalty_applied_at = self.now - timedelta(days=2)
                    elif roll < .14:
                        inv.extension_days, inv.extension_requested_at = 10, self.now - timedelta(days=4)
                    inv.save()
                    continue
                paid_at = self.at(inv.due_date - timedelta(days=self.r.randint(0, 9)), 12)
                method = self.r.choice(self.pm)
                png = _png((255, 102, 0) if method.kind == "orange_money" else (255, 204, 0), f"{base} FCFA - {inv.number}")
                status = "submitted" if (last and roll < .40) else "approved"
                proof = PaymentProof(invoice=inv, method=method, amount_declared=base, transaction_ref=f"PP{seq}{mi}",
                                     sha256=hashlib.sha256(png).hexdigest(), status=status)
                proof.screenshot.save(f"demo-{inv.number}.png", ContentFile(png), save=False)
                if status == "approved":
                    proof.amount_received, proof.reviewed_by, proof.reviewed_at = base, self.admin, paid_at
                proof.save()
                if status != "approved":
                    continue
                inv.amount_paid = inv.base_paid = base
                inv.status, inv.paid_at = "paid", paid_at
                inv.save()
                inv.receipt.save(f"{inv.number}.pdf", ContentFile(build_receipt(inv)), save=True)
                LedgerEntry.objects.create(kind="payment", amount=base, occurred_at=paid_at, parent=parent, invoice=inv,
                                           memo=f"{inv.number} · {method.label}", created_by=self.admin)
                for a in assigns:
                    LedgerEntry.objects.create(kind="tutor_credit", amount=round(a.monthly_amount_xaf * float(a.share_percent) / 100),
                                               occurred_at=paid_at, tutor=a.tutor, assignment=a, invoice=inv,
                                               memo=f"{inv.number} · {a.subject.name}", created_by=self.admin)

    def finance(self):
        from django.db.models import Sum

        from apps.finance.models import Expense, LedgerEntry, TutorPayout

        for t in self.tutor_list:
            credited = LedgerEntry.objects.filter(tutor=t, kind="tutor_credit").aggregate(s=Sum("amount"))["s"] or 0
            paid = round(credited * self.r.choice([.4, .6, .7]) / 1000) * 1000
            if paid:
                when = self.now - timedelta(days=self.r.randint(5, 25))
                TutorPayout.objects.create(tutor=t, amount=paid, method="Orange Money", reference=f"VERS{t.pk}",
                                           paid_at=when, note="Versement (démo)", created_by=self.admin)
                LedgerEntry.objects.create(kind="tutor_payout", amount=paid, occurred_at=when, tutor=t,
                                           memo="Versement (démo)", created_by=self.admin)
        for k in range(3):
            d = (self.today.replace(day=1) - timedelta(days=30 * k)).replace(day=20)
            for cat, amt, memo in (("hosting", 15000, "Serveur et nom de domaine"), ("marketing", self.r.randint(30, 80) * 1000,
                                                                                     "Publicité Facebook"),
                                   ("transfer_fees", self.r.randint(8, 20) * 1000, "Frais Mobile Money")):
                Expense.objects.create(date=d, category=cat, amount=amt, memo=f"{memo} (démo)", created_by=self.admin)
                LedgerEntry.objects.create(kind="expense", amount=amt, occurred_at=self.at(d, 10), memo=f"{memo} (démo)",
                                           created_by=self.admin)

    def reviews_tickets_chat(self):
        from apps.chat import services as chat
        from apps.chat.models import ChatGroup, DirectThread, Message
        from apps.reviews.models import Review
        from apps.support.models import Ticket

        for a in self.r.sample(self.assignments, k=min(30, len(self.assignments))):
            text = self.r.choice(REVIEW_TEXTS)
            Review.objects.create(author=a.learner.parent.user, assignment=a, tutor=a.tutor,
                                  period=(self.today.replace(day=1) - timedelta(days=1)).replace(day=1),
                                  rating=self.r.choice([5, 5, 4, 4, 4, 3]), comment=text,
                                  status="pending" if text and self.r.random() < .3 else "published")
        disputed = [s for s in self.sessions if s.status == "disputed"]
        for s in disputed[:2]:
            Ticket.objects.create(created_by=s.assignment.learner.parent.user, session=s, category="dispute",
                                  subject="Séance écourtée", description="Le cours a duré moins d'une heure.")
        Ticket.objects.create(created_by=self.parents[1].user, category="payment", subject="Reçu introuvable",
                              description="Je ne trouve pas le reçu de mon paiement d'octobre.")
        for t in self.tutor_list[:6]:
            # Uniquement les groupes réels déjà existants (on n'en crée pas pour la démo).
            for g in ChatGroup.objects.filter(subject__code__in=t.demo_subjects, active=True)[:2]:
                chat.join(tutor=t, group=g)
            th = DirectThread.objects.get_or_create(tutor=t)[0]
            Message.objects.create(thread=th, sender=t.user, body="Bonjour, la famille de mardi demande un créneau en plus.")
            Message.objects.create(thread=th, sender=self.admin, body="Bien reçu, je regarde et je vous confirme demain.")

    def contests(self):
        from apps.contests.models import Contest, ContestFollow, MockAttempt, MockExam, PrepPlan
        from apps.contests.services import rules_plan
        from apps.diagnostics.models import Question
        from apps.referential.models import Level, Subject

        maths, tle = Subject.objects.get(code="maths"), Level.objects.get(code="TLE")
        bank = [("Limites", "lim (2x+1)/(x−3) quand x→+∞ vaut :", ["2", "1", "0", "+∞"], 0),
                ("Limites", "lim (1/x) quand x→0⁺ vaut :", ["0", "+∞", "−∞", "1"], 1),
                ("Dérivées", "La dérivée de x² + 3x est :", ["2x + 3", "x + 3", "2x", "x²"], 0),
                ("Dérivées", "La dérivée de ln(x) est :", ["1/x", "x", "eˣ", "ln(x)/x"], 0),
                ("Suites", "Suite arithmétique de raison 3, u₀ = 2 : u₄ =", ["14", "12", "11", "17"], 0),
                ("Suites", "Suite géométrique de raison 2, u₀ = 1 : u₅ =", ["32", "16", "10", "64"], 0),
                ("Probabilités", "On lance un dé équilibré. P(6) =", ["1/6", "1/3", "1/2", "6"], 0),
                ("Complexes", "Le module de 3 + 4i est :", ["5", "7", "1", "25"], 0)]
        qids = []
        for ch, st, choices, ok in bank:
            q = Question.objects.create(subject=maths, chapter=ch, statement=f"[DÉMO] {st}", choices=choices, correct_index=ok,
                                        status="validated", explanation=f"Revoir le chapitre {ch.lower()}.")
            q.levels.add(tle)
            qids.append(q.pk)
        made = []
        for name, org, days in (("Concours ENSP Yaoundé (exemple de démo)", "ENSP Yaoundé", 75),
                                ("Concours FMSB Médecine (exemple de démo)", "FMSB Yaoundé", 120),
                                ("Concours ESSEC Douala (exemple de démo)", "ESSEC Douala", 40)):
            c = Contest.objects.create(name=name, organizer=org, track="after_bac", city="Douala, Yaoundé",
                                       description="Dates fictives pour la démonstration.", published=True,
                                       registration_opens=self.today - timedelta(days=10),
                                       registration_closes=self.today + timedelta(days=days - 30),
                                       exam_date=self.today + timedelta(days=days),
                                       results_date=self.today + timedelta(days=days + 30), fees_xaf=20000, seats=250)
            c.subjects.set(Subject.objects.filter(code__in=["maths", "physique", "chimie"]))
            made.append(c)
        mock = MockExam.objects.create(title="Maths — test blanc (démo)", contest=made[0], subject=maths, level=tle,
                                       question_count=8, duration_minutes=20)
        finals = [lr for lr in self.learners if lr.level.code in ("TLE", "US")]
        for lr in finals[:6]:
            ContestFollow.objects.get_or_create(user=lr.parent.user, contest=made[0])
            weeks, advice = rules_plan(made[0], lr, 6, self.today)
            PrepPlan.objects.create(user=lr.parent.user, learner=lr, contest=made[0], hours_per_week=6, weeks=weeks,
                                    advice=advice, source="rules")
            score = self.r.randint(35, 90)
            MockAttempt.objects.create(mock=mock, user=lr.user, question_ids=qids, answers={}, status="submitted",
                                       deadline=self.now - timedelta(days=3), submitted_at=self.now - timedelta(days=3),
                                       score_pct=score, chapter_scores={"Limites": score, "Suites": max(0, score - 20)})

    def students(self):
        from apps.campus.models import ServiceRequest, StudentProfile
        from apps.referential.models import City

        specs = [("thesis", "Mémoire de Master en économie", "new", None), ("contest_prep", "Préparer le concours de l'ENAM", "quoted", 60000),
                 ("course_support", "Soutien en statistiques L2", "paid", 45000), ("it_help", "Projet Python de fin d'année", "done", 35000)]
        for i, (kind, title, status, amount) in enumerate(specs):
            u = self.user("student", self.r.choice(FIRST_F + FIRST_M), self.r.choice(LAST), verified=i != 1)
            sp = StudentProfile.objects.create(user=u, university=self.r.choice(["Université de Douala", "Université de Yaoundé I",
                                                                                 "ESSEC Douala"]),
                                               program=self.r.choice(["Économie", "Mathématiques", "Informatique"]),
                                               year=self.r.choice(["l2", "l3", "m1"]), city=City.objects.get(name="Douala"))
            ServiceRequest.objects.create(student=sp, kind=kind, title=title, status=status,
                                          description="Besoin d'un accompagnement régulier (demande de démonstration).",
                                          quote_amount_xaf=amount, quoted_at=self.now if amount else None,
                                          tutor=self.tutor_list[4] if status in ("paid", "done") else None)
            if i == 0:
                self.summary["accounts"]["student"] = {"login": u.phone[4:], "password": DEMO_PASSWORD, "name": u.get_full_name()}

    def ai_traces(self):
        from apps.assistant.models import AssistantMessage
        from apps.notifications.models import Notification
        from apps.tutoring_ai.models import StudyQuestion

        for lr in self.learners[:8]:
            s = lr.subjects.first()
            if s is None:
                continue
            StudyQuestion.objects.create(user=lr.user, learner=lr, subject=s, chapter=self.r.choice(CHAPTERS.get(s.code, ["Cours"])),
                                         question="Je ne comprends pas cet exercice, tu peux m'aider ?",
                                         answer="Commençons par relire l'énoncé : que cherche-t-on exactement ?")
        t = self.tutor_list[0]
        AssistantMessage.objects.create(user=t.user, role="user", body="Quand suis-je payé ?")
        AssistantMessage.objects.create(user=t.user, role="assistant", sources=["Quand suis-je payé ?"],
                                        body="Votre compte est crédité dès que l'administration valide le paiement d'une famille.")
        for pp in self.parents[:10]:
            for title, body in (("Le cours a commencé", "Le cours de maths a démarré à 16 h 04."),
                                ("Compte rendu disponible", "Le compte rendu de la séance est disponible.")):
                Notification.objects.create(user=pp.user, event_type="DEMO", title=title, body=body, url="/parent")
