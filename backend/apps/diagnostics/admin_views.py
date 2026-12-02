from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse

from apps.referential.models import Level, Subject

from . import services


@staff_member_required
def question_bank(request):
    """Couverture de la banque : quelles matières × classes n'ont pas encore de test, et génération de brouillons."""
    if request.method == "POST":
        subject = get_object_or_404(Subject, pk=request.POST.get("subject_id"))
        level = get_object_or_404(Level, pk=request.POST.get("level_id"))
        try:
            n = services.generate_draft_questions(actor=request.user, subject=subject, level=level,
                                                  count=int(request.POST.get("count") or 10))
            url = (reverse("admin:diagnostics_question_changelist")
                   + f"?status__exact=draft&subject__id__exact={subject.pk}&levels__id__exact={level.pk}")
            messages.success(request, f"{n} question(s) proposée(s) en brouillon pour {subject.name} · {level.name}. "
                                      "Relisez-les puis validez-les (action « Valider ») pour ouvrir le test.")
            return redirect(url)
        except services.DiagnosticError as exc:
            messages.error(request, str(exc))
        return redirect(request.path)
    rows = services.coverage()
    return TemplateResponse(request, "admin/diagnostics/bank.html", {
        **admin.site.each_context(request),
        "title": "Banque de questions", "rows": rows, "missing": sum(1 for r in rows if not r["ready"]),
        "min": services.TEST_MIN_QUESTIONS,
    })
