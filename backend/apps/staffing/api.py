from datetime import date

from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import parent_only, tutor_only

from . import services
from .models import LearnerAbsence, TutorAbsence

router = Router(tags=["staffing"])


class AbsenceIn(Schema):
    start_date: date
    end_date: date
    kind: str
    reason: str = ""


class AbsenceOut(Schema):
    id: int
    start_date: date
    end_date: date
    kind: str
    kind_label: str
    reason: str
    status: str
    status_label: str
    decision_note: str
    sessions: int


def _out(a: TutorAbsence) -> dict:
    return {"id": a.pk, "start_date": a.start_date, "end_date": a.end_date, "kind": a.kind,
            "kind_label": a.get_kind_display(), "reason": a.reason, "status": a.status,
            "status_label": a.get_status_display(), "decision_note": a.decision_note,
            "sessions": services.impacted_sessions(a).count()}


@router.get("/tutor/absences", response=list[AbsenceOut], auth=tutor_only)
def my_absences(request):
    return [_out(a) for a in TutorAbsence.objects.filter(tutor__user=request.user)[:30]]


@router.post("/tutor/absences", response={201: AbsenceOut}, auth=tutor_only)
def declare(request, data: AbsenceIn):
    return Status(201, _out(services.request_absence(tutor_user=request.user, start=data.start_date,
                                                     end=data.end_date, kind=data.kind, reason=data.reason)))


@router.post("/tutor/absences/{absence_id}/cancel", response=AbsenceOut, auth=tutor_only)
def cancel(request, absence_id: int):
    a = TutorAbsence.objects.filter(pk=absence_id, tutor__user=request.user).first()
    if a is None:
        raise HttpError(404, "Absence introuvable.")
    return _out(services.cancel_absence(tutor_user=request.user, absence=a))


class LearnerAbsenceIn(Schema):
    start_date: date
    end_date: date
    reason: str


class LearnerAbsenceOut(Schema):
    id: int
    learner: str
    start_date: date
    end_date: date
    reason: str
    cancelled_sessions: int


@router.post("/parent/learners/{learner_id}/absences", response={201: LearnerAbsenceOut}, auth=parent_only)
def learner_absence(request, learner_id: int, data: LearnerAbsenceIn):
    lr = request.user.parent_profile.learners.filter(pk=learner_id).first()
    if lr is None:
        raise HttpError(404, "Enfant introuvable.")
    ab = services.declare_learner_absence(parent_user=request.user, learner=lr, start=data.start_date,
                                          end=data.end_date, reason=data.reason)
    return Status(201, {"id": ab.pk, "learner": lr.first_name, "start_date": ab.start_date, "end_date": ab.end_date,
                        "reason": ab.reason, "cancelled_sessions": ab.cancelled_sessions})


@router.get("/parent/absences", response=list[LearnerAbsenceOut], auth=parent_only)
def learner_absences(request):
    return [{"id": a.pk, "learner": a.learner.first_name, "start_date": a.start_date, "end_date": a.end_date,
             "reason": a.reason, "cancelled_sessions": a.cancelled_sessions}
            for a in LearnerAbsence.objects.filter(learner__parent__user=request.user).select_related("learner")[:30]]
