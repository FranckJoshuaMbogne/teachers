from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.html import format_html

from . import services
from .models import Invoice, InvoiceLine, PaymentMethod, PaymentProof


@admin.register(PaymentMethod)
class PaymentMethodAdmin(admin.ModelAdmin):
    list_display = ("label", "kind", "account_number", "beneficiary_name", "active", "order")
    list_editable = ("active", "order")


class LineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0
    can_delete = False
    readonly_fields = ("assignment", "label", "amount")

    def has_add_permission(self, request, obj=None):
        return False


def proof_link(p):
    return format_html('<a href="{}" target="_blank" rel="noopener">Voir la capture</a>',
                       reverse("admin-payment-proof", args=[p.pk])) if p.pk else "—"


class ProofInline(admin.TabularInline):
    model = PaymentProof
    extra = 0
    can_delete = False
    fields = ("created_at", "method", "amount_declared", "transaction_ref", "capture", "status", "amount_received")
    readonly_fields = fields

    @admin.display(description="capture")
    def capture(self, obj):
        return proof_link(obj)

    def has_add_permission(self, request, obj=None):
        return False


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Motif", max_length=300)


def reason_action(modeladmin, request, queryset, action, title, apply):
    if "apply" in request.POST:
        form = ReasonForm(request.POST)
        if form.is_valid():
            for obj in queryset:
                try:
                    apply(obj, form.cleaned_data["reason"])
                except services.BillingError as exc:
                    modeladmin.message_user(request, f"{obj} : {exc}", messages.WARNING)
            modeladmin.message_user(request, "Fait.", messages.SUCCESS)
            return redirect(request.get_full_path())
    else:
        form = ReasonForm()
    return render(request, "admin/reason_action.html", {
        **modeladmin.admin_site.each_context(request), "title": title, "objects": queryset, "form": form,
        "action": action, "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)})


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("number", "parent", "period", "total", "amount_paid", "status", "effective_due_display",
                    "penalty_amount", "penalty_waived", "receipt_link")
    list_filter = ("status", "period", "penalty_waived")
    search_fields = ("number", "parent__user__last_name", "parent__user__first_name", "parent__user__phone")
    readonly_fields = [f.name for f in Invoice._meta.fields]
    inlines = [LineInline, ProofInline]
    actions = ["waive_action"]

    @admin.display(description="total dû")
    def total(self, obj):
        return obj.total_due

    @admin.display(description="échéance")
    def effective_due_display(self, obj):
        return obj.effective_due

    @admin.display(description="reçu")
    def receipt_link(self, obj):
        return format_html('<a href="{}">PDF</a>', reverse("admin-receipt", args=[obj.pk])) if obj.receipt else "—"

    def has_add_permission(self, request):
        return False

    @admin.action(description="Cas exceptionnel : annuler l'amende")
    def waive_action(self, request, queryset):
        return reason_action(self, request, queryset, "waive_action", "Annuler l'amende (cas exceptionnel)",
                             lambda inv, r: services.waive_penalty(actor=request.user, invoice=inv, reason=r))


class ApproveForm(forms.Form):
    amount_received = forms.IntegerField(label="Montant effectivement reçu (FCFA)", min_value=1)


@admin.register(PaymentProof)
class PaymentProofAdmin(admin.ModelAdmin):
    list_display = ("created_at", "invoice", "parent", "method", "amount_declared", "transaction_ref", "capture",
                    "status")
    list_filter = ("status", "method")
    search_fields = ("invoice__number", "transaction_ref", "invoice__parent__user__last_name")
    readonly_fields = ("invoice", "method", "amount_declared", "transaction_ref", "capture", "status",
                       "amount_received", "rejection_reason", "reviewed_by", "reviewed_at", "created_at")
    exclude = ("screenshot", "sha256")
    actions = ["approve_action", "approve_amount_action", "reject_action"]

    @admin.display(description="parent")
    def parent(self, obj):
        return obj.invoice.parent

    @admin.display(description="capture")
    def capture(self, obj):
        return proof_link(obj)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Valider (montant déclaré reçu) → reçu PDF + crédit tuteurs")
    def approve_action(self, request, queryset):
        for proof in queryset:
            try:
                services.approve_proof(actor=request.user, proof=proof, request=request)
            except services.BillingError as exc:
                self.message_user(request, f"{proof} : {exc}", messages.WARNING)
        self.message_user(request, "Paiements validés.", messages.SUCCESS)

    @admin.action(description="Valider avec un autre montant reçu")
    def approve_amount_action(self, request, queryset):
        if "apply" in request.POST:
            form = ApproveForm(request.POST)
            if form.is_valid():
                for proof in queryset:
                    try:
                        services.approve_proof(actor=request.user, proof=proof,
                                               amount_received=form.cleaned_data["amount_received"], request=request)
                    except services.BillingError as exc:
                        self.message_user(request, f"{proof} : {exc}", messages.WARNING)
                return redirect(request.get_full_path())
        else:
            form = ApproveForm()
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": "Valider avec le montant reçu", "objects": queryset,
            "form": form, "action": "approve_amount_action",
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)})

    @admin.action(description="Refuser (motif envoyé au parent)")
    def reject_action(self, request, queryset):
        return reason_action(self, request, queryset, "reject_action", "Refuser des preuves de paiement",
                             lambda p, r: services.reject_proof(actor=request.user, proof=p, reason=r, request=request))
