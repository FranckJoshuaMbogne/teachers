from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from apps.accounts import services as accounts
from apps.accounts.models import User
from apps.audit import services as audit
from apps.audit.models import ConsentRecord
from apps.core import events

from .models import Learner, ParentProfile, TutorProfile


class ProfileError(Exception):
    pass


def create_parent_profile(user: User) -> ParentProfile:
    return ParentProfile.objects.create(user=user)


@dataclass
class LearnerCreated:
    learner: Learner
    pin: str  # affiché une seule fois au parent


@transaction.atomic
def create_learner(*, parent_user: User, data: dict, request=None) -> LearnerCreated:
    """Crée l'enfant, son compte élève (matricule + PIN) et le consentement parental."""
    if not data.get("consent"):
        raise ProfileError("Le consentement parental est obligatoire pour créer le profil d'un enfant.")
    level = data["level"]
    if level.subsystem_id != data["subsystem"].pk:
        raise ProfileError("La classe ne correspond pas au sous-système choisi.")
    series = data.get("series")
    if series and (not level.has_series or series.subsystem_id != level.subsystem_id):
        raise ProfileError("Cette série n'existe pas pour cette classe.")

    parent = parent_user.parent_profile
    matricule = accounts.generate_matricule()
    pin = accounts.generate_pin()
    user = User(username=matricule, matricule=matricule, role=User.Role.LEARNER,
                first_name=data["first_name"].strip(), last_name=data["last_name"].strip())
    user.set_unusable_password()
    accounts.set_pin(user, pin)
    user.save()

    learner = Learner.objects.create(
        user=user, parent=parent, first_name=user.first_name, last_name=user.last_name,
        sex=data["sex"], birth_year=data["birth_year"], subsystem=data["subsystem"], level=level,
        series=series, school=data.get("school", "").strip(),
        tutoring_mode=data.get("tutoring_mode", Learner.TutoringMode.SINGLE),
    )
    learner.subjects.set(data.get("subjects", []))
    ConsentRecord.objects.create(parent=parent_user, learner=learner, kind=ConsentRecord.Kind.MINOR_PROFILE)
    audit.log(audit.LEARNER_CREATED, actor=parent_user, target=learner, request=request)
    events.publish(events.LEARNER_CREATED, {"learner_id": learner.pk, "parent_user_id": parent_user.pk})
    return LearnerCreated(learner=learner, pin=pin)


@transaction.atomic
def validate_parent(*, actor: User, parent: ParentProfile, request=None) -> None:
    parent.validation_status = ParentProfile.Validation.VALIDATED
    parent.validated_at = timezone.now()
    parent.validated_by = actor
    parent.save(update_fields=["validation_status", "validated_at", "validated_by"])
    audit.log(audit.PARENT_VALIDATED, actor=actor, target=parent.user, request=request)
    events.publish(events.PARENT_VALIDATED, {"parent_user_id": parent.user_id})


@transaction.atomic
def create_tutor(*, actor: User, phone: str, first_name: str, last_name: str) -> tuple[TutorProfile, str]:
    """Crée un compte tuteur (par l'admin) et renvoie son PIN initial."""
    phone = accounts.normalize_phone(phone)
    if User.objects.filter(phone=phone).exists():
        raise ProfileError("Un compte existe déjà avec ce numéro.")
    pin = accounts.generate_pin()
    user = User(username=phone, phone=phone, phone_verified=True, role=User.Role.TUTOR,
                first_name=first_name, last_name=last_name)
    user.set_unusable_password()
    accounts.set_pin(user, pin)
    user.save()
    return TutorProfile.objects.create(user=user), pin


@transaction.atomic
def validate_tutor(*, actor: User, tutor: TutorProfile, request=None) -> None:
    tutor.validation_status = TutorProfile.Validation.VALIDATED
    tutor.validated_at = timezone.now()
    tutor.validated_by = actor
    tutor.save(update_fields=["validation_status", "validated_at", "validated_by"])
    audit.log(audit.TUTOR_VALIDATED, actor=actor, target=tutor.user, request=request,
              metadata={"default_share_percent": str(tutor.default_share_percent)})
