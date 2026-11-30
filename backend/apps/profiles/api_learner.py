"""Espace élève (lot 1) : identité, classe, matières, tuteurs, numéro du service."""
from ninja import Router, Schema

from apps.accounts.auth import learner_only
from apps.core.models import SiteSetting

router = Router(tags=["learner"], auth=learner_only)


class TutorBySubject(Schema):
    subject: str
    tutor: str


class LearnerMeOut(Schema):
    first_name: str
    last_name: str
    matricule: str
    level: str
    series: str | None
    subjects: list[str]
    tutors: list[TutorBySubject]
    service_phone: str


@router.get("/me", response=LearnerMeOut)
def learner_me(request):
    lr = request.user.learner_profile
    ss = lr.subsystem.code
    tutors = [{"subject": a.subject.label(ss), "tutor": a.tutor.user.get_full_name()}
              for a in lr.assignments.filter(active=True).select_related("subject", "tutor__user")]
    return {"first_name": lr.first_name, "last_name": lr.last_name, "matricule": request.user.matricule,
            "level": lr.level.name, "series": lr.series.code if lr.series else None,
            "subjects": [s.label(ss) for s in lr.subjects.all()], "tutors": tutors,
            "service_phone": SiteSetting.load().service_phone}
