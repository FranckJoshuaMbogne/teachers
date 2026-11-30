from ninja import File, Form, Router, Schema, Status, UploadedFile
from ninja.throttling import AnonRateThrottle

from apps.accounts import services as accounts
from apps.accounts.auth import tutor_only

from . import services
from .models import TutorDocument, TutorSkill, TutorVetting

router = Router(tags=["recruitment"])
public_throttle = [AnonRateThrottle("10/m")]


class SkillIn(Schema):
    subject_id: int
    cycle: str


class ApplyIn(Schema):
    first_name: str
    last_name: str
    phone: str
    email: str = ""
    neighborhood_ids: list[int]
    highest_diploma: str
    field_of_study: str = ""
    experience_years: int = 0
    current_occupation: str = ""
    bio: str = ""
    motivation: str = ""
    skills: list[SkillIn]


class ConfirmIn(Schema):
    phone: str
    code: str


class ConfirmOut(Schema):
    token: str
    role: str
    display_name: str
    pin: str


class Message(Schema):
    detail: str


class DocumentOut(Schema):
    id: int
    kind: str
    kind_label: str
    original_name: str
    status: str
    status_label: str
    review_note: str


class SkillOut(Schema):
    subject: str
    cycle: str
    validated: bool


class ApplicationOut(Schema):
    validation_status: str
    rejection_reason: str
    probation_until: str | None
    documents: list[DocumentOut]
    skills: list[SkillOut]
    missing: list[str]
    document_kinds: list[dict]


class Choice(Schema):
    code: str
    label: str


class ChoicesOut(Schema):
    diplomas: list[Choice]
    cycles: list[Choice]
    document_kinds: list[Choice]


@router.get("/choices", response=ChoicesOut, auth=None)
def choices(request):
    as_list = lambda c: [{"code": v, "label": lbl} for v, lbl in c.choices]  # noqa: E731
    return {"diplomas": as_list(TutorVetting.Diploma), "cycles": as_list(TutorSkill.Cycle),
            "document_kinds": as_list(TutorDocument.Kind)}


@router.post("/apply", response={201: Message}, auth=None, throttle=public_throttle)
def apply(request, data: ApplyIn):
    if data.highest_diploma not in TutorVetting.Diploma.values:
        raise services.RecruitmentError("Diplôme inconnu.")
    services.apply(data=data.dict(), request=request)
    return Status(201, {"detail": "Candidature enregistrée. Saisissez le code reçu par SMS."})


@router.post("/confirm-phone", response=ConfirmOut, auth=None, throttle=public_throttle)
def confirm_phone(request, data: ConfirmIn):
    user, pin = services.confirm_phone(phone=data.phone, code=data.code.strip())
    return {"token": accounts.issue_token(user), "role": user.role,
            "display_name": user.get_full_name(), "pin": pin}


def _application(tutor) -> dict:
    vetting = getattr(tutor, "vetting", None)
    missing = services.validation_blockers(tutor) if tutor.validation_status == "applicant" else []
    return {
        "validation_status": tutor.validation_status,
        "rejection_reason": vetting.rejection_reason if vetting else "",
        "probation_until": vetting.probation_until.isoformat() if vetting and vetting.probation_until else None,
        "documents": [{"id": d.id, "kind": d.kind, "kind_label": d.get_kind_display(), "original_name": d.original_name,
                       "status": d.status, "status_label": d.get_status_display(), "review_note": d.review_note}
                      for d in tutor.documents.all()],
        "skills": [{"subject": s.subject.name, "cycle": s.get_cycle_display(), "validated": s.validated}
                   for s in tutor.skills.select_related("subject")],
        "missing": missing,
        "document_kinds": [{"code": v, "label": lbl} for v, lbl in TutorDocument.Kind.choices],
    }


@router.get("/me", response=ApplicationOut, auth=tutor_only)
def my_application(request):
    return _application(request.user.tutor_profile)


@router.post("/me/documents", response={201: ApplicationOut}, auth=tutor_only)
def upload_document(request, kind: Form[str], file: File[UploadedFile]):
    tutor = request.user.tutor_profile
    services.add_document(tutor=tutor, kind=kind, uploaded=file)
    return Status(201, _application(tutor))
