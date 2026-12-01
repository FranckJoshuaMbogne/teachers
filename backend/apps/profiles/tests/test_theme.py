from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.matching import services as matching
from apps.referential.models import Subject
from apps.scheduling.models import Session
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for

pytestmark = pytest.mark.django_db(transaction=True)


def test_theme_follows_subject_of_the_day_and_live_session(referential):
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    learner = make_learner(make_parent(), subjects=("maths", "svt"), mode="per_subject")
    paul, _ = make_tutor(admin, "677000001", "Paul")
    anne, _ = make_tutor(admin, "677000002", "Anne", skills=(("svt", "upper_secondary"),))
    [m] = matching.assign(actor=admin, learner=learner, tutor=paul, subjects=[Subject.objects.get(code="maths")])
    [s] = matching.assign(actor=admin, learner=learner, tutor=anne, subjects=[Subject.objects.get(code="svt")])
    c, tok = Client(), token_for(learner.user)
    assert api(c, "get", "/learner/theme", tok).json()["state"] == "none"
    now = timezone.localtime()
    start = now + timedelta(minutes=30) if now.hour < 22 else now + timedelta(minutes=1)
    Session.objects.create(assignment=s, occurrence_date=start.date(), scheduled_start=start,
                           scheduled_end=start + timedelta(minutes=60))
    t = api(c, "get", "/learner/theme", tok).json()
    assert t["state"] == "today" and t["color"] == "#C9E83A" and t["color_ink"] == "#0E1726"  # SVT : vert citron
    Session.objects.create(assignment=m, occurrence_date=now.date(), scheduled_start=now - timedelta(minutes=20),
                           scheduled_end=now + timedelta(minutes=70), status="started", actual_start=now)
    t = api(c, "get", "/learner/theme", tok).json()
    assert t["state"] == "live" and t["subject"] == "Mathématiques" and t["color"] == "#1FA34A"
    assert api(c, "get", "/learner/theme", token_for(paul.user)).status_code == 403
