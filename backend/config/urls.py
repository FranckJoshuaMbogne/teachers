from django.contrib import admin
from django.urls import path

from apps.accounts import mfa
from apps.billing.admin_views import proof_file, receipt_file
from apps.chat import admin as chat_admin
from apps.demo.admin_views import demo_mode
from apps.diagnostics.admin_views import question_bank
from apps.staffing.admin_views import assignment_staffing, handle_absence, timetable
from apps.finance.admin import finance_report
from apps.matching.admin_views import recommendations
from apps.recruitment.admin_views import download_document

from .api import api

admin.site.site_header = "Teachers — Administration"
admin.site.site_title = "Teachers"
admin.site.index_title = "Tableau de bord"

urlpatterns = [
    path("admin/mfa/setup/", mfa.mfa_setup, name="admin-mfa-setup"),
    path("admin/mfa/verify/", mfa.mfa_verify, name="admin-mfa-verify"),
    path("admin/recruitment/document/<int:pk>/fichier/", download_document, name="admin-tutor-document"),
    path("admin/matching/eleve/<int:learner_id>/recommandations/", recommendations, name="admin-recommendations"),
    path("admin/billing/preuve/<int:pk>/fichier/", proof_file, name="admin-payment-proof"),
    path("admin/billing/facture/<int:pk>/recu/", receipt_file, name="admin-receipt"),
    path("admin/finance/rapport/", finance_report, name="admin-finance-report"),
    path("admin/mode-demo/", demo_mode, name="admin-demo"),
    path("admin/emploi-du-temps/", timetable, name="admin-timetable"),
    path("admin/banque-questions/", question_bank, name="admin-question-bank"),
    path("admin/absences/<int:absence_id>/", handle_absence, name="admin-absence-handle"),
    path("admin/affectations/<int:assignment_id>/suivi/", assignment_staffing, name="admin-assignment-staffing"),
    path("admin/chat/", chat_admin.inbox, name="admin-chat-inbox"),
    path("admin/chat/discussion/<int:pk>/", chat_admin.thread_view, name="admin-chat-thread"),
    path("admin/chat/groupe/<int:pk>/", chat_admin.group_view, name="admin-chat-group"),
    path("admin/chat/tuteur/<int:tutor_id>/", chat_admin.start_thread, name="admin-chat-start"),
    path("admin/", admin.site.urls),
    path("api/v1/", api.urls),
]
