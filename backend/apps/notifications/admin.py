from django.contrib import admin

from .models import Delivery, Notification, NotificationPreference, PushSubscription


class DeliveryInline(admin.TabularInline):
    model = Delivery
    extra = 0
    can_delete = False
    readonly_fields = ("channel", "status", "attempts", "detail", "sent_at")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "title", "critical", "read_at", "delivery_status")
    list_filter = ("event_type", "critical", "deliveries__status")
    search_fields = ("user__first_name", "user__last_name", "user__phone", "title")
    readonly_fields = [f.name for f in Notification._meta.fields]
    inlines = [DeliveryInline]

    @admin.display(description="envois")
    def delivery_status(self, obj):
        return ", ".join(f"{d.get_channel_display()} : {d.get_status_display()}" for d in obj.deliveries.all()) or "app"

    def has_add_permission(self, request):
        return False


@admin.register(Delivery)
class DeliveryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "notification", "channel", "status", "attempts", "detail")
    list_filter = ("status", "channel")
    readonly_fields = [f.name for f in Delivery._meta.fields]
    actions = ["retry_action"]

    def has_add_permission(self, request):
        return False

    @admin.action(description="Renvoyer")
    def retry_action(self, request, queryset):
        from .tasks import send_notification

        for d in queryset.filter(status__in=["failed", "pending"]):
            d.status = Delivery.Status.PENDING
            d.save(update_fields=["status"])
            send_notification.delay(d.notification_id)
        self.message_user(request, "Renvoi lancé.")


@admin.register(PushSubscription)
class PushSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "user_agent", "created_at", "last_success_at")
    readonly_fields = ("user", "endpoint", "user_agent", "created_at", "last_success_at")
    exclude = ("p256dh", "auth")

    def has_add_permission(self, request):
        return False


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("user", "push_enabled", "email_enabled", "reminders_enabled")
