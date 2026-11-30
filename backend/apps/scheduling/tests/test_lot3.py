"""Lot 3 : notifications, matching, créneaux et calendrier."""
import json
from datetime import time, timedelta

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from apps.accounts import services as accounts
from apps.accounts.models import User
from apps.matching import engine
from apps.matching import services as matching
from apps.notifications.models import Delivery, Notification, NotificationPreference, PushSubscription
from apps.notifications.services import EMAIL_SUBJECT, notify
from apps.profiles.models import Learner, ParentProfile, TutorProfile
from apps.profiles.services import create_learner, create_tutor
from apps.recruitment.models import TutorSkill, TutorVetting
from apps.referential.models import Level, Neighborhood, Subject, Subsystem
from apps.scheduling import services as scheduling
from apps.scheduling.models import Session

# Base transactionnelle : les événements et envois (lancés après commit) s'exécutent vraiment.
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)


def make_parent(hood="Bonamoussadi", phone="+237699112233", validated=True):
    u = User.objects.create_user(username=phone, phone=phone, email=f"{phone[-4:]}@example.cm", email_verified=True,
                                 role=User.Role.PARENT, first_name="Mireille", last_name="M", password="x" * 12)
    n = Neighborhood.objects.get(name=hood)
    ParentProfile.objects.create(user=u, neighborhood=n, city=n.city,
                                 validation_status="validated" if validated else "pending")
    return u


def make_learner(parent, subjects=("maths",), mode="single", level="TLE"):
    created = create_learner(parent_user=parent, data={
        "first_name": "Léa", "last_name": "M", "sex": "F", "birth_year": 2009,
        "subsystem": Subsystem.objects.get(code="FR"), "level": Level.objects.get(subsystem__code="FR", code=level),
        "subjects": list(Subject.objects.filter(code__in=subjects)), "tutoring_mode": mode, "consent": True})
    return created.learner


def make_tutor(admin, phone, name, hoods=("Bonamoussadi",), skills=(("maths", "upper_secondary"),),
               years=3, validated=True, city="Douala"):
    t, pin = create_tutor(actor=admin, phone=phone, first_name=name, last_name="T")
    t.user.email, t.user.email_verified = f"{name.lower()}@example.cm", True
    t.user.save()
    t.validation_status = "validated" if validated else "applicant"
    t.city = Neighborhood.objects.filter(city__name=city).first().city
    t.save()
    t.neighborhoods.set(Neighborhood.objects.filter(name__in=hoods))
    TutorVetting.objects.create(tutor=t, highest_diploma="master", experience_years=years)
    for code, cycle in skills:
        TutorSkill.objects.create(tutor=t, subject=Subject.objects.get(code=code), cycle=cycle, validated=True)
    return t, pin


def token_for(user):
    return accounts.issue_token(user)


def api(client, method, url, token, data=None):
    kw = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if method == "get":
        return client.get(f"/api/v1{url}", **kw)
    fn = client.post if method == "post" else client.put
    return fn(f"/api/v1{url}", json.dumps(data or {}), content_type="application/json", **kw)


# --- Notifications ---------------------------------------------------------

def test_notify_in_app_and_email_with_generic_subject(referential):
    parent = make_parent()
    n = notify(parent, "TEST", "Cours de Léa", "Léa a des difficultés en fractions.", url="/parent")
    assert Notification.objects.filter(pk=n.pk).exists()
    d = n.deliveries.get()
    assert d.channel == "email" and d.status == "sent"
    assert mail.outbox[-1].subject == EMAIL_SUBJECT  # rien de sensible dans l'objet
    assert "fractions" in mail.outbox[-1].body


def test_push_failure_falls_back_to_email(referential, settings):
    settings.VAPID_PUBLIC_KEY = settings.VAPID_PRIVATE_KEY = ""
    parent = make_parent()
    NotificationPreference.objects.create(user=parent, email_enabled=False)
    PushSubscription.objects.create(user=parent, endpoint="https://push.example/abc", p256dh="x", auth="y")
    n = notify(parent, "TEST", "Titre", "Corps")
    statuses = {d.channel: d.status for d in n.deliveries.all()}
    assert statuses == {"push": "failed", "email": "sent"}


def test_preferences_mute_non_critical_but_not_service_alerts(referential):
    parent = make_parent()
    NotificationPreference.objects.create(user=parent, email_enabled=False, reminders_enabled=False)
    assert notify(parent, "TEST", "Info", "x").deliveries.count() == 0
    assert notify(parent, "TEST", "Rappel", "x", reminder=True) is None
    assert notify(parent, "TEST", "Alerte", "x", critical=True).deliveries.get().status == "sent"


def test_inbox_api_and_push_subscription(referential):
    parent = make_parent()
    notify(parent, "A", "Un", "1")
    notify(parent, "B", "Deux", "2")
    c, tok = Client(), token_for(parent)
    inbox = api(c, "get", "/notifications", tok).json()
    assert inbox["unread"] == 2 and [i["title"] for i in inbox["items"]] == ["Deux", "Un"]
    assert api(c, "post", f"/notifications/{inbox['items'][0]['id']}/read", tok).json()["unread"] == 1
    assert api(c, "post", "/notifications/read-all", tok).json()["unread"] == 0
    bad = api(c, "post", "/notifications/push-subscriptions", tok, {"endpoint": "http://x", "p256dh": "a", "auth": "b"})
    assert bad.status_code == 400
    ok = api(c, "post", "/notifications/push-subscriptions", tok,
             {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "p256dh": "a", "auth": "b"})
    assert ok.status_code == 201 and PushSubscription.objects.filter(user=parent).count() == 1


# --- Matching --------------------------------------------------------------

def test_eligibility_and_ranking(referential, admin_user):
    parent = make_parent("Bonamoussadi")
    learner = make_learner(parent)
    near, _ = make_tutor(admin_user, "677000001", "Near", hoods=("Bonamoussadi",), years=2)
    far, _ = make_tutor(admin_user, "677000002", "Far", hoods=("Akwa",), years=10)
    make_tutor(admin_user, "677000003", "Applicant", validated=False)
    make_tutor(admin_user, "677000004", "Primary", skills=(("maths", "primary"),))
    make_tutor(admin_user, "677000005", "Yaounde", hoods=("Bastos",), city="Yaoundé")
    full, _ = make_tutor(admin_user, "677000006", "Full")
    full.max_learners = 0
    full.save()

    ranked = engine.recommend(learner, [Subject.objects.get(code="maths")])
    names = [c.tutor.user.first_name for c in ranked]
    assert names == ["Near", "Far"]
    assert "Dessert Bonamoussadi" in ranked[0].reasons


def test_availability_mismatch_excludes_tutor(referential, admin_user):
    from apps.diagnostics.services import submit_form

    parent = make_parent()
    learner = make_learner(parent)
    submit_form(parent_user=parent, learner=learner, data={
        "objectives": ["exam"], "days": ["sat"], "subjects": [{"subject_id": Subject.objects.get(code="maths").id}]})
    weekday_only, _ = make_tutor(admin_user, "677000001", "Weekday")
    scheduling.set_availability(tutor=weekday_only, ranges=[{"weekday": 1, "start_time": time(16), "end_time": time(19)}])
    saturday, _ = make_tutor(admin_user, "677000002", "Saturday")
    scheduling.set_availability(tutor=saturday, ranges=[{"weekday": 5, "start_time": time(9), "end_time": time(12)}])
    names = [c.tutor.user.first_name for c in engine.recommend(learner, [Subject.objects.get(code="maths")])]
    assert names == ["Saturday"]


def test_single_tutor_mode_needs_all_subjects(referential, admin_user):
    parent = make_parent()
    learner = make_learner(parent, subjects=("maths", "physique"))
    make_tutor(admin_user, "677000001", "MathsOnly")
    make_tutor(admin_user, "677000002", "Both", skills=(("maths", "upper_secondary"), ("physique", "upper_secondary")))
    both = engine.recommend(learner, list(Subject.objects.filter(code__in=["maths", "physique"])))
    assert [c.tutor.user.first_name for c in both] == ["Both"]


def test_assign_requires_validated_parent_and_notifies(referential, admin_user):
    parent = make_parent(validated=False)
    learner = make_learner(parent)
    tutor, _ = make_tutor(admin_user, "677000001", "Paul")
    maths = Subject.objects.get(code="maths")
    with pytest.raises(matching.MatchingError):
        matching.assign(actor=admin_user, learner=learner, tutor=tutor, subjects=[maths])
    ParentProfile.objects.filter(user=parent).update(validation_status="validated")
    learner.refresh_from_db()
    [a] = matching.assign(actor=admin_user, learner=learner, tutor=tutor, subjects=[maths])
    assert a.match_score and a.match_score > 50
    assert Notification.objects.filter(user=parent, title="Tuteur affecté").exists()
    assert Notification.objects.filter(user=tutor.user, title="Nouvel élève").exists()
    # Un tuteur déjà affecté pour cette matière n'est plus proposé
    assert engine.recommend(learner, [maths]) == []


def test_admin_recommendation_page_assigns(referential, admin_user):
    parent = make_parent()
    learner = make_learner(parent)
    tutor, _ = make_tutor(admin_user, "677000001", "Paul")
    c = Client()
    c.login(username="root", password="x" * 12)
    url = f"/admin/matching/eleve/{learner.pk}/recommandations/"
    r = c.get(url)
    assert r.status_code == 200 and "Paul T" in r.content.decode()
    c.post(url, {"tutor_id": tutor.pk, "subject_ids": [Subject.objects.get(code="maths").pk]})
    assert learner.assignments.filter(active=True, tutor=tutor).exists()


# --- Créneaux et calendrier ------------------------------------------------

@pytest.fixture
def assigned(referential, admin_user):
    parent = make_parent()
    learner = make_learner(parent)
    tutor, pin = make_tutor(admin_user, "677000001", "Paul")
    [a] = matching.assign(actor=admin_user, learner=learner, tutor=tutor, subjects=[Subject.objects.get(code="maths")])
    return {"parent": parent, "learner": learner, "tutor": tutor, "assignment": a, "admin": admin_user}


def tomorrow_weekday():
    return (timezone.localdate() + timedelta(days=1)).weekday()


def test_slot_respects_availability_and_conflicts(assigned):
    a, admin = assigned["assignment"], assigned["admin"]
    scheduling.set_availability(tutor=a.tutor, ranges=[{"weekday": 2, "start_time": time(15), "end_time": time(19)}])
    with pytest.raises(scheduling.SchedulingError, match="disponibilités"):
        scheduling.create_slot(actor=admin, assignment=a, weekday=2, start_time=time(18), duration_minutes=90)
    scheduling.create_slot(actor=admin, assignment=a, weekday=2, start_time=time(16), duration_minutes=90)
    with pytest.raises(scheduling.SchedulingError, match="Conflit"):
        scheduling.create_slot(actor=admin, assignment=a, weekday=2, start_time=time(17), duration_minutes=60)


def test_sessions_generated_and_calendar_views(assigned, settings):
    settings.SCHEDULING_HORIZON_DAYS = 21
    a, admin = assigned["assignment"], assigned["admin"]
    scheduling.create_slot(actor=admin, assignment=a, weekday=tomorrow_weekday(), start_time=time(16))
    assert a.sessions.count() == 3
    scheduling.generate_all()
    assert a.sessions.count() == 3  # pas de doublon
    assert Notification.objects.filter(user=assigned["parent"], title="Planning confirmé").exists()

    c = Client()
    for user in (assigned["parent"], assigned["learner"].user, assigned["tutor"].user):
        r = api(c, "get", "/scheduling/calendar?days=21", token_for(user))
        assert r.status_code == 200 and len(r.json()) == 3
        assert "677000001" not in r.content.decode()
    nxt = api(c, "get", "/scheduling/next", token_for(assigned["learner"].user)).json()
    assert nxt["subject"] == "Mathématiques" and nxt["tutor"] == "Paul T"


def test_cancel_and_reschedule_rules(assigned):
    a, admin = assigned["assignment"], assigned["admin"]
    scheduling.create_slot(actor=admin, assignment=a, weekday=tomorrow_weekday(), start_time=time(16))
    first, second = a.sessions.order_by("scheduled_start")[:2]
    c = Client()
    learner_tok, parent_tok = token_for(assigned["learner"].user), token_for(assigned["parent"])
    assert api(c, "post", f"/scheduling/sessions/{first.pk}/cancel", learner_tok, {"reason": "malade"}).status_code == 403
    assert api(c, "post", f"/scheduling/sessions/{first.pk}/cancel", parent_tok, {"reason": ""}).status_code == 400
    r = api(c, "post", f"/scheduling/sessions/{first.pk}/cancel", parent_tok, {"reason": "Voyage en famille"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert Notification.objects.filter(user=assigned["tutor"].user, title="Séance annulée").exists()

    tutor_tok = token_for(assigned["tutor"].user)
    assert api(c, "post", f"/scheduling/sessions/{second.pk}/reschedule", parent_tok,
               {"start": "2030-01-01T10:00:00"}).status_code == 403
    clash = timezone.localtime(second.scheduled_start) + timedelta(days=7, minutes=30)  # chevauche la 3e séance
    r = api(c, "post", f"/scheduling/sessions/{second.pk}/reschedule", tutor_tok,
            {"start": clash.replace(tzinfo=None).isoformat()})
    assert r.status_code == 400 and "Conflit" in r.json()["detail"]
    new = timezone.localtime(second.scheduled_start) + timedelta(days=1)
    r = api(c, "post", f"/scheduling/sessions/{second.pk}/reschedule", tutor_tok,
            {"start": new.replace(tzinfo=None).isoformat()})
    assert r.status_code == 200 and r.json()["rescheduled"] is True
    assert Notification.objects.filter(user=assigned["parent"], title="Séance déplacée").exists()


def test_reminders_sent_once_and_paused_when_suspended(assigned):
    a, admin = assigned["assignment"], assigned["admin"]
    scheduling.create_slot(actor=admin, assignment=a, weekday=tomorrow_weekday(), start_time=time(16))
    first = a.sessions.order_by("scheduled_start").first()
    now = first.scheduled_start - timedelta(hours=20)
    assert scheduling.send_reminders(now=now) == 1
    assert scheduling.send_reminders(now=now) == 0
    assert Notification.objects.filter(user=assigned["parent"], event_type="SESSION_REMINDER").count() == 1

    accounts.suspend_parent(actor=admin, parent=assigned["parent"], reason="Impayé après dérogation")
    second = a.sessions.order_by("scheduled_start")[1]
    assert scheduling.send_reminders(now=second.scheduled_start - timedelta(hours=20)) == 0
    assert Notification.objects.filter(user=assigned["tutor"].user, title="Séances suspendues").exists()


def test_ending_assignment_cancels_future_sessions(assigned):
    a, admin = assigned["assignment"], assigned["admin"]
    scheduling.create_slot(actor=admin, assignment=a, weekday=tomorrow_weekday(), start_time=time(16))
    matching.end_assignment(actor=admin, assignment=a, reason="Changement de tuteur")
    assert not a.sessions.filter(status=Session.Status.PLANNED).exists()
    assert not a.slots.filter(active=True).exists()


def test_tutor_availability_api(assigned):
    c, tok = Client(), token_for(assigned["tutor"].user)
    r = api(c, "put", "/scheduling/availability", tok, [
        {"weekday": 2, "start_time": "15:00", "end_time": "19:00"},
        {"weekday": 2, "start_time": "18:00", "end_time": "20:00"}])
    assert r.status_code == 400
    r = api(c, "put", "/scheduling/availability", tok, [{"weekday": 5, "start_time": "08:00", "end_time": "12:00"}])
    assert r.status_code == 200 and api(c, "get", "/scheduling/availability", tok).json()[0]["weekday"] == 5


def test_dashboard_and_new_admin_pages(assigned):
    c = Client()
    c.login(username="root", password="x" * 12)
    assert "Séances aujourd" in c.get("/admin/").content.decode()
    for url in ("/admin/scheduling/session/", "/admin/scheduling/weeklyslot/add/", "/admin/notifications/notification/",
                "/admin/notifications/delivery/", "/admin/matching/matchingsettings/", "/admin/matching/assignment/",
                f"/admin/profiles/learner/{assigned['learner'].pk}/change/"):
        assert c.get(url).status_code == 200, url
    assert Learner.objects.count() == 1 and TutorProfile.objects.count() == 1 and Delivery.objects.exists()
