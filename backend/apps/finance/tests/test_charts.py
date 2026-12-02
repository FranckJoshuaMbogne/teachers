from datetime import date

import pytest
from django.test import Client

from apps.accounts.models import User
from apps.finance import charts


def test_chart_helpers_render_svg():
    pts = [{"month": date(2026, m, 1), "received": 1000 * m, "credits": 600 * m, "net": 300 * m - 2000} for m in range(1, 13)]
    svg = charts.trend(pts)
    assert svg.startswith("<svg") and svg.count("<polyline") == 3 and "déc." in svg and "Marge nette" in svg
    assert "<rect" in charts.waterfall(1_000_000, 700_000, 400_000)  # marge négative tracée sous zéro
    assert "Aucun mouvement" in charts.waterfall(0, 0, 0)
    assert "Reste à encaisser" in charts.collection(100_000, 25_000) and "75 %" in charts.collection(100_000, 25_000)
    assert charts.short(1_250_000) == "1,2 M" or charts.short(1_250_000) == "1,3 M"


@pytest.mark.django_db
def test_finance_report_page(referential):
    admin = User.objects.create_superuser("root", password="x" * 12)
    c = Client()
    c.force_login(admin)
    r = c.get("/admin/finance/rapport/?mois=2026-11")
    assert r.status_code == 200 and b"tch-chart" in r.content and b"12 derniers mois" in r.content
    assert c.get("/admin/finance/rapport/?mois=2026-11&format=csv").status_code == 200
