from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.audit import services as audit

from .models import Ticket


def notify_staff(title: str, body: str, url: str = "/admin/") -> None:
    from apps.notifications.services import notify

    for admin in User.objects.filter(is_staff=True, is_active=True):
        notify(admin, "STAFF_ALERT", title, body, url=url, critical=True)


@transaction.atomic
def open_ticket(*, user, category: str, subject: str, description: str, session=None) -> Ticket:
    ticket = Ticket.objects.create(created_by=user, category=category, subject=subject[:120],
                                   description=description.strip()[:4000], session=session)
    transaction.on_commit(lambda: notify_staff(f"Ticket #{ticket.pk} : {ticket.get_category_display()}",
                                               f"{user.get_full_name()} — {ticket.subject}",
                                               url=f"/admin/support/ticket/{ticket.pk}/change/"))
    return ticket


@transaction.atomic
def resolve(*, actor, ticket: Ticket, resolution: str) -> Ticket:
    from apps.notifications.services import notify

    ticket.status = Ticket.Status.RESOLVED
    ticket.resolution = resolution.strip()
    ticket.resolved_by = actor
    ticket.resolved_at = timezone.now()
    ticket.save()
    audit.log("ticket_resolved", actor=actor, target=ticket, reason=resolution)
    notify(ticket.created_by, "TICKET_RESOLVED", f"Votre signalement #{ticket.pk} est traité", ticket.resolution,
           critical=True)
    return ticket
