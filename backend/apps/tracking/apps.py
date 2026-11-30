from django.apps import AppConfig


class TrackingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.tracking"
    verbose_name = "M15 · Suivi des séances"

    def ready(self):
        from . import subscribers  # noqa: F401
