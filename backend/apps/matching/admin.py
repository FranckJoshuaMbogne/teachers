from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render

from . import services
from .models import Assignment, MatchingSettings


class EndForm(forms.Form):
    reason = forms.CharField(label="Motif (changement de tuteur, fin des cours…)", max_length=200)


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    search_help_text = "Nom de l'élève, matricule ou nom du tuteur"
    list_display = ("learner", "subject", "tutor", "monthly_amount_xaf", "share_percent", "active", "match_score",
                    "staffing_link")
    list_editable = ("monthly_amount_xaf", "share_percent")
    list_filter = ("active", "subject")
    search_fields = ("learner__first_name", "learner__last_name", "learner__user__matricule",
                     "tutor__user__first_name", "tutor__user__last_name")
    fields = ("learner", "subject", "tutor", "staffing_link", "monthly_amount_xaf", "share_percent", "active", "match_score",
              "created_by", "created_at", "ended_at", "end_reason")
    readonly_fields = ("learner", "subject", "tutor", "staffing_link", "active", "match_score", "created_by",
                       "created_at", "ended_at", "end_reason")
    actions = ["end_action"]

    def has_add_permission(self, request):
        return False  # affectation depuis la fiche élève → « Tuteurs recommandés »

    @admin.display(description="remplacement / changement")
    def staffing_link(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html

        if not obj.active:
            return "—"
        return format_html('<a href="{}">Remplacer · changer →</a>', reverse("admin-assignment-staffing", args=[obj.pk]))

    @admin.action(description="Mettre fin à l'affectation (séances à venir annulées)")
    def end_action(self, request, queryset):
        if "apply" in request.POST:
            form = EndForm(request.POST)
            if form.is_valid():
                for a in queryset.filter(active=True):
                    services.end_assignment(actor=request.user, assignment=a, reason=form.cleaned_data["reason"],
                                            request=request)
                self.message_user(request, "Affectations terminées.", messages.SUCCESS)
                return redirect(request.get_full_path())
        else:
            form = EndForm()
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": "Mettre fin à des affectations", "objects": queryset,
            "form": form, "action": "end_action",
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)})


@admin.register(MatchingSettings)
class MatchingSettingsAdmin(admin.ModelAdmin):
    list_display = ("__str__", "w_subject", "w_experience", "w_reviews", "w_proximity", "w_availability", "w_load")

    def has_add_permission(self, request):
        return not MatchingSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False
