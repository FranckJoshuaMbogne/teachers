import csv

from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import render

from . import services
from .models import Expense, LedgerEntry, TutorPayout


@admin.register(LedgerEntry)
class LedgerEntryAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "kind", "amount", "parent", "tutor", "invoice", "memo")
    list_filter = ("kind", ("occurred_at", admin.DateFieldListFilter))
    search_fields = ("memo", "tutor__user__last_name", "parent__user__last_name", "invoice__number")
    date_hierarchy = "occurred_at"
    readonly_fields = [f.name for f in LedgerEntry._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(TutorPayout)
class TutorPayoutAdmin(admin.ModelAdmin):
    list_display = ("paid_at", "tutor", "amount", "method", "reference")
    search_fields = ("tutor__user__last_name", "reference")
    autocomplete_fields = ("tutor",)
    readonly_fields = ("created_by",)

    def has_change_permission(self, request, obj=None):
        return obj is None

    def save_model(self, request, obj, form, change):
        try:
            services.record_payout(actor=request.user, payout=obj)
        except ValueError as exc:
            self.message_user(request, str(exc), messages.ERROR)


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("date", "category", "amount", "memo")
    list_filter = ("category",)
    readonly_fields = ("created_by",)

    def has_change_permission(self, request, obj=None):
        return obj is None

    def save_model(self, request, obj, form, change):
        services.record_expense(actor=request.user, expense=obj)


@staff_member_required
def finance_report(request):
    year, month = services.current_month()
    if request.GET.get("mois"):
        year, month = (int(x) for x in request.GET["mois"].split("-"))
    data = services.report(year, month)
    if request.GET.get("format") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="teachers-finance-{year}-{month:02d}.csv"'
        resp.write("﻿")
        w = csv.writer(resp, delimiter=";")
        w.writerow(["Indicateur", "Montant (FCFA)"])
        for key, label in REPORT_ROWS:
            w.writerow([label, data[key]])
        w.writerow([])
        w.writerow(["Tuteur", "Solde dû (FCFA)"])
        for b in data["tutor_balances"]:
            w.writerow([b["tutor"], b["balance"]])
        return resp
    from . import charts

    trend = services.monthly_trend(year, month)
    prev = trend[-2] if len(trend) > 1 else None
    delta = (lambda cur, old: None if not old else round(100 * (cur - old) / abs(old)))
    return render(request, "admin/finance/report.html", {
        **admin.site.each_context(request), "title": f"Finance — {charts.MONTHS[month - 1]} {year}", "d": data,
        "chart_trend": charts.trend(trend),
        "chart_waterfall": charts.waterfall(data["received"], data["tutor_credits"], data["expenses"]),
        "chart_collection": charts.collection(data["billed"], data["unpaid"]),
        "chart_balances": charts.balances(data["tutor_balances"]),
        "delta_received": delta(data["received"], prev and prev["received"]),
        "delta_net": delta(data["net_margin"], prev and prev["net"]),
        "trend": trend,
        "rows": [(label, data[key]) for key, label in REPORT_ROWS], "mois": f"{year}-{month:02d}"})


REPORT_ROWS = [
    ("billed", "Facturé sur le mois"),
    ("received", "Encaissé (paiements validés)"),
    ("penalties", "dont amendes"),
    ("tutor_credits", "Reversé aux tuteurs (crédits)"),
    ("gross_margin", "Marge brute"),
    ("expenses", "Dépenses"),
    ("net_margin", "Marge nette"),
    ("payouts", "Versé aux tuteurs ce mois"),
    ("unpaid", "Reste à encaisser sur le mois"),
    ("due_to_tutors", "Total dû aux tuteurs (soldes)"),
]
