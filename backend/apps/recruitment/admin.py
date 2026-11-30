from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html

from . import services
from .models import TutorDocument, TutorReview, TutorSkill, TutorVetting


def document_link(doc: TutorDocument) -> str:
    if not doc.pk:
        return "—"
    return format_html('<a href="{}" target="_blank" rel="noopener">Ouvrir {}</a>',
                       reverse("admin-tutor-document", args=[doc.pk]), doc.original_name)


class VettingInline(admin.StackedInline):
    model = TutorVetting
    can_delete = False
    extra = 0
    readonly_fields = ("applied_at", "decided_at", "rejection_reason", "probation_until")
    fields = ("highest_diploma", "field_of_study", "experience_years", "current_occupation", "motivation",
              "applied_at", "decided_at", "probation_until", "rejection_reason")


class DocumentInline(admin.TabularInline):
    model = TutorDocument
    extra = 0
    can_delete = False
    fields = ("kind", "link", "uploaded_at", "status", "review_note")
    readonly_fields = fields

    @admin.display(description="fichier")
    def link(self, obj):
        return document_link(obj)

    def has_add_permission(self, request, obj=None):
        return False


class SkillInline(admin.TabularInline):
    model = TutorSkill
    extra = 0
    fields = ("subject", "cycle", "validated")


class ReviewInline(admin.StackedInline):
    model = TutorReview
    extra = 0
    fields = ("kind", "score", "passed", "notes", "reviewer", "created_at")
    readonly_fields = ("reviewer", "created_at")


RECRUITMENT_INLINES = [VettingInline, DocumentInline, SkillInline, ReviewInline]


def save_recruitment_formset(request, formset):
    """Trace qui valide une compétence et qui mène un entretien."""
    from apps.audit import services as audit

    instances = formset.save(commit=False)
    for obj in instances:
        if isinstance(obj, TutorReview) and obj.reviewer_id is None:
            obj.reviewer = request.user
        if isinstance(obj, TutorSkill) and obj.validated and obj.validated_by_id is None:
            obj.validated_by = request.user
            obj.save()
            audit.log(audit.SKILL_VALIDATED, actor=request.user, target=obj, request=request)
            continue
        obj.save()
    for obj in formset.deleted_objects:
        obj.delete()
    formset.save_m2m()


@admin.register(TutorDocument)
class TutorDocumentAdmin(admin.ModelAdmin):
    list_display = ("tutor", "kind", "link", "uploaded_at", "status", "review_note")
    list_filter = ("status", "kind")
    search_fields = ("tutor__user__first_name", "tutor__user__last_name", "tutor__user__phone")
    readonly_fields = ("tutor", "kind", "link", "original_name", "uploaded_at", "status",
                       "reviewed_by", "reviewed_at")
    exclude = ("file",)
    actions = ["accept_action", "reject_action"]

    @admin.display(description="fichier")
    def link(self, obj):
        return document_link(obj)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Accepter les pièces")
    def accept_action(self, request, queryset):
        for doc in queryset:
            services.review_document(actor=request.user, document=doc, accepted=True, request=request)
        self.message_user(request, "Pièces acceptées.", messages.SUCCESS)

    @admin.action(description="Refuser les pièces (illisible, non conforme…)")
    def reject_action(self, request, queryset):
        for doc in queryset:
            services.review_document(actor=request.user, document=doc, accepted=False,
                                     note="Refusée : merci d'envoyer une pièce lisible et conforme.", request=request)
        self.message_user(request, "Pièces refusées : le tuteur le voit dans son espace.", messages.WARNING)
