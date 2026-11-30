from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.shortcuts import redirect, render

from . import services
from .models import AdminTOTPDevice, User


class SuspendForm(forms.Form):
    reason = forms.CharField(label="Motif de la suspension", widget=forms.Textarea(attrs={"rows": 3}))


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("__str__", "role", "status", "phone", "matricule", "email_verified", "date_joined")
    list_filter = ("role", "status", "email_verified", "phone_verified", "is_staff")
    search_fields = ("first_name", "last_name", "phone", "matricule", "email")
    ordering = ("-date_joined",)
    readonly_fields = ("pin_hash", "pin_failed_attempts", "pin_locked_until", "token_version",
                       "suspended_at", "suspended_reason", "last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Identité", {"fields": ("first_name", "last_name", "email", "email_verified", "phone", "phone_verified", "matricule")}),
        ("Rôle et statut", {"fields": ("role", "status", "suspended_reason", "suspended_at", "is_active")}),
        ("PIN", {"fields": ("pin_failed_attempts", "pin_locked_until", "token_version")}),
        ("Accès back-office", {"fields": ("is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "role", "password1", "password2")}),
    )
    actions = ["reset_pin_action", "suspend_parent_action", "reactivate_parent_action"]

    @admin.action(description="Réinitialiser le PIN (élèves / tuteurs)")
    def reset_pin_action(self, request, queryset):
        for user in queryset:
            try:
                pin = services.reset_pin(actor=request.user, target=user, request=request)
            except services.AuthError as exc:
                self.message_user(request, f"{user} : {exc}", messages.WARNING)
                continue
            self.message_user(request, f"Nouveau PIN pour {user} : {pin} (à transmettre, il ne sera plus affiché).",
                              messages.SUCCESS)

    @admin.action(description="Suspendre le compte parent (et l'accès de ses enfants)")
    def suspend_parent_action(self, request, queryset):
        parents = queryset.filter(role=User.Role.PARENT)
        if "apply" in request.POST:
            form = SuspendForm(request.POST)
            if form.is_valid():
                for parent in parents:
                    services.suspend_parent(actor=request.user, parent=parent,
                                            reason=form.cleaned_data["reason"], request=request)
                self.message_user(request, f"{parents.count()} compte(s) parent suspendu(s).", messages.SUCCESS)
                return redirect(request.get_full_path())
        else:
            form = SuspendForm()
        return render(request, "admin/accounts/suspend.html", {
            **self.admin_site.each_context(request), "title": "Suspendre des comptes parents",
            "parents": parents, "form": form, "action": "suspend_parent_action",
            "selected": request.POST.getlist(admin.helpers.ACTION_CHECKBOX_NAME),
        })

    @admin.action(description="Réactiver le compte parent")
    def reactivate_parent_action(self, request, queryset):
        count = 0
        for parent in queryset.filter(role=User.Role.PARENT, status=User.Status.SUSPENDED):
            services.reactivate_parent(actor=request.user, parent=parent, request=request)
            count += 1
        self.message_user(request, f"{count} compte(s) réactivé(s).", messages.SUCCESS)


@admin.register(AdminTOTPDevice)
class AdminTOTPDeviceAdmin(admin.ModelAdmin):
    """Supprimer la ligne d'un admin qui a perdu son téléphone : il réactivera la double authentification."""

    list_display = ("user", "confirmed_at")
    readonly_fields = ("user", "confirmed_at")
    exclude = ("secret", "last_used_step")

    def has_add_permission(self, request):
        return False
