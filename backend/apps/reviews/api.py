from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import parent_only, tutor_only
from apps.matching.models import Assignment

from . import services
from .models import Review

router = Router(tags=["reviews"])


class ReviewIn(Schema):
    assignment_id: int
    rating: int
    comment: str = ""


class ReviewOut(Schema):
    rating: int
    comment: str
    status: str
    created_at: str


class TutorRatingOut(Schema):
    average: float | None
    count: int
    reviews: list[ReviewOut]


@router.post("", response={201: ReviewOut}, auth=parent_only)
def create(request, data: ReviewIn):
    a = Assignment.objects.filter(pk=data.assignment_id).select_related("learner__parent", "tutor").first()
    if a is None:
        raise HttpError(404, "Tuteur introuvable.")
    r = services.submit(parent_user=request.user, assignment=a, rating=data.rating, comment=data.comment)
    return Status(201, {"rating": r.rating, "comment": r.comment, "status": r.status,
                        "created_at": r.created_at.isoformat()})


@router.get("/tutor", response=TutorRatingOut, auth=tutor_only)
def my_rating(request):
    t = request.user.tutor_profile
    reviews = Review.objects.filter(tutor=t, status=Review.Status.PUBLISHED)[:30]
    return {**services.tutor_rating(t), "reviews": [
        {"rating": r.rating, "comment": r.comment, "status": r.status, "created_at": r.created_at.isoformat()}
        for r in reviews]}


class ReviewableOut(Schema):
    assignment_id: int
    learner: str
    subject: str
    tutor: str
    can_review: bool
    reason: str


@router.get("/parent", response=list[ReviewableOut], auth=parent_only)
def reviewable(request):
    from django.utils import timezone

    from apps.scheduling.models import Session

    period = timezone.localdate().replace(day=1)
    out = []
    for a in Assignment.objects.filter(learner__parent__user=request.user, active=True).select_related(
            "learner", "subject", "tutor__user"):
        if not Session.objects.filter(assignment=a, status=Session.Status.CONFIRMED).exists():
            can, reason = False, "Après la première séance confirmée."
        elif Review.objects.filter(assignment=a, period=period).exists():
            can, reason = False, "Avis déjà donné ce mois-ci."
        else:
            can, reason = True, ""
        out.append({"assignment_id": a.pk, "learner": a.learner.first_name, "subject": a.subject.name,
                    "tutor": a.tutor.user.get_full_name(), "can_review": can, "reason": reason})
    return out
