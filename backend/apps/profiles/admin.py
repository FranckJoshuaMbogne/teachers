from django import forms
from django.contrib import admin, messages
from django.shortcuts import redirect, render

from apps.accounts import services as accounts
from apps.matching.models import Assignment
from apps.recruitment import services as recruitment
from apps.recruitment.admin import RECRUITMENT_INLINES, save_recruitment_formset

from . import services
from .models import Learner, ParentProfile, TutorProfile


class LearnerInline(admin.TabularInline):
    model = Learner
    fields = ("first_name", "last_name", "level", "series", "tutoring_mode")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True


@admin.register(ParentProfile)
class ParentProfileAdmin(admin.ModelAdmin):
    list_display = ("__str__", "neighborhood", "validation_status", "account_status", "children", "created_at")
    list_filter = ("validation_status", "user__status", "city")
    search_fields = ("user__first_name", "user__last_name", "user__phone")
    readonly_fields = ("user", "validated_at", "validated_by", "created_at")
    inlines = [LearnerInline]
    actions = ["validate_action"]

    @admin.display(description="compte")
    def account_status(self, obj):
        return obj.user.get_status_display()

    @admin.display(description="enfants")
    def children(self, obj):
        return obj.learners.count()

    @admin.action(description="Valider le compte parent")
    def validate_action(self, request, queryset):
        for parent in queryset.filter(validation_status=ParentProfile.Validation.PENDING):
            services.validate_parent(actor=request.user, parent=parent, request=request)
        self.message_user(request, "Comptes validés.", messages.SUCCESS)


class AssignmentInline(admin.TabularInline):
    model = Assignment
    fields = ("subject", "tutor", "monthly_amount_xaf", "share_percent", "active", "match_score", "end_reason")
    readonly_fields = ("subject", "tutor", "active", "match_score", "end_reason")
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False  # on affecte depuis « Tuteurs recommandés » pour garder le contrôle d'éligibilité


@admin.register(Learner)
class LearnerAdmin(admin.ModelAdmin):
    list_display = ("__str__", "parent", "level", "series", "tutoring_mode", "match_link", "created_at")
    list_filter = ("subsystem", "level", "tutoring_mode", "sex")
    search_fields = ("first_name", "last_name", "user__matricule", "parent__user__phone")
    readonly_fields = ("user", "parent", "created_at", "match_link")

    @admin.display(description="tuteurs")
    def match_link(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html

        if not obj.pk:
            return "—"
        return format_html('<a href="{}">Tuteurs recommandés →</a>', reverse("admin-recommendations", args=[obj.pk]))
    filter_horizontal = ("subjects",)
    inlines = [AssignmentInline]


class TutorCreateForm(forms.ModelForm):
    phone = forms.CharField(label="Téléphone")
    first_name = forms.CharField(label="Prénom")
    last_name = forms.CharField(label="Nom")

    class Meta:
        model = TutorProfile
        fields = ("bio", "city", "default_share_percent")


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Motif", widget=forms.Textarea(attrs={"rows": 3}))


@admin.register(TutorProfile)
class TutorProfileAdmin(admin.ModelAdmin):
    list_display = ("__str__", "validation_status", "account_status", "phone_ok", "pending_documents",
                    "default_share_percent", "city", "created_at")
    list_filter = ("validation_status", "user__status", "city", "subjects")
    search_fields = ("user__first_name", "user__last_name", "user__phone")
    filter_horizontal = ("neighborhoods", "subjects", "levels")
    readonly_fields = ("user", "validation_status", "validated_at", "validated_by", "created_at", "blockers",
                       "chat_link")
    inlines = RECRUITMENT_INLINES
    actions = ["validate_action", "force_validate_action", "reject_action", "suspend_action", "reactivate_action"]

    @admin.display(description="compte")
    def account_status(self, obj):
        return obj.user.get_status_display()

    @admin.display(description="compte vérifié", boolean=True)
    def phone_ok(self, obj):
        return obj.user.contact_verified

    @admin.display(description="pièces à vérifier")
    def pending_documents(self, obj):
        return obj.documents.filter(status="pending").count()

    @admin.display(description="messagerie")
    def chat_link(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html

        return format_html('<a href="{}">Écrire au tuteur →</a>', reverse("admin-chat-start", args=[obj.pk]))

    @admin.display(description="reste à faire avant validation")
    def blockers(self, obj):
        if obj.validation_status != TutorProfile.Validation.APPLICANT:
            return "—"
        missing = recruitment.validation_blockers(obj)
        if not missing:
            return "Prêt à valider"
        return ", ".join(missing) + " — ou action « Valider manuellement » (motif obligatoire)."

    def get_inlines(self, request, obj):
        return RECRUITMENT_INLINES if obj else []

    def save_formset(self, request, form, formset, change):
        save_recruitment_formset(request, formset)

    def _reason_action(self, request, queryset, action, title, apply):
        if "apply" in request.POST:
            form = ReasonForm(request.POST)
            if form.is_valid():
                for obj in queryset:
                    try:
                        apply(obj, form.cleaned_data["reason"])
                    except Exception as exc:  # noqa: BLE001 — affiché à l'admin
                        self.message_user(request, f"{obj} : {exc}", messages.ERROR)
                self.message_user(request, "Action effectuée.", messages.SUCCESS)
                return redirect(request.get_full_path())
        else:
            form = ReasonForm()
        return render(request, "admin/reason_action.html", {
            **self.admin_site.each_context(request), "title": title, "objects": queryset, "form": form,
            "action": action, "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME),
        })

    @admin.action(description="Valider manuellement (sans tous les justificatifs) — motif obligatoire")
    def force_validate_action(self, request, queryset):
        return self._reason_action(
            request, queryset.exclude(validation_status=TutorProfile.Validation.VALIDATED), "force_validate_action",
            "Valider manuellement des tuteurs",
            lambda t, r: recruitment.approve(actor=request.user, tutor=t, request=request, force_reason=r))

    @admin.action(description="Refuser la candidature")
    def reject_action(self, request, queryset):
        return self._reason_action(request, queryset, "reject_action", "Refuser des candidatures",
                                   lambda t, r: recruitment.reject(actor=request.user, tutor=t, reason=r, request=request))

    @admin.action(description="Suspendre le tuteur")
    def suspend_action(self, request, queryset):
        return self._reason_action(request, queryset, "suspend_action", "Suspendre des tuteurs",
                                   lambda t, r: accounts.suspend_tutor(actor=request.user, tutor=t.user, reason=r,
                                                                       request=request))

    @admin.action(description="Réactiver le tuteur")
    def reactivate_action(self, request, queryset):
        for tutor in queryset.filter(user__status="suspended"):
            accounts.reactivate_tutor(actor=request.user, tutor=tutor.user, request=request)
        self.message_user(request, "Tuteurs réactivés.", messages.SUCCESS)

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = TutorCreateForm
        return super().get_form(request, obj, **kwargs)

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("phone", "first_name", "last_name", "bio", "city", "default_share_percent")
        return super().get_fields(request, obj)

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return super().get_fieldsets(request, obj)
        return [
            ("Décision", {"fields": ("user", "chat_link", "validation_status", "blockers", "default_share_percent",
                                     "max_learners", "validated_at", "validated_by")}),
            ("Profil", {"fields": ("bio", "city", "neighborhoods", "subjects", "levels")}),
        ]

    def save_model(self, request, obj, form, change):
        if change:
            return super().save_model(request, obj, form, change)
        try:
            tutor, pin = services.create_tutor(
                actor=request.user, phone=form.cleaned_data["phone"],
                first_name=form.cleaned_data["first_name"], last_name=form.cleaned_data["last_name"],
            )
        except Exception as exc:  # noqa: BLE001 — affiché à l'admin
            self.message_user(request, str(exc), messages.ERROR)
            raise
        for field in ("bio", "city", "default_share_percent"):
            setattr(tutor, field, form.cleaned_data[field])
        tutor.save()
        obj.pk, obj.user = tutor.pk, tutor.user
        obj._state.adding = False
        self.message_user(request, f"Tuteur créé. PIN initial : {pin} (à transmettre, il ne sera plus affiché).",
                          messages.SUCCESS)

    def save_related(self, request, form, formsets, change):
        if change:
            super().save_related(request, form, formsets, change)

    @admin.action(description="Valider le tuteur (pièces, compétences et entretien requis)")
    def validate_action(self, request, queryset):
        for tutor in queryset.exclude(validation_status=TutorProfile.Validation.VALIDATED):
            try:
                recruitment.approve(actor=request.user, tutor=tutor, request=request)
                self.message_user(request, f"{tutor} validé (période probatoire en cours).", messages.SUCCESS)
            except recruitment.RecruitmentError as exc:
                self.message_user(request, f"{tutor} : {exc}", messages.WARNING)
