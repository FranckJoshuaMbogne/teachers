import pytest

from apps.audit import services as audit
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db


def test_audit_log_is_append_only():
    entry = audit.log("test_action", reason="essai")
    entry.reason = "modifié"
    with pytest.raises(ValueError):
        entry.save()
    with pytest.raises(ValueError):
        entry.delete()
    assert AuditLog.objects.get(pk=entry.pk).reason == "essai"
