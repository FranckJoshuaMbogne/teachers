from celery import shared_task

from . import services


@shared_task
def generate_upcoming_sessions() -> int:
    return services.generate_all()


@shared_task
def send_session_reminders() -> int:
    return services.send_reminders()
