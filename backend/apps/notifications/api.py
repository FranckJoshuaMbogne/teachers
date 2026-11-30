from django.conf import settings
from django.utils import timezone
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import any_user

from .models import Notification, NotificationPreference, PushSubscription

router = Router(tags=["notifications"], auth=any_user)


class NotificationOut(Schema):
    id: int
    title: str
    body: str
    url: str
    created_at: str
    read: bool


class InboxOut(Schema):
    unread: int
    items: list[NotificationOut]


class SubscriptionIn(Schema):
    endpoint: str
    p256dh: str
    auth: str
    user_agent: str = ""


class PrefsIO(Schema):
    push_enabled: bool
    email_enabled: bool
    reminders_enabled: bool


class VapidOut(Schema):
    public_key: str


@router.get("", response=InboxOut)
def inbox(request, limit: int = 30):
    qs = Notification.objects.filter(user=request.user)
    items = [{"id": n.pk, "title": n.title, "body": n.body, "url": n.url, "created_at": n.created_at.isoformat(),
              "read": n.read_at is not None} for n in qs[: min(limit, 100)]]
    return {"unread": qs.filter(read_at__isnull=True).count(), "items": items}


@router.post("/{notification_id}/read", response=InboxOut)
def mark_read(request, notification_id: int):
    Notification.objects.filter(user=request.user, pk=notification_id, read_at__isnull=True).update(
        read_at=timezone.now())
    return inbox(request)


@router.post("/read-all", response=InboxOut)
def mark_all_read(request):
    Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
    return inbox(request)


@router.get("/vapid-key", response=VapidOut, auth=None)
def vapid_key(request):
    return {"public_key": settings.VAPID_PUBLIC_KEY}


@router.post("/push-subscriptions", response={201: dict})
def subscribe_push(request, data: SubscriptionIn):
    if not data.endpoint.startswith("https://"):
        raise HttpError(400, "Abonnement push invalide.")
    PushSubscription.objects.update_or_create(endpoint=data.endpoint, defaults={
        "user": request.user, "p256dh": data.p256dh, "auth": data.auth, "user_agent": data.user_agent[:200]})
    return Status(201, {"detail": "Notifications activées sur cet appareil."})


@router.post("/push-subscriptions/remove", response=dict)
def unsubscribe_push(request, data: SubscriptionIn):
    PushSubscription.objects.filter(user=request.user, endpoint=data.endpoint).delete()
    return {"detail": "Notifications désactivées sur cet appareil."}


@router.get("/preferences", response=PrefsIO)
def get_prefs(request):
    p = NotificationPreference.for_user(request.user)
    return {"push_enabled": p.push_enabled, "email_enabled": p.email_enabled, "reminders_enabled": p.reminders_enabled}


@router.put("/preferences", response=PrefsIO)
def set_prefs(request, data: PrefsIO):
    p = NotificationPreference.for_user(request.user)
    p.push_enabled, p.email_enabled, p.reminders_enabled = data.push_enabled, data.email_enabled, data.reminders_enabled
    p.save()
    return data
