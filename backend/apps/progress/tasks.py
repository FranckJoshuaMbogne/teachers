from celery import shared_task

from .services import send_monthly_reports


@shared_task
def monthly_reports() -> int:
    return send_monthly_reports()
