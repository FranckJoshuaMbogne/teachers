import time

import pytest
from django.test import Client

from apps.accounts import totp
from apps.accounts.models import AdminTOTPDevice, User

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(settings):
    settings.ADMIN_MFA_REQUIRED = True
    User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    c = Client()
    c.login(username="root", password="x" * 12)
    return c


def test_totp_matches_rfc6238_reference():
    # Vecteur de test RFC 6238 (SHA1, T = 59 s) : 94287082 sur 8 chiffres → 287082 sur 6.
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert totp.verify(secret, "287082", at=59) is not None
    assert totp.verify(secret, "000000", at=59) is None


def test_admin_must_enroll_then_verify_each_session(staff):
    r = staff.get("/admin/")
    assert r.status_code == 302 and r.url == "/admin/mfa/setup/"
    staff.get("/admin/mfa/setup/")
    secret = staff.session["admin_mfa_pending"]
    assert staff.post("/admin/mfa/setup/", {"code": "000000"}).status_code == 200  # refusé, page réaffichée
    code = totp._code(secret, totp.now_step())
    r = staff.post("/admin/mfa/setup/", {"code": code})
    assert r.status_code == 302
    assert staff.get("/admin/").status_code == 200

    # Nouvelle session : vérification exigée, et le même code ne peut pas resservir
    other = Client()
    other.login(username="root", password="x" * 12)
    r = other.get("/admin/profiles/learner/")
    assert r.status_code == 302 and r.url.startswith("/admin/mfa/verify/")
    r = other.post("/admin/mfa/verify/", {"code": code, "next": "/admin/profiles/learner/"})
    assert r.status_code == 200  # code déjà utilisé
    device = AdminTOTPDevice.objects.get()
    fresh = totp._code(device.secret, totp.now_step() + 1)
    r = other.post("/admin/mfa/verify/", {"code": fresh, "next": "/admin/profiles/learner/"})
    assert r.status_code == 302 and r.url == "/admin/profiles/learner/"


def test_five_wrong_codes_log_the_admin_out(staff):
    staff.get("/admin/mfa/setup/")
    secret = staff.session["admin_mfa_pending"]
    staff.post("/admin/mfa/setup/", {"code": totp._code(secret, totp.now_step())})
    c = Client()
    c.login(username="root", password="x" * 12)
    for _ in range(5):
        r = c.post("/admin/mfa/verify/", {"code": "000000"})
    assert r.status_code == 302 and "/admin/login/" in r.url
    assert c.get("/admin/").status_code == 302


def test_external_next_url_is_ignored(staff):
    staff.get("/admin/mfa/setup/")
    secret = staff.session["admin_mfa_pending"]
    staff.post("/admin/mfa/setup/", {"code": totp._code(secret, totp.now_step())})
    c = Client()
    c.login(username="root", password="x" * 12)
    time.sleep(0)  # même pas de temps : on utilise le pas suivant
    code = totp._code(AdminTOTPDevice.objects.get().secret, totp.now_step() + 1)
    r = c.post("/admin/mfa/verify/", {"code": code, "next": "https://evil.example/"})
    assert r.url == "/admin/"
