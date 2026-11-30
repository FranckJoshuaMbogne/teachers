"""Création automatique des groupes quand un tuteur est validé."""
from apps.core import events
from apps.core.events import subscribe
from apps.profiles.models import TutorProfile

from .services import ensure_groups_for


@subscribe(events.TUTOR_APPROVED)
def create_groups(p):
    tutor = TutorProfile.objects.filter(pk=p["tutor_id"]).first()
    if tutor:
        ensure_groups_for(tutor)
