"""Moteur de recommandation des tuteurs (M13).

1. Éligibilité (tout doit être vrai) : tuteur validé et actif ; compétence validée pour
   la matière et le cycle de l'élève ; quartier desservi ou même ville ; capacité non
   atteinte ; disponibilités compatibles quand les deux côtés les ont renseignées.
2. Score sur 100 : somme pondérée de critères entre 0 et 1, avec une phrase par critère
   pour que l'admin comprenne le classement.
"""
from dataclasses import dataclass, field

from django.db.models import Avg, Count, Q

from apps.profiles.models import Learner, TutorProfile
from apps.recruitment.models import TutorReview, TutorSkill
from apps.referential.models import Subject

from .models import Assignment, MatchingSettings

DAY_CODES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


@dataclass
class Candidate:
    tutor: TutorProfile
    score: int = 0
    parts: dict = field(default_factory=dict)
    reasons: list = field(default_factory=list)


def _learner_days(learner: Learner) -> set[int]:
    diag = learner.diagnostics.first()
    days = diag.availability.get("days", []) if diag else []
    return {DAY_CODES.index(d) for d in days if d in DAY_CODES}


def _tutor_days(tutor: TutorProfile) -> set[int]:
    return set(tutor.availabilities.values_list("weekday", flat=True))


def eligible_tutors(learner: Learner, subjects: list[Subject]):
    parent = learner.parent
    cycle = learner.level.cycle
    qs = (TutorProfile.objects.filter(validation_status=TutorProfile.Validation.VALIDATED, user__status="active",
                                      user__is_active=True)
          .annotate(load=Count("assignments__learner", filter=Q(assignments__active=True), distinct=True)))
    for subject in subjects:
        qs = qs.filter(pk__in=TutorSkill.objects.filter(subject=subject, cycle=cycle, validated=True).values("tutor"))
    if parent.neighborhood_id:
        qs = qs.filter(Q(neighborhoods=parent.neighborhood_id) | Q(city_id=parent.city_id))
    elif parent.city_id:
        qs = qs.filter(city_id=parent.city_id)
    already = Assignment.objects.filter(learner=learner, active=True, subject__in=subjects).values("tutor")
    return qs.exclude(pk__in=already).distinct().select_related("user", "city", "vetting")


def score(learner: Learner, tutor: TutorProfile, weights: MatchingSettings, learner_days: set[int]) -> Candidate | None:
    c = Candidate(tutor=tutor)
    parent = learner.parent

    if tutor.load >= tutor.max_learners:
        return None
    tutor_days = _tutor_days(tutor)
    if learner_days and tutor_days and not (learner_days & tutor_days):
        return None

    c.parts["subject"] = 1.0
    c.reasons.append(f"Compétence validée en {learner.level.get_cycle_display().lower()}")

    years = getattr(getattr(tutor, "vetting", None), "experience_years", 0) or 0
    best = TutorReview.objects.filter(tutor=tutor, passed=True).aggregate(a=Avg("score"))["a"]
    c.parts["experience"] = min(years, 10) / 10 * 0.6 + ((best or 12) / 20) * 0.4
    c.reasons.append(f"{years} an(s) d'expérience" + (f", recrutement noté {best:.0f}/20" if best else ""))

    from apps.reviews.services import rating_factor, tutor_rating

    factor = rating_factor(tutor)
    c.parts["reviews"] = factor if factor is not None else 0.5
    r = tutor_rating(tutor)
    if r["count"]:
        c.reasons.append(f"Avis des familles : {r['average']}/5 ({r['count']})")

    if parent.neighborhood_id and tutor.neighborhoods.filter(pk=parent.neighborhood_id).exists():
        c.parts["proximity"] = 1.0
        c.reasons.append(f"Dessert {parent.neighborhood.name}")
    else:
        c.parts["proximity"] = 0.4
        c.reasons.append(f"Même ville ({tutor.city.name if tutor.city else '—'}), autre quartier")

    if learner_days and tutor_days:
        c.parts["availability"] = len(learner_days & tutor_days) / len(learner_days)
        common = sorted(learner_days & tutor_days)
        names = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
        c.reasons.append("Disponible " + ", ".join(names[d] for d in common))
    else:
        c.parts["availability"] = 0.5
        c.reasons.append("Disponibilités à confirmer")

    c.parts["load"] = 1 - tutor.load / max(tutor.max_learners, 1)
    c.reasons.append(f"{tutor.load}/{tutor.max_learners} élèves suivis")

    total = (weights.w_subject * c.parts["subject"] + weights.w_experience * c.parts["experience"]
             + weights.w_reviews * c.parts["reviews"] + weights.w_proximity * c.parts["proximity"]
             + weights.w_availability * c.parts["availability"] + weights.w_load * c.parts["load"])
    max_total = (weights.w_subject + weights.w_experience + weights.w_reviews + weights.w_proximity
                 + weights.w_availability + weights.w_load) or 1
    c.score = round(100 * total / max_total)
    return c


def recommend(learner: Learner, subjects: list[Subject], limit: int = 5) -> list[Candidate]:
    """Classement pour une matière (ou, en mode tuteur unique, pour toutes les matières à la fois)."""
    weights = MatchingSettings.load()
    days = _learner_days(learner)
    out = [c for t in eligible_tutors(learner, subjects) if (c := score(learner, t, weights, days))]
    out.sort(key=lambda c: (-c.score, c.tutor.load, c.tutor.pk))
    return out[:limit]
