import json
import re

import pytest
from django.test import Client

from apps.accounts.models import User
from conftest import last_code
from apps.diagnostics.models import Question
from apps.matching.models import Assignment
from apps.profiles.models import Learner
from apps.profiles.services import create_tutor
from apps.referential.models import Level, Subject

pytestmark = pytest.mark.django_db


def call(client, method, url, data=None, token=None):
    kw = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    if method == "get":
        return client.get(f"/api/v1{url}", **kw)
    return client.post(f"/api/v1{url}", json.dumps(data or {}), content_type="application/json", **kw)


def parent_with_child(client, phone="699112233"):
    call(client, "post", "/auth/parent/register", {"first_name": "Mireille", "last_name": "M", "phone": phone,
                                                   "email": f"p{phone}@example.cm", "password": "Douala-2026!"})
    code = last_code()
    token = call(client, "post", "/auth/parent/verify-otp", {"phone": phone, "code": code}).json()["token"]
    level = Level.objects.get(subsystem__code="FR", code="3E")
    body = call(client, "post", "/parent/learners", {
        "first_name": "Junior", "last_name": "M", "sex": "M", "birth_year": 2011, "subsystem": "FR",
        "level_id": level.id, "subject_ids": [Subject.objects.get(code="maths").id], "consent": True,
    }, token).json()
    learner_token = call(client, "post", "/auth/learner/login",
                         {"identifier": body["learner"]["matricule"], "pin": body["pin"]}).json()["token"]
    return token, body["learner"]["id"], learner_token


def make_questions(n, status="validated", level_code="3E"):
    maths, level = Subject.objects.get(code="maths"), Level.objects.get(subsystem__code="FR", code=level_code)
    out = []
    for i in range(n):
        q = Question.objects.create(subject=maths, chapter="Fractions" if i % 2 else "Équations",
                                    statement=f"Question {i}", choices=["a", "b", "c"], correct_index=1, status=status)
        q.levels.add(level)
        out.append(q)
    return out


def test_parent_fills_form_and_profile_uses_declared_average(referential):
    c = Client()
    token, learner_id, _ = parent_with_child(c)
    r = call(c, "post", f"/diagnostics/learners/{learner_id}", {
        "objectives": ["raise_average", "exam"], "days": ["mon", "wed"], "slots": ["evening"],
        "sessions_per_week": 3, "subjects": [{"subject_id": Subject.objects.get(code="maths").id,
                                              "recent_average": 8.5, "feeling": 1,
                                              "difficult_chapters": "Fractions, Théorème de Thalès"}],
    }, token)
    assert r.status_code == 201, r.content
    row = r.json()["profile"][0]
    assert row["score_pct"] == 42 and row["source"] == "form" and row["confidence"] == "low"
    assert row["to_reinforce"] == ["Fractions", "Théorème de Thalès"]
    assert "Reprendre les bases" in row["recommendation"]


def test_other_parent_and_unassigned_tutor_cannot_read_diagnostic(referential):
    c = Client()
    _, learner_id, _ = parent_with_child(c)
    other_token, _, _ = parent_with_child(Client(), phone="699445566")
    assert call(c, "get", f"/diagnostics/learners/{learner_id}", token=other_token).status_code == 404

    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    tutor, pin = create_tutor(actor=admin, phone="677000111", first_name="Paul", last_name="N")
    t_token = call(c, "post", "/auth/tutor/login", {"identifier": "677000111", "pin": pin}).json()["token"]
    assert call(c, "get", f"/diagnostics/learners/{learner_id}", token=t_token).status_code == 404
    Assignment.objects.create(learner_id=learner_id, tutor=tutor, subject=Subject.objects.get(code="maths"))
    assert call(c, "get", f"/diagnostics/learners/{learner_id}", token=t_token).status_code == 200


def test_placement_test_requires_enough_validated_questions(referential):
    c = Client()
    _, _, learner_token = parent_with_child(c)
    make_questions(10, status="draft")
    make_questions(4)
    [row] = call(c, "get", "/diagnostics/tests", token=learner_token).json()
    assert row["available"] is False  # matière listée « bientôt », pas cachée
    maths = Subject.objects.get(code="maths")
    r = call(c, "post", f"/diagnostics/tests/{maths.id}/start", token=learner_token)
    assert r.status_code == 400 and "pas encore disponible" in r.json()["detail"]


def test_placement_test_scoring_and_no_answer_leak(referential):
    c = Client()
    _, learner_id, learner_token = parent_with_child(c)
    make_questions(6)
    make_questions(3, level_code="TLE")  # autre classe : jamais proposées
    maths = Subject.objects.get(code="maths")
    assert call(c, "get", "/diagnostics/tests", token=learner_token).json()[0]["subject_id"] == maths.id

    r = call(c, "post", f"/diagnostics/tests/{maths.id}/start", token=learner_token)
    assert r.status_code == 200
    test = r.json()
    assert len(test["questions"]) == 6
    assert "correct_index" not in r.content.decode()

    by_id = {q.pk: q for q in Question.objects.all()}
    answers = {}
    for q in test["questions"]:
        right = by_id[q["id"]].chapter == "Équations"
        answers[str(q["id"])] = 1 if right else 0
    r = call(c, "post", f"/diagnostics/tests/run/{test['test_id']}/submit", {"answers": answers}, learner_token)
    assert r.status_code == 200, r.content
    res = r.json()
    assert res["score_pct"] == 50
    assert res["chapter_scores"] == {"Équations": 100, "Fractions": 0}
    assert res["confidence"] == "low"
    assert "Fractions" in res["recommendation"]
    # Un test terminé ne se resoumet pas
    again = call(c, "post", f"/diagnostics/tests/run/{test['test_id']}/submit", {"answers": answers}, learner_token)
    assert again.status_code == 400

    profile = call(c, "get", "/diagnostics/me", token=learner_token).json()["profile"][0]
    assert profile["source"] == "test" and profile["score_pct"] == 50
    assert profile["strengths"] == ["Équations"] and profile["to_reinforce"] == ["Fractions"]
    assert Learner.objects.get(pk=learner_id).placement_tests.count() == 1


def test_ai_drafts_questions_and_test_opens_after_validation(referential, monkeypatch):
    from apps.ai import gateway
    from apps.diagnostics import services

    c = Client()
    _, _, learner_token = parent_with_child(c)
    admin = User.objects.create_superuser("root", password="x" * 12)
    payload = json.dumps([{"chapter": "Équations", "statement": f"Résoudre 2x + {i} = {i + 4}",
                           "choices": ["x = 1", "x = 2", "x = 3", "x = 4"], "correct_index": 1,
                           "explanation": "2x = 4"} for i in range(6)]
                         + [{"statement": "invalide", "choices": ["a"], "correct_index": 3}])
    monkeypatch.setattr(gateway, "complete", lambda **kw: gateway.AIResult(text="Voici :\n" + payload, provider="t"))
    rows = services.coverage()
    assert len(rows) == 1 and rows[0]["learners"] == 1 and not rows[0]["ready"]

    staff = Client()
    staff.force_login(admin)
    page = staff.get("/admin/banque-questions/")
    assert page.status_code == 200 and "pas encore de test" in page.content.decode()
    maths, level = Subject.objects.get(code="maths"), Level.objects.get(subsystem__code="FR", code="3E")
    n = services.generate_draft_questions(actor=admin, subject=maths, level=level, count=10)
    assert n == 6 and Question.objects.filter(status="draft", levels=level).count() == 6
    assert call(c, "get", "/diagnostics/tests", token=learner_token).json()[0]["available"] is False
    services.validate_questions(actor=admin, questions=Question.objects.filter(status="draft"))
    assert call(c, "get", "/diagnostics/tests", token=learner_token).json()[0]["available"] is True
    assert services.coverage()[0]["ready"]
