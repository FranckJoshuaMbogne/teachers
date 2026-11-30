from celery import shared_task

from . import services


@shared_task
def daily_billing() -> dict:
    return {"invoices": services.generate_invoices(), "reminders": services.send_reminders(),
            "penalties": services.apply_penalties()}
