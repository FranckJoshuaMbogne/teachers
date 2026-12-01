from django.contrib import admin

from .models import HomeAssessment


@admin.register(HomeAssessment)
class HomeAssessmentAdmin(admin.ModelAdmin):
    list_display = ("assignment", "scheduled_for", "status", "score", "max_score", "graded_at")
    list_filter = ("status",)
    search_fields = ("assignment__learner__first_name", "assignment__tutor__user__last_name")
    readonly_fields = [f.name for f in HomeAssessment._meta.fields]
