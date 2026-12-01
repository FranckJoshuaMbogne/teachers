"""M01 Identité & accès."""
from django.contrib.auth.models import AbstractUser, UserManager as BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # « createsuperuser » crée directement un compte administrateur Teachers.
        extra_fields.setdefault("role", "admin")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Utilisateur unique pour tous les rôles.

    Identifiant de connexion (`username`) :
      - parent et tuteur : numéro de téléphone normalisé (+237…)
      - élève : matricule aléatoire (ex. TCH-7K4P9X)
    """

    class Role(models.TextChoices):
        PARENT = "parent", "Parent"
        LEARNER = "learner", "Élève"
        TUTOR = "tutor", "Tuteur"
        STUDENT = "student", "Étudiant"
        ADMIN = "admin", "Administrateur"
        OPERATOR = "operator", "Opérateur / support"
        PEDAGOGY = "pedagogy", "Responsable pédagogique"

    class Status(models.TextChoices):
        ACTIVE = "active", "Actif"
        SUSPENDED = "suspended", "Suspendu"

    role = models.CharField(max_length=16, choices=Role.choices, db_index=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    suspended_reason = models.TextField("motif de suspension", blank=True)
    suspended_at = models.DateTimeField(null=True, blank=True)

    phone = models.CharField("téléphone", max_length=20, unique=True, null=True, blank=True)
    phone_verified = models.BooleanField("téléphone vérifié", default=False)
    email_verified = models.BooleanField("e-mail vérifié", default=False)
    matricule = models.CharField(max_length=16, unique=True, null=True, blank=True)

    # PIN à 4 chiffres (élèves et tuteurs) : stocké haché, jamais en clair.
    pin_hash = models.CharField(max_length=128, blank=True)
    pin_failed_attempts = models.PositiveSmallIntegerField(default=0)
    pin_locked_until = models.DateTimeField(null=True, blank=True)

    # Incrémenté à chaque suspension / réinitialisation : invalide les jetons existants.
    token_version = models.PositiveIntegerField(default=0)

    objects = UserManager()

    class Meta:
        verbose_name = "utilisateur"

    @property
    def contact_verified(self) -> bool:
        """Compte confirmé par un code (e-mail aujourd'hui, SMS plus tard)."""
        return self.phone_verified or self.email_verified

    def __str__(self) -> str:
        full = self.get_full_name()
        ident = self.matricule or self.phone or self.username
        return f"{full} ({ident})" if full else ident


class PhoneOTP(models.Model):
    """Code à usage unique envoyé par SMS (vérification du téléphone parent)."""

    class Purpose(models.TextChoices):
        VERIFY_PHONE = "verify_phone", "Vérification du téléphone"

    phone = models.CharField(max_length=20, db_index=True)
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class AdminTOTPDevice(models.Model):
    """Application d'authentification liée à un compte du back-office (double authentification)."""

    user = models.OneToOneField("accounts.User", on_delete=models.CASCADE, related_name="totp_device")
    secret = models.CharField(max_length=64)
    confirmed_at = models.DateTimeField(auto_now_add=True)
    last_used_step = models.BigIntegerField(default=-1)

    class Meta:
        verbose_name = "double authentification"
        verbose_name_plural = "double authentification"

    def __str__(self) -> str:
        return f"TOTP · {self.user}"
