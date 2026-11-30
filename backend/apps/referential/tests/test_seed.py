import pytest
from django.core.management import call_command

from apps.referential.models import City, Level, Neighborhood, Subject

pytestmark = pytest.mark.django_db


def test_seed_is_idempotent_and_covers_scope():
    call_command("seed_referential", verbosity=0)
    counts = (Level.objects.count(), Subject.objects.count(), Neighborhood.objects.count())
    call_command("seed_referential", verbosity=0)
    assert (Level.objects.count(), Subject.objects.count(), Neighborhood.objects.count()) == counts

    assert set(City.objects.values_list("name", flat=True)) == {"Douala", "Yaoundé"}
    assert Level.objects.filter(subsystem__code="FR").count() == 13
    assert Level.objects.filter(subsystem__code="EN").count() == 13
    assert Subject.objects.filter(code="informatique").exists()
    assert Subject.objects.filter(family="technical").count() >= 5


def test_excluded_subjects_are_absent():
    call_command("seed_referential", verbosity=0)
    names = " ".join(n for pair in Subject.objects.values_list("name", "name_en") for n in pair).lower()
    for excluded in ("géographie", "geography", "histoire", "history", "ecm", "citizenship"):
        assert excluded not in names
