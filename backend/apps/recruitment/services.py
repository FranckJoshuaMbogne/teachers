from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts import services as accounts
from apps.accounts.models import User
from apps.audit import services as audit
from apps.core import events
from apps.profiles.models import TutorProfile
from apps.profiles.services import validate_tutor as profile_validate_tutor
from apps.referential.models import Neighborhood, Subject

from .models import TutorDocument, TutorSkill, TutorVetting

ALLOWED_UPLOADS = {
    ".pdf": b"%PDF",
    ".png": b"\x89PNG",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
}


class RecruitmentError(Exception):
    pass


def _vetting(tutor: TutorProfile) -> TutorVetting:
    """Dossier du tuteur (créé à la volée pour un tuteur ajouté directement par l'admin)."""
    vetting, _ = TutorVetting.objects.get_or_create(tutor=tutor, defaults={"highest_diploma": "other"})
    return vetting


@transaction.atomic
def apply(*, data: dict, request=None) -> TutorProfile:
    """Candidature publique d'un tuteur. Le compte reste inutilisable tant que le téléphone n'est pas vérifié."""
    phone = accounts.normalize_phone(data["phone"])
    if User.objects.filter(phone=phone).exists():
        raise RecruitmentError("Un compte existe déjà avec ce numéro.")
    skills = data.get("skills") or []
    if not skills:
        raise RecruitmentError("Indiquez au moins une matière que vous enseignez.")
    hoods = list(Neighborhood.objects.filter(pk__in=data.get("neighborhood_ids", []), active=True))
    if not hoods:
        raise RecruitmentError("Indiquez au moins un quartier où vous pouvez vous déplacer.")

    email = accounts.normalize_email(data.get("email", ""))
    user = User(username=phone, phone=phone, role=User.Role.TUTOR,
                first_name=data["first_name"].strip(), last_name=data["last_name"].strip(), email=email)
    user.set_unusable_password()
    user.save()
    tutor = TutorProfile.objects.create(user=user, bio=data.get("bio", "").strip(), city=hoods[0].city)
    tutor.neighborhoods.set(hoods)
    TutorVetting.objects.create(
        tutor=tutor, highest_diploma=data["highest_diploma"], field_of_study=data.get("field_of_study", ""),
        experience_years=data.get("experience_years", 0), current_occupation=data.get("current_occupation", ""),
        motivation=data.get("motivation", ""),
    )
    valid_cycles = set(TutorSkill.Cycle.values)
    subjects = {s.pk: s for s in Subject.objects.filter(pk__in=[sk["subject_id"] for sk in skills], active=True)}
    for sk in skills:
        if sk["subject_id"] in subjects and sk["cycle"] in valid_cycles:
            TutorSkill.objects.get_or_create(tutor=tutor, subject=subjects[sk["subject_id"]], cycle=sk["cycle"])
    tutor.subjects.set(subjects.values())
    audit.log(audit.TUTOR_APPLIED, actor=user, target=user, request=request)
    def _send_code():
        try:
            accounts.request_otp(phone)
        except accounts.OTPDeliveryError:
            pass  # candidature enregistrée ; le candidat utilisera « Renvoyer le code »

    transaction.on_commit(_send_code)
    return tutor


@transaction.atomic
def confirm_phone(*, phone: str, code: str) -> tuple[User, str]:
    """Vérifie le téléphone du candidat et lui attribue son PIN (affiché une seule fois)."""
    phone = accounts.normalize_phone(phone)
    user = User.objects.filter(phone=phone, role=User.Role.TUTOR, phone_verified=False,
                               email_verified=False).first()
    if user is None:
        raise RecruitmentError("Code expiré ou introuvable. Demandez un nouveau code.")
    accounts.verify_otp(phone, code)
    pin = accounts.generate_pin()
    accounts.set_pin(user, pin)
    user.save(update_fields=["pin_hash", "pin_failed_attempts", "pin_locked_until"])
    accounts.mark_contact_verified(user)
    return user, pin


def add_document(*, tutor: TutorProfile, kind: str, uploaded) -> TutorDocument:
    if kind not in TutorDocument.Kind.values:
        raise RecruitmentError("Type de pièce inconnu.")
    name = uploaded.name or "document"
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_UPLOADS:
        raise RecruitmentError("Formats acceptés : PDF, JPG ou PNG.")
    if uploaded.size > settings.UPLOAD_MAX_BYTES:
        raise RecruitmentError(f"Fichier trop lourd (maximum {settings.UPLOAD_MAX_BYTES // (1024 * 1024)} Mo).")
    head = uploaded.read(8)
    uploaded.seek(0)
    if not head.startswith(ALLOWED_UPLOADS[ext]):
        raise RecruitmentError("Le contenu du fichier ne correspond pas à son format.")
    if tutor.documents.count() >= 15:
        raise RecruitmentError("Nombre maximum de pièces atteint. Contactez le service Teachers.")
    return TutorDocument.objects.create(tutor=tutor, kind=kind, file=uploaded, original_name=name[:200])


@transaction.atomic
def review_document(*, actor: User, document: TutorDocument, accepted: bool, note: str = "", request=None):
    document.status = TutorDocument.Status.ACCEPTED if accepted else TutorDocument.Status.REJECTED
    document.review_note = note[:200]
    document.reviewed_by = actor
    document.reviewed_at = timezone.now()
    document.save(update_fields=["status", "review_note", "reviewed_by", "reviewed_at"])
    audit.log(audit.DOCUMENT_REVIEWED, actor=actor, target=document, request=request,
              metadata={"status": document.status})
    events.publish(events.DOCUMENT_REVIEWED, {"document_id": document.pk})


def validation_blockers(tutor: TutorProfile) -> list[str]:
    """Conditions minimales avant de valider un tuteur."""
    blockers = []
    if not tutor.user.contact_verified:
        blockers.append("compte non vérifié")
    if not tutor.documents.filter(kind=TutorDocument.Kind.ID_CARD, status=TutorDocument.Status.ACCEPTED).exists():
        blockers.append("aucune pièce d'identité acceptée")
    if not tutor.documents.filter(kind=TutorDocument.Kind.DIPLOMA, status=TutorDocument.Status.ACCEPTED).exists():
        blockers.append("aucun diplôme accepté")
    if not tutor.skills.filter(validated=True).exists():
        blockers.append("aucune compétence validée")
    if not tutor.reviews.filter(passed=True).exists():
        blockers.append("aucun entretien ou test concluant")
    return blockers


@transaction.atomic
def approve(*, actor: User, tutor: TutorProfile, request=None, force_reason: str = "") -> None:
    """Validation normale (tous les justificatifs) ou manuelle par l'admin (motif obligatoire, journalisée)."""
    blockers = validation_blockers(tutor)
    if blockers and not force_reason.strip():
        raise RecruitmentError("Validation impossible : " + ", ".join(blockers) + ".")
    if blockers:
        # Validation manuelle : les compétences déclarées (ou à défaut les matières de la fiche) deviennent validées.
        tutor.skills.filter(validated=False).update(validated=True, validated_by=actor)
        if not tutor.skills.exists():
            cycles = sorted({lv.cycle for lv in tutor.levels.all()}) or ["primary", "lower_secondary", "upper_secondary"]
            for subject in tutor.subjects.all():
                for cycle in cycles:
                    TutorSkill.objects.get_or_create(tutor=tutor, subject=subject, cycle=cycle,
                                                     defaults={"validated": True, "validated_by": actor})
        if not tutor.user.contact_verified:
            accounts.mark_contact_verified(tutor.user)
        audit.log("tutor_force_approved", actor=actor, target=tutor.user, reason=force_reason, request=request,
                  metadata={"missing": blockers})
    if not tutor.skills.filter(validated=True).exists():
        raise RecruitmentError("Ajoutez au moins une matière (compétence) avant de valider ce tuteur.")
    profile_validate_tutor(actor=actor, tutor=tutor, request=request)
    # La liste publique des matières du tuteur = ses compétences validées
    tutor.subjects.set(Subject.objects.filter(pk__in=tutor.skills.filter(validated=True).values("subject")))
    vetting = _vetting(tutor)
    vetting.decided_at = timezone.now()
    vetting.rejection_reason = ""
    vetting.probation_until = (timezone.now() + timedelta(days=settings.TUTOR_PROBATION_DAYS)).date()
    vetting.save(update_fields=["decided_at", "rejection_reason", "probation_until"])
    events.publish(events.TUTOR_APPROVED, {"tutor_id": tutor.pk})


@transaction.atomic
def reject(*, actor: User, tutor: TutorProfile, reason: str, request=None) -> None:
    if not reason.strip():
        raise RecruitmentError("Le motif du refus est obligatoire.")
    tutor.validation_status = TutorProfile.Validation.REJECTED
    tutor.save(update_fields=["validation_status"])
    vetting = _vetting(tutor)
    vetting.decided_at = timezone.now()
    vetting.rejection_reason = reason.strip()
    vetting.save(update_fields=["decided_at", "rejection_reason"])
    audit.log(audit.TUTOR_REJECTED, actor=actor, target=tutor.user, reason=reason, request=request)
    events.publish(events.TUTOR_REJECTED, {"tutor_id": tutor.pk})
