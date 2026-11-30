"""M02 Profils & foyers : parents, enfants, tuteurs."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ParentProfile(models.Model):
    class Validation(models.TextChoices):
        PENDING = "pending", "En attente de validation"
        VALIDATED = "validated", "Validé"

    class PaymentMethod(models.TextChoices):
        ORANGE_MONEY = "orange_money", "Orange Money"
        MTN_MOMO = "mtn_momo", "MTN Mobile Money"
        WAVE = "wave", "Wave"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="parent_profile")
    city = models.ForeignKey("referential.City", null=True, blank=True, on_delete=models.PROTECT, verbose_name="ville")
    neighborhood = models.ForeignKey("referential.Neighborhood", null=True, blank=True, on_delete=models.PROTECT,
                                     verbose_name="quartier")
    address_details = models.TextField(
        "précisions d'adresse", blank=True,
        help_text="Communiquées au tuteur uniquement après affectation.",
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    preferred_payment_methods = models.JSONField("moyens de paiement souhaités", default=list, blank=True)
    notification_prefs = models.JSONField(default=dict, blank=True)
    validation_status = models.CharField(max_length=16, choices=Validation.choices, default=Validation.PENDING)
    validated_at = models.DateTimeField(null=True, blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "parent"

    def __str__(self) -> str:
        return str(self.user)


class Learner(models.Model):
    class Sex(models.TextChoices):
        M = "M", "Garçon"
        F = "F", "Fille"

    class TutoringMode(models.TextChoices):
        SINGLE = "single", "Tuteur unique pour toutes les matières"
        PER_SUBJECT = "per_subject", "Un tuteur par matière"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="learner_profile")
    parent = models.ForeignKey(ParentProfile, on_delete=models.CASCADE, related_name="learners")
    first_name = models.CharField("prénom", max_length=80)
    last_name = models.CharField("nom", max_length=80)
    sex = models.CharField(max_length=1, choices=Sex.choices)
    birth_year = models.PositiveSmallIntegerField(
        "année de naissance", validators=[MinValueValidator(1990), MaxValueValidator(2030)]
    )
    subsystem = models.ForeignKey("referential.Subsystem", on_delete=models.PROTECT)
    level = models.ForeignKey("referential.Level", on_delete=models.PROTECT, verbose_name="classe")
    series = models.ForeignKey("referential.Series", null=True, blank=True, on_delete=models.PROTECT)
    school = models.CharField("établissement", max_length=120, blank=True)
    subjects = models.ManyToManyField("referential.Subject", verbose_name="matières souhaitées", blank=True)
    tutoring_mode = models.CharField(max_length=16, choices=TutoringMode.choices, default=TutoringMode.SINGLE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["parent", "first_name"]
        verbose_name = "élève"

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name} ({self.user.matricule})"


class TutorProfile(models.Model):
    class Validation(models.TextChoices):
        APPLICANT = "applicant", "Candidat"
        VALIDATED = "validated", "Validé"
        REJECTED = "rejected", "Refusé"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tutor_profile")
    bio = models.TextField("présentation", blank=True)
    city = models.ForeignKey("referential.City", null=True, blank=True, on_delete=models.PROTECT, verbose_name="ville")
    neighborhoods = models.ManyToManyField("referential.Neighborhood", verbose_name="quartiers desservis", blank=True)
    subjects = models.ManyToManyField("referential.Subject", verbose_name="matières", blank=True)
    levels = models.ManyToManyField("referential.Level", verbose_name="classes", blank=True)
    default_share_percent = models.DecimalField(
        "part du tuteur par défaut (%)", max_digits=5, decimal_places=2, default=70,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Pourcentage du paiement parent reversé au tuteur. Ajustable par affectation.",
    )
    max_learners = models.PositiveSmallIntegerField(
        "élèves maximum", default=8, help_text="Au-delà, le tuteur n'est plus proposé par le matching.")
    validation_status = models.CharField(max_length=16, choices=Validation.choices, default=Validation.APPLICANT)
    validated_at = models.DateTimeField(null=True, blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "tuteur"

    def __str__(self) -> str:
        return str(self.user)
