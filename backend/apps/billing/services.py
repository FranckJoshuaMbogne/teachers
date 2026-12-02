import hashlib
from datetime import date, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.audit import services as audit
from apps.finance.models import LedgerEntry
from apps.matching.models import Assignment
from apps.notifications.services import notify
from apps.profiles.models import ParentProfile
from apps.recruitment.services import ALLOWED_UPLOADS
from apps.support.services import notify_staff

from .models import Invoice, InvoiceLine, PaymentMethod, PaymentProof, due_date_for, last_day


class BillingError(Exception):
    pass


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " FCFA"


# --- Factures ---------------------------------------------------------------

@transaction.atomic
def generate_invoices(today: date | None = None) -> int:
    """Une facture par parent validé et actif, pour le mois en cours, avec une ligne par affectation."""
    today = today or timezone.localdate()
    period = today.replace(day=1)
    created = 0
    parents = ParentProfile.objects.filter(validation_status="validated", user__status="active").exclude(
        invoices__period=period)
    for parent in parents:
        lines = list(Assignment.objects.filter(learner__parent=parent, active=True, monthly_amount_xaf__gt=0)
                     .select_related("learner", "subject", "tutor__user"))
        if not lines:
            continue
        seq = Invoice.objects.filter(period=period).count() + 1
        inv = Invoice.objects.create(
            parent=parent, period=period, number=f"TCH-{period:%Y-%m}-{seq:04d}",
            base_amount=sum(a.monthly_amount_xaf for a in lines), due_date=due_date_for(period))
        InvoiceLine.objects.bulk_create([InvoiceLine(
            invoice=inv, assignment=a, amount=a.monthly_amount_xaf,
            label=f"{a.learner.first_name} · {a.subject.name} · {a.tutor.user.get_full_name()}") for a in lines])
        created += 1
    return created


def _reminder_key(inv: Invoice, today: date) -> str | None:
    if today == inv.period.replace(day=25):
        return "j25"
    if today == last_day(inv.period):
        return "fin_mois"
    if today == inv.due_date:
        return "echeance"
    if inv.extension_days and today == inv.effective_due - timedelta(days=1):
        return "veille_derogation"
    return None


def send_reminders(today: date | None = None) -> int:
    """Rappels le 25, le dernier jour du mois et le 5 (date limite) ; veille de fin de dérogation."""
    today = today or timezone.localdate()
    sent = 0
    for inv in Invoice.objects.filter(status=Invoice.Status.OPEN).select_related("parent__user"):
        key = _reminder_key(inv, today)
        if key is None or key in inv.reminders_sent:
            continue
        when = "aujourd'hui" if today == inv.effective_due else f"le {inv.effective_due:%d/%m/%Y}"
        notify(inv.parent.user, "PAYMENT_REMINDER", f"Paiement de {inv.period_label()}",
               f"Montant : {fmt(inv.remaining)}. Date limite : {when}. Payez depuis l'onglet Paiements et "
               "envoyez la capture d'écran. Besoin de plus de temps ? Demandez une dérogation.",
               url="/parent/paiements", critical=True)
        inv.reminders_sent = [*inv.reminders_sent, key]
        inv.save(update_fields=["reminders_sent"])
        sent += 1
    return sent


@transaction.atomic
def apply_penalties(today: date | None = None) -> int:
    """Après la date limite (ou la fin de la dérogation) : amende de 25 %, sauf cas exceptionnel."""
    today = today or timezone.localdate()
    count = 0
    for inv in Invoice.objects.select_for_update().filter(status=Invoice.Status.OPEN, penalty_applied_at__isnull=True,
                                                          penalty_waived=False):
        if not inv.is_overdue(today):
            continue
        inv.penalty_amount = round(inv.base_amount * settings.PENALTY_RATE_PERCENT / 100)
        inv.penalty_applied_at = timezone.now()
        inv.save(update_fields=["penalty_amount", "penalty_applied_at"])
        audit.log("invoice_penalty", target=inv, metadata={"amount": inv.penalty_amount})
        notify(inv.parent.user, "PAYMENT_PENALTY", "Paiement en retard",
               f"Le paiement de {inv.period_label()} n'est pas arrivé à temps : une amende de "
               f"{settings.PENALTY_RATE_PERCENT} % ({fmt(inv.penalty_amount)}) s'applique. Reste à payer : "
               f"{fmt(inv.remaining)}.", url="/parent/paiements", critical=True)
        tutors = {line.assignment.tutor.user for line in inv.lines.select_related("assignment__tutor__user")}
        for t in tutors:
            notify(t, "PARENT_OVERDUE", "Paiement en attente",
                   f"La famille {inv.parent.user.last_name} n'a pas encore payé {inv.period_label()}. "
                   "Rappelez-le lors de votre prochaine séance.", url="/tuteur")
        count += 1
    return count


@transaction.atomic
def request_extension(*, parent_user, invoice: Invoice, days: int) -> Invoice:
    inv = Invoice.objects.select_for_update().get(pk=invoice.pk)
    if inv.parent.user_id != parent_user.pk:
        raise BillingError("Facture introuvable.")
    if days not in settings.DEROGATION_OPTIONS:
        raise BillingError("Dérogation possible : 5, 10 ou 15 jours.")
    if inv.status != Invoice.Status.OPEN:
        raise BillingError("Cette facture est déjà réglée.")
    if inv.extension_days:
        raise BillingError("Une dérogation a déjà été accordée pour ce mois.")
    if timezone.localdate() > inv.due_date:
        raise BillingError("La dérogation se demande avant la date limite du 5.")
    inv.extension_days, inv.extension_requested_at = days, timezone.now()
    inv.save(update_fields=["extension_days", "extension_requested_at"])
    audit.log("invoice_extension", actor=parent_user, target=inv, metadata={"days": days})
    transaction.on_commit(lambda: notify_staff(
        "Dérogation de paiement", f"{parent_user.get_full_name()} : +{days} jours pour {inv.period_label()}.",
        url=f"/admin/billing/invoice/{inv.pk}/change/"))
    return inv


@transaction.atomic
def waive_penalty(*, actor, invoice: Invoice, reason: str) -> Invoice:
    if not reason.strip():
        raise BillingError("Le motif du cas exceptionnel est obligatoire.")
    invoice.penalty_waived, invoice.waiver_reason = True, reason.strip()[:300]
    invoice.save(update_fields=["penalty_waived", "waiver_reason"])
    audit.log("invoice_penalty_waived", actor=actor, target=invoice, reason=reason)
    _settle_if_paid(invoice, actor)
    return invoice


# --- Preuves de paiement ---------------------------------------------------

@transaction.atomic
def submit_proof(*, parent_user, invoice: Invoice, method_id: int, amount: int, transaction_ref: str,
                 uploaded) -> PaymentProof:
    if invoice.parent.user_id != parent_user.pk:
        raise BillingError("Facture introuvable.")
    if invoice.status != Invoice.Status.OPEN:
        raise BillingError("Cette facture est déjà réglée.")
    method = PaymentMethod.objects.filter(pk=method_id, active=True).first()
    if method is None:
        raise BillingError("Moyen de paiement inconnu.")
    if amount <= 0:
        raise BillingError("Indiquez le montant envoyé.")
    name = uploaded.name or "capture"
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_UPLOADS:
        raise BillingError("Envoyez une capture d'écran (JPG, PNG) ou un PDF.")
    if uploaded.size > settings.UPLOAD_MAX_BYTES:
        raise BillingError("Fichier trop lourd (10 Mo maximum).")
    content = uploaded.read()
    if not content.startswith(ALLOWED_UPLOADS[ext]):
        raise BillingError("Le contenu du fichier ne correspond pas à son format.")
    digest = hashlib.sha256(content).hexdigest()
    if PaymentProof.objects.filter(sha256=digest).exclude(status=PaymentProof.Status.REJECTED).exists():
        raise BillingError("Cette capture a déjà été envoyée.")
    ref = transaction_ref.strip()
    if ref and PaymentProof.objects.filter(transaction_ref__iexact=ref, status=PaymentProof.Status.APPROVED).exists():
        raise BillingError("Cet ID de transaction a déjà été utilisé.")
    proof = PaymentProof(invoice=invoice, method=method, amount_declared=amount, transaction_ref=ref, sha256=digest)
    proof.screenshot.save(f"{invoice.number}-{digest[:12]}{ext}", ContentFile(content), save=False)
    proof.save()
    transaction.on_commit(lambda: notify_staff(
        "Preuve de paiement à vérifier",
        f"{parent_user.get_full_name()} · {invoice.period_label()} · {fmt(amount)} via {method.label}",
        url=f"/admin/billing/paymentproof/{proof.pk}/change/"))
    return proof


def _allocate_credits(invoice: Invoice, base_part: int, actor) -> list[tuple]:
    """Crédit tuteur = part du mois réglée × poids de la ligne × pourcentage de l'affectation."""
    credits = []
    if base_part <= 0 or invoice.base_amount <= 0:
        return credits
    for line in invoice.lines.select_related("assignment__tutor__user", "assignment__learner"):
        a = line.assignment
        share = float(a.effective_share_percent)
        amount = round(base_part * line.amount / invoice.base_amount * share / 100)
        if amount <= 0:
            continue
        # Remplacements : la part tuteur du mois est répartie au prorata des séances assurées par chacun.
        split = _sessions_split(a, invoice.period)
        total_sessions = sum(split.values())
        allocated = 0
        for i, (tutor, n) in enumerate(split.items() if total_sessions else [(a.tutor, 1)]):
            part = amount - allocated if i == len(split) - 1 or not total_sessions else round(amount * n / total_sessions)
            allocated += part
            if part <= 0:
                continue
            note = "" if tutor == a.tutor else f" · remplacement ({n} séance{'s' if n > 1 else ''})"
            LedgerEntry.objects.create(kind=LedgerEntry.Kind.TUTOR_CREDIT, amount=part, occurred_at=timezone.now(),
                                       tutor=tutor, assignment=a, invoice=invoice, parent=invoice.parent,
                                       memo=f"{a.learner.first_name} · {invoice.period_label()} · {share:g} %{note}"[:200],
                                       metadata={"share_percent": share, "sessions": n if total_sessions else None},
                                       created_by=actor)
            credits.append((tutor, part, a.learner.first_name))
    return credits


def _sessions_split(assignment, period) -> dict:
    """{tuteur: nombre de séances assurées} sur le mois facturé (titulaire et remplaçants)."""
    from datetime import datetime, time

    from apps.scheduling.models import LOCAL_TZ, Session

    start = datetime.combine(period, time.min, tzinfo=LOCAL_TZ)
    end = datetime.combine((period + timedelta(days=32)).replace(day=1), time.min, tzinfo=LOCAL_TZ)
    counts: dict = {}
    for s in Session.objects.filter(assignment=assignment, scheduled_start__gte=start, scheduled_start__lt=end,
                                    status__in=("completed", "confirmed")).select_related("substitute"):
        t = s.substitute or assignment.tutor
        counts[t] = counts.get(t, 0) + 1
    # Titulaire en premier ; le dernier de la liste reçoit le reste de l'arrondi.
    return dict(sorted(counts.items(), key=lambda kv: kv[0] != assignment.tutor))


def _allocate_penalty_share(invoice: Invoice, penalty_part: int, actor) -> list[tuple]:
    """Part de l'amende reversée aux tuteurs (0 % par défaut, réglage PENALTY_TUTOR_SHARE_PERCENT)."""
    share_total = round(penalty_part * settings.PENALTY_TUTOR_SHARE_PERCENT / 100)
    credits = []
    for line in invoice.lines.select_related("assignment__tutor__user", "assignment__learner"):
        amount = round(share_total * line.amount / invoice.base_amount)
        if amount > 0:
            LedgerEntry.objects.create(kind=LedgerEntry.Kind.TUTOR_CREDIT, amount=amount, occurred_at=timezone.now(),
                                       tutor=line.assignment.tutor, assignment=line.assignment, invoice=invoice,
                                       parent=invoice.parent, memo=f"Part d'amende · {invoice.period_label()}",
                                       created_by=actor)
            credits.append((line.assignment.tutor, amount, line.assignment.learner.first_name))
    return credits


def _settle_if_paid(invoice: Invoice, actor) -> bool:
    if invoice.status == Invoice.Status.OPEN and invoice.amount_paid >= invoice.total_due:
        invoice.status, invoice.paid_at = Invoice.Status.PAID, timezone.now()
        invoice.save(update_fields=["status", "paid_at"])
        from .receipts import build_receipt

        invoice.receipt.save(f"{invoice.number}.pdf", ContentFile(build_receipt(invoice)), save=True)
        notify(invoice.parent.user, "PAYMENT_CONFIRMED", "Paiement validé",
               f"Votre paiement de {invoice.period_label()} est validé. Le reçu {invoice.number} est disponible.",
               url="/parent/paiements", critical=True)
        return True
    return False


@transaction.atomic
def approve_proof(*, actor, proof: PaymentProof, amount_received: int | None = None, request=None) -> PaymentProof:
    proof = PaymentProof.objects.select_for_update().get(pk=proof.pk)
    if proof.status != PaymentProof.Status.SUBMITTED:
        raise BillingError("Cette preuve a déjà été traitée.")
    received = amount_received if amount_received is not None else proof.amount_declared
    if received <= 0:
        raise BillingError("Montant reçu invalide.")
    if proof.transaction_ref and PaymentProof.objects.filter(
            transaction_ref__iexact=proof.transaction_ref, status=PaymentProof.Status.APPROVED).exists():
        raise BillingError("Cet ID de transaction a déjà été validé sur une autre preuve.")
    inv = Invoice.objects.select_for_update().get(pk=proof.invoice_id)
    base_part = min(received, max(inv.base_amount - inv.base_paid, 0))
    penalty_part = received - base_part
    proof.status, proof.amount_received = PaymentProof.Status.APPROVED, received
    proof.reviewed_by, proof.reviewed_at = actor, timezone.now()
    proof.save()
    inv.amount_paid += received
    inv.base_paid += base_part
    inv.save(update_fields=["amount_paid", "base_paid"])
    LedgerEntry.objects.create(kind=LedgerEntry.Kind.PAYMENT, amount=received, occurred_at=timezone.now(),
                               parent=inv.parent, invoice=inv, memo=f"{inv.number} · {proof.method.label}",
                               metadata={"proof_id": proof.pk, "base_part": base_part, "penalty_part": penalty_part,
                                         "transaction_ref": proof.transaction_ref}, created_by=actor)
    credits = _allocate_credits(inv, base_part, actor)
    if penalty_part and settings.PENALTY_TUTOR_SHARE_PERCENT:
        credits += _allocate_penalty_share(inv, penalty_part, actor)
    audit.log("payment_approved", actor=actor, target=proof, request=request,
              metadata={"received": received, "base_part": base_part, "penalty_part": penalty_part})
    for tutor, amount, first_name in credits:
        notify(tutor.user, "TUTOR_CREDITED", "Votre compte est crédité",
               f"+{fmt(amount)} pour {first_name} ({inv.period_label()}).", url="/tuteur/solde")
    if not _settle_if_paid(inv, actor):
        notify(inv.parent.user, "PAYMENT_PARTIAL", "Paiement reçu",
               f"{fmt(received)} reçus pour {inv.period_label()}. Reste à payer : {fmt(inv.remaining)}.",
               url="/parent/paiements", critical=True)
    return proof


@transaction.atomic
def reject_proof(*, actor, proof: PaymentProof, reason: str, request=None) -> PaymentProof:
    if proof.status != PaymentProof.Status.SUBMITTED:
        raise BillingError("Cette preuve a déjà été traitée.")
    if not reason.strip():
        raise BillingError("Le motif du refus est obligatoire.")
    proof.status, proof.rejection_reason = PaymentProof.Status.REJECTED, reason.strip()[:300]
    proof.reviewed_by, proof.reviewed_at = actor, timezone.now()
    proof.save()
    audit.log("payment_rejected", actor=actor, target=proof, reason=reason, request=request)
    notify(proof.invoice.parent.user, "PAYMENT_REJECTED", "Paiement non validé",
           f"Votre preuve pour {proof.invoice.period_label()} n'a pas été validée : {proof.rejection_reason}",
           url="/parent/paiements", critical=True)
    return proof


def overdue_families_for(tutor) -> list[dict]:
    today = timezone.localdate()
    out = {}
    for inv in Invoice.objects.filter(status=Invoice.Status.OPEN, lines__assignment__tutor=tutor).distinct() \
            .select_related("parent__user"):
        if not inv.is_overdue(today):
            continue
        learners = sorted({ln.assignment.learner.first_name for ln in inv.lines.select_related("assignment__learner")
                           if ln.assignment.tutor_id == tutor.pk})
        out[inv.pk] = {"family": inv.parent.user.last_name, "learners": learners, "period": inv.period_label(),
                       "due": inv.effective_due.isoformat(), "days_late": (today - inv.effective_due).days}
    return sorted(out.values(), key=lambda r: -r["days_late"])
