from django.contrib import admin

from .models import Offer, OfferPrice


class OfferPriceInline(admin.TabularInline):
    model = OfferPrice
    extra = 1


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("name", "universe", "kind", "exam", "order", "active")
    list_filter = ("universe", "kind", "active")
    list_editable = ("order", "active")
    prepopulated_fields = {"code": ("name",)}
    inlines = [OfferPriceInline]
