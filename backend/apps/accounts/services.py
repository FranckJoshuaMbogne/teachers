import logging
"""Règles d'identité : matricules, PIN, OTP, jetons, suspension.

Toute écriture sensible passe par ces fonctions (jamais directement depuis l'API
ou l'admin), pour garantir le journal d'audit et les événements.
"""
import re
import secrets
from datetime import timedelta

import jwt
from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.core import events
from apps.core.sms import send_sms

from .models import PhoneOTP, User

# Sans 0/O ni 1/I/L pour éviter les confusions à l'oral et à l'écrit.
MATRICULE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
MATRICULE_PREFIX = "TCH-"
MATRICULE_LENGTH = 6
WEAK_PINS = {"0000", "1111", "2222", "3333", "4444", "5555", "6666", "7777", "8888", "9999", "1234", "4321"}

logger = logging.getLogger("teachers.accounts")


class AuthError(Exception):
    """Erreur d'authentification avec message affichable à l'utilisateur."""


# --- Téléphone -------------------------------------------------------------

def normalize_phone(raw: str) -> str:
    """Normalise un numéro camerounais au format +2376XXXXXXXX."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 9:
        digits = "237" + digits
    if not re.fullmatch(r"2376\d{8}", digits):
        raise AuthError("Numéro de téléphone camerounais invalide (9 chiffres commençant par 6).")
    return "+" + digits


def normalize_email(raw: str) -> str:
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    email = (raw or "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        raise AuthError("Adresse e-mail invalide.") from None
    return email


# --- Matricule et PIN ------------------------------------------------------

def generate_matricule() -> str:
    while True:
        code = MATRICULE_PREFIX + "".join(secrets.choice(MATRICULE_ALPHABET) for _ in range(MATRICULE_LENGTH))
        if not User.objects.filter(matricule=code).exists():
            return code


def generate_pin() -> str:
    while True:
        pin = f"{secrets.randbelow(10_000):04d}"
        if pin not in WEAK_PINS:
            return pin


def set_pin(user: User, pin: str) -> None:
    user.pin_hash = make_password(pin)
    user.pin_failed_attempts = 0
    user.pin_locked_until = None


def check_pin(user: User, pin: str, request=None) -> None:
    """Vérifie le PIN avec verrouillage après plusieurs échecs (un PIN de 4 chiffres se devine vite)."""
    now = timezone.now()
    if user.pin_locked_until and user.pin_locked_until > now:
        minutes = int((user.pin_locked_until - now).total_seconds() // 60) + 1
        raise AuthError(f"Compte temporairement bloqué. Réessayez dans {minutes} min ou demandez un nouveau PIN.")
    if user.pin_hash and check_password(pin, user.pin_hash):
        if user.pin_failed_attempts:
            user.pin_failed_attempts = 0
            user.pin_locked_until = None
            user.save(update_fields=["pin_failed_attempts", "pin_locked_until"])
        return
    user.pin_failed_attempts += 1
    if user.pin_failed_attempts >= settings.PIN_MAX_ATTEMPTS:
        user.pin_locked_until = now + timedelta(minutes=settings.PIN_LOCK_MINUTES)
        user.pin_failed_attempts = 0
        audit.log(audit.PIN_LOCKED, target=user, request=request)
    user.save(update_fields=["pin_failed_attempts", "pin_locked_until"])
    audit.log(audit.LOGIN_FAILED, target=user, request=request, metadata={"method": "pin"})
    raise AuthError("Identifiant ou PIN incorrect.")


@transaction.atomic
def reset_pin(*, actor: User, target: User, request=None) -> str:
    """Génère un nouveau PIN, invalide les sessions de la cible et renvoie le PIN (affiché une seule fois)."""
    if target.role not in (User.Role.LEARNER, User.Role.TUTOR):
        raise AuthError("Seuls les élèves et les tuteurs ont un PIN.")
    pin = generate_pin()
    set_pin(target, pin)
    target.token_version += 1
    target.save(update_fields=["pin_hash", "pin_failed_attempts", "pin_locked_until", "token_version"])
    audit.log(audit.PIN_RESET, actor=actor, target=target, request=request)
    events.publish(events.PIN_RESET, {"user_id": target.pk, "actor_id": actor.pk})
    return pin


# --- Accès, suspension -----------------------------------------------------

def access_block_reason(user: User) -> str | None:
    """Renvoie un message si l'utilisateur ne doit pas accéder à la plateforme."""
    if not user.is_active:
        return "Ce compte est désactivé."
    if user.status == User.Status.SUSPENDED:
        return "Ce compte est suspendu. Contactez le service Teachers."
    if user.role == User.Role.LEARNER:
        learner = getattr(user, "learner_profile", None)
        if learner and learner.parent.user.status == User.Status.SUSPENDED:
            return "L'accès est suspendu. Demandez à votre parent de contacter le service Teachers."
    return None


@transaction.atomic
def suspend_parent(*, actor: User, parent: User, reason: str, request=None) -> None:
    if parent.role != User.Role.PARENT:
        raise AuthError("Seul un compte parent peut être suspendu par cette action.")
    if not reason.strip():
        raise AuthError("Le motif de suspension est obligatoire.")
    parent.status = User.Status.SUSPENDED
    parent.suspended_reason = reason.strip()
    parent.suspended_at = timezone.now()
    parent.token_version += 1
    parent.save(update_fields=["status", "suspended_reason", "suspended_at", "token_version"])
    # Les enfants perdent l'accès : on invalide aussi leurs jetons.
    child_ids = list(parent.parent_profile.learners.values_list("user_id", flat=True))
    for child in User.objects.filter(pk__in=child_ids):
        child.token_version += 1
        child.save(update_fields=["token_version"])
    audit.log(audit.PARENT_SUSPENDED, actor=actor, target=parent, reason=reason, request=request,
              metadata={"learners": child_ids})
    events.publish(events.PARENT_SUSPENDED, {"parent_user_id": parent.pk, "learner_user_ids": child_ids})


@transaction.atomic
def reactivate_parent(*, actor: User, parent: User, request=None) -> None:
    parent.status = User.Status.ACTIVE
    parent.suspended_reason = ""
    parent.suspended_at = None
    parent.save(update_fields=["status", "suspended_reason", "suspended_at"])
    audit.log(audit.PARENT_REACTIVATED, actor=actor, target=parent, request=request)
    events.publish(events.PARENT_REACTIVATED, {"parent_user_id": parent.pk})


@transaction.atomic
def suspend_tutor(*, actor: User, tutor: User, reason: str, request=None) -> None:
    if tutor.role != User.Role.TUTOR:
        raise AuthError("Ce compte n'est pas un tuteur.")
    if not reason.strip():
        raise AuthError("Le motif de suspension est obligatoire.")
    tutor.status = User.Status.SUSPENDED
    tutor.suspended_reason = reason.strip()
    tutor.suspended_at = timezone.now()
    tutor.token_version += 1
    tutor.save(update_fields=["status", "suspended_reason", "suspended_at", "token_version"])
    audit.log(audit.TUTOR_SUSPENDED, actor=actor, target=tutor, reason=reason, request=request)


@transaction.atomic
def reactivate_tutor(*, actor: User, tutor: User, request=None) -> None:
    tutor.status = User.Status.ACTIVE
    tutor.suspended_reason = ""
    tutor.suspended_at = None
    tutor.save(update_fields=["status", "suspended_reason", "suspended_at"])
    audit.log(audit.TUTOR_REACTIVATED, actor=actor, target=tutor, request=request)


# --- OTP SMS ---------------------------------------------------------------

class OTPDeliveryError(AuthError):
    """Le code est enregistré mais l'e-mail ou le SMS n'a pas pu être envoyé."""


def request_otp(phone: str, purpose: str = PhoneOTP.Purpose.VERIFY_PHONE) -> None:
    """Envoie un code de vérification à 6 chiffres (par e-mail ou SMS selon VERIFICATION_CHANNEL)."""
    recent = PhoneOTP.objects.filter(phone=phone, created_at__gte=timezone.now() - timedelta(seconds=60))
    if recent.exists():
        raise AuthError("Un code vient d'être envoyé. Patientez une minute avant d'en demander un autre.")
    code = f"{secrets.randbelow(1_000_000):06d}"
    PhoneOTP.objects.create(
        phone=phone, purpose=purpose, code_hash=make_password(code),
        expires_at=timezone.now() + timedelta(minutes=settings.OTP_TTL_MINUTES),
    )
    message = (f"Teachers : votre code de vérification est {code}. "
               f"Il expire dans {settings.OTP_TTL_MINUTES} minutes.")
    if settings.VERIFICATION_CHANNEL == "sms":
        send_sms(phone, message)
        return
    user = User.objects.filter(phone=phone).first()
    if user is None or not user.email:
        raise AuthError("Aucune adresse e-mail pour envoyer le code.")
    try:
        send_mail("Votre code Teachers", message + "\n\nSi vous n'avez rien demandé, ignorez cet e-mail.",
                  None, [user.email])
    except Exception as exc:  # serveur d'e-mail injoignable, mauvais réglage SMTP…
        logger.error("Envoi du code de vérification impossible (%s) : %s", user.email, exc)
        if settings.DEBUG:
            # Poste de développement : le code est lisible dans le terminal, on ne bloque pas le parcours.
            logger.warning("DEV — code de vérification pour %s : %s", phone, code)
            return
        raise OTPDeliveryError("Votre compte est bien créé, mais l'e-mail avec le code n'a pas pu partir. "
                               "Appuyez sur « Renvoyer le code » dans un instant.") from exc


def mark_contact_verified(user: User) -> None:
    if settings.VERIFICATION_CHANNEL == "sms":
        user.phone_verified = True
    else:
        user.email_verified = True
    user.save(update_fields=["phone_verified", "email_verified"])


def verify_otp(phone: str, code: str, purpose: str = PhoneOTP.Purpose.VERIFY_PHONE) -> None:
    otp = PhoneOTP.objects.filter(phone=phone, purpose=purpose, consumed_at__isnull=True).first()
    if otp is None or otp.expires_at < timezone.now():
        raise AuthError("Code expiré ou introuvable. Demandez un nouveau code.")
    if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise AuthError("Trop d'essais. Demandez un nouveau code.")
    otp.attempts += 1
    if not check_password(code, otp.code_hash):
        otp.save(update_fields=["attempts"])
        raise AuthError("Code incorrect.")
    otp.consumed_at = timezone.now()
    otp.save(update_fields=["attempts", "consumed_at"])


# --- Jetons d'accès --------------------------------------------------------

def issue_token(user: User) -> str:
    now = timezone.now()
    payload = {
        "sub": str(user.pk),
        "role": user.role,
        "tv": user.token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + settings.JWT_ACCESS_TTL).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def user_from_token(token: str) -> User | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    user = User.objects.filter(pk=payload.get("sub")).first()
    if user is None or user.token_version != payload.get("tv"):
        return None
    if access_block_reason(user):
        return None
    return user
