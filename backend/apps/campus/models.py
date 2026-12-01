"""M32 Section universitaire : profil étudiant et demandes de services (sur devis)."""
from django.conf import settings
from django.db import models

from apps.recruitment.models import get_private_storage


class StudentProfile(models.Model):
    class Year(models.TextChoices):
        PREPA = "prepa", "Classe préparatoire"
        BTS1 = "bts1", "BTS / HND 1re année"
        BTS2 = "bts2", "BTS / HND 2e année"
        L1 = "l1", "Licence 1"
        L2 = "l2", "Licence 2"
        L3 = "l3", "Licence 3"
        M1 = "m1", "Master 1"
        M2 = "m2", "Master 2"
        DOC = "doc", "Doctorat"
        OTHER = "other", "Autre"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile")
    university = models.CharField("université / école", max_length=150, blank=True)
    program = models.CharField("filière", max_length=150, blank=True)
    year = models.CharField("niveau", max_length=6, choices=Year.choices, blank=True)
    city = models.ForeignKey("referential.City", null=True, blank=True, on_delete=models.PROTECT)
    neighborhood = models.ForeignKey("referential.Neighborhood", null=True, blank=True, on_delete=models.PROTECT,
                                     verbose_name="quartier")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "étudiant"

    def __str__(self) -> str:
        return self.user.get_full_name()


class ServiceRequest(models.Model):
    class Kind(models.TextChoices):
        CONTEST_PREP = "contest_prep", "Préparation à un concours"
        COURSE_SUPPORT = "course_support", "Répétition / soutien en cours universitaires"
        DOCUMENTATION = "documentation", "Documentation (cours, annales, sujets)"
        THESIS = "thesis", "Accompagnement mémoire / rapport de stage"
        HOME_ASSISTANCE = "home_assistance", "Assistance à domicile"
        IT_HELP = "it_help", "Informatique (logiciels, programmation)"

    class Mode(models.TextChoices):
        HOME = "home", "À domicile"
        ONLINE = "online", "En ligne"
        EITHER = "either", "Peu importe"

    class Status(models.TextChoices):
        NEW = "new", "Nouvelle"
        QUOTED = "quoted", "Devis envoyé"
        ACCEPTED = "accepted", "Devis accepté — paiement attendu"
        PAID = "paid", "Payée"
        IN_PROGRESS = "in_progress", "En cours"
        DONE = "done", "Terminée"
        DECLINED = "declined", "Refusée par l'étudiant"
        CANCELLED = "cancelled", "Annulée"

    OPEN = ("new", "quoted", "accepted", "paid", "in_progress")

    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, related_name="requests")
    kind = models.CharField("type de service", max_length=16, choices=Kind.choices)
    title = models.CharField("objet", max_length=150)
    description = models.TextField("besoin détaillé", max_length=3000)
    subject = models.CharField("matière / domaine", max_length=120, blank=True)
    contest = models.ForeignKey("contests.Contest", null=True, blank=True, on_delete=models.SET_NULL)
    mode = models.CharField(max_length=6, choices=Mode.choices, default=Mode.EITHER)
    wished_by = models.DateField("souhaité pour le", null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    quote_amount_xaf = models.PositiveIntegerField("montant du devis (FCFA)", null=True, blank=True)
    quote_note = models.TextField("détail du devis", blank=True)
    quoted_at = models.DateTimeField(null=True, blank=True)
    tutor = models.ForeignKey("profiles.TutorProfile", null=True, blank=True, on_delete=models.PROTECT,
                              related_name="campus_requests", verbose_name="tuteur chargé")
    tutor_share_percent = models.DecimalField("part du tuteur (%)", max_digits=5, decimal_places=2, default=70)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "demande de service universitaire"
        verbose_name_plural = "demandes de services universitaires"

    def __str__(self) -> str:
        return f"#{self.pk} {self.title}"


class ServiceProof(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "À vérifier"
        APPROVED = "approved", "Validée"
        REJECTED = "rejected", "Refusée"

    request = models.ForeignKey(ServiceRequest, on_delete=models.PROTECT, related_name="proofs")
    method = models.ForeignKey("billing.PaymentMethod", on_delete=models.PROTECT)
    amount_declared = models.PositiveIntegerField()
    transaction_ref = models.CharField(max_length=60, blank=True)
    screenshot = models.FileField(storage=get_private_storage, upload_to="campus_proofs/")
    sha256 = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField("motif du refus", max_length=200, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "preuve de paiement étudiant"
