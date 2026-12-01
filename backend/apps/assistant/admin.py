from django.contrib import admin

from .models import AssistantMessage, KnowledgeArticle


@admin.register(KnowledgeArticle)
class KnowledgeArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "audience", "active", "updated_at")
    list_filter = ("audience", "active")
    search_fields = ("title", "body", "keywords")


@admin.register(AssistantMessage)
class AssistantMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "role", "short", "escalated", "via_voice")
    list_filter = ("role", "escalated")
    search_fields = ("body", "user__last_name")
    readonly_fields = [f.name for f in AssistantMessage._meta.fields]

    @admin.display(description="message")
    def short(self, obj):
        return obj.body[:90]

    def has_add_permission(self, request):
        return False
