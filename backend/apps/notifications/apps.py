from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    verbose_name = "M04 · Notifications"

    def ready(self):
        from . import subscribers  # noqa: F401 — branche les abonnés aux événements
