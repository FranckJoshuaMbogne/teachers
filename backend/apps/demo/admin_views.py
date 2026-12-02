from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from . import services
from .models import DemoRecord, DemoState


@staff_member_required
@require_http_methods(["GET", "POST"])
def demo_mode(request):
    if not request.user.is_superuser:
        messages.error(request, "Réservé à l'administrateur principal.")
        return redirect("admin:index")
    state = DemoState.load()
    if request.method == "POST":
        try:
            if request.POST.get("action") == "on":
                s = services.enable(actor=request.user)
                messages.success(request, f"Mode démo activé : {s['objects']} éléments fictifs créés.")
            elif request.POST.get("action") == "off":
                n = services.disable()
                messages.success(request, f"Retour en réel : {n} éléments de démonstration supprimés. Vos données réelles sont intactes.")
        except services.DemoError as exc:
            messages.error(request, str(exc))
        return redirect("admin-demo")
    return render(request, "admin/demo.html", {
        **admin.site.each_context(request), "title": "Mode démo", "state": state,
        "count": DemoRecord.objects.count()})
