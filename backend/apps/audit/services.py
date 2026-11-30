from .models import AuditLog

# Actions journalisées (liste de référence)
LOGIN_FAILED = "login_failed"
PIN_LOCKED = "pin_locked"
PIN_RESET = "pin_reset"
PARENT_SUSPENDED = "parent_suspended"
PARENT_REACTIVATED = "parent_reactivated"
PARENT_VALIDATED = "parent_validated"
TUTOR_VALIDATED = "tutor_validated"
TUTOR_REJECTED = "tutor_rejected"
TUTOR_SUSPENDED = "tutor_suspended"
TUTOR_REACTIVATED = "tutor_reactivated"
TUTOR_APPLIED = "tutor_applied"
DOCUMENT_REVIEWED = "document_reviewed"
SKILL_VALIDATED = "skill_validated"
QUESTION_VALIDATED = "question_validated"
ADMIN_MFA_ENROLLED = "admin_mfa_enrolled"
ADMIN_MFA_FAILED = "admin_mfa_failed"
LEARNER_CREATED = "learner_created"


def _client_ip(request):
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    return (forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")) or None


def log(action, *, actor=None, target=None, reason="", metadata=None, request=None) -> AuditLog:
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        actor_label=str(actor) if actor else "système",
        action=action,
        target_type=target._meta.label if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        target_label=str(target)[:150] if target is not None else "",
        reason=reason,
        metadata=metadata or {},
        ip_address=_client_ip(request),
        correlation_id=getattr(request, "correlation_id", "") if request else "",
    )
