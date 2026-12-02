from django.apps import AppConfig


class StaffingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.staffing"
    verbose_name = "M14 · Emplois du temps, absences et remplacements"

    def ready(self):
        from . import subscribers  # noqa: F401
