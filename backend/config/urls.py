from django.contrib import admin
from django.urls import path

from apps.accounts import mfa
from apps.recruitment.admin_views import download_document

from .api import api

admin.site.site_header = "Teachers — Administration"
admin.site.site_title = "Teachers"
admin.site.index_title = "Tableau de bord"

urlpatterns = [
    path("admin/mfa/setup/", mfa.mfa_setup, name="admin-mfa-setup"),
    path("admin/mfa/verify/", mfa.mfa_verify, name="admin-mfa-verify"),
    path("admin/recruitment/document/<int:pk>/fichier/", download_document, name="admin-tutor-document"),
    path("admin/", admin.site.urls),
    path("api/v1/", api.urls),
]
