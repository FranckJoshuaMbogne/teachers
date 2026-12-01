from datetime import datetime

from django.http import FileResponse
from ninja import File, Form, Router, Schema, Status, UploadedFile
from ninja.errors import HttpError

from apps.accounts.auth import any_user, learner_only, parent_only, tutor_only
from apps.referential.models import Level, Subject

from . import services
from .models import Document, DocumentView

router = Router(tags=["documents"])


class DocOut(Schema):
    id: int
    title: str
    kind: str
    kind_label: str
    subject: str
    chapter: str
    tutor: str
    size_kb: int
    created_at: str
    available_from: str | None
    library: str
    opened: bool
    learners: list[str]


def _out(d: Document, user) -> dict:
    return {"id": d.pk, "title": d.title, "kind": d.kind, "kind_label": d.get_kind_display(), "subject": d.subject.name,
            "chapter": d.chapter, "tutor": d.uploaded_by.user.get_full_name(), "size_kb": d.size_bytes // 1024,
            "created_at": d.created_at.isoformat(),
            "available_from": d.available_from.isoformat() if d.available_from else None,
            "library": d.library, "opened": d.views.filter(user=user).exists(),
            "learners": [lr.first_name for lr in d.learners.all()] if user.role == "tutor" else []}


@router.post("/tutor", response={201: DocOut}, auth=tutor_only)
def upload(request, title: Form[str], kind: Form[str], subject_id: Form[int], level_id: Form[int],
           learner_ids: Form[str], file: File[UploadedFile], chapter: Form[str] = "",
           available_from: Form[datetime | None] = None, propose_library: Form[bool] = False):
    if kind not in Document.Kind.values:
        raise HttpError(400, "Type de document inconnu.")
    subject, level = Subject.objects.filter(pk=subject_id).first(), Level.objects.filter(pk=level_id).first()
    if not subject or not level:
        raise HttpError(400, "Matière ou classe inconnue.")
    ids = [int(x) for x in learner_ids.split(",") if x.strip().isdigit()]
    doc = services.upload(tutor=request.user.tutor_profile, uploaded=file, data={
        "title": title, "kind": kind, "subject": subject, "level": level, "chapter": chapter, "learner_ids": ids,
        "available_from": available_from, "propose_library": propose_library})
    return Status(201, _out(doc, request.user))


@router.get("/tutor", response=list[DocOut], auth=tutor_only)
def tutor_docs(request):
    return [_out(d, request.user) for d in Document.objects.filter(uploaded_by__user=request.user)
            .select_related("subject", "uploaded_by__user").prefetch_related("learners")[:200]]


@router.get("/learner", response=list[DocOut], auth=learner_only)
def learner_docs(request):
    return [_out(d, request.user) for d in services.visible_for_learner(request.user.learner_profile)[:200]]


@router.get("/parent/{learner_id}", response=list[DocOut], auth=parent_only)
def parent_docs(request, learner_id: int):
    lr = request.user.parent_profile.learners.filter(pk=learner_id).first()
    if lr is None:
        raise HttpError(404, "Élève introuvable.")
    return [_out(d, request.user) for d in services.visible_for_learner(lr)[:200]]


@router.get("/{doc_id}/file", auth=any_user)
def download(request, doc_id: int):
    doc = Document.objects.filter(pk=doc_id).select_related("uploaded_by").first()
    if doc is None or not services.can_read(request.user, doc):
        raise HttpError(404, "Document introuvable.")
    DocumentView.objects.get_or_create(document=doc, user=request.user)
    return FileResponse(doc.file.open("rb"), filename=f"{doc.title}.pdf", content_type="application/pdf")
