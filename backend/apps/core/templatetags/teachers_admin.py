"""Indicateurs du tableau de bord admin (M22, version de base)."""
from django import template
from django.urls import reverse

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

register = template.Library()


@register.simple_tag
def admin_dashboard():
    from apps.accounts.models import User
    from apps.diagnostics.models import Question
    from apps.matching.models import Assignment
    from apps.profiles.models import Learner, ParentProfile, TutorProfile
    from apps.billing.models import Invoice, PaymentProof
    from apps.assistant.models import AssistantMessage
    from apps.campus.models import ServiceProof, ServiceRequest
    from apps.staffing.models import TutorAbsence
    from apps.staffing.services import impacted_sessions

    uncovered = sum(impacted_sessions(ab).filter(substitute__isnull=True).count() for ab in TutorAbsence.objects.filter(
        status="approved", end_date__gte=timezone.localdate(), start_date__lte=timezone.localdate() + timedelta(days=14)))
    from apps.contests.models import Contest
    from apps.documents.models import Document
    from apps.reviews.models import Review
    from apps.notifications.models import Delivery
    from apps.support.models import Ticket
    from apps.recruitment.models import TutorDocument
    from apps.scheduling.models import Session

    def item(label, count, url, urgent=True):
        return {"label": label, "count": count, "url": url, "urgent": urgent and count > 0, "todo": urgent}

    assigned = Assignment.objects.filter(active=True).values("learner")
    today = timezone.localdate()
    return [
        item("Paiements à vérifier", PaymentProof.objects.filter(status="submitted").count(),
             reverse("admin:billing_paymentproof_changelist") + "?status__exact=submitted"),
        item("Factures en retard", sum(1 for i in Invoice.objects.filter(status="open") if i.is_overdue(today)),
             reverse("admin:billing_invoice_changelist") + "?status__exact=open"),
        item("Tickets ouverts", Ticket.objects.exclude(status="resolved").count(),
             reverse("admin:support_ticket_changelist")),
        item("Questions transmises par l'assistant (7 j)",
             AssistantMessage.objects.filter(escalated=True, created_at__gte=timezone.now() - timedelta(days=7)).count(),
             reverse("admin:assistant_assistantmessage_changelist") + "?escalated__exact=1"),
        item("Demandes étudiantes à chiffrer", ServiceRequest.objects.filter(status="new").count(),
             reverse("admin:campus_servicerequest_changelist") + "?status__exact=new"),
        item("Paiements étudiants à vérifier", ServiceProof.objects.filter(status="pending").count(),
             reverse("admin:campus_serviceproof_changelist") + "?status__exact=pending"),
        item("Concours non publiés", Contest.objects.filter(published=False).count(),
             reverse("admin:contests_contest_changelist") + "?published__exact=0"),
        item("Absences de tuteurs à traiter", TutorAbsence.objects.filter(status="requested").count(),
             reverse("admin:staffing_tutorabsence_changelist") + "?status__exact=requested"),
        item("Séances à couvrir (absences acceptées, 14 j)", uncovered,
             reverse("admin:staffing_tutorabsence_changelist") + "?status__exact=approved"),
        item("Avis à modérer", Review.objects.filter(status="pending").count(),
             reverse("admin:reviews_review_changelist") + "?status__exact=pending"),
        item("Documents proposés à la bibliothèque", Document.objects.filter(library="pending").count(),
             reverse("admin:documents_document_changelist") + "?library__exact=pending"),
        item("Parents à valider", ParentProfile.objects.filter(validation_status="pending").count(),
             reverse("admin:profiles_parentprofile_changelist") + "?validation_status__exact=pending"),
        item("Candidatures tuteurs", TutorProfile.objects.filter(validation_status="applicant").filter(
            Q(user__phone_verified=True) | Q(user__email_verified=True)).count(),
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
        item("Séances aujourd'hui", Session.objects.filter(status="planned",
                                                           scheduled_start__date=timezone.localdate()).count(),
             reverse("admin:scheduling_session_changelist") + "?scheduled_start__day=" + str(timezone.localdate().day),
             urgent=False),
        item("Annulations tardives (7 j)", Session.objects.filter(
            late_cancellation=True, cancelled_at__gte=timezone.now() - timedelta(days=7)).count(),
             reverse("admin:scheduling_session_changelist") + "?late_cancellation__exact=1"),
        item("Envois en échec", Delivery.objects.filter(status="failed").count(),
             reverse("admin:notifications_delivery_changelist") + "?status__exact=failed"),
    ]


@register.filter
def xaf(value) -> str:
    """40000 → « 40 000 FCFA »."""
    try:
        return f"{int(value):,}".replace(",", " ") + " FCFA"
    except (TypeError, ValueError):
        return value


@register.filter
def urgent_cards(cards):
    return [c for c in cards if c["urgent"]]


@register.filter
def calm_cards(cards):
    """Indicateurs d'activité (pas des tâches)."""
    return [c for c in cards if not c["todo"]]


@register.filter
def done_cards(cards):
    """Tâches sans rien en attente."""
    return [c for c in cards if c["todo"] and not c["urgent"]]
