from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render

from . import services
from .models import Ticket


class ResolveForm(forms.Form):
    resolution = forms.CharField(label="Réponse envoyée à l'auteur", widget=forms.Textarea(attrs={"rows": 3}))


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("pk", "created_at", "category", "subject", "created_by", "session", "status")
    list_filter = ("status", "category")
    search_fields = ("subject", "description", "created_by__first_name", "created_by__last_name")
    readonly_fields = ("created_by", "session", "category", "subject", "description", "created_at",
                       "resolved_by", "resolved_at")
    actions = ["resolve_action"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Résoudre (réponse envoyée à l'auteur)")
    def resolve_action(self, request, queryset):
        if "apply" in request.POST:
            form = ResolveForm(request.POST)
            if form.is_valid():
                for t in queryset.exclude(status="resolved"):
                    services.resolve(actor=request.user, ticket=t, resolution=form.cleaned_data["resolution"])
                self.message_user(request, "Tickets résolus.", messages.SUCCESS)
                return redirect(request.get_full_path())
        else:
            form = ResolveForm()
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": "Résoudre des tickets", "objects": queryset,
            "form": form, "action": "resolve_action",
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)})
