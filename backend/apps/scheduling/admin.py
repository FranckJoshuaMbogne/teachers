from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render
from django.utils import timezone

from apps.core import events
from apps.tracking.models import SessionReport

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


class CloseForm(forms.Form):
    actual_end = forms.DateTimeField(label="Heure de fin réelle (vérifiée auprès de la famille)",
                                     widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))
    reason = forms.CharField(label="Motif / justification", max_length=300)


class ReportInline(admin.StackedInline):
    model = SessionReport
    can_delete = False
    extra = 0
    readonly_fields = ("chapters", "exercises", "participation", "homework", "recommendation", "submitted_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("scheduled_start", "assignment", "substitute", "mode", "status", "actual_start", "actual_end",
                    "duration", "deferred_validation", "late_cancellation")
    list_filter = ("status", "mode", "deferred_validation", "late_cancellation",
                   ("scheduled_start", admin.DateFieldListFilter))
    search_fields = ("assignment__learner__first_name", "assignment__learner__last_name",
                     "assignment__tutor__user__last_name")
    date_hierarchy = "scheduled_start"
    readonly_fields = [f.name for f in Session._meta.fields if f.name not in ("meeting_url", "start_code")]
    exclude = ("start_code",)  # le code reste entre l'élève et sa famille
    inlines = [ReportInline]
    actions = ["cancel_action", "close_action"]

    @admin.display(description="durée (min)")
    def duration(self, obj):
        return obj.duration_minutes

    def save_model(self, request, obj, form, change):
        from apps.tracking import services as tracking

        if change and "meeting_url" in form.changed_data and obj.meeting_url:
            try:
                tracking.set_meeting_url(actor=request.user, session=obj, url=obj.meeting_url)
            except tracking.TrackingError as exc:
                self.message_user(request, str(exc), messages.ERROR)
            return
        super().save_model(request, obj, form, change)

    @admin.action(description="Clôturer une séance oubliée (heure de fin et motif)")
    def close_action(self, request, queryset):
        from apps.tracking import services as tracking

        if "apply" in request.POST:
            form = CloseForm(request.POST)
            if form.is_valid():
                end = form.cleaned_data["actual_end"]
                for s in queryset:
                    try:
                        tracking.admin_close(actor=request.user, session=s, actual_end=end,
                                             reason=form.cleaned_data["reason"])
                    except tracking.TrackingError as exc:
                        self.message_user(request, f"{s} : {exc}", messages.WARNING)
                return redirect(request.get_full_path())
        else:
            form = CloseForm()
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": "Clôturer des séances", "objects": queryset,
            "form": form, "action": "close_action",
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME)})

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
