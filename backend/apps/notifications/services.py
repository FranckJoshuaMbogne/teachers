"""Point d'entrée unique pour prévenir quelqu'un : `notify(user, …)`.

Règles (cahier des charges §7.3) :
  - la notification est toujours visible dans l'application ;
  - push si l'utilisateur a un appareil abonné et ne l'a pas désactivé ;
  - e-mail si l'adresse est vérifiée et activée, ou en repli quand le push échoue ;
  - les alertes de service (critical) ignorent les préférences ;
  - aucun détail scolaire sensible dans l'objet d'un e-mail.
"""
import json
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import Delivery, Notification, NotificationPreference, PushSubscription

logger = logging.getLogger("teachers.notifications")
EMAIL_SUBJECT = "Teachers — nouvelle notification"


def notify(user, event_type: str, title: str, body: str, *, url: str = "", critical: bool = False,
           reminder: bool = False) -> Notification | None:
    if user is None or not user.is_active:
        return None
    pref = NotificationPreference.for_user(user)
    if reminder and not pref.reminders_enabled and not critical:
        return None
    notif = Notification.objects.create(user=user, event_type=event_type, title=title[:120], body=body,
                                        url=url, critical=critical)
    channels = []
    # Parents et étudiants non vérifiés : la notification reste dans l'appli, mais rien n'est envoyé (ni push ni e-mail).
    unverified = user.role in ("parent", "student") and not user.contact_verified
    if not unverified and (critical or pref.push_enabled) and user.push_subscriptions.exists():
        channels.append(Delivery.Channel.PUSH)
    if (critical or pref.email_enabled) and user.email and user.email_verified:
        channels.append(Delivery.Channel.EMAIL)
    for channel in channels:
        Delivery.objects.create(notification=notif, channel=channel)

    def _send():
        from .tasks import send_notification

        send_notification.delay(notif.pk)

    transaction.on_commit(_send)
    return notif


# --- Envoi par canal --------------------------------------------------------

def _push_payload(notif: Notification) -> str:
    return json.dumps({"title": notif.title, "body": notif.body, "url": notif.url or "/", "tag": notif.event_type})


def send_push(notif: Notification) -> tuple[bool, str]:
    """Envoie à tous les appareils de l'utilisateur. Supprime les abonnements expirés (404/410)."""
    if not (settings.VAPID_PRIVATE_KEY and settings.VAPID_PUBLIC_KEY):
        return False, "clés VAPID non configurées"
    from pywebpush import WebPushException, webpush

    ok, errors = False, []
    for sub in notif.user.push_subscriptions.all():
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=_push_payload(notif), vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT}, ttl=60 * 60 * 12,
            )
            sub.last_success_at = timezone.now()
            sub.save(update_fields=["last_success_at"])
            ok = True
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                sub.delete()
            errors.append(f"{status or ''} {exc}"[:120])
    return ok, "; ".join(errors)


def send_email(notif: Notification) -> tuple[bool, str]:
    link = f"{settings.PUBLIC_APP_URL.rstrip('/')}{notif.url}" if notif.url else settings.PUBLIC_APP_URL
    text = f"{notif.title}\n\n{notif.body}\n\nOuvrir Teachers : {link}\n"
    # L'objet reste générique : pas de difficultés scolaires ni de nom d'enfant dans l'objet.
    send_mail(EMAIL_SUBJECT, text, None, [notif.user.email])
    return True, ""


def deliver(notif: Notification) -> None:
    deliveries = {d.channel: d for d in notif.deliveries.all()}
    push = deliveries.get(Delivery.Channel.PUSH)
    if push and push.status == Delivery.Status.PENDING:
        _attempt(push, send_push)
        if push.status == Delivery.Status.FAILED and Delivery.Channel.EMAIL not in deliveries \
                and notif.user.email and notif.user.email_verified:
            # Repli : le push n'est pas passé, on tente l'e-mail même si l'utilisateur l'avait coupé.
            deliveries[Delivery.Channel.EMAIL] = Delivery.objects.create(
                notification=notif, channel=Delivery.Channel.EMAIL, detail="repli après échec du push")
    email = deliveries.get(Delivery.Channel.EMAIL)
    if email and email.status == Delivery.Status.PENDING:
        _attempt(email, send_email)


def _attempt(delivery: Delivery, sender) -> None:
    delivery.attempts += 1
    try:
        ok, detail = sender(delivery.notification)
    except Exception as exc:  # noqa: BLE001 — journalisé, visible dans le back-office
        ok, detail = False, repr(exc)[:300]
        logger.exception("Échec d'envoi %s", delivery)
    delivery.status = Delivery.Status.SENT if ok else Delivery.Status.FAILED
    delivery.detail = (detail or delivery.detail)[:300]
    delivery.sent_at = timezone.now() if ok else None
    delivery.save(update_fields=["attempts", "status", "detail", "sent_at"])
