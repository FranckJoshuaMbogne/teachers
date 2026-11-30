"""M23 Finance : grand livre de tout l'argent qui entre et qui sort.

Teachers n'encaisse rien en ligne : les écritures naissent des paiements validés par
l'admin (preuve de transfert), des versements faits aux tuteurs et des dépenses saisies.
Montants en FCFA, entiers.
"""
from django.conf import settings
from django.db import models


class LedgerEntry(models.Model):
    class Kind(models.TextChoices):
        PAYMENT = "payment", "Paiement reçu d'un parent"
        TUTOR_CREDIT = "tutor_credit", "Part due au tuteur"
        TUTOR_PAYOUT = "tutor_payout", "Versement au tuteur"
        EXPENSE = "expense", "Dépense"

    kind = models.CharField(max_length=16, choices=Kind.choices, db_index=True)
    amount = models.PositiveIntegerField("montant (FCFA)")
    occurred_at = models.DateTimeField(db_index=True)
    parent = models.ForeignKey("profiles.ParentProfile", null=True, blank=True, on_delete=models.PROTECT)
    tutor = models.ForeignKey("profiles.TutorProfile", null=True, blank=True, on_delete=models.PROTECT)
    assignment = models.ForeignKey("matching.Assignment", null=True, blank=True, on_delete=models.PROTECT)
    invoice = models.ForeignKey("billing.Invoice", null=True, blank=True, on_delete=models.PROTECT)
    memo = models.CharField(max_length=200, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-occurred_at", "-pk"]
        verbose_name = "écriture"
        verbose_name_plural = "grand livre"

    def __str__(self) -> str:
        return f"{self.get_kind_display()} · {self.amount} FCFA"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Une écriture ne se modifie pas : passez une écriture de correction.")
        super().save(*args, **kwargs)


class TutorPayout(models.Model):
    tutor = models.ForeignKey("profiles.TutorProfile", on_delete=models.PROTECT, related_name="payouts")
    amount = models.PositiveIntegerField("montant versé (FCFA)")
    method = models.CharField("moyen", max_length=40, help_text="Orange Money, MTN MoMo, Wave, espèces…")
    reference = models.CharField("référence de transaction", max_length=80, blank=True)
    paid_at = models.DateTimeField("versé le")
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-paid_at"]
        verbose_name = "versement au tuteur"
        verbose_name_plural = "versements aux tuteurs"

    def __str__(self) -> str:
        return f"{self.tutor} · {self.amount} FCFA"


class Expense(models.Model):
    class Category(models.TextChoices):
        TRANSFER_FEES = "transfer_fees", "Frais de transfert (MoMo, OM, Wave)"
        MESSAGING = "messaging", "E-mails, notifications"
        HOSTING = "hosting", "Hébergement, logiciels"
        MARKETING = "marketing", "Marketing"
        STAFF = "staff", "Personnel"
        OTHER = "other", "Autre"

    date = models.DateField()
    category = models.CharField(max_length=16, choices=Category.choices)
    amount = models.PositiveIntegerField("montant (FCFA)")
    memo = models.CharField(max_length=200)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date"]
        verbose_name = "dépense"

    def __str__(self) -> str:
        return f"{self.get_category_display()} · {self.amount} FCFA"
