from django.contrib import admin

from .models import City, Exam, Level, Neighborhood, Series, Subject, Subsystem


@admin.register(Subsystem)
class SubsystemAdmin(admin.ModelAdmin):
    list_display = ("code", "name")


@admin.register(Level)
class LevelAdmin(admin.ModelAdmin):
    list_display = ("name", "subsystem", "cycle", "order", "has_series", "active")
    list_filter = ("subsystem", "cycle", "active")
    list_editable = ("active",)


@admin.register(Series)
class SeriesAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "subsystem", "track", "active")
    list_filter = ("subsystem", "track", "active")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "family", "swatch", "color", "color_ink", "active")
    list_filter = ("family", "subsystems", "active")
    list_editable = ("active", "color", "color_ink")

    @admin.display(description="ambiance")
    def swatch(self, obj):
        from django.utils.html import format_html

        return format_html('<span style="display:inline-block;padding:2px 10px;border-radius:999px;'
                           'background:{};color:{};border:1px solid #ccc;font-weight:700">{}</span>',
                           obj.color, obj.color_ink, obj.name[:14])
    search_fields = ("name", "code")


class NeighborhoodInline(admin.TabularInline):
    model = Neighborhood
    extra = 1


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "active")
    inlines = [NeighborhoodInline]


@admin.register(Neighborhood)
class NeighborhoodAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "active")
    list_filter = ("city", "active")
    search_fields = ("name",)


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ("name", "subsystem", "level", "active")
    list_filter = ("subsystem", "active")
