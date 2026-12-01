import hashlib

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.billing.models import PaymentMethod
from apps.finance.models import LedgerEntry
from apps.notifications.services import notify
from apps.recruitment.services import ALLOWED_UPLOADS
from apps.support.services import notify_staff

from .models import ServiceProof, ServiceRequest, StudentProfile

MAX_OPEN = 5


class CampusError(Exception):
    pass


def create_student_profile(user) -> StudentProfile:
    return StudentProfile.objects.get_or_create(user=user)[0]


def update_profile(profile: StudentProfile, data: dict) -> StudentProfile:
    for f in ("university", "program", "year", "city", "neighborhood"):
        if f in data and data[f] is not None:
            setattr(profile, f, data[f])
    if profile.year and profile.year not in StudentProfile.Year.values:
        raise CampusError("Niveau inconnu.")
    profile.save()
    return profile


def create_request(*, student: StudentProfile, data: dict) -> ServiceRequest:
    if not student.university or not student.year:
        raise CampusError("Complétez d'abord votre profil (université et niveau).")
    if student.requests.filter(status__in=ServiceRequest.OPEN).count() >= MAX_OPEN:
        raise CampusError("Vous avez déjà 5 demandes en cours.")
    if data["kind"] not in ServiceRequest.Kind.values:
        raise CampusError("Type de service inconnu.")
    title, desc = data["title"].strip(), data["description"].strip()
    if len(title) < 5 or len(desc) < 20:
        raise CampusError("Décrivez votre besoin (objet et au moins une phrase de détail).")
    req = ServiceRequest.objects.create(
        student=student, kind=data["kind"], title=title[:150], description=desc[:3000],
        subject=(data.get("subject") or "").strip()[:120], contest=data.get("contest"),
        mode=data.get("mode") or ServiceRequest.Mode.EITHER, wished_by=data.get("wished_by"))
    transaction.on_commit(lambda: notify_staff(
        "Nouvelle demande étudiante", f"{req.get_kind_display()} : {req.title}",
        url=f"/admin/campus/servicerequest/{req.pk}/change/"))
    return req


def quote(*, actor, request: ServiceRequest, amount: int, note: str) -> ServiceRequest:
    if request.status not in ("new", "quoted"):
        raise CampusError("Le devis ne peut plus être modifié.")
    if amount <= 0:
        raise CampusError("Montant invalide.")
    request.quote_amount_xaf, request.quote_note = amount, note.strip()[:2000]
    request.status, request.quoted_at = ServiceRequest.Status.QUOTED, timezone.now()
    request.save()
    notify(request.student.user, "CAMPUS_QUOTE", "Votre devis est prêt",
           f"{request.title} : {amount:,} FCFA.".replace(",", " "), url="/etudiant", critical=True)
    return request


def respond(*, user, request: ServiceRequest, accept: bool) -> ServiceRequest:
    if request.student.user_id != user.pk:
        raise CampusError("Demande introuvable.")
    if request.status != ServiceRequest.Status.QUOTED:
        raise CampusError("Aucun devis en attente de réponse.")
    request.status = ServiceRequest.Status.ACCEPTED if accept else ServiceRequest.Status.DECLINED
    request.save(update_fields=["status", "updated_at"])
    notify_staff(f"Devis {'accepté' if accept else 'refusé'}", request.title,
                 url=f"/admin/campus/servicerequest/{request.pk}/change/")
    return request


def cancel(*, user, request: ServiceRequest) -> ServiceRequest:
    if request.student.user_id != user.pk:
        raise CampusError("Demande introuvable.")
    if request.status not in ("new", "quoted", "accepted"):
        raise CampusError("Cette demande ne peut plus être annulée ici. Contactez le service.")
    request.status = ServiceRequest.Status.CANCELLED
    request.save(update_fields=["status", "updated_at"])
    return request


@transaction.atomic
def submit_proof(*, user, request: ServiceRequest, method_id: int, amount: int, transaction_ref: str, uploaded):
    if request.student.user_id != user.pk:
        raise CampusError("Demande introuvable.")
    if request.status != ServiceRequest.Status.ACCEPTED:
        raise CampusError("Acceptez d'abord le devis.")
    method = PaymentMethod.objects.filter(pk=method_id, active=True).first()
    if method is None:
        raise CampusError("Moyen de paiement inconnu.")
    if amount <= 0:
        raise CampusError("Indiquez le montant envoyé.")
    name = uploaded.name or "capture"
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_UPLOADS or uploaded.size > settings.UPLOAD_MAX_BYTES:
        raise CampusError("Envoyez une capture d'écran (JPG, PNG) ou un PDF de moins de 10 Mo.")
    content = uploaded.read()
    if not content.startswith(ALLOWED_UPLOADS[ext]):
        raise CampusError("Le contenu du fichier ne correspond pas à son format.")
    digest = hashlib.sha256(content).hexdigest()
    if ServiceProof.objects.filter(sha256=digest).exclude(status="rejected").exists():
        raise CampusError("Cette capture a déjà été envoyée.")
    proof = ServiceProof(request=request, method=method, amount_declared=amount,
                         transaction_ref=transaction_ref.strip()[:60], sha256=digest)
    proof.screenshot.save(f"etu-{request.pk}-{digest[:12]}{ext}", ContentFile(content), save=False)
    proof.save()
    transaction.on_commit(lambda: notify_staff("Paiement étudiant à vérifier", f"{request.title} · {amount} FCFA",
                                               url=f"/admin/campus/serviceproof/{proof.pk}/change/"))
    return proof


@transaction.atomic
def approve_proof(*, actor, proof: ServiceProof, amount_received: int | None = None) -> ServiceProof:
    if proof.status != ServiceProof.Status.PENDING:
        raise CampusError("Preuve déjà traitée.")
    req = proof.request
    amount = amount_received or proof.amount_declared
    proof.status, proof.reviewed_by = ServiceProof.Status.APPROVED, actor
    proof.save(update_fields=["status", "reviewed_by"])
    now = timezone.now()
    LedgerEntry.objects.create(kind=LedgerEntry.Kind.PAYMENT, amount=amount, occurred_at=now,
                               memo=f"Étudiant · {req.title}"[:200], created_by=actor,
                               metadata={"campus_request": req.pk, "student_user": req.student.user_id})
    req.status = ServiceRequest.Status.PAID
    req.save(update_fields=["status", "updated_at"])
    if req.tutor_id:
        _credit_tutor(req, amount, actor)
    notify(req.student.user, "CAMPUS_PAID", "Paiement confirmé",
           f"Votre paiement pour « {req.title} » est validé. Nous lançons le service.", url="/etudiant", critical=True)
    return proof


def _credit_tutor(req: ServiceRequest, amount: int, actor) -> None:
    credit = round(amount * float(req.tutor_share_percent) / 100)
    if credit > 0:
        LedgerEntry.objects.create(kind=LedgerEntry.Kind.TUTOR_CREDIT, amount=credit, occurred_at=timezone.now(),
                                   tutor=req.tutor, created_by=actor,
                                   memo=f"Étudiant · {req.title} · {float(req.tutor_share_percent):g} %"[:200],
                                   metadata={"campus_request": req.pk})


def reject_proof(*, actor, proof: ServiceProof, reason: str) -> ServiceProof:
    if proof.status != ServiceProof.Status.PENDING:
        raise CampusError("Preuve déjà traitée.")
    proof.status, proof.reason, proof.reviewed_by = ServiceProof.Status.REJECTED, reason[:200], actor
    proof.save(update_fields=["status", "reason", "reviewed_by"])
    notify(proof.request.student.user, "CAMPUS_PROOF_REJECTED", "Paiement non validé", reason, url="/etudiant",
           critical=True)
    return proof


def assign_tutor(*, actor, request: ServiceRequest, tutor, share_percent=None) -> ServiceRequest:
    already_paid = request.status in ("paid", "in_progress") and request.tutor_id is None
    request.tutor = tutor
    if share_percent is not None:
        request.tutor_share_percent = share_percent
    if request.status == ServiceRequest.Status.PAID:
        request.status = ServiceRequest.Status.IN_PROGRESS
    request.save()
    if already_paid:
        paid = sum(p.amount_declared for p in request.proofs.filter(status="approved"))
        _credit_tutor(request, paid, actor)
    notify(tutor.user, "CAMPUS_ASSIGNED", "Nouvelle mission étudiante",
           f"{request.get_kind_display()} : {request.title}", url="/tuteur/etudiants")
    notify(request.student.user, "CAMPUS_TUTOR", "Votre accompagnateur est désigné",
           f"{tutor.user.first_name} s'occupe de « {request.title} ».", url="/etudiant")
    return request


def set_status(*, actor, request: ServiceRequest, status: str) -> ServiceRequest:
    if status not in (ServiceRequest.Status.IN_PROGRESS, ServiceRequest.Status.DONE, ServiceRequest.Status.CANCELLED):
        raise CampusError("Statut non autorisé.")
    request.status = status
    request.save(update_fields=["status", "updated_at"])
    if status == ServiceRequest.Status.DONE:
        notify(request.student.user, "CAMPUS_DONE", "Service terminé", request.title, url="/etudiant")
    return request
