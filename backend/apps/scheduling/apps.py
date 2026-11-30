from django.apps import AppConfig


class SchedulingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.scheduling"
    verbose_name = "M14 · Disponibilités & calendrier"

    def ready(self):
        from . import services  # noqa: F401 — abonnement à ASSIGNMENT_ENDED
