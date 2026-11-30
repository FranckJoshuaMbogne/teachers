from django.conf import settings
from django.http import FileResponse
from django.utils import timezone
from ninja import File, Form, Router, Schema, Status, UploadedFile
from ninja.errors import HttpError

from apps.accounts.auth import parent_only, tutor_only
from apps.finance.models import LedgerEntry, TutorPayout
from apps.finance.services import tutor_balance

from . import services
from .models import Invoice, PaymentMethod

router = Router(tags=["billing"])


class MethodOut(Schema):
    id: int
    kind: str
    label: str
    account_number: str
    beneficiary_name: str
    steps: list[str]


class LineOut(Schema):
    label: str
    amount: int


class ProofOut(Schema):
    id: int
    method: str
    amount_declared: int
    status: str
    status_label: str
    rejection_reason: str
    created_at: str


class InvoiceOut(Schema):
    id: int
    number: str
    period_label: str
    status: str
    base_amount: int
    penalty: int
    total_due: int
    amount_paid: int
    remaining: int
    due_date: str
    effective_due: str
    extension_days: int
    overdue: bool
    can_extend: bool
    extension_options: list[int]
    has_receipt: bool
    lines: list[LineOut]
    proofs: list[ProofOut]


class ExtensionIn(Schema):
    days: int


def invoice_out(inv: Invoice) -> dict:
    today = timezone.localdate()
    return {
        "id": inv.pk, "number": inv.number, "period_label": inv.period_label(), "status": inv.status,
        "base_amount": inv.base_amount, "penalty": inv.penalty_due, "total_due": inv.total_due,
        "amount_paid": inv.amount_paid, "remaining": inv.remaining, "due_date": inv.due_date.isoformat(),
        "effective_due": inv.effective_due.isoformat(), "extension_days": inv.extension_days,
        "overdue": inv.is_overdue(today),
        "can_extend": inv.status == "open" and not inv.extension_days and today <= inv.due_date,
        "extension_options": list(settings.DEROGATION_OPTIONS), "has_receipt": bool(inv.receipt),
        "lines": [{"label": ln.label, "amount": ln.amount} for ln in inv.lines.all()],
        "proofs": [{"id": p.pk, "method": p.method.label, "amount_declared": p.amount_declared, "status": p.status,
                    "status_label": p.get_status_display(), "rejection_reason": p.rejection_reason,
                    "created_at": p.created_at.isoformat()} for p in inv.proofs.select_related("method")],
    }


def _own(request, invoice_id: int) -> Invoice:
    inv = Invoice.objects.filter(pk=invoice_id, parent__user=request.user).first()
    if inv is None:
        raise HttpError(404, "Facture introuvable.")
    return inv


@router.get("/methods", response=list[MethodOut], auth=parent_only)
def methods(request):
    """Numéros et bénéficiaires, filtrés sur les moyens choisis par le parent s'il en a choisi."""
    chosen = request.user.parent_profile.preferred_payment_methods
    qs = PaymentMethod.objects.filter(active=True)
    if chosen and qs.filter(kind__in=chosen).exists():
        qs = qs.filter(kind__in=chosen)
    return [{"id": m.pk, "kind": m.kind, "label": m.label, "account_number": m.account_number,
             "beneficiary_name": m.beneficiary_name,
             "steps": [s.strip() for s in m.instructions.splitlines() if s.strip()]} for m in qs]


@router.get("/invoices", response=list[InvoiceOut], auth=parent_only)
def invoices(request):
    return [invoice_out(i) for i in Invoice.objects.filter(parent__user=request.user).exclude(status="cancelled")
            .prefetch_related("lines")[:24]]


@router.post("/invoices/{invoice_id}/extension", response=InvoiceOut, auth=parent_only)
def extension(request, invoice_id: int, data: ExtensionIn):
    return invoice_out(services.request_extension(parent_user=request.user, invoice=_own(request, invoice_id),
                                                  days=data.days))


@router.post("/invoices/{invoice_id}/proofs", response={201: InvoiceOut}, auth=parent_only)
def submit_proof(request, invoice_id: int, method_id: Form[int], amount: Form[int], file: File[UploadedFile],
                 transaction_ref: Form[str] = ""):
    inv = _own(request, invoice_id)
    services.submit_proof(parent_user=request.user, invoice=inv, method_id=method_id, amount=amount,
                          transaction_ref=transaction_ref, uploaded=file)
    return Status(201, invoice_out(inv))


@router.get("/invoices/{invoice_id}/receipt", auth=parent_only)
def receipt(request, invoice_id: int):
    inv = _own(request, invoice_id)
    if not inv.receipt:
        raise HttpError(404, "Reçu disponible après validation du paiement.")
    return FileResponse(inv.receipt.open("rb"), filename=f"{inv.number}.pdf", content_type="application/pdf")


class CreditOut(Schema):
    date: str
    amount: int
    memo: str


class PayoutOut(Schema):
    date: str
    amount: int
    method: str


class BalanceOut(Schema):
    balance: int
    credits: list[CreditOut]
    payouts: list[PayoutOut]


class OverdueOut(Schema):
    family: str
    learners: list[str]
    period: str
    due: str
    days_late: int


@router.get("/tutor/balance", response=BalanceOut, auth=tutor_only)
def tutor_balance_view(request):
    tutor = request.user.tutor_profile
    credits = LedgerEntry.objects.filter(tutor=tutor, kind=LedgerEntry.Kind.TUTOR_CREDIT)[:50]
    payouts = TutorPayout.objects.filter(tutor=tutor)[:24]
    return {"balance": tutor_balance(tutor),
            "credits": [{"date": c.occurred_at.isoformat(), "amount": c.amount, "memo": c.memo} for c in credits],
            "payouts": [{"date": p.paid_at.isoformat(), "amount": p.amount, "method": p.method} for p in payouts]}


@router.get("/tutor/overdue-families", response=list[OverdueOut], auth=tutor_only)
def tutor_overdue(request):
    """Familles en retard parmi les élèves du tuteur, pour qu'il le rappelle à domicile (sans montant)."""
    return services.overdue_families_for(request.user.tutor_profile)
