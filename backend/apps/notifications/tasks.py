from celery import shared_task

from .models import Notification
from .services import deliver


@shared_task
def send_notification(notification_id: int) -> None:
    notif = Notification.objects.filter(pk=notification_id).select_related("user").first()
    if notif:
        deliver(notif)
