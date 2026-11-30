from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.core import events

from . import services
from .models import Session, TutorAvailability, WeeklySlot


@admin.register(TutorAvailability)
class TutorAvailabilityAdmin(admin.ModelAdmin):
    list_display = ("tutor", "weekday", "start_time", "end_time")
    list_filter = ("weekday",)
    search_fields = ("tutor__user__first_name", "tutor__user__last_name")


@admin.register(WeeklySlot)
class WeeklySlotAdmin(admin.ModelAdmin):
    list_display = ("assignment", "weekday", "start_time", "duration_minutes", "starts_on", "ends_on", "active")
    list_filter = ("weekday", "active")
    search_fields = ("assignment__learner__first_name", "assignment__learner__last_name",
                     "assignment__tutor__user__last_name")
    autocomplete_fields = ("assignment",)
    readonly_fields = ("created_by", "created_at")

    def save_model(self, request, obj, form, change):
        creating = obj.pk is None
        if creating:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        n = services.generate_for_slot(obj)
        if creating:
            events.publish(events.SCHEDULE_CREATED, {"slot_id": obj.pk})
        if not obj.active:
            obj.sessions.filter(status="planned", scheduled_start__gt=timezone.now()).update(
                status="cancelled", cancel_reason="Créneau supprimé par l'administration",
                cancelled_by=request.user, cancelled_at=timezone.now())
        self.message_user(request, f"{n} séance(s) générée(s). Famille et tuteur sont prévenus.", messages.SUCCESS)


class CancelForm(forms.Form):
    reason = forms.CharField(label="Motif", max_length=300)


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("scheduled_start", "assignment", "status", "late_cancellation", "cancel_reason")
    list_filter = ("status", "late_cancellation", ("scheduled_start", admin.DateFieldListFilter))
    search_fields = ("assignment__learner__first_name", "assignment__learner__last_name",
                     "assignment__tutor__user__last_name")
    date_hierarchy = "scheduled_start"
    readonly_fields = [f.name for f in Session._meta.fields]
    actions = ["cancel_action"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Annuler les séances")
    def cancel_action(self, request, queryset):
        if "apply" in request.POST:
            form = CancelForm(request.POST)
            if form.is_valid():
                for s in queryset:
                    try:
                        services.cancel_session(actor=request.user, session=s, reason=form.cleaned_data["reason"],
                                                request=request)
                    except services.SchedulingError as exc:
                        self.message_user(request, f"{s} : {exc}", messages.WARNING)
                return redirect(request.get_full_path())
        else:
            form = CancelForm()
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": "Annuler des séances", "objects": queryset,
            "form": form, "action": "cancel_action",
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)})
