from datetime import date

from ninja import File, Form, Router, Schema, Status, UploadedFile
from ninja.errors import HttpError

from apps.accounts.auth import student_only, tutor_only
from apps.billing.models import PaymentMethod
from apps.contests.models import Contest
from apps.referential.models import City, Neighborhood

from . import services
from .models import ServiceRequest, StudentProfile

router = Router(tags=["campus"])


class ProfileOut(Schema):
    first_name: str
    last_name: str
    email: str
    university: str
    program: str
    year: str
    year_label: str
    city_id: int | None
    neighborhood_id: int | None
    complete: bool


class ProfileIn(Schema):
    university: str | None = None
    program: str | None = None
    year: str | None = None
    city_id: int | None = None
    neighborhood_id: int | None = None


def _profile(p: StudentProfile) -> dict:
    u = p.user
    return {"first_name": u.first_name, "last_name": u.last_name, "email": u.email, "university": p.university,
            "program": p.program, "year": p.year, "year_label": p.get_year_display() if p.year else "",
            "city_id": p.city_id, "neighborhood_id": p.neighborhood_id, "complete": bool(p.university and p.year)}


@router.get("/me", response=ProfileOut, auth=student_only)
def me(request):
    return _profile(services.create_student_profile(request.user))


@router.patch("/me", response=ProfileOut, auth=student_only)
def update_me(request, data: ProfileIn):
    p = services.create_student_profile(request.user)
    payload = data.dict(exclude_unset=True)
    if "city_id" in payload:
        payload["city"] = City.objects.filter(pk=payload.pop("city_id")).first()
    if "neighborhood_id" in payload:
        nb = Neighborhood.objects.filter(pk=payload.pop("neighborhood_id")).first()
        if nb and payload.get("city", p.city) and nb.city_id != (payload.get("city") or p.city).pk:
            raise HttpError(400, "Ce quartier n'est pas dans la ville choisie.")
        payload["neighborhood"] = nb
    return _profile(services.update_profile(p, {k: (v.strip() if isinstance(v, str) else v) for k, v in payload.items()}))


class RequestIn(Schema):
    kind: str
    title: str
    description: str
    subject: str = ""
    mode: str = "either"
    wished_by: date | None = None
    contest_id: int | None = None


class RequestOut(Schema):
    id: int
    kind: str
    kind_label: str
    title: str
    description: str
    subject: str
    mode: str
    status: str
    status_label: str
    quote_amount_xaf: int | None
    quote_note: str
    tutor: str | None
    created_at: str
    pending_proof: bool


def _req(r: ServiceRequest) -> dict:
    return {"id": r.pk, "kind": r.kind, "kind_label": r.get_kind_display(), "title": r.title,
            "description": r.description, "subject": r.subject, "mode": r.mode, "status": r.status,
            "status_label": r.get_status_display(), "quote_amount_xaf": r.quote_amount_xaf,
            "quote_note": r.quote_note, "tutor": r.tutor.user.first_name if r.tutor else None,
            "created_at": r.created_at.isoformat(),
            "pending_proof": r.proofs.filter(status="pending").exists()}


def _mine(request, request_id: int) -> ServiceRequest:
    r = ServiceRequest.objects.filter(pk=request_id, student__user=request.user).select_related("tutor__user").first()
    if r is None:
        raise HttpError(404, "Demande introuvable.")
    return r


@router.get("/kinds", response=list[dict], auth=None)
def kinds(request):
    return [{"value": v, "label": l} for v, l in ServiceRequest.Kind.choices]


@router.get("/requests", response=list[RequestOut], auth=student_only)
def my_requests(request):
    return [_req(r) for r in ServiceRequest.objects.filter(student__user=request.user).select_related("tutor__user")]


@router.post("/requests", response={201: RequestOut}, auth=student_only)
def create(request, data: RequestIn):
    contest = Contest.objects.filter(pk=data.contest_id, published=True).first() if data.contest_id else None
    if data.mode not in ServiceRequest.Mode.values:
        raise HttpError(400, "Mode inconnu.")
    r = services.create_request(student=services.create_student_profile(request.user),
                                data={**data.dict(), "contest": contest})
    return Status(201, _req(r))


@router.post("/requests/{request_id}/accept", response=RequestOut, auth=student_only)
def accept(request, request_id: int):
    return _req(services.respond(user=request.user, request=_mine(request, request_id), accept=True))


@router.post("/requests/{request_id}/decline", response=RequestOut, auth=student_only)
def decline(request, request_id: int):
    return _req(services.respond(user=request.user, request=_mine(request, request_id), accept=False))


@router.post("/requests/{request_id}/cancel", response=RequestOut, auth=student_only)
def cancel(request, request_id: int):
    return _req(services.cancel(user=request.user, request=_mine(request, request_id)))


@router.get("/payment-methods", response=list[dict], auth=student_only)
def payment_methods(request):
    return [{"id": m.pk, "kind": m.kind, "label": m.label, "account_number": m.account_number,
             "beneficiary_name": m.beneficiary_name,
             "steps": [s.strip() for s in m.instructions.splitlines() if s.strip()]}
            for m in PaymentMethod.objects.filter(active=True)]


@router.post("/requests/{request_id}/proofs", response={201: RequestOut}, auth=student_only)
def proof(request, request_id: int, method_id: Form[int], amount: Form[int], file: File[UploadedFile],
          transaction_ref: Form[str] = ""):
    r = _mine(request, request_id)
    services.submit_proof(user=request.user, request=r, method_id=method_id, amount=amount,
                          transaction_ref=transaction_ref, uploaded=file)
    return Status(201, _req(r))


class TutorRequestOut(Schema):
    id: int
    kind_label: str
    title: str
    description: str
    subject: str
    mode: str
    status_label: str
    student: str
    university: str
    year: str


@router.get("/tutor/requests", response=list[TutorRequestOut], auth=tutor_only)
def tutor_requests(request):
    """Missions étudiantes confiées au tuteur (sans coordonnées : tout passe par la plateforme)."""
    qs = ServiceRequest.objects.filter(tutor__user=request.user, status__in=("paid", "in_progress", "done")) \
        .select_related("student__user")
    return [{"id": r.pk, "kind_label": r.get_kind_display(), "title": r.title, "description": r.description,
             "subject": r.subject, "mode": r.get_mode_display(), "status_label": r.get_status_display(),
             "student": r.student.user.first_name, "university": r.student.university,
             "year": r.student.get_year_display() if r.student.year else ""} for r in qs]
