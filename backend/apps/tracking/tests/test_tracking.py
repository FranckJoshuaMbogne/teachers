from datetime import time, timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts import services as accounts
from apps.matching import services as matching
from apps.notifications.models import Notification
from apps.referential.models import Subject
from apps.scheduling import services as scheduling
from apps.scheduling.models import Session
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for
from apps.support.models import Ticket
from apps.tracking import services as tracking

pytestmark = pytest.mark.django_db(transaction=True)

REPORT = {"chapters": "Fonctions : limites", "exercises": "Exercices 3 à 7 p. 45", "participation": 4,
          "homework": "Exercice 8", "recommendation": "Revoir les limites usuelles"}


@pytest.fixture
def ctx(referential):
    from apps.accounts.models import User

    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    parent = make_parent()
    learner = make_learner(parent)
    tutor, _ = make_tutor(admin, "677000001", "Paul")
    [a] = matching.assign(actor=admin, learner=learner, tutor=tutor, subjects=[Subject.objects.get(code="maths")])
    now = timezone.localtime()
    start = (now + timedelta(minutes=10)).replace(second=0, microsecond=0)
    s = Session.objects.create(assignment=a, occurrence_date=start.date(), scheduled_start=start,
                               scheduled_end=start + timedelta(minutes=90))
    return {"admin": admin, "parent": parent, "learner": learner, "tutor": tutor, "a": a, "s": s}


def test_code_visible_to_learner_and_parent_never_to_tutor(ctx):
    c, s = Client(), ctx["s"]
    codes = api(c, "get", "/tracking/codes", token_for(ctx["learner"].user)).json()
    assert codes == [{"session_id": s.pk, "subject": "Mathématiques", "learner": "Léa", "start": codes[0]["start"],
                      "code": s.start_code}]
    assert api(c, "get", "/tracking/parent/codes", token_for(ctx["parent"])).json()[0]["code"] == s.start_code
    tutor_tok = token_for(ctx["tutor"].user)
    assert api(c, "get", "/tracking/codes", tutor_tok).status_code == 403
    for url in ("/scheduling/calendar", f"/tracking/sessions/{s.pk}"):
        assert s.start_code not in api(c, "get", url, tutor_tok).content.decode().replace(str(s.pk), "")


def test_full_session_lifecycle_with_notifications(ctx):
    c, s = Client(), ctx["s"]
    tok = token_for(ctx["tutor"].user)
    bad = api(c, "post", f"/tracking/sessions/{s.pk}/start", tok, {"code": "0000" if s.start_code != "0000" else "1111"})
    assert bad.status_code == 400 and "Code incorrect" in bad.json()["detail"]
    r = api(c, "post", f"/tracking/sessions/{s.pk}/start", tok, {"code": s.start_code})
    assert r.status_code == 200 and r.json()["status"] == "started"
    started = Notification.objects.get(user=ctx["parent"], event_type="SESSION_STARTED")
    assert "a commencé à" in started.body and started.critical

    r = api(c, "post", f"/tracking/sessions/{s.pk}/finish", tok, {**REPORT, "chapters": ""})
    assert r.status_code == 400
    Session.objects.filter(pk=s.pk).update(actual_start=timezone.now() - timedelta(minutes=92))
    r = api(c, "post", f"/tracking/sessions/{s.pk}/finish", tok, REPORT)
    body = r.json()
    assert r.status_code == 200 and body["status"] == "completed" and body["duration_minutes"] == 92
    assert body["report"]["homework"] == "Exercice 8"
    done = Notification.objects.get(user=ctx["parent"], event_type="SESSION_COMPLETED")
    assert "Durée enregistrée : 1 h 32" in done.body

    ptok = token_for(ctx["parent"])
    r = api(c, "post", f"/tracking/sessions/{s.pk}/confirm", ptok)
    assert r.json()["status"] == "confirmed"


def test_code_attempts_are_limited(ctx, settings):
    c, s = Client(), ctx["s"]
    tok = token_for(ctx["tutor"].user)
    wrong = "0000" if s.start_code != "0000" else "1111"
    for _ in range(settings.SESSION_CODE_MAX_ATTEMPTS):
        api(c, "post", f"/tracking/sessions/{s.pk}/start", tok, {"code": wrong})
    r = api(c, "post", f"/tracking/sessions/{s.pk}/start", tok, {"code": s.start_code})
    assert r.status_code == 400 and "Trop de codes" in r.json()["detail"]
    # Secours : le parent valide depuis son espace
    r = api(c, "post", f"/tracking/sessions/{s.pk}/parent-start", token_for(ctx["parent"]))
    assert r.status_code == 200 and r.json()["status"] == "started"


def test_start_window_and_offline_sync(ctx):
    s = ctx["s"]
    Session.objects.filter(pk=s.pk).update(scheduled_start=timezone.now() + timedelta(hours=3),
                                           scheduled_end=timezone.now() + timedelta(hours=4, minutes=30))
    s.refresh_from_db()
    with pytest.raises(tracking.TrackingError, match="30 min avant"):
        tracking.start(tutor=ctx["tutor"].user, session=s, code=s.start_code)
    Session.objects.filter(pk=s.pk).update(scheduled_start=timezone.now() - timedelta(minutes=40),
                                           scheduled_end=timezone.now() + timedelta(minutes=50))
    s.refresh_from_db()
    device = timezone.now() - timedelta(minutes=35)
    s = tracking.start(tutor=ctx["tutor"].user, session=s, code=s.start_code, device_time=device, offline=True)
    assert s.deferred_validation and s.actual_start == device


def test_dispute_opens_ticket_and_window_closes(ctx):
    s = ctx["s"]
    tracking.start(tutor=ctx["tutor"].user, session=s, code=s.start_code)
    Session.objects.filter(pk=s.pk).update(actual_start=timezone.now() - timedelta(minutes=60))
    s.refresh_from_db()
    tracking.finish(tutor=ctx["tutor"].user, session=s, report=REPORT)
    c, ptok = Client(), token_for(ctx["parent"])
    assert api(c, "post", f"/tracking/sessions/{s.pk}/dispute", ptok, {"reason": "court"}).status_code == 400
    r = api(c, "post", f"/tracking/sessions/{s.pk}/dispute", ptok,
            {"reason": "Le tuteur est parti après 45 minutes seulement."})
    assert r.json()["status"] == "disputed"
    t = Ticket.objects.get(category="dispute")
    assert t.session_id == s.pk
    assert Notification.objects.filter(user=ctx["admin"], event_type="STAFF_ALERT").exists()
    assert Notification.objects.filter(user=ctx["tutor"].user, event_type="SESSION_DISPUTED").exists()


def test_watch_late_alert_forgotten_end_and_auto_confirm(ctx):
    s = ctx["s"]
    later = s.scheduled_start + timedelta(minutes=20)
    assert tracking.watch(now=later)["late"] == 1
    assert tracking.watch(now=later)["late"] == 0
    assert Notification.objects.filter(user=ctx["parent"], event_type="TUTOR_LATE").count() == 1

    tracking.start(tutor=ctx["tutor"].user, session=s, code=s.start_code)
    assert tracking.watch(now=s.scheduled_end + timedelta(minutes=61))["end_reminders"] == 1
    with pytest.raises(tracking.TrackingError):
        tracking.admin_close(actor=ctx["admin"], session=s, actual_end=timezone.now(), reason="")
    s.refresh_from_db()
    tracking.admin_close(actor=ctx["admin"], session=s, actual_end=timezone.now(), reason="Confirmé par la mère")
    s.refresh_from_db()
    assert s.status == "completed" and s.closed_by_admin_reason
    assert tracking.watch(now=timezone.now() + timedelta(hours=25))["auto_confirmed"] == 1


def test_online_rescue_request_and_link(ctx):
    s = ctx["s"]
    c, ptok = Client(), token_for(ctx["parent"])
    r = api(c, "post", f"/tracking/sessions/{s.pk}/online", ptok, {"reason": "Toute la famille est en déplacement"})
    assert r.status_code == 200 and r.json()["mode"] == "online"
    with pytest.raises(tracking.TrackingError):
        tracking.set_meeting_url(actor=ctx["admin"], session=s, url="https://zoom.us/j/1")
    s.refresh_from_db()
    tracking.set_meeting_url(actor=ctx["admin"], session=s, url="https://meet.google.com/abc-defg-hij")
    assert Notification.objects.filter(user=ctx["learner"].user, event_type="ONLINE_LINK_READY").exists()
    s.refresh_from_db()
    started = tracking.start(tutor=ctx["tutor"].user, session=s)
    assert started.start_method == "en_ligne"


def test_suspended_family_cannot_start(ctx):
    accounts.suspend_parent(actor=ctx["admin"], parent=ctx["parent"], reason="Impayé après dérogation")
    s = ctx["s"]
    with pytest.raises(tracking.TrackingError, match="suspendues"):
        tracking.start(tutor=ctx["tutor"].user, session=s, code=s.start_code)


def test_calendar_shows_actions(ctx):
    scheduling.set_availability(tutor=ctx["tutor"], ranges=[{"weekday": d, "start_time": time(6), "end_time": time(22)}
                                                             for d in range(7)])
    c = Client()
    item = next(i for i in api(c, "get", "/scheduling/calendar", token_for(ctx["tutor"].user)).json()
                if i["id"] == ctx["s"].pk)
    assert item["can_start"] and not item["can_finish"]
    pitem = next(i for i in api(c, "get", "/scheduling/calendar", token_for(ctx["parent"])).json()
                 if i["id"] == ctx["s"].pk)
    assert pitem["can_go_online"] and pitem["can_start"]
