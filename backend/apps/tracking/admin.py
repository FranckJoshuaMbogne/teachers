from django.contrib import admin

from .models import SessionReport


@admin.register(SessionReport)
class SessionReportAdmin(admin.ModelAdmin):
    list_display = ("session", "participation", "submitted_at")
    search_fields = ("session__assignment__learner__first_name", "session__assignment__tutor__user__last_name")
    readonly_fields = [f.name for f in SessionReport._meta.fields]

    def has_add_permission(self, request):
        return False
