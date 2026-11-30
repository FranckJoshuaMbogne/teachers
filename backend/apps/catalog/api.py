from django.db.models import Q
from ninja import Router, Schema
from ninja.errors import HttpError

from .models import Offer

router = Router(tags=["catalog"], auth=None)


class PriceOut(Schema):
    cycle: str
    sessions_per_week: int
    monthly_price_xaf: int
    city: str | None


class OfferOut(Schema):
    code: str
    name: str
    universe: str
    kind: str
    kind_label: str
    summary: str
    description: str
    cycles: list[str]
    exam: str | None
    session_minutes: int
    sessions_per_week_options: list[int]
    duration_weeks: int | None
    prices: list[PriceOut]


def _out(o: Offer, city_id: int | None) -> dict:
    prices = o.prices.all()
    if city_id:
        prices = prices.filter(Q(city_id=city_id) | Q(city__isnull=True))
    return {"code": o.code, "name": o.name, "universe": o.universe, "kind": o.kind, "kind_label": o.get_kind_display(),
            "summary": o.summary, "description": o.description, "cycles": o.cycles,
            "exam": o.exam.name if o.exam else None, "session_minutes": o.session_minutes,
            "sessions_per_week_options": o.sessions_per_week_options, "duration_weeks": o.duration_weeks,
            "prices": [{"cycle": p.cycle, "sessions_per_week": p.sessions_per_week,
                        "monthly_price_xaf": p.monthly_price_xaf, "city": p.city.name if p.city else None}
                       for p in prices.select_related("city")]}


@router.get("/offers", response=list[OfferOut])
def offers(request, universe: str = "school", cycle: str | None = None, city_id: int | None = None):
    qs = Offer.objects.filter(active=True, universe=universe).select_related("exam")
    items = [o for o in qs if not cycle or cycle in o.cycles]
    return [_out(o, city_id) for o in items]


@router.get("/offers/{code}", response=OfferOut)
def offer_detail(request, code: str, city_id: int | None = None):
    o = Offer.objects.filter(code=code, active=True).select_related("exam").first()
    if o is None:
        raise HttpError(404, "Offre introuvable.")
    return _out(o, city_id)
