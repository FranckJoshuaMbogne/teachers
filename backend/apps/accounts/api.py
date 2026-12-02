from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from ninja import Router, Schema, Status
from ninja.errors import HttpError
from ninja.throttling import AnonRateThrottle

from apps.audit import services as audit
from apps.core import events

from . import services
from .auth import any_user
from .models import User
from .services import AuthError

router = Router(tags=["auth"])

# Limite par adresse IP, en plus du verrouillage par compte (devinette de PIN ou de matricule).
login_throttle = [AnonRateThrottle("20/m")]


class TokenOut(Schema):
    token: str
    role: str
    display_name: str
    contact_verified: bool = True
    detail: str = ""


class MessageOut(Schema):
    detail: str


class ParentRegisterIn(Schema):
    first_name: str
    last_name: str
    phone: str
    email: str
    password: str


class PhoneIn(Schema):
    phone: str


class OtpVerifyIn(Schema):
    phone: str
    code: str


class ParentLoginIn(Schema):
    phone: str
    password: str


class PinLoginIn(Schema):
    identifier: str  # matricule (élève) ou téléphone (tuteur)
    pin: str


class MeOut(Schema):
    id: int
    role: str
    first_name: str
    last_name: str
    phone: str | None
    matricule: str | None
    status: str
    email: str = ""
    contact_verified: bool = True


def _token(user: User, detail: str = "") -> dict:
    return {"token": services.issue_token(user), "role": user.role,
            "display_name": user.get_full_name() or user.username,
            "contact_verified": user.contact_verified if user.role in ("parent", "student") else True,
            "detail": detail}


@router.post("/parent/register", response={201: TokenOut}, auth=None, throttle=login_throttle)
def parent_register(request, data: ParentRegisterIn):
    from apps.profiles.services import create_parent_profile

    phone = services.normalize_phone(data.phone)
    if User.objects.filter(phone=phone).exists():
        raise AuthError("Un compte existe déjà avec ce numéro.")
    email = services.normalize_email(data.email)
    try:
        validate_password(data.password)
    except ValidationError as exc:
        raise AuthError(" ".join(exc.messages)) from exc
    with transaction.atomic():
        user = User.objects.create_user(
            username=phone, password=data.password, phone=phone, email=email,
            first_name=data.first_name.strip(), last_name=data.last_name.strip(), role=User.Role.PARENT,
        )
        create_parent_profile(user)
        events.publish(events.PARENT_REGISTERED, {"parent_user_id": user.pk})
    # Vérification facultative : le compte s'utilise tout de suite ; sans vérification, pas de notifications.
    return Status(201, _token(user, _send_first_code(phone)))


@router.post("/parent/otp/resend", response=MessageOut, auth=None, throttle=login_throttle)
def otp_resend(request, data: PhoneIn):
    phone = services.normalize_phone(data.phone)
    if User.objects.filter(phone=phone, role=User.Role.PARENT, phone_verified=False, email_verified=False).exists():
        try:
            services.request_otp(phone)
        except services.OTPDeliveryError as exc:
            return {"detail": str(exc)}
    # Même réponse dans tous les cas : on ne révèle pas quels numéros sont inscrits.
    return {"detail": "Si ce compte attend une vérification, un nouveau code a été envoyé."}


@router.post("/parent/verify-otp", response=TokenOut, auth=None, throttle=login_throttle)
def parent_verify_otp(request, data: OtpVerifyIn):
    phone = services.normalize_phone(data.phone)
    user = User.objects.filter(phone=phone, role=User.Role.PARENT).first()
    if user is None:
        raise AuthError("Code expiré ou introuvable. Demandez un nouveau code.")
    services.verify_otp(phone, data.code.strip())
    services.mark_contact_verified(user)
    return _token(user)


@router.post("/parent/login", response=TokenOut, auth=None, throttle=login_throttle)
def parent_login(request, data: ParentLoginIn):
    phone = services.normalize_phone(data.phone)
    user = User.objects.filter(phone=phone, role=User.Role.PARENT).first()
    if user is None or not user.check_password(data.password):
        if user:
            audit.log(audit.LOGIN_FAILED, target=user, request=request, metadata={"method": "password"})
        raise AuthError("Numéro ou mot de passe incorrect.")
    if reason := services.access_block_reason(user):
        raise HttpError(403, reason)
    return _token(user)


@router.post("/learner/login", response=TokenOut, auth=None, throttle=login_throttle)
def learner_login(request, data: PinLoginIn):
    ident = data.identifier.strip().upper().replace(" ", "")
    if not ident.startswith(services.MATRICULE_PREFIX):
        ident = services.MATRICULE_PREFIX + ident
    user = User.objects.filter(matricule=ident, role=User.Role.LEARNER).first()
    if user is None:
        raise AuthError("Identifiant ou PIN incorrect.")
    services.check_pin(user, data.pin.strip(), request)
    if reason := services.access_block_reason(user):
        raise HttpError(403, reason)
    return _token(user)


@router.post("/tutor/login", response=TokenOut, auth=None, throttle=login_throttle)
def tutor_login(request, data: PinLoginIn):
    try:
        phone = services.normalize_phone(data.identifier)
    except AuthError:
        raise AuthError("Identifiant ou PIN incorrect.") from None
    user = User.objects.filter(phone=phone, role=User.Role.TUTOR).first()
    if user is None or not user.pin_hash:
        raise AuthError("Identifiant ou PIN incorrect.")
    if not user.contact_verified:
        raise AuthError("Compte non vérifié. Terminez votre candidature avec le code reçu par e-mail.")
    services.check_pin(user, data.pin.strip(), request)
    if reason := services.access_block_reason(user):
        raise HttpError(403, reason)
    return _token(user)


# --- Étudiants (lot 7) : même parcours que les parents, code de vérification par e-mail ---------------

def _send_first_code(phone: str) -> str:
    """Le compte existe déjà : un échec d'envoi ne doit pas faire croire à l'échec de l'inscription."""
    try:
        services.request_otp(phone)
    except services.OTPDeliveryError as exc:
        return str(exc)
    return "Compte créé. Saisissez le code reçu par e-mail."


@router.post("/student/register", response={201: TokenOut}, auth=None, throttle=login_throttle)
def student_register(request, data: ParentRegisterIn):
    from apps.campus.services import create_student_profile

    phone = services.normalize_phone(data.phone)
    if User.objects.filter(phone=phone).exists():
        raise AuthError("Un compte existe déjà avec ce numéro.")
    email = services.normalize_email(data.email)
    try:
        validate_password(data.password)
    except ValidationError as exc:
        raise AuthError(" ".join(exc.messages)) from exc
    with transaction.atomic():
        user = User.objects.create_user(
            username=phone, password=data.password, phone=phone, email=email,
            first_name=data.first_name.strip(), last_name=data.last_name.strip(), role=User.Role.STUDENT,
        )
        create_student_profile(user)
    # Vérification facultative : le compte s'utilise tout de suite ; sans vérification, pas de notifications.
    return Status(201, _token(user, _send_first_code(phone)))


@router.post("/student/otp/resend", response=MessageOut, auth=None, throttle=login_throttle)
def student_otp_resend(request, data: PhoneIn):
    phone = services.normalize_phone(data.phone)
    if User.objects.filter(phone=phone, role=User.Role.STUDENT, phone_verified=False, email_verified=False).exists():
        try:
            services.request_otp(phone)
        except services.OTPDeliveryError as exc:
            return {"detail": str(exc)}
    return {"detail": "Si ce compte attend une vérification, un nouveau code a été envoyé."}


@router.post("/student/verify-otp", response=TokenOut, auth=None, throttle=login_throttle)
def student_verify_otp(request, data: OtpVerifyIn):
    phone = services.normalize_phone(data.phone)
    user = User.objects.filter(phone=phone, role=User.Role.STUDENT).first()
    if user is None:
        raise AuthError("Code expiré ou introuvable. Demandez un nouveau code.")
    services.verify_otp(phone, data.code.strip())
    services.mark_contact_verified(user)
    return _token(user)


@router.post("/student/login", response=TokenOut, auth=None, throttle=login_throttle)
def student_login(request, data: ParentLoginIn):
    phone = services.normalize_phone(data.phone)
    user = User.objects.filter(phone=phone, role=User.Role.STUDENT).first()
    if user is None or not user.check_password(data.password):
        if user:
            audit.log(audit.LOGIN_FAILED, target=user, request=request, metadata={"method": "password"})
        raise AuthError("Numéro ou mot de passe incorrect.")
    if reason := services.access_block_reason(user):
        raise HttpError(403, reason)
    return _token(user)


@router.get("/me", response=MeOut, auth=any_user)
def me(request):
    u = request.user
    return {"id": u.pk, "role": u.role, "first_name": u.first_name, "last_name": u.last_name,
            "phone": u.phone, "matricule": u.matricule, "status": u.status, "email": u.email or "",
            "contact_verified": u.contact_verified if u.role in ("parent", "student") else True}


class CodeIn(Schema):
    code: str


@router.post("/me/verify", response=MeOut, auth=any_user, throttle=login_throttle)
def me_verify(request, data: CodeIn):
    """Vérification facultative depuis le bandeau de l'espace parent / étudiant."""
    u = request.user
    if not u.phone:
        raise AuthError("Ce compte n'a pas besoin de vérification.")
    services.verify_otp(u.phone, data.code.strip())
    services.mark_contact_verified(u)
    return me(request)


@router.post("/me/resend-code", response=MessageOut, auth=any_user, throttle=login_throttle)
def me_resend(request):
    u = request.user
    if u.contact_verified or not u.phone:
        return {"detail": "Votre compte est déjà vérifié."}
    try:
        services.request_otp(u.phone)
    except services.OTPDeliveryError as exc:
        return {"detail": str(exc)}
    return {"detail": f"Un nouveau code a été envoyé à {u.email}."}
