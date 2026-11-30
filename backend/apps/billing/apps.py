from django.apps import AppConfig


class BillingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.billing"
    verbose_name = "M19 · Paiements"

    def ready(self):
        from . import subscribers  # noqa: F401
