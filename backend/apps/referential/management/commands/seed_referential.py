from django.core.management.base import BaseCommand
from django.db import transaction

from apps.referential import seed_data as data
from apps.referential.subject_colors import SUBJECT_COLORS
from apps.referential.models import City, Exam, Level, Neighborhood, Series, Subject, Subsystem


class Command(BaseCommand):
    help = "Charge le référentiel initial (classes, séries, matières, villes, quartiers). Idempotent."

    @transaction.atomic
    def handle(self, *args, **options):
        subsystems = {}
        for code, name in data.SUBSYSTEMS:
            subsystems[code], _ = Subsystem.objects.update_or_create(code=code, defaults={"name": name})

        for ss_code, levels in data.LEVELS.items():
            for order, (code, name, cycle, has_series) in enumerate(levels, start=1):
                Level.objects.update_or_create(
                    subsystem=subsystems[ss_code], code=code,
                    defaults={"name": name, "cycle": cycle, "order": order, "has_series": has_series},
                )

        for ss_code, series in data.SERIES.items():
            for code, name, track in series:
                Series.objects.update_or_create(
                    subsystem=subsystems[ss_code], code=code, defaults={"name": name, "track": track}
                )

        for code, name, family, ss_codes, cycles in data.SUBJECTS:
            fr, _, en = name.partition(" / ")
            if not en:
                en = fr if ss_codes == ["EN"] else ""
            subject, _ = Subject.objects.update_or_create(
                code=code, defaults={"name": fr, "name_en": en, "family": family, "cycles": cycles}
            )
            subject.subsystems.set([subsystems[c] for c in ss_codes])
            if code in SUBJECT_COLORS and subject.color == "#1F5E3B":
                subject.color, subject.color_ink = SUBJECT_COLORS[code]
                subject.save(update_fields=["color", "color_ink"])

        for code, name, ss_code, level_code in data.EXAMS:
            Exam.objects.update_or_create(code=code, defaults={
                "name": name, "subsystem": subsystems[ss_code],
                "level": Level.objects.get(subsystem=subsystems[ss_code], code=level_code),
            })

        for city_name, hoods in data.NEIGHBORHOODS.items():
            city, _ = City.objects.get_or_create(name=city_name)
            for hood in hoods:
                Neighborhood.objects.get_or_create(city=city, name=hood)

        self.stdout.write(self.style.SUCCESS(
            f"Référentiel : {Level.objects.count()} classes, {Series.objects.count()} séries, "
            f"{Subject.objects.count()} matières, {Neighborhood.objects.count()} quartiers."
        ))
