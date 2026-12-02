import re

import pytest
from django.test import Client

from apps.accounts import services
from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.models import OutboxEvent
from conftest import last_code
from apps.matching.models import Assignment
from apps.profiles.services import create_tutor
from apps.referential.models import Level, Subject

pytestmark = pytest.mark.django_db

PHONE = "699 11 22 33"


def post(client, url, data, token=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.post(f"/api/v1{url}", data, content_type="application/json", **headers)


def get(client, url, token):
    return client.get(f"/api/v1{url}", HTTP_AUTHORIZATION=f"Bearer {token}")


def register_parent(client, phone=PHONE):
    r = post(client, "/auth/parent/register", {"first_name": "Mireille", "last_name": "Mendomo",
                                               "phone": phone, "email": "mireille@example.cm", "password": "Douala-2026!"})
    assert r.status_code == 201, r.content
    code = last_code()
    r = post(client, "/auth/parent/verify-otp", {"phone": phone, "code": code})
    assert r.status_code == 200, r.content
    return r.json()["token"]


def add_child(client, token, consent=True):
    level = Level.objects.get(subsystem__code="FR", code="TLE")
    r = post(client, "/parent/learners", {
        "first_name": "Léa", "last_name": "Mendomo", "sex": "F", "birth_year": 2009, "subsystem": "FR",
        "level_id": level.id, "series_id": level.subsystem.series.get(code="D").id,
        "subject_ids": list(Subject.objects.filter(code__in=["maths", "physique"]).values_list("id", flat=True)),
        "consent": consent,
    }, token)
    return r


def test_normalize_phone():
    assert services.normalize_phone("699112233") == "+237699112233"
    assert services.normalize_phone("+237 6 99 11 22 33") == "+237699112233"
    with pytest.raises(services.AuthError):
        services.normalize_phone("12345")


def test_parent_register_verify_and_login(referential, django_capture_on_commit_callbacks):
    c = Client()
    with django_capture_on_commit_callbacks(execute=True):
        register_parent(c)
    r = post(c, "/auth/parent/login", {"phone": PHONE, "password": "Douala-2026!"})
    assert r.status_code == 200
    assert r.json()["role"] == "parent"
    assert OutboxEvent.objects.filter(event_type="PARENT_REGISTERED", processed_at__isnull=False).exists()


def test_unverified_parent_can_use_platform_but_gets_no_push_or_email(referential):
    from apps.accounts.models import User
    from apps.notifications.models import Delivery, PushSubscription
    from apps.notifications.services import notify

    c = Client()
    r = post(c, "/auth/parent/register", {"first_name": "A", "last_name": "B", "phone": PHONE, "email": "a@example.cm",
                                          "password": "Douala-2026!"})
    assert r.status_code == 201 and r.json()["token"] and r.json()["contact_verified"] is False
    r = post(c, "/auth/parent/login", {"phone": PHONE, "password": "Douala-2026!"})
    assert r.status_code == 200 and r.json()["contact_verified"] is False
    token = r.json()["token"]
    me = c.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {token}").json()
    assert me["contact_verified"] is False and me["email"] == "a@example.cm"
    user = User.objects.get(phone="+237699112233")
    PushSubscription.objects.create(user=user, endpoint="https://push.example/1", p256dh="k", auth="a")
    notify(user, "TEST", "Titre", "Corps", critical=True)
    assert user.notifications.count() >= 1 and not Delivery.objects.filter(notification__user=user).exists()
    # Vérification depuis le bandeau
    bad = c.post("/api/v1/auth/me/verify", {"code": "000000"}, content_type="application/json",
                 HTTP_AUTHORIZATION=f"Bearer {token}")
    assert bad.status_code == 400
    ok = c.post("/api/v1/auth/me/verify", {"code": last_code()}, content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {token}")
    assert ok.status_code == 200 and ok.json()["contact_verified"] is True
    user.refresh_from_db()
    notify(user, "TEST", "Titre", "Corps", critical=True)
    assert Delivery.objects.filter(notification__user=user, channel="push").exists()


def test_child_creation_requires_consent(referential):
    c = Client()
    token = register_parent(c)
    r = add_child(c, token, consent=False)
    assert r.status_code == 400
    assert "consentement" in r.json()["detail"]


def test_learner_gets_random_matricule_and_pin_and_can_log_in(referential):
    c = Client()
    token = register_parent(c)
    r = add_child(c, token)
    assert r.status_code == 201, r.content
    body = r.json()
    matricule, pin = body["learner"]["matricule"], body["pin"]
    assert re.fullmatch(r"TCH-[2-9A-HJKMNP-Z]{6}", matricule)
    assert re.fullmatch(r"\d{4}", pin)
    # Saisie souple : sans préfixe et en minuscules
    r = post(c, "/auth/learner/login", {"identifier": matricule.removeprefix("TCH-").lower(), "pin": pin})
    assert r.status_code == 200
    me = get(c, "/learner/me", r.json()["token"]).json()
    assert me["matricule"] == matricule
    assert len(me["subjects"]) == 2


def test_pin_lockout_after_five_failures(referential, settings):
    c = Client()
    token = register_parent(c)
    body = add_child(c, token).json()
    matricule, pin = body["learner"]["matricule"], body["pin"]
    wrong = "0001" if pin != "0001" else "0002"
    for _ in range(settings.PIN_MAX_ATTEMPTS):
        assert post(c, "/auth/learner/login", {"identifier": matricule, "pin": wrong}).status_code == 400
    r = post(c, "/auth/learner/login", {"identifier": matricule, "pin": pin})
    assert r.status_code == 400
    assert "bloqué" in r.json()["detail"]
    assert AuditLog.objects.filter(action="pin_locked").exists()


def test_suspension_blocks_parent_and_children_then_reactivation(referential):
    c = Client()
    parent_token = register_parent(c)
    body = add_child(c, parent_token).json()
    child_token = post(c, "/auth/learner/login",
                       {"identifier": body["learner"]["matricule"], "pin": body["pin"]}).json()["token"]
    admin = User.objects.create_superuser("admin", password="x" * 12, role=User.Role.ADMIN)
    parent = User.objects.get(role=User.Role.PARENT)

    with pytest.raises(services.AuthError):
        services.suspend_parent(actor=admin, parent=parent, reason="  ")
    services.suspend_parent(actor=admin, parent=parent, reason="Refus de payer après dérogation")

    assert get(c, "/parent/me", parent_token).status_code == 401
    assert get(c, "/learner/me", child_token).status_code == 401
    assert post(c, "/auth/parent/login", {"phone": PHONE, "password": "Douala-2026!"}).status_code == 403
    r = post(c, "/auth/learner/login", {"identifier": body["learner"]["matricule"], "pin": body["pin"]})
    assert r.status_code == 403
    log = AuditLog.objects.get(action="parent_suspended")
    assert log.reason == "Refus de payer après dérogation"

    services.reactivate_parent(actor=admin, parent=parent)
    assert post(c, "/auth/parent/login", {"phone": PHONE, "password": "Douala-2026!"}).status_code == 200


def test_tutor_resets_pin_only_for_assigned_learner(referential):
    c = Client()
    parent_token = register_parent(c)
    body = add_child(c, parent_token).json()
    admin = User.objects.create_superuser("admin", password="x" * 12, role=User.Role.ADMIN)
    tutor, tutor_pin = create_tutor(actor=admin, phone="677000111", first_name="Paul", last_name="Ndongo")
    other, other_pin = create_tutor(actor=admin, phone="677000222", first_name="Anne", last_name="Atang")
    Assignment.objects.create(learner_id=body["learner"]["id"], tutor=tutor,
                              subject=Subject.objects.get(code="maths"))

    tutor_token = post(c, "/auth/tutor/login", {"identifier": "677000111", "pin": tutor_pin}).json()["token"]
    other_token = post(c, "/auth/tutor/login", {"identifier": "677000222", "pin": other_pin}).json()["token"]

    assert post(c, f"/tutor/learners/{body['learner']['id']}/reset-pin", {}, other_token).status_code == 404
    r = post(c, f"/tutor/learners/{body['learner']['id']}/reset-pin", {}, tutor_token)
    assert r.status_code == 200
    new_pin = r.json()["pin"]
    assert post(c, "/auth/learner/login",
                {"identifier": body["learner"]["matricule"], "pin": new_pin}).status_code == 200
    assert AuditLog.objects.filter(action="pin_reset").count() == 1


def test_tutor_phone_never_exposed_to_parent_or_learner(referential):
    c = Client()
    parent_token = register_parent(c)
    body = add_child(c, parent_token).json()
    admin = User.objects.create_superuser("admin", password="x" * 12, role=User.Role.ADMIN)
    tutor, _ = create_tutor(actor=admin, phone="677000111", first_name="Paul", last_name="Ndongo")
    Assignment.objects.create(learner_id=body["learner"]["id"], tutor=tutor,
                              subject=Subject.objects.get(code="maths"))
    child_token = post(c, "/auth/learner/login",
                       {"identifier": body["learner"]["matricule"], "pin": body["pin"]}).json()["token"]

    parent_view = get(c, "/parent/learners", parent_token).content.decode()
    learner_view = get(c, "/learner/me", child_token).content.decode()
    for payload in (parent_view, learner_view):
        assert "Paul Ndongo" in payload
        assert "677000111" not in payload and "+237677000111" not in payload


def test_parent_cannot_use_learner_or_tutor_endpoints(referential):
    c = Client()
    token = register_parent(c)
    assert get(c, "/learner/me", token).status_code == 403
    assert get(c, "/tutor/learners", token).status_code == 403


def test_subject_labels_follow_learner_subsystem(referential):
    c = Client()
    token = register_parent(c)
    body = add_child(c, token).json()
    assert "Mathématiques" in body["learner"]["subjects"]
    assert all("/" not in s for s in body["learner"]["subjects"])


def test_admin_pages_load(referential, client):
    User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    client.login(username="root", password="x" * 12)
    for url in ("/admin/", "/admin/accounts/user/", "/admin/profiles/parentprofile/", "/admin/profiles/learner/",
                "/admin/profiles/tutorprofile/", "/admin/profiles/tutorprofile/add/", "/admin/audit/auditlog/",
                "/admin/matching/assignment/", "/admin/core/sitesetting/", "/admin/referential/subject/"):
        assert client.get(url).status_code == 200, url


def test_admin_suspend_action_requires_reason_then_applies(referential, client):
    c = Client()
    register_parent(c)
    parent = User.objects.get(role=User.Role.PARENT)
    User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    client.login(username="root", password="x" * 12)
    url = "/admin/accounts/user/"
    r = client.post(url, {"action": "suspend_parent_action", "_selected_action": [parent.pk]})
    assert r.status_code == 200 and "Motif" in r.content.decode()
    client.post(url, {"action": "suspend_parent_action", "_selected_action": [parent.pk], "apply": "1",
                      "reason": "Impayé après dérogation"})
    parent.refresh_from_db()
    assert parent.status == User.Status.SUSPENDED
    assert parent.suspended_reason == "Impayé après dérogation"


def test_admin_creates_tutor_with_initial_pin(referential, client):
    User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    client.login(username="root", password="x" * 12)
    r = client.post("/admin/profiles/tutorprofile/add/", {
        "phone": "677 55 44 33", "first_name": "Sandra", "last_name": "Atang", "bio": "",
        "city": "", "default_share_percent": "70",
    }, follow=True)
    assert r.status_code == 200
    msgs = [str(m) for m in r.context["messages"]]
    pin = re.search(r"PIN initial : (\d{4})", " ".join(msgs)).group(1)
    tutor = User.objects.get(phone="+237677554433")
    assert tutor.role == User.Role.TUTOR and tutor.tutor_profile.default_share_percent == 70
    c = Client()
    assert post(c, "/auth/tutor/login", {"identifier": "677554433", "pin": pin}).status_code == 200
