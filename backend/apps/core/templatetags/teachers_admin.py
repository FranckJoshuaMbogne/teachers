"""Indicateurs du tableau de bord admin (M22, version de base)."""
from django import template
from django.urls import reverse

register = template.Library()


@register.simple_tag
def admin_dashboard():
    from apps.accounts.models import User
    from apps.diagnostics.models import Question
    from apps.matching.models import Assignment
    from apps.profiles.models import Learner, ParentProfile, TutorProfile
    from apps.recruitment.models import TutorDocument

    def item(label, count, url, urgent=True):
        return {"label": label, "count": count, "url": url, "urgent": urgent and count > 0}

    assigned = Assignment.objects.filter(active=True).values("learner")
    return [
        item("Parents à valider", ParentProfile.objects.filter(validation_status="pending").count(),
             reverse("admin:profiles_parentprofile_changelist") + "?validation_status__exact=pending"),
        item("Candidatures tuteurs", TutorProfile.objects.filter(validation_status="applicant",
                                                                  user__phone_verified=True).count(),
             reverse("admin:profiles_tutorprofile_changelist") + "?validation_status__exact=applicant"),
        item("Pièces à vérifier", TutorDocument.objects.filter(status="pending").count(),
             reverse("admin:recruitment_tutordocument_changelist") + "?status__exact=pending"),
        item("Élèves sans tuteur", Learner.objects.exclude(pk__in=assigned).count(),
             reverse("admin:profiles_learner_changelist")),
        item("Questions à relire", Question.objects.filter(status="draft").count(),
             reverse("admin:diagnostics_question_changelist") + "?status__exact=draft"),
        item("Comptes suspendus", User.objects.filter(status="suspended").count(),
             reverse("admin:accounts_user_changelist") + "?status__exact=suspended", urgent=False),
        item("Tuteurs actifs", TutorProfile.objects.filter(validation_status="validated",
                                                            user__status="active").count(),
             reverse("admin:profiles_tutorprofile_changelist") + "?validation_status__exact=validated", urgent=False),
        item("Élèves inscrits", Learner.objects.count(), reverse("admin:profiles_learner_changelist"), urgent=False),
    ]
