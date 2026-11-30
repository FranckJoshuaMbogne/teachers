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


@pytest.fixture
def referential(db):
    call_command("seed_referential", verbosity=0)


@pytest.fixture
def catalog(referential):
    call_command("seed_catalog", verbosity=0)
