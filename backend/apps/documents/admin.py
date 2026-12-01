from django.contrib import admin, messages

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "subject", "level", "uploaded_by", "library", "available_from", "created_at")
    list_filter = ("library", "kind", "subject", "level")
    search_fields = ("title", "chapter", "uploaded_by__user__last_name")
    readonly_fields = ("uploaded_by", "file", "size_bytes", "created_at")
    filter_horizontal = ("learners",)
    actions = ["approve_library", "refuse_library"]

    @admin.action(description="Ajouter à la bibliothèque (visible par la classe)")
    def approve_library(self, request, queryset):
        queryset.update(library=Document.Library.APPROVED)
        self.message_user(request, "Documents ajoutés à la bibliothèque.", messages.SUCCESS)

    @admin.action(description="Refuser pour la bibliothèque")
    def refuse_library(self, request, queryset):
        queryset.update(library=Document.Library.REFUSED)
