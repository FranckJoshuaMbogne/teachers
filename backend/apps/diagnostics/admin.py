from django import forms
from django.contrib import admin, messages

from . import services
from .models import Diagnostic, DiagnosticSubject, PlacementTest, Question


class QuestionForm(forms.ModelForm):
    choices_text = forms.CharField(
        label="Propositions", widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Une proposition par ligne (2 à 6).")

    class Meta:
        model = Question
        fields = ("subject", "levels", "chapter", "statement", "choices_text", "correct_index", "explanation")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and isinstance(self.instance.choices, list):
            self.fields["choices_text"].initial = "\n".join(self.instance.choices)
        self.fields["correct_index"].help_text = "Numéro de la bonne ligne, en commençant à 0."

    def clean(self):
        data = super().clean()
        lines = [ln.strip() for ln in data.get("choices_text", "").splitlines() if ln.strip()]
        self.instance.choices = lines
        if not 2 <= len(lines) <= 6:
            self.add_error("choices_text", "Entre 2 et 6 propositions.")
        elif data.get("correct_index") is not None and data["correct_index"] >= len(lines):
            self.add_error("correct_index", "Aucune proposition à cet index.")
        return data


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    form = QuestionForm
    list_display = ("statement_short", "subject", "chapter", "status", "created_at")
    list_filter = ("status", "subject", "levels")
    search_fields = ("statement", "chapter")
    filter_horizontal = ("levels",)
    actions = ["validate_action", "retire_action"]

    @admin.display(description="énoncé")
    def statement_short(self, obj):
        return obj.statement[:80]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        if change and "status" not in form.changed_data and obj.status == Question.Status.VALIDATED:
            # Toute modification d'une question validée la repasse en brouillon pour relecture.
            obj.status = Question.Status.DRAFT
            obj.validated_by = None
        super().save_model(request, obj, form, change)

    @admin.action(description="Valider les questions (responsable pédagogique)")
    def validate_action(self, request, queryset):
        n = services.validate_questions(actor=request.user, questions=queryset)
        self.message_user(request, f"{n} question(s) validée(s) : elles entrent dans les tests.", messages.SUCCESS)

    @admin.action(description="Retirer les questions des tests")
    def retire_action(self, request, queryset):
        queryset.update(status=Question.Status.RETIRED)
        self.message_user(request, "Questions retirées.", messages.SUCCESS)


class DiagnosticSubjectInline(admin.TabularInline):
    model = DiagnosticSubject
    extra = 0
    can_delete = False
    readonly_fields = ("subject", "recent_average", "feeling", "difficult_chapters")


@admin.register(Diagnostic)
class DiagnosticAdmin(admin.ModelAdmin):
    list_display = ("learner", "created_at", "sessions_per_week", "exam")
    list_filter = ("exam",)
    search_fields = ("learner__first_name", "learner__last_name", "learner__user__matricule")
    readonly_fields = [f.name for f in Diagnostic._meta.fields]
    inlines = [DiagnosticSubjectInline]

    def has_add_permission(self, request):
        return False


@admin.register(PlacementTest)
class PlacementTestAdmin(admin.ModelAdmin):
    list_display = ("learner", "subject", "status", "score_pct", "confidence", "completed_at")
    list_filter = ("status", "subject", "confidence")
    search_fields = ("learner__first_name", "learner__last_name", "learner__user__matricule")
    readonly_fields = [f.name for f in PlacementTest._meta.fields]

    def has_add_permission(self, request):
        return False
