from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit import services as audit

from .models import Expense, LedgerEntry, TutorPayout

TZ = ZoneInfo(settings.TIME_ZONE)


def tutor_balance(tutor) -> int:
    agg = lambda kind: LedgerEntry.objects.filter(tutor=tutor, kind=kind).aggregate(s=Sum("amount"))["s"] or 0  # noqa
    return agg(LedgerEntry.Kind.TUTOR_CREDIT) - agg(LedgerEntry.Kind.TUTOR_PAYOUT)


@transaction.atomic
def record_payout(*, actor, payout: TutorPayout) -> TutorPayout:
    balance = tutor_balance(payout.tutor)
    if payout.amount > balance:
        raise ValueError(f"Le versement dépasse le solde du tuteur ({balance} FCFA).")
    payout.created_by = actor
    payout.save()
    LedgerEntry.objects.create(kind=LedgerEntry.Kind.TUTOR_PAYOUT, amount=payout.amount, occurred_at=payout.paid_at,
                               tutor=payout.tutor, memo=f"Versement {payout.method} {payout.reference}".strip(),
                               created_by=actor)
    audit.log("tutor_payout", actor=actor, target=payout, metadata={"amount": payout.amount})
    return payout


@transaction.atomic
def record_expense(*, actor, expense: Expense) -> Expense:
    expense.created_by = actor
    expense.save()
    LedgerEntry.objects.create(kind=LedgerEntry.Kind.EXPENSE, amount=expense.amount,
                               occurred_at=datetime.combine(expense.date, time(12), tzinfo=TZ),
                               memo=f"{expense.get_category_display()} : {expense.memo}"[:200], created_by=actor)
    return expense


def month_bounds(year: int, month: int) -> tuple[datetime, datetime]:
    start = datetime(year, month, 1, tzinfo=TZ)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=TZ)
    return start, end


def report(year: int, month: int) -> dict:
    """Indicateurs du mois : encaissé, reversé aux tuteurs, marges, dépenses, impayés."""
    from apps.billing.models import Invoice

    start, end = month_bounds(year, month)
    period = LedgerEntry.objects.filter(occurred_at__gte=start, occurred_at__lt=end)
    total = lambda kind: period.filter(kind=kind).aggregate(s=Sum("amount"))["s"] or 0  # noqa: E731
    received, credits = total(LedgerEntry.Kind.PAYMENT), total(LedgerEntry.Kind.TUTOR_CREDIT)
    expenses, payouts = total(LedgerEntry.Kind.EXPENSE), total(LedgerEntry.Kind.TUTOR_PAYOUT)
    penalties = sum(e.metadata.get("penalty_part", 0) for e in period.filter(kind=LedgerEntry.Kind.PAYMENT))
    gross = received - credits
    invoices = Invoice.objects.filter(period=date(year, month, 1)).exclude(status="cancelled")
    billed = sum(i.total_due for i in invoices)
    unpaid = sum(i.remaining for i in invoices)
    from apps.profiles.models import TutorProfile

    balances = [{"tutor": str(t), "balance": tutor_balance(t)} for t in TutorProfile.objects.filter(
        pk__in=LedgerEntry.objects.filter(tutor__isnull=False).values("tutor")).select_related("user")]
    return {
        "year": year, "month": month, "received": received, "penalties": penalties, "tutor_credits": credits,
        "gross_margin": gross, "gross_margin_pct": round(100 * gross / received) if received else 0,
        "expenses": expenses, "net_margin": gross - expenses, "payouts": payouts,
        "billed": billed, "unpaid": unpaid, "invoices": invoices.count(),
        "paid_invoices": invoices.filter(status="paid").count(),
        "tutor_balances": sorted(balances, key=lambda b: -b["balance"]),
        "due_to_tutors": sum(b["balance"] for b in balances),
    }


def current_month() -> tuple[int, int]:
    today = timezone.localdate()
    return today.year, today.month


def monthly_trend(year: int, month: int, months: int = 12) -> list[dict]:
    """Encaissé, reversé aux tuteurs et marge nette des `months` derniers mois (jusqu'au mois choisi)."""
    out = []
    y, m = year, month
    for _ in range(months):
        start, end = month_bounds(y, m)
        period = LedgerEntry.objects.filter(occurred_at__gte=start, occurred_at__lt=end)
        tot = {k: period.filter(kind=k).aggregate(s=Sum("amount"))["s"] or 0 for k in (
            LedgerEntry.Kind.PAYMENT, LedgerEntry.Kind.TUTOR_CREDIT, LedgerEntry.Kind.EXPENSE)}
        received, credits = tot[LedgerEntry.Kind.PAYMENT], tot[LedgerEntry.Kind.TUTOR_CREDIT]
        out.append({"month": date(y, m, 1), "received": received, "credits": credits,
                    "net": received - credits - tot[LedgerEntry.Kind.EXPENSE]})
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]
