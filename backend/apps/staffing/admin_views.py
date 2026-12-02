"""Écrans admin : emploi du temps, traitement d'une absence, remplacement / changement de tuteur."""
from datetime import date, datetime, timedelta

from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from apps.matching.models import Assignment
from apps.profiles.models import Learner, TutorProfile
from apps.referential.models import City
from apps.scheduling import services as scheduling
from apps.scheduling.models import WEEKDAYS, LOCAL_TZ, Session, WeeklySlot

from . import services
from .models import TutorAbsence

HOURS = list(range(7, 22))


def _date(value, default=None):
    try:
        return date.fromisoformat(value) if value else default
    except ValueError:
        return default




def _lanes(blocks):
    """Séances qui se chevauchent côte à côte : chaque groupe de chevauchement partage la largeur de la colonne."""
    blocks.sort(key=lambda b: (b["top"], -b["height"]))
    group, group_end = [], -1
    for b in blocks + [None]:
        if b is None or b["top"] >= group_end:
            n = max((g["lane"] for g in group), default=-1) + 1
            for g in group:
                g["left"], g["width"], g["lanes"] = f"{100 * g['lane'] / n:.2f}", f"{100 / n:.2f}", n
            if b is None:
                break
            group, group_end = [], -1
        ends = {}
        for g in group:
            ends[g["lane"]] = max(ends.get(g["lane"], 0), g["top"] + g["height"])
        b["lane"] = next((ln for ln in range(len(group) + 1) if ends.get(ln, 0) <= b["top"]), 0)
        group.append(b)
        group_end = max(group_end, b["top"] + b["height"])


@staff_member_required
def timetable(request):
    """Emploi du temps de la semaine (tout le monde, un tuteur, un élève ou une ville) + créneaux réguliers."""
    today = timezone.localdate()
    monday = _date(request.GET.get("semaine"), today)
    monday -= timedelta(days=monday.weekday())
    tutor = TutorProfile.objects.filter(pk=request.GET.get("tuteur") or 0).select_related("user").first()
    learner = Learner.objects.filter(pk=request.GET.get("eleve") or 0).first()
    city = City.objects.filter(pk=request.GET.get("ville") or 0).first()

    if request.method == "POST" and request.POST.get("action") == "add_slot":
        a = get_object_or_404(Assignment, pk=request.POST.get("assignment_id"), active=True)
        try:
            h, m = (int(x) for x in request.POST["start_time"].split(":"))
            scheduling.create_slot(actor=request.user, assignment=a, weekday=int(request.POST["weekday"]),
                                   start_time=datetime.min.replace(hour=h, minute=m).time(),
                                   duration_minutes=int(request.POST.get("duration") or 90),
                                   starts_on=_date(request.POST.get("starts_on"), today))
            messages.success(request, "Créneau ajouté : les séances sont générées, famille et tuteur prévenus.")
        except (scheduling.SchedulingError, ValueError, KeyError) as exc:
            messages.error(request, f"Créneau refusé : {exc}")
        return redirect(request.get_full_path())
    if request.method == "POST" and request.POST.get("action") == "stop_slot":
        sl = get_object_or_404(WeeklySlot, pk=request.POST.get("slot_id"))
        sl.active, sl.ends_on = False, today
        sl.save(update_fields=["active", "ends_on"])
        Session.objects.filter(slot=sl, status="planned", scheduled_start__gt=timezone.now()).update(
            status="cancelled", cancel_reason="Créneau supprimé par l'administration", cancelled_by=request.user,
            cancelled_at=timezone.now())
        messages.success(request, "Créneau arrêté, séances à venir annulées.")
        return redirect(request.get_full_path())

    sessions = list(services.week_sessions(monday, tutor=tutor, learner=learner, city=city))
    days = []
    for i in range(7):
        d = monday + timedelta(days=i)
        blocks = []
        for s in sessions:
            st = timezone.localtime(s.scheduled_start, LOCAL_TZ)
            if st.date() != d:
                continue
            en = timezone.localtime(s.scheduled_end, LOCAL_TZ)
            top = max(0, (st.hour - HOURS[0]) * 60 + st.minute)
            blocks.append({"s": s, "top": top, "height": max(28, int((en - st).total_seconds() // 60)),
                           "start": st, "end": en, "color": s.assignment.subject.color,
                           "ink": s.assignment.subject.color_ink})
        _lanes(blocks)
        lanes = max((b["lanes"] for b in blocks), default=1)
        days.append({"date": d, "label": dict(WEEKDAYS)[i], "blocks": blocks, "today": d == today,
                     "min_width": max(120, 84 * lanes)})
    slots = WeeklySlot.objects.filter(active=True, assignment__active=True).select_related(
        "assignment__learner", "assignment__tutor__user", "assignment__subject").order_by("weekday", "start_time")
    if tutor:
        slots = slots.filter(assignment__tutor=tutor)
    if learner:
        slots = slots.filter(assignment__learner=learner)
    if city:
        slots = slots.filter(assignment__learner__parent__city=city)
    assignments = Assignment.objects.filter(active=True).select_related("learner", "tutor__user", "subject")
    if tutor:
        assignments = assignments.filter(tutor=tutor)
    if learner:
        assignments = assignments.filter(learner=learner)
    qs = request.GET.copy()
    nav = lambda d: (qs.__setitem__("semaine", d.isoformat()), "?" + qs.urlencode())[1]  # noqa: E731
    return render(request, "admin/staffing/timetable.html", {
        **admin.site.each_context(request), "title": "Emploi du temps", "days": days, "hours": HOURS,
        "monday": monday, "sunday": monday + timedelta(days=6), "prev": nav(monday - timedelta(days=7)),
        "next": nav(monday + timedelta(days=7)), "this_week": nav(today - timedelta(days=today.weekday())),
        "tutor": tutor, "learner": learner, "city": city, "slots": slots[:300], "assignments": assignments[:500],
        "tutors": TutorProfile.objects.filter(validation_status="validated").select_related("user").order_by("user__first_name"),
        "learners": Learner.objects.filter(assignments__active=True).distinct().order_by("first_name"),
        "cities": City.objects.all(), "weekdays": WEEKDAYS, "grid_height": len(HOURS) * 60,
        "count": len(sessions), "substituted": sum(1 for s in sessions if s.substitute_id),
    })


@staff_member_required
def handle_absence(request, absence_id: int):
    absence = get_object_or_404(TutorAbsence.objects.select_related("tutor__user"), pk=absence_id)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action in ("approve", "reject"):
                services.decide_absence(actor=request.user, absence=absence, approve=action == "approve",
                                        note=request.POST.get("note", ""))
                messages.success(request, "Décision enregistrée et envoyée au tuteur.")
            elif action == "replace_all":
                a = get_object_or_404(Assignment, pk=request.POST["assignment_id"])
                sub = get_object_or_404(TutorProfile, pk=request.POST["substitute_id"])
                services.create_replacement(actor=request.user, assignment=a, substitute=sub,
                                            start=absence.start_date, end=absence.end_date,
                                            reason=f"Absence de {absence.tutor.user.get_full_name()}", absence=absence)
                messages.success(request, f"{sub} remplace sur toute la période. Famille et tuteurs prévenus.")
            elif action == "substitute":
                s = get_object_or_404(Session, pk=request.POST["session_id"])
                sub = get_object_or_404(TutorProfile, pk=request.POST["substitute_id"])
                services.substitute_session(actor=request.user, session=s, substitute=sub,
                                            note=f"Absence de {absence.tutor.user.get_full_name()}")
                messages.success(request, f"Séance confiée à {sub}.")
            elif action == "cancel":
                s = get_object_or_404(Session, pk=request.POST["session_id"])
                services.cancel_for_absence(actor=request.user, sessions=[s],
                                            reason=f"Absence du tuteur ({absence.get_kind_display().lower()})")
                messages.success(request, "Séance annulée, famille prévenue.")
            elif action == "cancel_all":
                n = services.cancel_for_absence(actor=request.user, sessions=list(services.impacted_sessions(absence).filter(
                    substitute__isnull=True)), reason=f"Absence du tuteur ({absence.get_kind_display().lower()})")
                messages.success(request, f"{n} séance(s) annulée(s), familles prévenues.")
        except services.StaffingError as exc:
            messages.error(request, str(exc))
        return redirect(request.path)
    impacted = list(services.impacted_sessions(absence))
    by_assignment: dict = {}
    for s in impacted:
        by_assignment.setdefault(s.assignment, []).append(s)
    groups = [{"assignment": a, "sessions": ss,
               "candidates": services.substitute_candidates(a, [s for s in ss if not s.substitute_id])}
              for a, ss in by_assignment.items()]
    return render(request, "admin/staffing/absence.html", {
        **admin.site.each_context(request), "title": f"Absence de {absence.tutor.user.get_full_name()}",
        "absence": absence, "groups": groups, "total": len(impacted),
        "uncovered": sum(1 for s in impacted if not s.substitute_id)})


@staff_member_required
def assignment_staffing(request, assignment_id: int):
    """Remplaçant pour un jour / une période, ou changement définitif du tuteur d'une affectation."""
    a = get_object_or_404(Assignment.objects.select_related("learner__parent__neighborhood", "tutor__user", "subject"),
                          pk=assignment_id)
    today = timezone.localdate()
    if request.method == "POST":
        sub = get_object_or_404(TutorProfile, pk=request.POST.get("tutor_id"))
        try:
            if request.POST.get("action") == "replace":
                start = _date(request.POST.get("start"), today)
                end = _date(request.POST.get("end"), start)
                services.create_replacement(actor=request.user, assignment=a, substitute=sub, start=start, end=end,
                                            reason=request.POST.get("reason", ""))
                messages.success(request, f"{sub} remplace {a.tutor} du {start:%d/%m} au {end:%d/%m}.")
            elif request.POST.get("action") == "change":
                new = services.change_tutor(actor=request.user, assignment=a, new_tutor=sub,
                                            effective=_date(request.POST.get("effective"), today),
                                            reason=request.POST.get("reason", ""))
                messages.success(request, f"{sub} reprend le suivi. Créneaux et séances transférés.")
                return redirect(reverse("admin-assignment-staffing", args=[new.pk]))
        except services.StaffingError as exc:
            messages.error(request, str(exc))
        return redirect(request.path)
    upcoming = Session.objects.filter(assignment=a, status="planned", scheduled_start__gte=timezone.now()).select_related(
        "substitute__user")[:12]
    return render(request, "admin/staffing/assignment.html", {
        **admin.site.each_context(request), "title": f"{a.learner.first_name} · {a.subject.name}",
        "a": a, "candidates": services.substitute_candidates(a, limit=12), "upcoming": upcoming,
        "replacements": a.replacements.select_related("substitute__user")[:10], "today": today,
        "month_end": today + timedelta(days=30)})
