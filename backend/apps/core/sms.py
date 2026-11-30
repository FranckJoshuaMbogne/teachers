"""Envoi de SMS (OTP). Le fournisseur réel sera branché dans M04 Notifications."""
import logging

from django.conf import settings
from django.utils.module_loading import import_string

logger = logging.getLogger("teachers.sms")


class BaseSmsBackend:
    def send(self, phone: str, message: str) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class ConsoleSmsBackend(BaseSmsBackend):
    """Écrit le SMS dans les logs. Pour le développement uniquement."""

    def send(self, phone: str, message: str) -> None:
        logger.info("SMS à %s : %s", phone, message)


class MemorySmsBackend(BaseSmsBackend):
    """Garde les SMS en mémoire (tests)."""

    outbox: list[tuple[str, str]] = []

    def send(self, phone: str, message: str) -> None:
        self.outbox.append((phone, message))


def send_sms(phone: str, message: str) -> None:
    backend = import_string(settings.SMS_BACKEND)()
    backend.send(phone, message)
