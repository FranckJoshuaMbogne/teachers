from django.utils import timezone
from ninja import Router, Schema

from apps.accounts.auth import any_user
from apps.diagnostics.api import _learner_for

from . import services

router = Router(tags=["progress"])


class Point(Schema):
    date: str
    pct: int
    source: str


class SubjectSeries(Schema):
    subject_id: int
    subject: str
    points: list[Point]


class ProgressOut(Schema):
    first_name: str
    series: list[SubjectSeries]
    month: dict


@router.get("/learners/{learner_id}", response=ProgressOut, auth=any_user)
def progress(request, learner_id: int):
    lr = _learner_for(request.user, learner_id)
    return {"first_name": lr.first_name, "series": services.series(lr),
            "month": services.month_stats(lr, timezone.localdate().replace(day=1))}


@router.get("/me", response=ProgressOut, auth=any_user)
def my_progress(request):
    from ninja.errors import HttpError

    lr = getattr(request.user, "learner_profile", None)
    if request.user.role != "learner" or lr is None:
        raise HttpError(403, "Réservé à l'élève.")
    return {"first_name": lr.first_name, "series": services.series(lr),
            "month": services.month_stats(lr, timezone.localdate().replace(day=1))}
