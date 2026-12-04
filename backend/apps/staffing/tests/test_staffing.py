"""Emplois du temps, absences, remplacements, changement de tuteur, validation manuelle, groupes automatiques."""
from datetime import time, timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.billing.models import Invoice, InvoiceLine, PaymentProof
from apps.billing import services as billing
from apps.chat.models import GroupMembership
from apps.finance.models import LedgerEntry
from apps.matching import services as matching
from apps.notifications.models import Notification
from apps.profiles.models import TutorProfile
from apps.recruitment.models import TutorSkill
from apps.referential.models import Neighborhood, Subject
from apps.scheduling import services as scheduling
from apps.scheduling.models import Session
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for
from apps.staffing import services
from apps.staffing.models import Replacement, TutorAbsence

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def ctx(referential):
    admin = User.objects.create_superuser("root", password="x" * 12)
    parent = make_parent()
    learner = make_learner(parent)
    paul, _ = make_tutor(admin, "677000001", "Paul")
    anne, _ = make_tutor(admin, "677000002", "Anne")
    zoe, _ = make_tutor(admin, "677000003", "Zoe")
    [a] = matching.assign(actor=admin, learner=learner, tutor=paul, subjects=[Subject.objects.get(code="maths")])
    a.monthly_amount_xaf = 40000
    a.save()
    wd = (timezone.localdate() + timedelta(days=3)).weekday()
    slot = scheduling.create_slot(actor=admin, assignment=a, weekday=wd, start_time=time(16), duration_minutes=90)
    return {"admin": admin, "parent": parent, "learner": learner, "paul": paul, "anne": anne, "zoe": zoe, "a": a,
            "slot": slot}


def upcoming(a):
    return list(Session.objects.filter(assignment=a, status="planned").order_by("scheduled_start"))


def test_absence_request_approve_and_replace_whole_period(ctx):
    c = Client()
    ptok = token_for(ctx["paul"].user)
    first = upcoming(ctx["a"])[0]
    start = timezone.localtime(first.scheduled_start).date()
    r = api(c, "post", "/staffing/tutor/absences", ptok, {"start_date": start.isoformat(),
                                                         "end_date": (start + timedelta(days=8)).isoformat(),
                                                         "kind": "illness", "reason": "Paludisme"})
    assert r.status_code == 201 and r.json()["sessions"] == 2
    ab = TutorAbsence.objects.get()
    assert Notification.objects.filter(user=ctx["admin"], title="Demande d'absence").exists()

    adm = Client()
    adm.force_login(ctx["admin"])
    page = adm.get(f"/admin/absences/{ab.pk}/")
    assert page.status_code == 200 and b"Anne" in page.content and b"Paul" in page.content
    adm.post(f"/admin/absences/{ab.pk}/", {"action": "approve", "note": "Bon rétablissement"})
    adm.post(f"/admin/absences/{ab.pk}/", {"action": "replace_all", "assignment_id": ctx["a"].pk,
                                            "substitute_id": ctx["anne"].pk})
    ab.refresh_from_db()
    assert ab.status == "approved" and Replacement.objects.filter(substitute=ctx["anne"], active=True).exists()
    subs = [s for s in upcoming(ctx["a"]) if s.substitute_id == ctx["anne"].pk]
    assert len(subs) == 2
    assert Notification.objects.filter(user=ctx["parent"], event_type="SESSION_SUBSTITUTED").exists()
    assert Notification.objects.filter(user=ctx["anne"].user, title="Remplacement confié").exists()

    # Le remplaçant voit la séance et peut la démarrer ; le titulaire la voit « remplacée » sans pouvoir la démarrer.
    atok = token_for(ctx["anne"].user)
    cal_a = api(c, "get", f"/scheduling/calendar?start={start.isoformat()}&days=10", atok).json()
    assert cal_a[0]["is_substitute"] and cal_a[0]["tutor"].startswith("Anne")
    cal_p = api(c, "get", f"/scheduling/calendar?start={start.isoformat()}&days=10", ptok).json()
    assert cal_p[0]["substitute"].startswith("Anne") and cal_p[0]["can_reschedule"] is False
    s = subs[0]
    Session.objects.filter(pk=s.pk).update(scheduled_start=timezone.now() - timedelta(minutes=5),
                                           scheduled_end=timezone.now() + timedelta(minutes=85))
    s.refresh_from_db()
    assert api(c, "post", f"/tracking/sessions/{s.pk}/start", ptok, {"code": s.start_code}).status_code in (400, 404)
    assert api(c, "post", f"/tracking/sessions/{s.pk}/start", atok, {"code": s.start_code}).status_code == 200


def test_replacement_applies_to_generated_sessions_and_can_end(ctx):
    today = timezone.localdate()
    rep = services.create_replacement(actor=ctx["admin"], assignment=ctx["a"], substitute=ctx["anne"], start=today,
                                      end=today + timedelta(days=60), reason="Stage du tuteur")
    Session.objects.filter(assignment=ctx["a"]).delete()
    scheduling.generate_for_slot(ctx["slot"], horizon_days=20)
    assert all(s.substitute_id == ctx["anne"].pk for s in upcoming(ctx["a"]))
    services.end_replacement(actor=ctx["admin"], replacement=rep)
    assert all(s.substitute_id is None for s in upcoming(ctx["a"]))


def test_single_day_substitution_checks_skill_and_clash(ctx):
    s = upcoming(ctx["a"])[0]
    TutorSkill.objects.filter(tutor=ctx["zoe"]).delete()
    with pytest.raises(services.StaffingError, match="compétence"):
        services.substitute_session(actor=ctx["admin"], session=s, substitute=ctx["zoe"], note="Absence")
    other = make_learner(make_parent(phone="+237699000777"))
    [b] = matching.assign(actor=ctx["admin"], learner=other, tutor=ctx["anne"], subjects=[Subject.objects.get(code="maths")])
    Session.objects.create(assignment=b, occurrence_date=s.occurrence_date, scheduled_start=s.scheduled_start,
                           scheduled_end=s.scheduled_end)
    with pytest.raises(services.StaffingError, match="déjà une séance"):
        services.substitute_session(actor=ctx["admin"], session=s, substitute=ctx["anne"], note="Absence")
    assert services.substitute_candidates(ctx["a"], [s]) == [] or all(
        c.tutor.pk != ctx["anne"].pk for c in services.substitute_candidates(ctx["a"], [s]))


def test_tutor_credit_split_by_sessions_taught(ctx):
    a = ctx["a"]
    period = timezone.localdate().replace(day=1)
    for i, sub in enumerate([None, None, ctx["anne"]]):
        st = timezone.make_aware(timezone.datetime.combine(period + timedelta(days=i), time(10)))
        Session.objects.create(assignment=a, occurrence_date=st.date(), scheduled_start=st,
                               scheduled_end=st + timedelta(minutes=90), status="confirmed", substitute=sub)
    inv = Invoice.objects.create(parent=a.learner.parent, period=period, number="T-1", base_amount=40000,
                                 due_date=period + timedelta(days=35))
    InvoiceLine.objects.create(invoice=inv, assignment=a, label="Maths", amount=40000)
    from apps.billing.models import PaymentMethod

    m = PaymentMethod.objects.create(kind="orange_money", label="OM", account_number="1", beneficiary_name="T",
                                     instructions="x")
    proof = PaymentProof.objects.create(invoice=inv, method=m, amount_declared=40000, sha256="x", screenshot="p.png")
    billing.approve_proof(actor=ctx["admin"], proof=proof)
    credits = {e.tutor_id: e.amount for e in LedgerEntry.objects.filter(kind="tutor_credit")}
    total = round(40000 * float(a.effective_share_percent) / 100)
    assert credits[ctx["anne"].pk] == round(total / 3) and credits[ctx["paul"].pk] + credits[ctx["anne"].pk] == total


def test_change_tutor_moves_slots_and_sessions(ctx):
    adm = Client()
    adm.force_login(ctx["admin"])
    before = len(upcoming(ctx["a"]))
    r = adm.post(f"/admin/affectations/{ctx['a'].pk}/suivi/", {"action": "change", "tutor_id": ctx["anne"].pk,
                                                               "effective": timezone.localdate().isoformat(),
                                                               "reason": "Demande de la famille"})
    assert r.status_code == 302
    ctx["a"].refresh_from_db()
    assert not ctx["a"].active
    new = ctx["learner"].assignments.get(active=True)
    assert new.tutor == ctx["anne"] and new.monthly_amount_xaf == 40000
    assert len(upcoming(new)) >= before and not upcoming(ctx["a"])
    assert new.slots.filter(active=True).count() == 1
    assert Notification.objects.filter(user=ctx["parent"], event_type="TUTOR_CHANGED").exists()
    assert Notification.objects.filter(user=ctx["paul"].user, title="Fin de suivi").exists()


def test_learner_absence_cancels_sessions(ctx):
    c = Client()
    s = upcoming(ctx["a"])[0]
    d = timezone.localtime(s.scheduled_start).date()
    r = api(c, "post", f"/staffing/parent/learners/{ctx['learner'].pk}/absences", token_for(ctx["parent"]),
            {"start_date": d.isoformat(), "end_date": d.isoformat(), "reason": "Voyage familial"})
    assert r.status_code == 201 and r.json()["cancelled_sessions"] == 1
    s.refresh_from_db()
    assert s.status == "cancelled"
    assert Notification.objects.filter(user=ctx["paul"].user, event_type="SESSION_CANCELLED").exists()


def test_manual_validation_and_auto_groups(ctx):
    t = TutorProfile.objects.create(user=User.objects.create_user("+237677000099", phone="+237677000099", role="tutor",
                                                                  first_name="Eric", last_name="N"))
    t.subjects.set([Subject.objects.get(code="physique")])
    t.neighborhoods.set([Neighborhood.objects.get(name="Bonamoussadi")])
    from apps.recruitment import services as recruitment

    with pytest.raises(recruitment.RecruitmentError):
        recruitment.approve(actor=ctx["admin"], tutor=t)
    recruitment.approve(actor=ctx["admin"], tutor=t, force_reason="Ancien enseignant connu de la direction")
    t.refresh_from_db()
    assert t.validation_status == "validated" and t.skills.filter(validated=True, subject__code="physique").exists()
    names = set(GroupMembership.objects.filter(tutor=t).values_list("group__name", flat=True))
    assert any("Physique" in n for n in names) and any("Bonamoussadi" in n for n in names)
    # Nouveau quartier → groupe rejoint automatiquement
    t.neighborhoods.add(Neighborhood.objects.get(name="Akwa"))
    assert GroupMembership.objects.filter(tutor=t, group__name__contains="Akwa").exists()


def test_timetable_admin(ctx):
    adm = Client()
    adm.force_login(ctx["admin"])
    first = upcoming(ctx["a"])[0]
    r = adm.get(f"/admin/emploi-du-temps/?semaine={timezone.localtime(first.scheduled_start).date().isoformat()}")
    assert r.status_code == 200 and b"tch-tt-block" in r.content
    r = adm.post("/admin/emploi-du-temps/", {"action": "add_slot", "assignment_id": ctx["a"].pk, "weekday": 5,
                                             "start_time": "09:00", "duration": 90})
    assert r.status_code == 302 and ctx["a"].slots.filter(weekday=5, active=True).exists()
    r = adm.post("/admin/emploi-du-temps/", {"action": "add_slot", "assignment_id": ctx["a"].pk, "weekday": 5,
                                             "start_time": "09:30", "duration": 90}, follow=True)
    assert "Conflit" in r.content.decode()
    assert adm.get(f"/admin/emploi-du-temps/?tuteur={ctx['paul'].pk}").status_code == 200
    assert adm.get("/admin/").status_code == 200
    for url in ("/admin/staffing/tutorabsence/", "/admin/staffing/replacement/", "/admin/staffing/learnerabsence/"):
        assert adm.get(url).status_code == 200
