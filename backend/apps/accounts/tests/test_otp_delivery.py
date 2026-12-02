from unittest import mock

import pytest
from django.test import Client

from apps.accounts.models import User


@pytest.mark.django_db(transaction=True)
def test_registration_survives_mail_server_down(referential, settings):
    settings.DEBUG = False
    c = Client()
    with mock.patch("apps.accounts.services.send_mail", side_effect=OSError("nodename nor servname provided")):
        r = c.post("/api/v1/auth/parent/register", {"first_name": "Awa", "last_name": "N", "phone": "699000111",
                                                     "email": "awa@example.cm", "password": "Douala-2026!x"},
                   content_type="application/json")
    assert r.status_code == 201 and "Renvoyer le code" in r.json()["detail"]
    assert User.objects.filter(phone="+237699000111").exists()


@pytest.mark.django_db(transaction=True)
def test_resend_never_500_or_400_when_mail_down(referential, settings):
    settings.DEBUG = False
    c = Client()
    with mock.patch("apps.accounts.services.send_mail", side_effect=OSError("down")):
        c.post("/api/v1/auth/parent/register", {"first_name": "Awa", "last_name": "N", "phone": "699000112",
                                                "email": "awa2@example.cm", "password": "Douala-2026!x"},
               content_type="application/json")
        from apps.accounts.models import PhoneOTP
        PhoneOTP.objects.update(created_at="2020-01-01T00:00:00Z")
        r = c.post("/api/v1/auth/parent/otp/resend", {"phone": "699000112"}, content_type="application/json")
    assert r.status_code == 200 and "Renvoyer" in r.json()["detail"]
