from django.db.models import Count, Q
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import tutor_only

from . import services
from .models import ChatGroup, GroupMembership, Message

router = Router(tags=["chat"], auth=tutor_only)


class MessageOut(Schema):
    id: int
    author: str
    from_admin: bool
    mine: bool
    body: str
    created_at: str


class BodyIn(Schema):
    body: str


class GroupOut(Schema):
    id: int
    name: str
    kind: str
    members: int
    joined: bool
    unread: int


def _out(m: Message, user) -> dict:
    return {"id": m.pk, "author": "Administration Teachers" if m.sender.is_staff else m.sender.get_full_name(),
            "from_admin": m.sender.is_staff, "mine": m.sender_id == user.pk, "body": m.body,
            "created_at": m.created_at.isoformat()}


@router.get("/direct", response=list[MessageOut])
def direct(request):
    thread = services.thread_for(request.user.tutor_profile)
    services.mark_read_direct(thread, request.user)
    return [_out(m, request.user) for m in thread.messages.filter(hidden=False).select_related("sender")
            .order_by("-created_at")[:100][::-1]]


@router.post("/direct", response=list[MessageOut])
def send_direct(request, data: BodyIn):
    thread = services.thread_for(request.user.tutor_profile)
    services.send_direct(sender=request.user, thread=thread, body=data.body)
    return direct(request)


@router.get("/groups", response=list[GroupOut])
def groups(request):
    tutor = request.user.tutor_profile
    memberships = {m.group_id: m for m in GroupMembership.objects.filter(tutor=tutor)}
    out = []
    for g in services.suggested_groups(tutor).annotate(n=Count("memberships", distinct=True)):
        m = memberships.get(g.pk)
        unread = 0
        if m:
            q = g.messages.filter(hidden=False).exclude(sender=request.user)
            unread = q.filter(created_at__gt=m.last_read_at).count() if m.last_read_at else q.count()
        out.append({"id": g.pk, "name": g.name, "kind": g.kind, "members": g.n, "joined": bool(m), "unread": unread})
    return sorted(out, key=lambda g: (not g["joined"], g["kind"], g["name"]))


def _group(request, group_id: int) -> ChatGroup:
    g = ChatGroup.objects.filter(pk=group_id, active=True).first()
    if g is None:
        raise HttpError(404, "Groupe introuvable.")
    return g


@router.post("/groups/{group_id}/join", response=list[GroupOut])
def join(request, group_id: int):
    services.join(tutor=request.user.tutor_profile, group=_group(request, group_id))
    return groups(request)


@router.post("/groups/{group_id}/leave", response=list[GroupOut])
def leave(request, group_id: int):
    services.leave(tutor=request.user.tutor_profile, group=_group(request, group_id))
    return groups(request)


@router.get("/groups/{group_id}/messages", response=list[MessageOut])
def group_messages(request, group_id: int):
    g = _group(request, group_id)
    m = GroupMembership.objects.filter(group=g, tutor=request.user.tutor_profile).first()
    if m is None:
        raise HttpError(403, "Rejoignez le groupe pour lire les messages.")
    GroupMembership.objects.filter(pk=m.pk).update(last_read_at=timezone.now())
    return [_out(x, request.user) for x in g.messages.filter(hidden=False).select_related("sender")
            .order_by("-created_at")[:100][::-1]]


@router.post("/groups/{group_id}/messages", response=list[MessageOut])
def post_group(request, group_id: int, data: BodyIn):
    services.post_in_group(sender=request.user, group=_group(request, group_id), body=data.body)
    return group_messages(request, group_id)
