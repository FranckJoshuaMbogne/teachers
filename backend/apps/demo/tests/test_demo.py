import pytest
from django.test import Client

from apps.accounts.models import User
from apps.billing.models import Invoice
from apps.demo import services
from apps.demo.models import DemoRecord
from apps.finance.models import LedgerEntry
from apps.profiles.models import Learner, ParentProfile
from apps.referential.models import Subject
from apps.scheduling.models import Session


@pytest.mark.django_db(transaction=True)
def test_demo_on_off_is_complete_and_leaves_real_data(referential, settings, tmp_path):
    settings.PRIVATE_MEDIA_ROOT = tmp_path
    admin = User.objects.create_superuser("root", password="x" * 12)
    real_parent = User.objects.create_user("+237677123456", phone="+237677123456", role="parent", password="x" * 12)
    ParentProfile.objects.create(user=real_parent)
    subjects = Subject.objects.count()

    summary = services.enable(actor=admin, seed=7)
    assert services.is_enabled() and summary["objects"] > 1000
    assert Learner.objects.count() > 20 and Invoice.objects.filter(status="paid").exists()
    assert Session.objects.filter(status="started").count() >= 2 and LedgerEntry.objects.exists()
    c = Client()
    r = c.post("/api/v1/auth/parent/login", {"phone": summary["accounts"]["parent"]["login"],
                                              "password": "Demo-Teachers-2026"}, content_type="application/json")
    assert r.status_code == 200
    r = c.post("/api/v1/auth/learner/login", {"identifier": summary["accounts"]["learner"]["login"], "pin": "2580"},
               content_type="application/json")
    assert r.status_code == 200
    assert c.get("/api/v1/core/service").json()["demo_mode"] is True
    with pytest.raises(services.DemoError):
        services.enable(actor=admin)

    services.disable()
    assert not services.is_enabled() and DemoRecord.objects.count() == 0
    assert set(User.objects.values_list("pk", flat=True)) == {admin.pk, real_parent.pk}
    assert Subject.objects.count() == subjects and not Session.objects.exists() and not LedgerEntry.objects.exists()
    assert not any(tmp_path.rglob("*.*"))


@pytest.mark.django_db(transaction=True)
def test_demo_admin_page_toggle(referential, settings, tmp_path):
    settings.PRIVATE_MEDIA_ROOT = tmp_path
    admin = User.objects.create_superuser("root", password="x" * 12)
    c = Client()
    c.force_login(admin)
    assert b"Passer en d" in c.get("/admin/mode-demo/").content
    assert c.post("/admin/mode-demo/", {"action": "on"}).status_code == 302
    page = c.get("/admin/").content.decode()
    assert "MODE DÉMO" in page and "revenir en réel" in page
    assert c.get("/admin/finance/rapport/").status_code == 200
    assert c.post("/admin/mode-demo/", {"action": "off"}).status_code == 302
    assert not services.is_enabled()
