"""Écran admin : tuteurs recommandés pour un élève, avec bouton « Affecter »."""
from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render

from apps.profiles.models import Learner, TutorProfile
from apps.referential.models import Subject

from . import engine, services


@staff_member_required
def recommendations(request, learner_id: int):
    learner = get_object_or_404(Learner.objects.select_related("parent__user", "parent__neighborhood", "level",
                                                               "subsystem"), pk=learner_id)
    if request.method == "POST":
        tutor = get_object_or_404(TutorProfile, pk=request.POST.get("tutor_id"))
        subjects = list(Subject.objects.filter(pk__in=request.POST.getlist("subject_ids")))
        try:
            services.assign(actor=request.user, learner=learner, tutor=tutor, subjects=subjects, request=request)
            messages.success(request, f"{tutor} affecté à {learner.first_name}. Famille et tuteur sont prévenus.")
        except services.MatchingError as exc:
            messages.error(request, str(exc))
        return redirect(request.path)

    assigned = {a.subject_id: a for a in learner.assignments.filter(active=True).select_related("tutor__user")}
    open_subjects = [s for s in learner.subjects.all() if s.pk not in assigned]
    groups = []
    if learner.tutoring_mode == Learner.TutoringMode.SINGLE and len(open_subjects) > 1:
        groups.append({"title": "Un tuteur pour toutes les matières : " + ", ".join(s.name for s in open_subjects),
                       "subjects": open_subjects, "candidates": engine.recommend(learner, open_subjects)})
    for s in open_subjects:
        groups.append({"title": s.name, "subjects": [s], "candidates": engine.recommend(learner, [s])})
    return render(request, "admin/matching/recommendations.html", {
        **admin.site.each_context(request), "title": f"Tuteurs recommandés pour {learner.first_name} {learner.last_name}",
        "learner": learner, "assigned": assigned.values(), "groups": groups,
        "parent_validated": learner.parent.validation_status == "validated",
    })
