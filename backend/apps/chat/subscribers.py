"""Création automatique des groupes quand un tuteur est validé."""
from apps.core import events
from apps.core.events import subscribe
from apps.profiles.models import TutorProfile

from .services import sync_memberships


@subscribe(events.TUTOR_APPROVED)
def create_groups(p):
    tutor = TutorProfile.objects.filter(pk=p["tutor_id"]).first()
    if tutor:
        sync_memberships(tutor)


# Groupes tenus à jour quand un tuteur validé change de quartiers ou obtient une nouvelle matière.
from django.db import transaction  # noqa: E402
from django.db.models.signals import m2m_changed, post_save  # noqa: E402
from django.dispatch import receiver  # noqa: E402

from apps.recruitment.models import TutorSkill  # noqa: E402


@receiver(m2m_changed, sender=TutorProfile.neighborhoods.through)
def _hoods_changed(sender, instance, action, **kwargs):
    if action == "post_add" and isinstance(instance, TutorProfile):
        transaction.on_commit(lambda: sync_memberships(instance))


@receiver(post_save, sender=TutorSkill)
def _skill_saved(sender, instance, **kwargs):
    if instance.validated:
        transaction.on_commit(lambda: sync_memberships(instance.tutor))
