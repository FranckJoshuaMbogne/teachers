import logging

from celery import shared_task
from django.utils import timezone

from .events import subscribers_for
from .models import OutboxEvent

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=5, default_retry_delay=30)
def dispatch_event(self, event_id: int) -> None:
    event = OutboxEvent.objects.filter(pk=event_id, processed_at__isnull=True).first()
    if event is None:
        return
    event.attempts += 1
    try:
        for handler in subscribers_for(event.event_type):
            handler(event.payload)
    except Exception as exc:  # noqa: BLE001 — on journalise et on réessaie
        event.last_error = repr(exc)
        event.save(update_fields=["attempts", "last_error"])
        logger.exception("Échec du traitement de l'événement %s", event)
        raise self.retry(exc=exc)
    event.processed_at = timezone.now()
    event.save(update_fields=["attempts", "processed_at"])
