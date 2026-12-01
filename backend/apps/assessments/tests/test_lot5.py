"""Lot 5 : évaluations à domicile, documents, avis, progression."""
from datetime import date, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.assessments.models import HomeAssessment
from apps.diagnostics.services import learner_profile
from apps.documents.models import Document
from apps.matching import engine, services as matching
from apps.notifications.models import Notification
from apps.progress.models import MonthlyReport
from apps.progress.services import send_monthly_reports
from apps.referential.models import Level, Subject
from apps.reviews.models import Review
from apps.scheduling.models import Session
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for
from apps.tracking.models import SessionReport

pytestmark = pytest.mark.django_db(transaction=True)
PDF = b"%PDF-1.4\n% sujet de test\n"


@pytest.fixture
def ctx(referential):
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    parent = make_parent()
    learner = make_learner(parent)
    tutor, _ = make_tutor(admin, "677000001", "Paul")
    other, _ = make_tutor(admin, "677000002", "Anne")
    [a] = matching.assign(actor=admin, learner=learner, tutor=tutor, subjects=[Subject.objects.get(code="maths")])
    return {"admin": admin, "parent": parent, "learner": learner, "tutor": tutor, "other": other, "a": a}


def confirmed_session(a, when=None):
    when = when or timezone.now() - timedelta(days=2)
    s = Session.objects.create(assignment=a, occurrence_date=when.date(), scheduled_start=when,
                               scheduled_end=when + timedelta(minutes=90), status=Session.Status.CONFIRMED,
                               actual_start=when, actual_end=when + timedelta(minutes=90))
    SessionReport.objects.create(session=s, chapters="Limites", exercises="Ex 1", participation=4,
                                 recommendation="Revoir les limites")
    return s


# --- M17 Évaluations ---------------------------------------------------------

def test_assessment_schedule_grade_and_feeds_profile(ctx):
    c, tok = Client(), token_for(ctx["tutor"].user)
    when = (timezone.now() + timedelta(days=3)).isoformat()
    r = api(c, "post", "/assessments", tok, {"assignment_id": ctx["a"].pk, "scheduled_for": when,
                                             "chapters": ["Limites", "Dérivées"], "max_score": 20})
    assert r.status_code == 201
    aid = r.json()["id"]
    assert Notification.objects.filter(user=ctx["learner"].user, event_type="ASSESSMENT_SCHEDULED").exists()
    # Un autre tuteur ne peut ni programmer ni noter
    other = token_for(ctx["other"].user)
    assert api(c, "post", "/assessments", other, {"assignment_id": ctx["a"].pk, "scheduled_for": when,
                                                  "chapters": ["X"]}).status_code == 400
    assert api(c, "post", f"/assessments/{aid}/grade", other, {"score": 10, "chapter_scores": {}}).status_code == 404
    bad = api(c, "post", f"/assessments/{aid}/grade", tok, {"score": 14, "chapter_scores": {"Limites": 80}})
    assert bad.status_code == 400 and "Dérivées" in bad.json()["detail"]
    r = api(c, "post", f"/assessments/{aid}/grade", tok,
            {"score": 14, "chapter_scores": {"Limites": 85, "Dérivées": 40}, "comment": "Bon travail"})
    assert r.status_code == 200 and r.json()["score_pct"] == 70
    assert Notification.objects.get(user=ctx["parent"], event_type="ASSESSMENT_GRADED").critical
    row = learner_profile(ctx["learner"])[0]
    assert row["source"] == "evaluation" and row["score_pct"] == 70
    assert row["strengths"] == ["Limites"] and row["to_reinforce"] == ["Dérivées"]
    # Le parent et l'élève voient la note
    assert api(c, "get", "/assessments", token_for(ctx["parent"])).json()[0]["score"] == 14
    assert api(c, "get", "/assessments", token_for(ctx["learner"].user)).json()[0]["status"] == "graded"


# --- M18 Documents -----------------------------------------------------------

def upload(c, tok, ctx, **extra):
    data = {"title": "Bac blanc 2025", "kind": "exam", "subject_id": Subject.objects.get(code="maths").pk,
            "level_id": ctx["learner"].level_id, "learner_ids": str(ctx["learner"].pk),
            "file": SimpleUploadedFile("sujet.pdf", PDF, content_type="application/pdf"), **extra}
    return c.post("/api/v1/documents/tutor", data, HTTP_AUTHORIZATION=f"Bearer {tok}")


def test_document_upload_visibility_and_private_download(ctx):
    c, tok = Client(), token_for(ctx["tutor"].user)
    fake = SimpleUploadedFile("sujet.pdf", b"MZ not a pdf", content_type="application/pdf")
    assert upload(c, tok, ctx, file=fake).status_code == 400
    assert upload(c, token_for(ctx["other"].user), ctx).status_code == 400  # pas son élève
    r = upload(c, tok, ctx)
    assert r.status_code == 201
    doc_id = r.json()["id"]
    assert Notification.objects.filter(user=ctx["learner"].user, event_type="DOCUMENT_SHARED").exists()
    ltok = token_for(ctx["learner"].user)
    assert [d["id"] for d in api(c, "get", "/documents/learner", ltok).json()] == [doc_id]
    assert api(c, "get", f"/documents/parent/{ctx['learner'].pk}", token_for(ctx["parent"])).json()[0]["id"] == doc_id
    f = c.get(f"/api/v1/documents/{doc_id}/file", HTTP_AUTHORIZATION=f"Bearer {ltok}")
    assert f.status_code == 200 and b"".join(f.streaming_content).startswith(b"%PDF")
    assert api(c, "get", "/documents/learner", ltok).json()[0]["opened"] is True
    assert c.get(f"/api/v1/documents/{doc_id}/file",
                 HTTP_AUTHORIZATION=f"Bearer {token_for(ctx['other'].user)}").status_code == 404


def test_correction_hidden_until_release_and_library(ctx):
    c, tok = Client(), token_for(ctx["tutor"].user)
    later = (timezone.now() + timedelta(days=2)).isoformat()
    r = upload(c, tok, ctx, kind="correction", title="Corrigé", available_from=later, propose_library="true")
    assert r.status_code == 201
    ltok = token_for(ctx["learner"].user)
    assert api(c, "get", "/documents/learner", ltok).json() == []
    Document.objects.update(available_from=timezone.now() - timedelta(minutes=1))
    assert len(api(c, "get", "/documents/learner", ltok).json()) == 1
    # Bibliothèque : un élève de même classe et matière d'une autre famille le voit après validation admin
    p2 = make_parent(phone="+237699000099")
    l2 = make_learner(p2)
    assert api(c, "get", "/documents/learner", token_for(l2.user)).json() == []
    Document.objects.update(library=Document.Library.APPROVED)
    assert len(api(c, "get", "/documents/learner", token_for(l2.user)).json()) == 1


# --- M20 Avis ----------------------------------------------------------------

def test_review_needs_confirmed_session_one_per_month_and_moderation(ctx):
    c, tok = Client(), token_for(ctx["parent"])
    body = {"assignment_id": ctx["a"].pk, "rating": 5, "comment": ""}
    assert "séance confirmée" in api(c, "post", "/reviews", tok, body).json()["detail"]
    confirmed_session(ctx["a"])
    r = api(c, "post", "/reviews", tok, body)
    assert r.status_code == 201 and r.json()["status"] == "published"
    assert api(c, "post", "/reviews", tok, body).status_code == 400
    Review.objects.create(author=ctx["parent"], assignment=ctx["a"], tutor=ctx["tutor"], period=date(2026, 1, 1),
                          rating=4, comment="Très pédagogue", status="pending")
    mine = api(c, "get", "/reviews/tutor", token_for(ctx["tutor"].user)).json()
    assert mine["count"] == 1 and mine["average"] == 5.0  # l'avis à modérer n'est pas compté


def test_reviews_feed_matching_after_three(ctx):
    t = ctx["tutor"]
    for m, rating in ((1, 5), (2, 5), (3, 3)):
        Review.objects.create(author=ctx["parent"], assignment=ctx["a"], tutor=t, period=date(2026, m, 1),
                              rating=rating)
    from apps.matching.models import MatchingSettings

    t.load = 1
    cand = engine.score(ctx["learner"], t, MatchingSettings.load(), engine._learner_days(ctx["learner"]))
    assert cand and abs(cand.parts["reviews"] - (13 / 3 - 1) / 4) < 0.01
    assert any("Avis des familles" in r for r in cand.reasons)


# --- M16 Progression ---------------------------------------------------------

def test_progress_series_and_monthly_report(ctx):
    last_month = (timezone.localdate().replace(day=1) - timedelta(days=1)).replace(day=10)
    when = timezone.make_aware(timezone.datetime.combine(last_month, timezone.datetime.min.time())) + timedelta(hours=16)
    confirmed_session(ctx["a"], when)
    HomeAssessment.objects.create(assignment=ctx["a"], scheduled_for=when, chapters=["Limites"], status="graded",
                                  score=15, chapter_scores={"Limites": 75}, graded_at=when)
    c = Client()
    r = api(c, "get", f"/progress/learners/{ctx['learner'].pk}", token_for(ctx["parent"]))
    assert r.status_code == 200 and r.json()["series"][0]["points"][0]["pct"] == 75
    assert api(c, "get", f"/progress/learners/{ctx['learner'].pk}",
               token_for(ctx["other"].user)).status_code in (403, 404)
    first = timezone.localdate().replace(day=1)
    assert send_monthly_reports(first + timedelta(days=1)) == 0
    assert send_monthly_reports(first) == 1
    assert send_monthly_reports(first) == 0
    rep = MonthlyReport.objects.get()
    assert rep.content["sessions"] == 1 and rep.content["hours"] == 1.5
    n = Notification.objects.get(user=ctx["parent"], event_type="MONTHLY_REPORT")
    assert "Mathématiques 15/20" in n.body


def test_admin_pages_lot5(ctx):
    c = Client()
    c.force_login(ctx["admin"])
    for url in ("/admin/", "/admin/documents/document/", "/admin/assessments/homeassessment/",
                "/admin/reviews/review/", "/admin/progress/monthlyreport/"):
        assert c.get(url).status_code == 200, url


def test_helper_endpoints_for_screens(ctx):
    c = Client()
    rows = api(c, "get", "/assessments/tutor/assignments", token_for(ctx["tutor"].user)).json()
    assert rows[0]["id"] == ctx["a"].pk and rows[0]["subject"] == "Mathématiques"
    rv = api(c, "get", "/reviews/parent", token_for(ctx["parent"])).json()
    assert rv[0]["can_review"] is False
    confirmed_session(ctx["a"])
    assert api(c, "get", "/reviews/parent", token_for(ctx["parent"])).json()[0]["can_review"] is True
    assert api(c, "get", "/progress/me", token_for(ctx["learner"].user)).status_code == 200
    assert api(c, "get", "/progress/me", token_for(ctx["parent"])).status_code == 403
