from django import forms
from django.contrib import admin, messages

from apps.matching.models import Assignment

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
    fields = ("subject", "tutor", "share_percent", "active")
    extra = 0
    autocomplete_fields = ("tutor",)


@admin.register(Learner)
class LearnerAdmin(admin.ModelAdmin):
    list_display = ("__str__", "parent", "level", "series", "tutoring_mode", "created_at")
    list_filter = ("subsystem", "level", "tutoring_mode", "sex")
    search_fields = ("first_name", "last_name", "user__matricule", "parent__user__phone")
    readonly_fields = ("user", "parent", "created_at")
    filter_horizontal = ("subjects",)
    inlines = [AssignmentInline]


class TutorCreateForm(forms.ModelForm):
    phone = forms.CharField(label="Téléphone")
    first_name = forms.CharField(label="Prénom")
    last_name = forms.CharField(label="Nom")

    class Meta:
        model = TutorProfile
        fields = ("bio", "city", "default_share_percent")


@admin.register(TutorProfile)
class TutorProfileAdmin(admin.ModelAdmin):
    list_display = ("__str__", "validation_status", "default_share_percent", "city", "created_at")
    list_filter = ("validation_status", "city", "subjects")
    search_fields = ("user__first_name", "user__last_name", "user__phone")
    filter_horizontal = ("neighborhoods", "subjects", "levels")
    readonly_fields = ("user", "validated_at", "validated_by", "created_at")
    actions = ["validate_action"]

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = TutorCreateForm
        return super().get_form(request, obj, **kwargs)

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("phone", "first_name", "last_name", "bio", "city", "default_share_percent")
        return super().get_fields(request, obj)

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

    @admin.action(description="Valider le tuteur")
    def validate_action(self, request, queryset):
        for tutor in queryset.exclude(validation_status=TutorProfile.Validation.VALIDATED):
            services.validate_tutor(actor=request.user, tutor=tutor, request=request)
        self.message_user(request, "Tuteurs validés.", messages.SUCCESS)
