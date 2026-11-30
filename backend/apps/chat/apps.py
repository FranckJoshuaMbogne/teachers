from django.apps import AppConfig


class ChatConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.chat"
    verbose_name = "M24 · Messagerie & groupes"

    def ready(self):
        from . import subscribers  # noqa: F401
