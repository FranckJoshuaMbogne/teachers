"""Double authentification (TOTP) pour le back-office Django."""
import segno
from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe

from apps.audit import services as audit

from . import totp
from .models import AdminTOTPDevice

SESSION_KEY = "admin_mfa_user"
FAILS_KEY = "admin_mfa_fails"
MAX_FAILS = 5
OPEN_PATHS = ("/admin/login/", "/admin/logout/", "/admin/mfa/", "/admin/jsi18n/")


def _verified(request) -> bool:
    return request.session.get(SESSION_KEY) == request.user.pk


class AdminMFAMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path
        user = getattr(request, "user", None)
        if (path.startswith("/admin/") and not path.startswith(OPEN_PATHS)
                and user is not None and user.is_authenticated and user.is_staff and not _verified(request)):
            if AdminTOTPDevice.objects.filter(user=user).exists():
                return redirect(f"{reverse('admin-mfa-verify')}?next={path}")
            if settings.ADMIN_MFA_REQUIRED:
                return redirect(reverse("admin-mfa-setup"))
        return self.get_response(request)


staff_required = user_passes_test(lambda u: u.is_authenticated and u.is_staff, login_url="admin:login")


def _ctx(request, **extra):
    from django.contrib import admin

    return {**admin.site.each_context(request), **extra}


@staff_required
def mfa_setup(request):
    if AdminTOTPDevice.objects.filter(user=request.user).exists():
        return redirect("admin-mfa-verify")
    secret = request.session.get("admin_mfa_pending") or totp.new_secret()
    request.session["admin_mfa_pending"] = secret
    error = None
    if request.method == "POST":
        step = totp.verify(secret, request.POST.get("code", ""))
        if step is not None:
            AdminTOTPDevice.objects.create(user=request.user, secret=secret, last_used_step=step)
            request.session.pop("admin_mfa_pending", None)
            request.session[SESSION_KEY] = request.user.pk
            audit.log(audit.ADMIN_MFA_ENROLLED, actor=request.user, target=request.user, request=request)
            return redirect("admin:index")
        error = "Code incorrect. Vérifiez l'heure de votre téléphone et réessayez."
    uri = totp.provisioning_uri(secret, request.user.get_username())
    qr = segno.make(uri, error="m").svg_inline(scale=5, dark="#14213d")
    grouped = " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))
    return render(request, "admin/mfa_setup.html", _ctx(
        request, title="Activer la double authentification", qr=mark_safe(qr), secret=grouped, uri=uri, error=error))


@staff_required
def mfa_verify(request):
    device = AdminTOTPDevice.objects.filter(user=request.user).first()
    if device is None:
        return redirect("admin-mfa-setup")
    next_url = request.GET.get("next") or request.POST.get("next") or reverse("admin:index")
    if not next_url.startswith("/admin/"):
        next_url = reverse("admin:index")
    error = None
    if request.method == "POST":
        step = totp.verify(device.secret, request.POST.get("code", ""), last_step=device.last_used_step)
        if step is not None:
            device.last_used_step = step
            device.save(update_fields=["last_used_step"])
            request.session[SESSION_KEY] = request.user.pk
            request.session.pop(FAILS_KEY, None)
            return redirect(next_url)
        fails = request.session.get(FAILS_KEY, 0) + 1
        request.session[FAILS_KEY] = fails
        audit.log(audit.ADMIN_MFA_FAILED, actor=request.user, target=request.user, request=request)
        if fails >= MAX_FAILS:
            logout(request)
            return redirect("admin:login")
        error = f"Code incorrect ({MAX_FAILS - fails} essai(s) restant(s))."
    return render(request, "admin/mfa_verify.html", _ctx(
        request, title="Double authentification", error=error, next=next_url))
