from django.db.models import Avg, Count
from django.utils import timezone

from apps.scheduling.models import Session

from .models import Review

MIN_REVIEWS_FOR_SCORE = 3


class ReviewError(Exception):
    pass


def submit(*, parent_user, assignment, rating: int, comment: str = "") -> Review:
    if assignment.learner.parent.user_id != parent_user.pk:
        raise ReviewError("Tuteur introuvable.")
    if rating not in (1, 2, 3, 4, 5):
        raise ReviewError("Note de 1 à 5.")
    if not Session.objects.filter(assignment=assignment, status=Session.Status.CONFIRMED).exists():
        raise ReviewError("Vous pourrez donner votre avis après une première séance confirmée.")
    period = timezone.localdate().replace(day=1)
    if Review.objects.filter(assignment=assignment, period=period).exists():
        raise ReviewError("Vous avez déjà donné votre avis ce mois-ci pour ce tuteur.")
    comment = comment.strip()[:1000]
    return Review.objects.create(author=parent_user, assignment=assignment, tutor=assignment.tutor, period=period,
                                 rating=rating, comment=comment,
                                 status=Review.Status.PENDING if comment else Review.Status.PUBLISHED)


def tutor_rating(tutor) -> dict:
    agg = Review.objects.filter(tutor=tutor, status=Review.Status.PUBLISHED).aggregate(avg=Avg("rating"), n=Count("pk"))
    return {"average": round(agg["avg"], 1) if agg["avg"] else None, "count": agg["n"]}


def rating_factor(tutor) -> float | None:
    """Part « avis » du matching (0 à 1), seulement à partir de 3 avis publiés."""
    r = tutor_rating(tutor)
    return (r["average"] - 1) / 4 if r["count"] >= MIN_REVIEWS_FOR_SCORE else None
