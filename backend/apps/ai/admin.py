from django.contrib import admin
from django.db.models import Sum

from .gateway import FEATURES, feature
from .models import AIFeature, AIUsage


@admin.register(AIFeature)
class AIFeatureAdmin(admin.ModelAdmin):
    list_display = ("label", "code", "enabled", "daily_quota", "max_output_tokens")
    list_editable = ("enabled", "daily_quota", "max_output_tokens")

    def changelist_view(self, request, extra_context=None):
        for code in FEATURES:
            feature(code)
        return super().changelist_view(request, extra_context)


@admin.register(AIUsage)
class AIUsageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "feature", "user", "provider", "input_tokens", "output_tokens", "latency_ms", "ok")
    list_filter = ("feature", "ok", "provider")
    readonly_fields = [f.name for f in AIUsage._meta.fields]

    def has_add_permission(self, request):
        return False

    def changelist_view(self, request, extra_context=None):
        totals = AIUsage.objects.aggregate(i=Sum("input_tokens"), o=Sum("output_tokens"))
        extra_context = {**(extra_context or {}),
                         "title": f"Journal IA — {totals['i'] or 0:,} tokens envoyés, {totals['o'] or 0:,} reçus".replace(",", " ")}
        return super().changelist_view(request, extra_context)
