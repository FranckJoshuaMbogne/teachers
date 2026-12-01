"""M19 Paiements manuels (sans processeur intégré).

Le parent paie par Orange Money, MTN MoMo ou Wave vers les numéros affichés, puis
envoie la capture d'écran. L'admin vérifie et valide : la facture passe « payée »,
le reçu PDF est émis et chaque tuteur est crédité de sa part.
"""
import calendar
from datetime import date, timedelta

from django.conf import settings
from django.db import models

from apps.recruitment.models import get_private_storage


class PaymentMethod(models.Model):
    class Kind(models.TextChoices):
        ORANGE_MONEY = "orange_money", "Orange Money"
        MTN_MOMO = "mtn_momo", "MTN Mobile Money"
        WAVE = "wave", "Wave"
        OTHER = "other", "Autre"

    kind = models.CharField(max_length=16, choices=Kind.choices)
    label = models.CharField("nom affiché", max_length=60)
    account_number = models.CharField("numéro de réception", max_length=30)
    beneficiary_name = models.CharField("nom du bénéficiaire", max_length=80)
    instructions = models.TextField("étapes pour payer", help_text="Une étape par ligne, affichées dans la fenêtre « Payer ».")
    active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "label"]
        verbose_name = "moyen de paiement"
        verbose_name_plural = "moyens de paiement"

    def __str__(self) -> str:
        return f"{self.label} · {self.account_number}"


def due_date_for(period: date) -> date:
    """Le mois M se paie au plus tard le 5 du mois M+1."""
    nxt = date(period.year + (period.month == 12), period.month % 12 + 1, 1)
    return nxt.replace(day=settings.PAYMENT_DUE_DAY)


def last_day(period: date) -> date:
    return period.replace(day=calendar.monthrange(period.year, period.month)[1])


class Invoice(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "À payer"
        PAID = "paid", "Payée"
        CANCELLED = "cancelled", "Annulée"

    parent = models.ForeignKey("profiles.ParentProfile", on_delete=models.PROTECT, related_name="invoices")
    period = models.DateField("mois", help_text="Premier jour du mois facturé.")
    number = models.CharField("numéro", max_length=24, unique=True)
    base_amount = models.PositiveIntegerField("montant du mois (FCFA)")
    penalty_amount = models.PositiveIntegerField("amende (FCFA)", default=0)
    penalty_applied_at = models.DateTimeField(null=True, blank=True)
    penalty_waived = models.BooleanField("cas exceptionnel : amende annulée", default=False)
    waiver_reason = models.CharField(max_length=300, blank=True)
    due_date = models.DateField("date limite")
    extension_days = models.PositiveSmallIntegerField("dérogation (jours)", default=0)
    extension_requested_at = models.DateTimeField(null=True, blank=True)
    amount_paid = models.PositiveIntegerField("montant reçu (FCFA)", default=0)
    base_paid = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    receipt = models.FileField(storage=get_private_storage, upload_to="receipts/", blank=True)
    reminders_sent = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-period", "parent"]
        unique_together = [("parent", "period")]
        verbose_name = "facture mensuelle"
        verbose_name_plural = "factures mensuelles"

    def __str__(self) -> str:
        return self.number

    @property
    def effective_due(self) -> date:
        return self.due_date + timedelta(days=self.extension_days)

    @property
    def penalty_due(self) -> int:
        return 0 if self.penalty_waived else self.penalty_amount

    @property
    def total_due(self) -> int:
        return self.base_amount + self.penalty_due

    @property
    def remaining(self) -> int:
        return max(self.total_due - self.amount_paid, 0) if self.status != self.Status.CANCELLED else 0

    def is_overdue(self, today: date) -> bool:
        return self.status == self.Status.OPEN and today > self.effective_due

    def period_label(self) -> str:
        months = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
                  "novembre", "décembre"]
        return f"{months[self.period.month - 1]} {self.period.year}"


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    assignment = models.ForeignKey("matching.Assignment", on_delete=models.PROTECT)
    label = models.CharField(max_length=160)
    amount = models.PositiveIntegerField()

    class Meta:
        verbose_name = "ligne"


class PaymentProof(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "À vérifier"
        APPROVED = "approved", "Validée"
        REJECTED = "rejected", "Refusée"

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="proofs")
    method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, verbose_name="moyen utilisé")
    amount_declared = models.PositiveIntegerField("montant déclaré (FCFA)")
    transaction_ref = models.CharField("ID de transaction", max_length=80, blank=True)
    screenshot = models.FileField(storage=get_private_storage, upload_to="payment_proofs/")
    sha256 = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED, db_index=True)
    amount_received = models.PositiveIntegerField("montant reçu (vérifié)", null=True, blank=True)
    rejection_reason = models.CharField(max_length=300, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "preuve de paiement"
        verbose_name_plural = "preuves de paiement"

    def __str__(self) -> str:
        return f"{self.invoice} · {self.amount_declared} FCFA · {self.get_status_display()}"
