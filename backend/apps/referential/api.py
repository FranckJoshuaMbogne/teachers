from ninja import Router, Schema

from .models import City, Exam, Level, Neighborhood, Series, Subject

router = Router(tags=["referential"], auth=None)


class LevelOut(Schema):
    id: int
    code: str
    name: str
    subsystem: str
    cycle: str
    has_series: bool


class SeriesOut(Schema):
    id: int
    code: str
    name: str
    track: str


class SubjectOut(Schema):
    id: int
    code: str
    name: str
    family: str


class CityOut(Schema):
    id: int
    name: str


class NeighborhoodOut(Schema):
    id: int
    name: str
    city_id: int


@router.get("/levels", response=list[LevelOut])
def levels(request, subsystem: str = "FR"):
    qs = Level.objects.filter(active=True, subsystem__code=subsystem).select_related("subsystem")
    return [
        {"id": lv.id, "code": lv.code, "name": lv.name, "subsystem": lv.subsystem.code,
         "cycle": lv.cycle, "has_series": lv.has_series}
        for lv in qs
    ]


@router.get("/series", response=list[SeriesOut])
def series(request, subsystem: str = "FR"):
    return Series.objects.filter(active=True, subsystem__code=subsystem)


@router.get("/subjects", response=list[SubjectOut])
def subjects(request, subsystem: str = "FR", level_id: int | None = None):
    qs = list(Subject.objects.filter(active=True, subsystems__code=subsystem))
    if level_id:
        level = Level.objects.filter(pk=level_id).first()
        if level:
            qs = [s for s in qs if level.cycle in s.cycles]
    return [{"id": s.id, "code": s.code, "name": s.label(subsystem), "family": s.family} for s in qs]


@router.get("/cities", response=list[CityOut])
def cities(request):
    return City.objects.filter(active=True)


@router.get("/neighborhoods", response=list[NeighborhoodOut])
def neighborhoods(request, city_id: int):
    return Neighborhood.objects.filter(active=True, city_id=city_id)


class ExamOut(Schema):
    id: int
    code: str
    name: str
    subsystem: str
    level: str


@router.get("/exams", response=list[ExamOut])
def exams(request):
    return [{"id": e.id, "code": e.code, "name": e.name, "subsystem": e.subsystem.code, "level": e.level.name}
            for e in Exam.objects.filter(active=True).select_related("subsystem", "level")]
