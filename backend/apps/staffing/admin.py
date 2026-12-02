from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html

from . import services
from .models import LearnerAbsence, Replacement, TutorAbsence


@admin.register(TutorAbsence)
class TutorAbsenceAdmin(admin.ModelAdmin):
    list_display = ("tutor", "start_date", "end_date", "kind", "status", "impact", "handle_link")
    list_filter = ("status", "kind")
    search_fields = ("tutor__user__first_name", "tutor__user__last_name")
    readonly_fields = ("tutor", "start_date", "end_date", "kind", "reason", "status", "decided_by", "decided_at",
                       "decision_note", "created_at", "handle_link")

    @admin.display(description="séances concernées")
    def impact(self, obj):
        n = services.impacted_sessions(obj).count()
        uncovered = services.impacted_sessions(obj).filter(substitute__isnull=True).count()
        return f"{n} ({uncovered} à couvrir)" if n else "0"

    @admin.display(description="")
    def handle_link(self, obj):
        return format_html('<a class="button" href="{}">Traiter : remplaçants / annulations →</a>',
                           reverse("admin-absence-handle", args=[obj.pk]))

    def has_add_permission(self, request):
        return False


@admin.register(Replacement)
class ReplacementAdmin(admin.ModelAdmin):
    list_display = ("assignment", "substitute", "start_date", "end_date", "reason", "active")
    list_filter = ("active",)
    readonly_fields = ("assignment", "substitute", "start_date", "end_date", "reason", "absence", "created_by", "created_at")
    actions = ["end_action"]

    @admin.action(description="Mettre fin au remplacement (séances à venir rendues au titulaire)")
    def end_action(self, request, queryset):
        for r in queryset.filter(active=True):
            services.end_replacement(actor=request.user, replacement=r)
        self.message_user(request, "Remplacement(s) terminé(s).", messages.SUCCESS)

    def has_add_permission(self, request):
        return False  # depuis l'emploi du temps ou la fiche d'affectation


@admin.register(LearnerAbsence)
class LearnerAbsenceAdmin(admin.ModelAdmin):
    list_display = ("learner", "start_date", "end_date", "reason", "cancelled_sessions", "created_at")
    readonly_fields = [f.name for f in LearnerAbsence._meta.fields]

    def has_add_permission(self, request):
        return False
