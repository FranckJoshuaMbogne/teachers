from django.contrib import admin

from .models import LearnerAIConsent, StudyQuestion


@admin.register(LearnerAIConsent)
class LearnerAIConsentAdmin(admin.ModelAdmin):
    list_display = ("learner", "enabled", "changed_by", "changed_at")
    list_filter = ("enabled",)
    readonly_fields = ("learner", "enabled", "changed_by", "changed_at")


@admin.register(StudyQuestion)
class StudyQuestionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "subject", "chapter", "short", "flagged_to_tutor")
    list_filter = ("flagged_to_tutor", "subject")
    search_fields = ("question", "chapter")
    readonly_fields = [f.name for f in StudyQuestion._meta.fields]

    @admin.display(description="question")
    def short(self, obj):
        return obj.question[:80]

    def has_add_permission(self, request):
        return False
