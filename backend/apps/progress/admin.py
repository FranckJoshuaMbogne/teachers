from django.contrib import admin

from .models import MonthlyReport


@admin.register(MonthlyReport)
class MonthlyReportAdmin(admin.ModelAdmin):
    list_display = ("learner", "period", "sent_at")
    readonly_fields = ("learner", "period", "content", "sent_at")
