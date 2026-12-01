from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("created_at", "tutor", "rating", "comment", "status", "author")
    list_filter = ("status", "rating")
    search_fields = ("comment", "tutor__user__last_name")
    readonly_fields = ("author", "assignment", "tutor", "period", "rating", "comment", "created_at")
    actions = ["publish", "hide"]

    @admin.action(description="Publier")
    def publish(self, request, queryset):
        queryset.update(status=Review.Status.PUBLISHED)

    @admin.action(description="Masquer")
    def hide(self, request, queryset):
        queryset.update(status=Review.Status.HIDDEN)
