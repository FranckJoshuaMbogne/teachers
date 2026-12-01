"""M03 Référentiel pédagogique et géographique.

Tout le reste de la plateforme se rattache à ces tables. L'admin peut ajouter,
renommer ou désactiver une entrée sans toucher au code.
"""
from django.db import models


class Subsystem(models.Model):
    code = models.CharField(max_length=2, unique=True)  # FR / EN
    name = models.CharField(max_length=60)

    class Meta:
        verbose_name = "sous-système"

    def __str__(self) -> str:
        return self.name


class Level(models.Model):
    class Cycle(models.TextChoices):
        PRIMARY = "primary", "Primaire"
        LOWER_SECONDARY = "lower_secondary", "Premier cycle du secondaire"
        UPPER_SECONDARY = "upper_secondary", "Second cycle du secondaire"

    subsystem = models.ForeignKey(Subsystem, on_delete=models.PROTECT, related_name="levels")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=60)
    cycle = models.CharField(max_length=20, choices=Cycle.choices)
    order = models.PositiveSmallIntegerField()
    has_series = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["subsystem", "order"]
        unique_together = [("subsystem", "code")]
        verbose_name = "classe"

    def __str__(self) -> str:
        return f"{self.name} ({self.subsystem.code})"


class Series(models.Model):
    class Track(models.TextChoices):
        GENERAL = "general", "Enseignement général"
        TECHNICAL = "technical", "Enseignement technique"

    subsystem = models.ForeignKey(Subsystem, on_delete=models.PROTECT, related_name="series")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=120)
    track = models.CharField(max_length=20, choices=Track.choices)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["subsystem", "track", "code"]
        unique_together = [("subsystem", "code")]
        verbose_name = "série"
        verbose_name_plural = "séries"

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Subject(models.Model):
    class Family(models.TextChoices):
        SCIENCES = "sciences", "Sciences"
        COMPUTING = "computing", "Informatique"
        LANGUAGES = "languages", "Langues"
        LITERATURE = "literature", "Littérature"
        PHILOSOPHY = "philosophy", "Philosophie"
        ECONOMICS = "economics", "Économie"
        TECHNICAL = "technical", "Enseignement technique"
        NATIONAL_LANGUAGES = "national_languages", "Langues nationales"
        PRIMARY = "primary", "Primaire"

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField("nom (francophone)", max_length=80)
    name_en = models.CharField("nom (anglophone)", max_length=80, blank=True)
    family = models.CharField(max_length=24, choices=Family.choices)
    subsystems = models.ManyToManyField(Subsystem, related_name="subjects")
    cycles = models.JSONField(default=list, help_text="Cycles concernés (primary, lower_secondary, upper_secondary).")
    active = models.BooleanField(default=True)
    color = models.CharField("couleur de l'ambiance élève", max_length=7, default="#1F5E3B",
                             help_text="Couleur hexadécimale, ex. #1FA34A. Elle habille l'espace élève pendant le cours.")
    color_ink = models.CharField("couleur du texte sur cette couleur", max_length=7, default="#FFFFFF")

    class Meta:
        ordering = ["family", "name"]
        verbose_name = "matière"

    def __str__(self) -> str:
        return self.name

    def label(self, subsystem_code: str) -> str:
        """Nom affiché selon le sous-système de l'élève."""
        return (self.name_en or self.name) if subsystem_code == "EN" else self.name


class Exam(models.Model):
    """Examen officiel préparé sur la plateforme (CEP, BEPC, Bac, GCE…)."""

    subsystem = models.ForeignKey(Subsystem, on_delete=models.PROTECT, related_name="exams")
    code = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=80)
    level = models.ForeignKey(Level, on_delete=models.PROTECT, verbose_name="classe d'examen")
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["subsystem", "level__order"]
        verbose_name = "examen"

    def __str__(self) -> str:
        return self.name


class City(models.Model):
    name = models.CharField(max_length=60, unique=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "ville"

    def __str__(self) -> str:
        return self.name


class Neighborhood(models.Model):
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="neighborhoods")
    name = models.CharField(max_length=80)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["city", "name"]
        unique_together = [("city", "name")]
        verbose_name = "quartier"

    def __str__(self) -> str:
        return f"{self.name} ({self.city.name})"
