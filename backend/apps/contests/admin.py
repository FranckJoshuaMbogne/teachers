from django.contrib import admin, messages

from . import services
from .models import Contest, MockAttempt, MockExam, PrepPlan

DATE_FIELDS = ("registration_opens", "registration_closes", "exam_date", "results_date")


@admin.register(Contest)
class ContestAdmin(admin.ModelAdmin):
    list_display = ("name", "organizer", "track", "registration_closes", "exam_date", "published", "followers")
    list_filter = ("track", "published")
    search_fields = ("name", "organizer")
    filter_horizontal = ("subjects",)
    actions = ["publish_and_announce", "unpublish"]

    @admin.display(description="abonnés")
    def followers(self, obj):
        return obj.follows.count()

    def save_model(self, request, obj, form, change):
        changed_dates = change and obj.published and any(f in form.changed_data for f in DATE_FIELDS)
        newly_published = "published" in form.changed_data and obj.published
        super().save_model(request, obj, form, change)
        if changed_dates:
            services.dates_changed(obj)
        if newly_published:
            n = services.announce(obj)
            self.message_user(request, f"Concours publié : {n} personne(s) prévenue(s).", messages.SUCCESS)

    @admin.action(description="Publier et prévenir les élèves concernés")
    def publish_and_announce(self, request, queryset):
        total = 0
        for c in queryset.filter(published=False):
            c.published = True
            c.save(update_fields=["published"])
            total += services.announce(c)
        self.message_user(request, f"{total} notification(s) envoyée(s).", messages.SUCCESS)

    @admin.action(description="Dépublier")
    def unpublish(self, request, queryset):
        queryset.update(published=False)


@admin.register(MockExam)
class MockExamAdmin(admin.ModelAdmin):
    list_display = ("title", "contest", "subject", "level", "question_count", "duration_minutes", "available",
                    "published")
    list_filter = ("published", "subject")

    @admin.display(description="questions validées disponibles")
    def available(self, obj):
        return services.mock_questions(obj).count()


@admin.register(MockAttempt)
class MockAttemptAdmin(admin.ModelAdmin):
    list_display = ("started_at", "mock", "user", "status", "score_pct")
    list_filter = ("status", "mock")
    readonly_fields = [f.name for f in MockAttempt._meta.fields]


@admin.register(PrepPlan)
class PrepPlanAdmin(admin.ModelAdmin):
    list_display = ("created_at", "contest", "user", "learner", "source", "hours_per_week")
    list_filter = ("source", "contest")
    readonly_fields = [f.name for f in PrepPlan._meta.fields]
