from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.matching.models import Assignment
from apps.notifications.services import notify
from apps.profiles.models import Learner

from .models import Document


class DocumentError(Exception):
    pass


@transaction.atomic
def upload(*, tutor, data: dict, uploaded) -> Document:
    name = (uploaded.name or "").lower()
    if not name.endswith(".pdf"):
        raise DocumentError("Seuls les fichiers PDF sont acceptés.")
    if uploaded.size > settings.DOCUMENT_MAX_MB * 1024 * 1024:
        raise DocumentError(f"PDF trop lourd ({settings.DOCUMENT_MAX_MB} Mo maximum).")
    if uploaded.read(4) != b"%PDF":
        raise DocumentError("Ce fichier n'est pas un PDF valide.")
    uploaded.seek(0)
    learner_ids = set(data.get("learner_ids") or [])
    allowed = set(Assignment.objects.filter(tutor=tutor, active=True).values_list("learner_id", flat=True))
    if not learner_ids or not learner_ids <= allowed:
        raise DocumentError("Choisissez au moins un de vos élèves.")
    doc = Document.objects.create(
        uploaded_by=tutor, title=data["title"].strip()[:150], kind=data["kind"], subject=data["subject"],
        level=data["level"], chapter=(data.get("chapter") or "").strip()[:120], file=uploaded,
        size_bytes=uploaded.size, available_from=data.get("available_from"),
        library=Document.Library.PENDING if data.get("propose_library") else Document.Library.PRIVATE)
    doc.learners.set(Learner.objects.filter(pk__in=learner_ids))

    def _notify():
        visible_now = doc.available_from is None or doc.available_from <= timezone.now()
        for lr in doc.learners.select_related("user", "parent__user"):
            if visible_now:
                notify(lr.user, "DOCUMENT_SHARED", "Nouveau document", f"{doc.get_kind_display()} : {doc.title}",
                       url="/eleve/documents")
                notify(lr.parent.user, "DOCUMENT_SHARED", f"Nouveau document pour {lr.first_name}",
                       f"{doc.get_kind_display()} : {doc.title}", url="/parent")
    transaction.on_commit(_notify)
    return doc


def visible_for_learner(learner: Learner):
    """Documents destinés à l'élève + bibliothèque validée de sa classe et de ses matières, hors corrigés à venir."""
    now = timezone.now()
    return Document.objects.filter(
        Q(learners=learner) | Q(library=Document.Library.APPROVED, level=learner.level,
                                subject__in=learner.subjects.all())
    ).filter(Q(available_from__isnull=True) | Q(available_from__lte=now)).distinct().select_related(
        "subject", "uploaded_by__user")


def can_read(user, doc: Document) -> bool:
    role = user.role
    if role == "tutor":
        return doc.uploaded_by.user_id == user.pk
    if role == "learner":
        return visible_for_learner(user.learner_profile).filter(pk=doc.pk).exists()
    if role == "parent":
        return any(visible_for_learner(lr).filter(pk=doc.pk).exists() for lr in user.parent_profile.learners.all())
    return user.is_staff
