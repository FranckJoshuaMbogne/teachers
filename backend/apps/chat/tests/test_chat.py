import pytest
from django.test import Client

from apps.accounts.models import User
from apps.chat.models import ChatGroup, DirectThread
from apps.notifications.models import Notification
from apps.recruitment import services as recruitment
from apps.recruitment.models import TutorReview
from apps.scheduling.tests.test_lot3 import api, make_parent, make_tutor, token_for

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def ctx(referential):
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    paul, _ = make_tutor(admin, "677000001", "Paul", hoods=("Bonamoussadi", "Makepe"))
    anne, _ = make_tutor(admin, "677000002", "Anne", hoods=("Bonamoussadi",))
    return {"admin": admin, "paul": paul, "anne": anne}


def test_groups_auto_created_on_approval(ctx, referential):
    admin = ctx["admin"]
    t, _ = make_tutor(admin, "677000003", "Nouveau", validated=False, hoods=("Akwa",))
    from apps.recruitment.models import TutorDocument

    for kind in ("id_card", "diploma"):
        TutorDocument.objects.create(tutor=t, kind=kind, file="x.pdf", original_name="x.pdf", status="accepted")
    TutorReview.objects.create(tutor=t, kind="interview", passed=True, reviewer=admin)
    recruitment.approve(actor=admin, tutor=t)
    names = set(ChatGroup.objects.values_list("name", flat=True))
    assert "Tuteurs · Mathématiques" in names and "Quartier · Akwa (Douala)" in names


def test_tutor_sees_own_groups_joins_and_posts(ctx):
    c, tok = Client(), token_for(ctx["paul"].user)
    groups = api(c, "get", "/chat/groups", tok).json()
    names = {g["name"] for g in groups}
    assert names == {"Tuteurs · Mathématiques", "Quartier · Bonamoussadi (Douala)", "Quartier · Makepe (Douala)"}
    hood = next(g for g in groups if "Bonamoussadi" in g["name"])
    assert api(c, "get", f"/chat/groups/{hood['id']}/messages", tok).status_code == 403
    assert api(c, "post", f"/chat/groups/{hood['id']}/messages", tok, {"body": "Bonjour"}).status_code == 400
    api(c, "post", f"/chat/groups/{hood['id']}/join", tok)
    msgs = api(c, "post", f"/chat/groups/{hood['id']}/messages", tok, {"body": "Qui a des élèves à Bonamoussadi ?"})
    assert msgs.json()[-1]["mine"] is True

    anne_tok = token_for(ctx["anne"].user)
    api(c, "post", f"/chat/groups/{hood['id']}/join", anne_tok)
    anne_groups = api(c, "get", "/chat/groups", anne_tok).json()
    assert next(g for g in anne_groups if g["id"] == hood["id"])["unread"] == 1
    api(c, "get", f"/chat/groups/{hood['id']}/messages", anne_tok)
    assert next(g for g in api(c, "get", "/chat/groups", anne_tok).json() if g["id"] == hood["id"])["unread"] == 0


def test_direct_chat_with_admin_both_ways(ctx):
    c, tok = Client(), token_for(ctx["paul"].user)
    msgs = api(c, "post", "/chat/direct", tok, {"body": "Bonjour, un parent n'était pas là."}).json()
    assert msgs[-1]["mine"] and not msgs[-1]["from_admin"]
    assert Notification.objects.filter(user=ctx["admin"], event_type="CHAT_DIRECT").exists()

    staff = Client()
    staff.login(username="root", password="x" * 12)
    thread = DirectThread.objects.get(tutor=ctx["paul"])
    assert "un parent" in staff.get("/admin/chat/").content.decode()
    staff.post(f"/admin/chat/discussion/{thread.pk}/", {"body": "Merci, je l'appelle."})
    msgs = api(c, "get", "/chat/direct", tok).json()
    assert msgs[-1]["from_admin"] and msgs[-1]["author"] == "Administration Teachers"
    assert Notification.objects.filter(user=ctx["paul"].user, event_type="CHAT_DIRECT").exists()


def test_parents_and_learners_have_no_access(ctx):
    parent = make_parent()
    assert api(Client(), "get", "/chat/groups", token_for(parent)).status_code == 403


def test_admin_chat_pages(ctx):
    staff = Client()
    staff.login(username="root", password="x" * 12)
    r = staff.get(f"/admin/chat/tuteur/{ctx['paul'].pk}/")
    assert r.status_code == 302
    assert staff.get(r.url).status_code == 200
    from apps.chat.services import ensure_groups_for

    g = ensure_groups_for(ctx["paul"])[0]
    staff.post(f"/admin/chat/groupe/{g.pk}/", {"body": "Réunion des tuteurs samedi."})
    assert g.messages.count() == 1
    for url in ("/admin/chat/chatgroup/", "/admin/chat/message/"):
        assert staff.get(url).status_code == 200
