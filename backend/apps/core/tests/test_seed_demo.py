import pytest
from django.core.management import call_command
from django.test import Client

from apps.accounts.models import User
from apps.scheduling.models import Session


@pytest.mark.django_db(transaction=True)
def test_seed_demo_is_idempotent_and_accounts_work(settings):
    settings.DEBUG = True
    User.objects.create_superuser("admin", password="x" * 12)
    assert User.objects.get(username="admin").role == "admin"
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)
    assert Session.objects.count() == 8
    c = Client()
    r = c.post("/api/v1/auth/parent/login", {"phone": "699112233", "password": "Demo-Teachers-2026"},
               content_type="application/json")
    assert r.status_code == 200
    lea = User.objects.get(role="learner")
    r = c.post("/api/v1/auth/learner/login", {"identifier": lea.matricule, "pin": "2580"}, content_type="application/json")
    assert r.status_code == 200
    settings.DEBUG = False
    with pytest.raises(Exception, match="production"):
        call_command("seed_demo", verbosity=0)
