from celery import shared_task

from . import services


@shared_task
def watch_sessions() -> dict:
    return services.watch()
