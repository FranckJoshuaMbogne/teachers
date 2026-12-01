from celery import shared_task

from . import services


@shared_task
def daily_contest_jobs() -> dict:
    return {"alerts": services.send_alerts(), "plans": services.weekly_plan_reminders(),
            "expired_mocks": services.expire_overdue()}
