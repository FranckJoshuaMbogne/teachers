from django import forms
from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from . import services
from .models import ServiceProof, ServiceRequest, StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("__str__", "university", "program", "year", "city", "created_at")
    list_filter = ("year", "city")
    search_fields = ("user__first_name", "user__last_name", "university", "program")


class QuoteForm(forms.Form):
    amount = forms.IntegerField(label="Montant (FCFA)", min_value=1)
    note = forms.CharField(label="Détail du devis", widget=forms.Textarea, required=False)


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = ("pk", "title", "kind", "student", "status", "quote_amount_xaf", "tutor", "created_at")
    list_filter = ("status", "kind", "mode")
    search_fields = ("title", "description", "student__user__last_name")
    readonly_fields = ("student", "kind", "title", "description", "subject", "contest", "mode", "wished_by",
                       "quote_amount_xaf", "quote_note", "quoted_at", "created_at", "quote_link")
    fields = ("student", "kind", "title", "description", "subject", "contest", "mode", "wished_by", "status",
              "quote_amount_xaf", "quote_note", "quoted_at", "quote_link", "tutor", "tutor_share_percent", "created_at")
    autocomplete_fields = ()
    actions = ["mark_in_progress", "mark_done"]

    def get_urls(self):
        return [path("<int:pk>/devis/", self.admin_site.admin_view(self.quote_view), name="campus-quote")] + super().get_urls()

    @admin.display(description="devis")
    def quote_link(self, obj):
        if obj.pk and obj.status in ("new", "quoted"):
            return format_html('<a class="button" href="{}">Envoyer / modifier le devis</a>',
                               reverse("admin:campus-quote", args=[obj.pk]))
        return "—"

    def quote_view(self, request, pk):
        obj = get_object_or_404(ServiceRequest, pk=pk)
        form = QuoteForm(request.POST or None, initial={"amount": obj.quote_amount_xaf, "note": obj.quote_note})
        if request.method == "POST" and form.is_valid():
            try:
                services.quote(actor=request.user, request=obj, amount=form.cleaned_data["amount"],
                               note=form.cleaned_data["note"])
                self.message_user(request, "Devis envoyé à l'étudiant.", messages.SUCCESS)
                return redirect("admin:campus_servicerequest_change", pk)
            except services.CampusError as exc:
                form.add_error(None, str(exc))
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": f"Devis — {obj.title}", "form": form,
            "objects": [obj], "action": None, "opts": self.model._meta})

    def save_model(self, request, obj, form, change):
        tutor_changed = change and "tutor" in form.changed_data and obj.tutor_id
        status_changed = change and "status" in form.changed_data
        if tutor_changed:
            obj.save()
            services.assign_tutor(actor=request.user, request=obj, tutor=obj.tutor)
        elif status_changed and obj.status in ("in_progress", "done", "cancelled"):
            services.set_status(actor=request.user, request=obj, status=obj.status)
        else:
            super().save_model(request, obj, form, change)

    @admin.action(description="Marquer « en cours »")
    def mark_in_progress(self, request, queryset):
        for r in queryset:
            services.set_status(actor=request.user, request=r, status="in_progress")

    @admin.action(description="Marquer « terminée »")
    def mark_done(self, request, queryset):
        for r in queryset:
            services.set_status(actor=request.user, request=r, status="done")


@staff_member_required
def proof_file(request, pk: int):
    proof = get_object_or_404(ServiceProof, pk=pk)
    if not request.user.has_perm("campus.view_serviceproof"):
        raise Http404
    return FileResponse(proof.screenshot.open("rb"), filename=proof.screenshot.name.rsplit("/", 1)[-1])


@admin.register(ServiceProof)
class ServiceProofAdmin(admin.ModelAdmin):
    list_display = ("created_at", "request", "method", "amount_declared", "transaction_ref", "status", "file_link")
    list_filter = ("status", "method")
    readonly_fields = ("request", "method", "amount_declared", "transaction_ref", "file_link", "sha256", "status",
                       "reason", "reviewed_by", "created_at")
    exclude = ("screenshot",)
    actions = ["approve", "reject"]

    def get_urls(self):
        return [path("<int:pk>/fichier/", self.admin_site.admin_view(proof_file), name="campus-proof-file")] + super().get_urls()

    @admin.display(description="capture")
    def file_link(self, obj):
        return format_html('<a href="{}" target="_blank">Voir la capture</a>', reverse("admin:campus-proof-file", args=[obj.pk]))

    def has_add_permission(self, request):
        return False

    @admin.action(description="Valider le paiement (montant déclaré)")
    def approve(self, request, queryset):
        for p in queryset.filter(status="pending"):
            services.approve_proof(actor=request.user, proof=p)
        self.message_user(request, "Paiement(s) validé(s).", messages.SUCCESS)

    @admin.action(description="Refuser (capture illisible ou paiement introuvable)")
    def reject(self, request, queryset):
        for p in queryset.filter(status="pending"):
            services.reject_proof(actor=request.user, proof=p,
                                  reason="Paiement introuvable ou capture illisible. Renvoyez une capture nette.")
