from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Max
from django.shortcuts import get_object_or_404, redirect, render

from . import services
from .models import ChatGroup, DirectThread, Message


@admin.register(ChatGroup)
class ChatGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "members", "active", "chat_link")
    actions = ["sync_action"]

    @admin.action(description="Inscrire automatiquement tous les tuteurs validés (matières et quartiers)")
    def sync_action(self, request, queryset):
        from django.contrib import messages

        from .services import sync_all

        self.message_user(request, f"{sync_all()} inscription(s) ajoutée(s).", messages.SUCCESS)
    list_filter = ("kind", "active")
    list_editable = ("active",)
    search_fields = ("name",)

    @admin.display(description="membres")
    def members(self, obj):
        return obj.memberships.count()

    @admin.display(description="messages")
    def chat_link(self, obj):
        from django.urls import reverse
        from django.utils.html import format_html

        return format_html('<a href="{}">Ouvrir →</a>', reverse("admin-chat-group", args=[obj.pk]))


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "sender", "thread", "group", "body", "hidden")
    list_filter = ("hidden", "group")
    search_fields = ("body", "sender__last_name")
    actions = ["hide_action", "unhide_action"]
    readonly_fields = ("thread", "group", "sender", "body", "created_at")

    def has_add_permission(self, request):
        return False

    @admin.action(description="Masquer (modération)")
    def hide_action(self, request, queryset):
        queryset.update(hidden=True)
        self.message_user(request, "Messages masqués.", messages.SUCCESS)

    @admin.action(description="Réafficher")
    def unhide_action(self, request, queryset):
        queryset.update(hidden=False)


@staff_member_required
def inbox(request):
    threads = DirectThread.objects.select_related("tutor__user").annotate(
        last=Max("messages__created_at")).filter(last__isnull=False).order_by("-last")
    rows = []
    for t in threads:
        q = t.messages.filter(sender__is_staff=False)
        unread = q.filter(created_at__gt=t.admin_last_read_at).count() if t.admin_last_read_at else q.count()
        rows.append({"thread": t, "last": t.last, "unread": unread, "preview": t.messages.last().body[:80]})
    return render(request, "admin/chat/inbox.html", {
        **admin.site.each_context(request), "title": "Messagerie tuteurs", "rows": rows,
        "groups": ChatGroup.objects.filter(active=True).annotate(n=Count("memberships"))})


@staff_member_required
def thread_view(request, pk: int):
    thread = get_object_or_404(DirectThread.objects.select_related("tutor__user"), pk=pk)
    if request.method == "POST":
        try:
            services.send_direct(sender=request.user, thread=thread, body=request.POST.get("body", ""))
        except services.ChatError as exc:
            messages.error(request, str(exc))
        return redirect(request.path)
    services.mark_read_direct(thread, request.user)
    return render(request, "admin/chat/conversation.html", {
        **admin.site.each_context(request), "title": f"Discussion avec {thread.tutor.user.get_full_name()}",
        "items": thread.messages.select_related("sender")})


@staff_member_required
def group_view(request, pk: int):
    group = get_object_or_404(ChatGroup, pk=pk)
    if request.method == "POST":
        try:
            services.post_in_group(sender=request.user, group=group, body=request.POST.get("body", ""))
        except services.ChatError as exc:
            messages.error(request, str(exc))
        return redirect(request.path)
    return render(request, "admin/chat/conversation.html", {
        **admin.site.each_context(request), "title": f"{group.name} · {group.memberships.count()} membre(s)",
        "items": group.messages.select_related("sender"), "is_group": True})


@staff_member_required
def start_thread(request, tutor_id: int):
    from apps.profiles.models import TutorProfile

    thread = services.thread_for(get_object_or_404(TutorProfile, pk=tutor_id))
    return redirect("admin-chat-thread", pk=thread.pk)
