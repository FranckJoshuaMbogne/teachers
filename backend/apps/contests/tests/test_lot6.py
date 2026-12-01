"""Lot 6 : concours, tests blancs, passerelle IA, plan de préparation, assistant Direction."""
import json
from datetime import date, timedelta
from unittest import mock

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.ai import gateway
from apps.ai.models import AIFeature, AIUsage
from apps.assistant.models import AssistantMessage
from apps.chat.models import Message
from apps.contests import services
from apps.contests.models import Contest, ContestAlert, MockAttempt, MockExam, PrepPlan
from apps.diagnostics.models import Question
from apps.notifications.models import Notification
from apps.referential.models import Level, Subject
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def ctx(referential):
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    parent = make_parent()
    learner = make_learner(parent, subjects=("maths", "physique"))
    tutor, _ = make_tutor(admin, "677000001", "Paul")
    maths, phys = Subject.objects.get(code="maths"), Subject.objects.get(code="physique")
    c = Contest.objects.create(name="Polytechnique Yaoundé", organizer="ENSP", track="after_bac",
                               exam_date=timezone.localdate() + timedelta(days=45),
                               registration_closes=timezone.localdate() + timedelta(days=7))
    c.subjects.set([maths, phys])
    tle = Level.objects.get(code="TLE")
    for i in range(8):
        q = Question.objects.create(subject=maths, chapter="Suites" if i % 2 else "Limites", statement=f"Q{i}",
                                    choices=["a", "b", "c"], correct_index=i % 3, status="validated")
        q.levels.add(tle)
    m = MockExam.objects.create(title="Maths ENSP", contest=c, subject=maths, level=tle, question_count=6,
                                duration_minutes=20)
    return {"admin": admin, "parent": parent, "learner": learner, "tutor": tutor, "c": c, "mock": m}


# --- M30 --------------------------------------------------------------------------

def test_publication_announces_to_final_year_families_and_hidden_before(ctx):
    c = Client()
    tok = token_for(ctx["learner"].user)
    assert api(c, "get", "/contests", tok).json() == []
    ctx["c"].published = True
    ctx["c"].save()
    assert services.announce(ctx["c"]) == 2  # élève de Terminale + son parent
    assert Notification.objects.filter(user=ctx["parent"], event_type="CONTEST_PUBLISHED").exists()
    rows = api(c, "get", "/contests", tok).json()
    assert rows[0]["name"] == "Polytechnique Yaoundé" and rows[0]["days_to_exam"] == 45
    assert api(c, "post", f"/contests/{ctx['c'].pk}/follow", tok).json()["followed"] is True


def test_alerts_follow_calendar_once(ctx):
    ctx["c"].published = True
    ctx["c"].save()
    services.follow(ctx["learner"].user, ctx["c"])
    today = timezone.localdate()
    assert services.send_alerts(today) == 1  # clôture des inscriptions à J-7
    assert services.send_alerts(today) == 0
    assert services.send_alerts(today + timedelta(days=15)) == 1  # épreuve à J-30
    assert ContestAlert.objects.count() == 2


def test_admin_publish_action_and_date_change(ctx):
    c = Client()
    c.force_login(ctx["admin"])
    r = c.post("/admin/contests/contest/", {"action": "publish_and_announce", "_selected_action": [ctx["c"].pk]})
    assert r.status_code == 302 and Contest.objects.get().published
    ctx["c"].refresh_from_db()
    services.follow(ctx["learner"].user, ctx["c"])
    url = f"/admin/contests/contest/{ctx['c'].pk}/change/"
    form = {"name": "Polytechnique Yaoundé", "organizer": "ENSP", "track": "after_bac", "published": "on",
            "exam_date": (timezone.localdate() + timedelta(days=50)).isoformat(),
            "registration_closes": ctx["c"].registration_closes.isoformat(),
            "subjects": [s.pk for s in ctx["c"].subjects.all()]}
    assert c.post(url, form).status_code == 302
    assert Notification.objects.filter(user=ctx["learner"].user, event_type="CONTEST_UPDATED").exists()
    call_command("seed_contests")
    assert Contest.objects.filter(published=False).count() == 10


# --- M31 --------------------------------------------------------------------------

def test_mock_exam_timer_scoring_and_corrections(ctx):
    ctx["c"].published = True
    ctx["c"].save()
    c, tok = Client(), token_for(ctx["learner"].user)
    assert api(c, "post", f"/contests/mocks/{ctx['mock'].pk}/start", token_for(ctx["parent"])).status_code == 403
    a = api(c, "post", f"/contests/mocks/{ctx['mock'].pk}/start", tok).json()
    assert len(a["questions"]) == 6 and a["corrections"] == [] and "correct_index" not in json.dumps(a["questions"])
    again = api(c, "post", f"/contests/mocks/{ctx['mock'].pk}/start", tok).json()
    assert again["id"] == a["id"]  # reprise du test en cours
    qs = {q.pk: q for q in Question.objects.all()}
    answers = {str(q["id"]): qs[q["id"]].correct_index for q in a["questions"][:3]}
    answers.update({str(q["id"]): (qs[q["id"]].correct_index + 1) % 3 for q in a["questions"][3:]})
    r = api(c, "post", f"/contests/attempts/{a['id']}/submit", tok, {"answers": answers}).json()
    assert r["status"] == "submitted" and r["score_pct"] == 50 and len(r["corrections"]) == 6
    assert api(c, "get", f"/contests/{ctx['c'].pk}", tok).json()["mocks"][0]["best_score"] == 50


def test_mock_late_answers_are_refused_and_expired(ctx):
    a = services.start_mock(ctx["learner"].user, ctx["mock"])
    first = str(a.question_ids[0])
    services.save_answers(a, {first: Question.objects.get(pk=first).correct_index})
    MockAttempt.objects.filter(pk=a.pk).update(deadline=timezone.now() - timedelta(minutes=5))
    a.refresh_from_db()
    with pytest.raises(services.ContestError, match="Temps écoulé"):
        services.save_answers(a, {str(a.question_ids[1]): 0})
    a.refresh_from_db()
    assert a.status == "expired" and a.score_pct == round(100 / 6)


# --- M40 --------------------------------------------------------------------------

def test_gateway_pseudonymizes_logs_and_enforces_quota_and_switch(ctx):
    seen = {}

    def spy(system, messages, max_tokens):
        seen["text"] = system + messages[0]["content"]
        return gateway.AIResult(text="Bonjour [PERSONNE_1] !", provider="spy")

    user = ctx["learner"].user
    with mock.patch.dict(gateway.PROVIDERS, {"fake": spy}):
        r = gateway.complete(user=user, feature_code="learner_tutor", system="Élève : Léa",
                             messages=[{"role": "user", "content": "Écris à lea@mail.cm ou 699 11 22 33"}],
                             names=["Léa"])
    assert "Léa" not in seen["text"] and "lea@mail.cm" not in seen["text"] and "699 11 22 33" not in seen["text"]
    assert r.text == "Bonjour Léa !"
    assert AIUsage.objects.filter(user=user, feature="learner_tutor", ok=True).count() == 1
    AIFeature.objects.filter(code="learner_tutor").update(daily_quota=1)
    with pytest.raises(gateway.AIUnavailable, match="Limite"):
        gateway.complete(user=user, feature_code="learner_tutor", system="x", messages=[{"role": "user", "content": "y"}])
    AIFeature.objects.filter(code="learner_tutor").update(enabled=False, daily_quota=10)
    with pytest.raises(gateway.AIUnavailable, match="désactivée"):
        gateway.complete(user=user, feature_code="learner_tutor", system="x", messages=[{"role": "user", "content": "y"}])


def test_provider_failure_is_logged_and_wrapped(ctx):
    def boom(*a):
        raise TimeoutError("réseau")

    with mock.patch.dict(gateway.PROVIDERS, {"fake": boom}), pytest.raises(gateway.AIUnavailable):
        gateway.complete(user=None, feature_code="direction", system="x", messages=[{"role": "user", "content": "y"}])
    assert AIUsage.objects.get().ok is False


# --- M42 --------------------------------------------------------------------------

def test_plan_rules_fallback_prioritises_weak_subject(ctx):
    ctx["c"].published = True
    ctx["c"].save()
    from apps.diagnostics.models import PlacementTest

    PlacementTest.objects.create(learner=ctx["learner"], subject=Subject.objects.get(code="physique"),
                                 status="completed", score_pct=30, completed_at=timezone.now(), question_ids=[])
    c = Client()
    r = api(c, "post", f"/contests/{ctx['c'].pk}/plan", token_for(ctx["parent"]),
            {"hours_per_week": 6, "learner_id": ctx["learner"].pk})
    plan = r.json()
    assert r.status_code == 200 and plan["source"] == "rules" and len(plan["weeks"]) == 6
    assert plan["weeks"][0]["focus"][0].startswith("Physique")  # matière la plus faible d'abord
    assert "Tests blancs" in plan["weeks"][-1]["tasks"][0]
    assert ctx["c"].follows.filter(user=ctx["parent"]).exists()
    assert api(c, "post", f"/contests/{ctx['c'].pk}/plan", token_for(ctx["parent"]), {}).status_code == 400


def test_plan_uses_valid_ai_json_and_weekly_reminder(ctx):
    ctx["c"].published = True
    ctx["c"].save()
    weeks = [{"week": i + 1, "focus": ["Maths"], "tasks": [f"Tâche {i + 1}"]} for i in range(6)]

    def ai(system, messages, max_tokens):
        return gateway.AIResult(text="Voici : " + json.dumps({"advice": "Régularité.", "weeks": weeks}), provider="x")

    with mock.patch.dict(gateway.PROVIDERS, {"fake": ai}):
        plan = services.generate_plan(user=ctx["learner"].user, contest=ctx["c"], learner=ctx["learner"])
    assert plan.source == "ai" and plan.weeks[0]["tasks"] == ["Tâche 1"] and plan.advice == "Régularité."
    monday = date.fromisoformat(plan.weeks[1]["start"])
    assert services.weekly_plan_reminders(monday + timedelta(days=1)) == 0
    assert services.weekly_plan_reminders(monday) == 1
    assert services.weekly_plan_reminders(monday) == 0
    n = Notification.objects.get(user=ctx["learner"].user, event_type="PREP_PLAN_WEEK")
    assert "semaine 2" in n.title and "Tâche 2" in n.body


def test_invalid_ai_json_falls_back_to_rules(ctx):
    ctx["c"].published = True
    ctx["c"].save()
    with mock.patch.dict(gateway.PROVIDERS, {"fake": lambda *a: gateway.AIResult(text="pas du json", provider="x")}):
        plan = services.generate_plan(user=ctx["learner"].user, contest=ctx["c"], learner=ctx["learner"])
    assert plan.source == PrepPlan.Source.RULES


# --- M44 --------------------------------------------------------------------------

def test_direction_assistant_answers_from_knowledge_base(ctx):
    call_command("seed_knowledge")
    c, tok = Client(), token_for(ctx["tutor"].user)
    r = api(c, "post", "/assistant/direction", tok, {"question": "Comment démarrer la séance avec le code ?"})
    body = r.json()
    assert r.status_code == 200 and not body["escalated"]
    assert "code à 4 chiffres" in body["body"] and body["sources"][0].startswith("Démarrer une séance")
    assert len(api(c, "get", "/assistant/direction", tok).json()) == 2
    assert api(c, "post", "/assistant/direction", token_for(ctx["parent"]), {"question": "x"}).status_code == 403


def test_direction_assistant_escalates_to_admin_thread(ctx):
    c, tok = Client(), token_for(ctx["tutor"].user)
    r = api(c, "post", "/assistant/direction", tok, {"question": "Je veux parler à la direction pour une augmentation"})
    assert r.json()["escalated"] and "transmis" in r.json()["body"]
    assert Message.objects.filter(body__startswith="[Transmis par l'assistant]").exists()
    assert Notification.objects.filter(user=ctx["admin"], event_type="CHAT_DIRECT").exists()
    # Sans article pertinent : escalade aussi
    r = api(c, "post", "/assistant/direction", tok, {"question": "Xyzzy quantique ?"})
    assert r.json()["escalated"]
    assert AssistantMessage.objects.filter(escalated=True).count() == 2


def test_admin_pages_lot6(ctx):
    c = Client()
    c.force_login(ctx["admin"])
    for url in ("/admin/", "/admin/contests/contest/", "/admin/contests/mockexam/", "/admin/contests/prepplan/",
                "/admin/ai/aifeature/", "/admin/ai/aiusage/", "/admin/assistant/knowledgearticle/",
                "/admin/assistant/assistantmessage/"):
        assert c.get(url).status_code == 200, url
