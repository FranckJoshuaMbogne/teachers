"""Bus d'événements interne (pattern outbox).

Usage :
    from apps.core.events import publish, subscribe

    publish("LEARNER_CREATED", {"learner_id": 12})

    @subscribe("LEARNER_CREATED")
    def notify_parent(payload): ...

L'événement est écrit en base dans la transaction courante, puis traité après le
commit par une tâche Celery. Si un abonné échoue, l'action d'origine n'est pas annulée.
"""
from collections import defaultdict
from typing import Callable

from django.db import transaction

from .models import OutboxEvent

_subscribers: dict[str, list[Callable[[dict], None]]] = defaultdict(list)

# Événements connus (référence unique, pour éviter les fautes de frappe)
PARENT_REGISTERED = "PARENT_REGISTERED"
PARENT_SUSPENDED = "PARENT_SUSPENDED"
PARENT_REACTIVATED = "PARENT_REACTIVATED"
LEARNER_CREATED = "LEARNER_CREATED"
PIN_RESET = "PIN_RESET"
PARENT_VALIDATED = "PARENT_VALIDATED"
TUTOR_APPROVED = "TUTOR_APPROVED"
TUTOR_REJECTED = "TUTOR_REJECTED"
DOCUMENT_REVIEWED = "DOCUMENT_REVIEWED"
ASSIGNMENT_CREATED = "ASSIGNMENT_CREATED"
ASSIGNMENT_ENDED = "ASSIGNMENT_ENDED"
SCHEDULE_CREATED = "SCHEDULE_CREATED"
SESSION_CANCELLED = "SESSION_CANCELLED"
SESSION_RESCHEDULED = "SESSION_RESCHEDULED"
SESSION_SUBSTITUTED = "SESSION_SUBSTITUTED"
TUTOR_CHANGED = "TUTOR_CHANGED"


def subscribe(event_type: str):
    def decorator(func: Callable[[dict], None]):
        _subscribers[event_type].append(func)
        return func

    return decorator


def subscribers_for(event_type: str) -> list[Callable[[dict], None]]:
    return list(_subscribers.get(event_type, []))


def publish(event_type: str, payload: dict | None = None) -> OutboxEvent:
    event = OutboxEvent.objects.create(event_type=event_type, payload=payload or {})

    def _dispatch():
        from .tasks import dispatch_event

        dispatch_event.delay(event.pk)

    transaction.on_commit(_dispatch)
    return event
