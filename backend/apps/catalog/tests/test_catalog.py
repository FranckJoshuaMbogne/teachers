import pytest
from django.test import Client

from apps.catalog.models import Offer, OfferPrice
from apps.referential.models import City

pytestmark = pytest.mark.django_db


def test_catalog_lists_school_offers_with_exam_preps(catalog):
    data = Client().get("/api/v1/catalog/offers").json()
    codes = {o["code"] for o in data}
    assert {"domicile-mensuel", "prepa-bepc", "prepa-bac", "prepa-gce-a"} <= codes
    bepc = next(o for o in data if o["code"] == "prepa-bepc")
    assert bepc["exam"] == "BEPC" and bepc["prices"] == []


def test_cycle_filter_and_city_prices(catalog):
    offer = Offer.objects.get(code="domicile-mensuel")
    douala, yaounde = City.objects.get(name="Douala"), City.objects.get(name="Yaoundé")
    OfferPrice.objects.create(offer=offer, city=None, cycle="upper_secondary", sessions_per_week=2,
                              monthly_price_xaf=40000)
    OfferPrice.objects.create(offer=offer, city=yaounde, cycle="upper_secondary", sessions_per_week=3,
                              monthly_price_xaf=55000)
    lower = Client().get("/api/v1/catalog/offers?cycle=lower_secondary").json()
    assert "prepa-bac" not in {o["code"] for o in lower}
    d = Client().get(f"/api/v1/catalog/offers/domicile-mensuel?city_id={douala.id}").json()
    assert [p["monthly_price_xaf"] for p in d["prices"]] == [40000]
    y = Client().get(f"/api/v1/catalog/offers/domicile-mensuel?city_id={yaounde.id}").json()
    assert sorted(p["monthly_price_xaf"] for p in y["prices"]) == [40000, 55000]
