"""Lot 7 : étudiants et services universitaires, assistant élève, copilote tuteur."""
import json
from datetime import timedelta
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.ai import gateway
from apps.billing.models import PaymentMethod
from apps.campus.models import ServiceProof, ServiceRequest
from apps.campus import services as campus
from apps.diagnostics.models import Question
from apps.finance.models import LedgerEntry
from apps.finance.services import tutor_balance
from apps.matching import services as matching
from apps.notifications.models import Notification
from apps.referential.models import City, Level, Subject
from apps.scheduling.models import Session
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for
from apps.tutoring_ai.models import StudyQuestion
from conftest import last_code

pytestmark = pytest.mark.django_db(transaction=True)
PNG = b"\x89PNG\r\n\x1a\n" + b"preuve"


@pytest.fixture
def ctx(referential):
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    parent = make_parent()
    learner = make_learner(parent)
    tutor, _ = make_tutor(admin, "677000001", "Paul")
    [a] = matching.assign(actor=admin, learner=learner, tutor=tutor, subjects=[Subject.objects.get(code="maths")])
    om = PaymentMethod.objects.create(kind="orange_money", label="Orange Money", account_number="690000000",
                                      beneficiary_name="TEACHERS SARL")
    return {"admin": admin, "parent": parent, "learner": learner, "tutor": tutor, "a": a, "om": om}


def register_student(c):
    r = api(c, "post", "/auth/student/register", None, {"first_name": "Aïcha", "last_name": "Bello",
                                                        "phone": "655443322", "email": "aicha@example.cm",
                                                        "password": "Etudiante-2026!"})
    assert r.status_code == 201 and r.json()["contact_verified"] is False
    assert api(c, "post", "/auth/student/login", None,
               {"phone": "655443322", "password": "Etudiante-2026!"}).status_code == 200  # vérification facultative
    tok = api(c, "post", "/auth/student/verify-otp", None, {"phone": "655443322", "code": last_code()}).json()
    assert tok["role"] == "student"
    return tok["token"]


# --- Étudiants et M32 ---------------------------------------------------------------

def test_student_signup_profile_request_quote_payment_and_tutor(ctx):
    c = Client()
    tok = register_student(c)
    body = {"kind": "thesis", "title": "Mémoire de Master", "description": "Aide pour structurer mon mémoire en économie."}
    assert "Complétez" in api(c, "post", "/campus/requests", tok, body).json()["detail"]
    douala = City.objects.get(name="Douala")
    r = c.patch("/api/v1/campus/me", json.dumps({"university": "Université de Douala", "year": "m1",
                                                 "city_id": douala.pk}),
                content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {tok}")
    assert r.json()["complete"] is True
    r = api(c, "post", "/campus/requests", tok, body)
    assert r.status_code == 201 and r.json()["status"] == "new"
    req = ServiceRequest.objects.get()
    assert Notification.objects.filter(user=ctx["admin"], title="Nouvelle demande étudiante").exists()

    # Devis par l'admin depuis le back-office
    admin = Client()
    admin.force_login(ctx["admin"])
    assert admin.post(f"/admin/campus/servicerequest/{req.pk}/devis/", {"amount": 50000, "note": "4 séances"}).status_code == 302
    assert Notification.objects.filter(user__role="student", event_type="CAMPUS_QUOTE").exists()
    assert api(c, "post", f"/campus/requests/{req.pk}/accept", tok).json()["status"] == "accepted"

    up = lambda tag: c.post(f"/api/v1/campus/requests/{req.pk}/proofs",  # noqa: E731
                            {"method_id": ctx["om"].pk, "amount": 50000, "transaction_ref": "OM123",
                             "file": SimpleUploadedFile("p.png", PNG + tag, content_type="image/png")},
                            HTTP_AUTHORIZATION=f"Bearer {tok}")
    assert up(b"1").status_code == 201
    assert up(b"1").status_code == 400  # même capture
    proof = ServiceProof.objects.get()
    assert admin.get(f"/admin/campus/serviceproof/{proof.pk}/fichier/").status_code == 200
    admin.post("/admin/campus/serviceproof/", {"action": "approve", "_selected_action": [proof.pk]})
    req.refresh_from_db()
    assert req.status == "paid"
    assert LedgerEntry.objects.filter(kind="payment", amount=50000, metadata__campus_request=req.pk).exists()

    # Tuteur désigné après paiement : crédité de sa part et prévenu ; il ne voit pas le numéro de l'étudiant
    campus.assign_tutor(actor=ctx["admin"], request=req, tutor=ctx["tutor"])
    assert tutor_balance(ctx["tutor"]) == 35000
    rows = api(c, "get", "/campus/tutor/requests", token_for(ctx["tutor"].user))
    assert rows.json()[0]["title"] == "Mémoire de Master" and "655443322" not in rows.content.decode()
    assert api(c, "get", "/campus/requests", tok).json()[0]["tutor"] == "Paul"


def test_student_cannot_touch_other_requests_and_roles(ctx):
    c = Client()
    tok = register_student(c)
    assert api(c, "get", "/campus/requests", token_for(ctx["parent"])).status_code == 403
    assert api(c, "post", "/campus/requests/999/accept", tok).status_code == 404


# --- M41 Assistant élève --------------------------------------------------------------

def test_learner_assistant_requires_parent_consent_and_flags_tutor(ctx):
    c = Client()
    ltok, ptok = token_for(ctx["learner"].user), token_for(ctx["parent"])
    maths = Subject.objects.get(code="maths")
    q = {"question": "Comment calculer une limite en +∞ ?", "subject_id": maths.pk, "chapter": "Limites"}
    assert "parent" in api(c, "post", "/tutoring-ai/study", ltok, q).json()["detail"]
    lid = ctx["learner"].pk
    assert api(c, "put", f"/tutoring-ai/parent/learners/{lid}/consent", ptok, {"enabled": True}).json()["enabled"]
    assert api(c, "get", "/tutoring-ai/study/status", ltok).json()["enabled"] is True

    seen = {}

    def spy(system, messages, max_tokens):
        seen["system"], seen["messages"] = system, messages
        return gateway.AIResult(text="Que se passe-t-il pour 1/x quand x devient très grand ?", provider="spy")

    with mock.patch.dict(gateway.PROVIDERS, {"fake": spy}):
        for _ in range(3):
            r = api(c, "post", "/tutoring-ai/study", ltok, q)
            assert r.status_code == 200
    assert "JAMAIS directement la réponse" in seen["system"] and "Léa" not in seen["system"]
    assert Notification.objects.filter(user=ctx["tutor"].user, event_type="AI_NOTION_FLAG").count() == 1
    assert StudyQuestion.objects.filter(flagged_to_tutor=True).count() == 3
    # Matière non suivie refusée
    other = Subject.objects.get(code="chimie")
    assert api(c, "post", "/tutoring-ai/study", ltok, {**q, "subject_id": other.pk}).status_code == 400
    assert len(api(c, "get", "/tutoring-ai/study", ltok).json()) == 3


def test_assistant_falls_back_when_ai_down(ctx):
    from apps.tutoring_ai import services

    services.set_consent(parent_user=ctx["parent"], learner=ctx["learner"], enabled=True)
    with mock.patch.dict(gateway.PROVIDERS, {"fake": lambda *a: (_ for _ in ()).throw(TimeoutError())}):
        q = services.ask(user=ctx["learner"].user, question="Aide moi", subject=None)
    assert "tuteur" in q.answer


# --- M43 Copilote ----------------------------------------------------------------------

def test_copilot_draft_report_and_exercises(ctx):
    c, tok = Client(), token_for(ctx["tutor"].user)
    now = timezone.now()
    s = Session.objects.create(assignment=ctx["a"], occurrence_date=now.date(), scheduled_start=now,
                               scheduled_end=now + timedelta(minutes=90), status="started", actual_start=now)
    notes = "Limites usuelles en +∞\nExercices 3 et 4 p. 45\nDevoir : exercice 8"
    r = api(c, "post", f"/tutoring-ai/copilot/sessions/{s.pk}/draft-report", tok, {"notes": notes}).json()
    assert r["source"] == "ai" or r["source"] == "rules"
    assert "Exercices 3" in r["exercises"] and "exercice 8" in r["homework"]
    other, _ = make_tutor(ctx["admin"], "677000009", "Zoé")
    assert api(c, "post", f"/tutoring-ai/copilot/sessions/{s.pk}/draft-report", token_for(other.user),
               {"notes": notes}).status_code == 400

    payload = {"chapters": "Limites", "exercises": "Ex 3", "homework": "Ex 8", "participation": 9,
               "recommendation": "Revoir"}
    with mock.patch.dict(gateway.PROVIDERS, {"fake": lambda *a: gateway.AIResult(text=json.dumps(payload), provider="x")}):
        r = api(c, "post", f"/tutoring-ai/copilot/sessions/{s.pk}/draft-report", tok, {"notes": notes}).json()
    assert r["source"] == "ai" and r["participation"] == 3  # valeur hors limites corrigée

    maths, tle = Subject.objects.get(code="maths"), Level.objects.get(code="TLE")
    qn = Question.objects.create(subject=maths, chapter="Limites", statement="lim 1/x en +∞ ?", choices=["0", "1"],
                                 correct_index=0, status="validated")
    qn.levels.add(tle)
    r = api(c, "post", "/tutoring-ai/copilot/exercises", tok,
            {"subject_id": maths.pk, "level_id": tle.pk, "chapter": "Limites", "count": 3}).json()
    assert r["source"] == "bank" and "lim 1/x" in r["text"] and "Réponse : A" in r["text"]
    assert api(c, "post", "/tutoring-ai/copilot/exercises", tok,
               {"subject_id": Subject.objects.get(code="chimie").pk, "chapter": "x"}).status_code == 400


def test_admin_pages_lot7(ctx):
    c = Client()
    c.force_login(ctx["admin"])
    for url in ("/admin/", "/admin/campus/studentprofile/", "/admin/campus/servicerequest/",
                "/admin/campus/serviceproof/", "/admin/tutoring_ai/studyquestion/",
                "/admin/tutoring_ai/learneraiconsent/"):
        assert c.get(url).status_code == 200, url
