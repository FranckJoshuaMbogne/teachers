from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import User
from apps.notifications.services import notify
from apps.profiles.models import TutorProfile
from apps.recruitment.models import TutorSkill

from .models import ChatGroup, DirectThread, GroupMembership, Message


class ChatError(Exception):
    pass


def ensure_groups_for(tutor: TutorProfile) -> list[ChatGroup]:
    """Crée (si besoin) les groupes des matières validées et des quartiers desservis du tuteur."""
    groups = []
    for skill in TutorSkill.objects.filter(tutor=tutor, validated=True).select_related("subject"):
        g, _ = ChatGroup.objects.get_or_create(subject=skill.subject, defaults={
            "kind": ChatGroup.Kind.SUBJECT, "name": f"Tuteurs · {skill.subject.name}"})
        groups.append(g)
    for hood in tutor.neighborhoods.select_related("city"):
        g, _ = ChatGroup.objects.get_or_create(neighborhood=hood, defaults={
            "kind": ChatGroup.Kind.NEIGHBORHOOD, "name": f"Quartier · {hood.name} ({hood.city.name})"})
        groups.append(g)
    return groups


def sync_memberships(tutor: TutorProfile) -> int:
    """Tuteur validé : inscrit automatiquement aux groupes de ses matières validées et de ses quartiers."""
    if tutor.validation_status != TutorProfile.Validation.VALIDATED:
        return 0
    added = 0
    for g in ensure_groups_for(tutor):
        _, created = GroupMembership.objects.get_or_create(group=g, tutor=tutor)
        added += created
    return added


def sync_all() -> int:
    return sum(sync_memberships(t) for t in TutorProfile.objects.filter(validation_status="validated",
                                                                       user__status="active"))


def suggested_groups(tutor: TutorProfile):
    """Groupes de ses matières et de ses quartiers, plus ceux qu'il a déjà rejoints."""
    ensure_groups_for(tutor)
    subject_ids = TutorSkill.objects.filter(tutor=tutor, validated=True).values("subject")
    return ChatGroup.objects.filter(active=True).filter(
        Q(subject__in=subject_ids) | Q(neighborhood__in=tutor.neighborhoods.values("pk"))
        | Q(memberships__tutor=tutor)).distinct()


def thread_for(tutor: TutorProfile) -> DirectThread:
    thread, _ = DirectThread.objects.get_or_create(tutor=tutor)
    return thread


def _check_text(body: str) -> str:
    body = (body or "").strip()
    if not body:
        raise ChatError("Message vide.")
    if len(body) > 2000:
        raise ChatError("Message trop long (2 000 caractères maximum).")
    return body


@transaction.atomic
def send_direct(*, sender: User, thread: DirectThread, body: str) -> Message:
    body = _check_text(body)
    is_admin = sender.is_staff
    if not is_admin and thread.tutor.user_id != sender.pk:
        raise ChatError("Discussion introuvable.")
    msg = Message.objects.create(thread=thread, sender=sender, body=body)
    thread.save(update_fields=["updated_at"])
    if is_admin:
        notify(thread.tutor.user, "CHAT_DIRECT", "Message de l'administration", body[:140], url="/tuteur/messages")
    else:
        for admin in User.objects.filter(is_staff=True, is_active=True):
            notify(admin, "CHAT_DIRECT", f"Message de {sender.get_full_name()}", body[:140],
                   url=f"/admin/chat/discussion/{thread.pk}/")
    return msg


def join(*, tutor: TutorProfile, group: ChatGroup) -> GroupMembership:
    if not group.active:
        raise ChatError("Groupe fermé.")
    if tutor.validation_status != "validated":
        raise ChatError("Les groupes sont ouverts aux tuteurs validés.")
    m, _ = GroupMembership.objects.get_or_create(group=group, tutor=tutor)
    return m


def leave(*, tutor: TutorProfile, group: ChatGroup) -> None:
    GroupMembership.objects.filter(group=group, tutor=tutor).delete()


def post_in_group(*, sender: User, group: ChatGroup, body: str) -> Message:
    body = _check_text(body)
    if not sender.is_staff and not GroupMembership.objects.filter(group=group, tutor__user=sender).exists():
        raise ChatError("Rejoignez le groupe pour écrire.")
    if not group.active:
        raise ChatError("Groupe fermé.")
    msg = Message.objects.create(group=group, sender=sender, body=body)
    if sender.is_staff:
        for m in group.memberships.select_related("tutor__user"):
            notify(m.tutor.user, "CHAT_GROUP", f"Annonce · {group.name}", body[:140], url="/tuteur/groupes")
    return msg


def mark_read_direct(thread: DirectThread, user: User) -> None:
    field = "admin_last_read_at" if user.is_staff else "tutor_last_read_at"
    setattr(thread, field, timezone.now())
    DirectThread.objects.filter(pk=thread.pk).update(**{field: getattr(thread, field)})
