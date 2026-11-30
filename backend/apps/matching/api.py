"""Espace tuteur (lot 1) : profil, élèves affectés, réinitialisation du PIN élève."""
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts import services as accounts
from apps.accounts.auth import tutor_only
from apps.profiles.models import Learner

from .models import Assignment

router = Router(tags=["tutor"], auth=tutor_only)


class TutorMeOut(Schema):
    first_name: str
    last_name: str
    validation_status: str
    default_share_percent: float


class TutorLearnerOut(Schema):
    id: int
    first_name: str
    last_name: str
    matricule: str
    level: str
    subjects: list[str]
    neighborhood: str | None
    parent_suspended: bool


class PinOut(Schema):
    matricule: str
    pin: str


@router.get("/me", response=TutorMeOut)
def tutor_me(request):
    tp = request.user.tutor_profile
    return {"first_name": request.user.first_name, "last_name": request.user.last_name,
            "validation_status": tp.validation_status, "default_share_percent": float(tp.default_share_percent)}


@router.get("/learners", response=list[TutorLearnerOut])
def tutor_learners(request):
    assignments = (Assignment.objects.filter(tutor=request.user.tutor_profile, active=True)
                   .select_related("learner__user", "learner__level", "learner__subsystem", "learner__parent__neighborhood",
                                   "learner__parent__user", "subject"))
    by_learner: dict[int, dict] = {}
    for a in assignments:
        lr = a.learner
        row = by_learner.setdefault(lr.pk, {
            "id": lr.pk, "first_name": lr.first_name, "last_name": lr.last_name, "matricule": lr.user.matricule,
            "level": lr.level.name, "subjects": [],
            "neighborhood": lr.parent.neighborhood.name if lr.parent.neighborhood else None,
            "parent_suspended": lr.parent.user.status == "suspended",
        })
        row["subjects"].append(a.subject.label(lr.subsystem.code))
    return list(by_learner.values())


@router.post("/learners/{learner_id}/reset-pin", response=PinOut)
def tutor_reset_learner_pin(request, learner_id: int):
    """Le tuteur génère un nouveau PIN pour un élève qu'il suit (PIN oublié)."""
    if not Assignment.objects.filter(tutor=request.user.tutor_profile, learner_id=learner_id, active=True).exists():
        raise HttpError(404, "Élève introuvable.")
    learner = Learner.objects.select_related("user").get(pk=learner_id)
    pin = accounts.reset_pin(actor=request.user, target=learner.user, request=request)
    return {"matricule": learner.user.matricule, "pin": pin}
