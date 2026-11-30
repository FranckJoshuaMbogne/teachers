from django.contrib import admin

from .models import Assignment


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ("learner", "subject", "tutor", "share_percent", "active", "created_at")
    list_filter = ("active", "subject")
    search_fields = ("learner__first_name", "learner__last_name", "learner__user__matricule",
                     "tutor__user__first_name", "tutor__user__last_name")
    autocomplete_fields = ("learner", "tutor")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
