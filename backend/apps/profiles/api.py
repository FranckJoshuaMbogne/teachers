"""Espace parent (lot 1) : profil, domicile, moyens de paiement souhaités, enfants."""
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import parent_only
from apps.referential.models import Level, Neighborhood, Series, Subject, Subsystem

from .models import Learner, ParentProfile
from .services import ProfileError, create_learner

router = Router(tags=["parent"], auth=parent_only)


class ParentOut(Schema):
    first_name: str
    last_name: str
    phone: str
    email: str
    city_id: int | None
    neighborhood_id: int | None
    address_details: str
    preferred_payment_methods: list[str]
    validation_status: str


class ParentUpdateIn(Schema):
    neighborhood_id: int | None = None
    address_details: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    preferred_payment_methods: list[str] | None = None


class LearnerIn(Schema):
    first_name: str
    last_name: str
    sex: str
    birth_year: int
    subsystem: str  # FR / EN
    level_id: int
    series_id: int | None = None
    school: str = ""
    subject_ids: list[int] = []
    tutoring_mode: str = "single"
    consent: bool


class LearnerOut(Schema):
    id: int
    first_name: str
    last_name: str
    matricule: str
    sex: str
    birth_year: int
    subsystem: str
    level: str
    series: str | None
    subjects: list[str]
    tutoring_mode: str
    tutors: list[str]


class LearnerCreatedOut(Schema):
    learner: LearnerOut
    pin: str


def _parent_out(p: ParentProfile) -> dict:
    u = p.user
    return {"first_name": u.first_name, "last_name": u.last_name, "phone": u.phone, "email": u.email,
            "city_id": p.city_id, "neighborhood_id": p.neighborhood_id, "address_details": p.address_details,
            "preferred_payment_methods": p.preferred_payment_methods, "validation_status": p.validation_status}


def learner_out(lr: Learner) -> dict:
    # Uniquement le nom des tuteurs : jamais leur numéro.
    tutors = sorted({a.tutor.user.get_full_name() for a in lr.assignments.filter(active=True)
                     .select_related("tutor__user")})
    return {"id": lr.pk, "first_name": lr.first_name, "last_name": lr.last_name, "matricule": lr.user.matricule,
            "sex": lr.sex, "birth_year": lr.birth_year, "subsystem": lr.subsystem.code, "level": lr.level.name,
            "series": lr.series.code if lr.series else None, "subjects": [s.label(lr.subsystem.code) for s in lr.subjects.all()],
            "tutoring_mode": lr.tutoring_mode, "tutors": tutors}


@router.get("/me", response=ParentOut)
def parent_me(request):
    return _parent_out(request.user.parent_profile)


@router.patch("/me", response=ParentOut)
def parent_update(request, data: ParentUpdateIn):
    p = request.user.parent_profile
    fields = []
    if data.neighborhood_id is not None:
        hood = Neighborhood.objects.filter(pk=data.neighborhood_id, active=True).select_related("city").first()
        if hood is None:
            raise HttpError(400, "Quartier inconnu.")
        p.neighborhood, p.city = hood, hood.city
        fields += ["neighborhood", "city"]
    if data.address_details is not None:
        p.address_details = data.address_details.strip()
        fields.append("address_details")
    if data.latitude is not None and data.longitude is not None:
        p.latitude, p.longitude = data.latitude, data.longitude
        fields += ["latitude", "longitude"]
    if data.preferred_payment_methods is not None:
        allowed = set(ParentProfile.PaymentMethod.values)
        if not set(data.preferred_payment_methods) <= allowed:
            raise HttpError(400, "Moyen de paiement inconnu.")
        p.preferred_payment_methods = data.preferred_payment_methods
        fields.append("preferred_payment_methods")
    if fields:
        p.save(update_fields=fields)
    return _parent_out(p)


@router.get("/learners", response=list[LearnerOut])
def parent_learners(request):
    qs = (request.user.parent_profile.learners.select_related("user", "subsystem", "level", "series")
          .prefetch_related("subjects"))
    return [learner_out(lr) for lr in qs]


@router.post("/learners", response={201: LearnerCreatedOut})
def parent_add_learner(request, data: LearnerIn):
    subsystem = Subsystem.objects.filter(code=data.subsystem).first()
    level = Level.objects.filter(pk=data.level_id, active=True).first()
    if subsystem is None or level is None:
        raise HttpError(400, "Sous-système ou classe inconnus.")
    if data.sex not in ("M", "F"):
        raise HttpError(400, "Sexe invalide.")
    if data.tutoring_mode not in Learner.TutoringMode.values:
        raise HttpError(400, "Mode d'encadrement invalide.")
    series = Series.objects.filter(pk=data.series_id).first() if data.series_id else None
    subjects = list(Subject.objects.filter(pk__in=data.subject_ids, active=True, subsystems=subsystem))
    try:
        created = create_learner(parent_user=request.user, request=request, data={
            "first_name": data.first_name, "last_name": data.last_name, "sex": data.sex,
            "birth_year": data.birth_year, "subsystem": subsystem, "level": level, "series": series,
            "school": data.school, "subjects": subjects, "tutoring_mode": data.tutoring_mode,
            "consent": data.consent,
        })
    except ProfileError as exc:
        raise HttpError(400, str(exc)) from exc
    return Status(201, {"learner": learner_out(created.learner), "pin": created.pin})
