import pytest
from django.core.management import call_command


@pytest.fixture(autouse=True)
def _sms_and_celery(settings, tmp_path):
    settings.ADMIN_MFA_REQUIRED = False
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private"
    settings.SMS_BACKEND = "apps.core.sms.MemorySmsBackend"
    settings.CELERY_TASK_ALWAYS_EAGER = True
    from apps.core.sms import MemorySmsBackend

    MemorySmsBackend.outbox.clear()
    from django.core.cache import cache

    cache.clear()  # remet à zéro les compteurs de limitation par IP


def last_code() -> str:
    """Dernier code de vérification envoyé (e-mail ou SMS)."""
    import re

    from django.core import mail

    from apps.core.sms import MemorySmsBackend

    texts = [m.body for m in mail.outbox] + [t for _, t in MemorySmsBackend.outbox]
    return re.search(r"\b(\d{6})\b", texts[-1]).group(1)


@pytest.fixture
def referential(db):
    call_command("seed_referential", verbosity=0)


@pytest.fixture
def catalog(referential):
    call_command("seed_catalog", verbosity=0)
