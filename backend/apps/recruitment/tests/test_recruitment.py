import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services import suspend_tutor
from apps.core.sms import MemorySmsBackend
from apps.profiles.models import TutorProfile
from apps.recruitment import services
from apps.recruitment.models import TutorReview, TutorSkill
from apps.referential.models import Neighborhood, Subject

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def apply_payload(phone="690112233"):
    return {
        "first_name": "Sandra", "last_name": "Atang", "phone": phone, "email": "",
        "neighborhood_ids": list(Neighborhood.objects.filter(name__in=["Bonamoussadi", "Makepe"])
                                 .values_list("id", flat=True)),
        "highest_diploma": "master", "field_of_study": "Mathématiques", "experience_years": 4,
        "skills": [{"subject_id": Subject.objects.get(code="maths").id, "cycle": "upper_secondary"},
                   {"subject_id": Subject.objects.get(code="physique").id, "cycle": "upper_secondary"}],
    }


def apply_and_confirm(client, django_capture_on_commit_callbacks, phone="690112233"):
    with django_capture_on_commit_callbacks(execute=True):
        r = client.post("/api/v1/recruitment/apply", apply_payload(phone), content_type="application/json")
    assert r.status_code == 201, r.content
    code = re.search(r"\b(\d{6})\b", MemorySmsBackend.outbox[-1][1]).group(1)
    r = client.post("/api/v1/recruitment/confirm-phone", {"phone": phone, "code": code},
                    content_type="application/json")
    assert r.status_code == 200, r.content
    return r.json()


def upload(client, token, kind, content=PDF, name="piece.pdf"):
    return client.post("/api/v1/recruitment/me/documents",
                       {"kind": kind, "file": SimpleUploadedFile(name, content)},
                       HTTP_AUTHORIZATION=f"Bearer {token}")


def test_full_application_then_approval(referential, django_capture_on_commit_callbacks):
    c = Client()
    out = apply_and_confirm(c, django_capture_on_commit_callbacks)
    assert re.fullmatch(r"\d{4}", out["pin"])
    token = out["token"]
    # Le PIN fonctionne pour se reconnecter
    r = c.post("/api/v1/auth/tutor/login", {"identifier": "690112233", "pin": out["pin"]},
               content_type="application/json")
    assert r.status_code == 200

    assert upload(c, token, "id_card").status_code == 201
    r = upload(c, token, "diploma")
    assert r.status_code == 201
    status = r.json()
    assert status["validation_status"] == "applicant"
    assert "aucune compétence validée" in status["missing"]

    tutor = TutorProfile.objects.get(user__phone="+237690112233")
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    with pytest.raises(services.RecruitmentError):
        services.approve(actor=admin, tutor=tutor)

    for doc in tutor.documents.all():
        services.review_document(actor=admin, document=doc, accepted=True)
    TutorSkill.objects.filter(tutor=tutor, subject__code="maths").update(validated=True)
    TutorReview.objects.create(tutor=tutor, kind="interview", score=16, passed=True, reviewer=admin)
    services.approve(actor=admin, tutor=tutor)

    tutor.refresh_from_db()
    assert tutor.validation_status == "validated"
    assert tutor.vetting.probation_until > timezone.now().date()
    # Seules les compétences validées sont retenues
    assert list(tutor.subjects.values_list("code", flat=True)) == ["maths"]


def test_upload_rejects_fake_or_wrong_files(referential, django_capture_on_commit_callbacks):
    c = Client()
    token = apply_and_confirm(c, django_capture_on_commit_callbacks)["token"]
    r = upload(c, token, "id_card", content=b"MZ\x90\x00 not a pdf", name="cni.pdf")
    assert r.status_code == 400 and "contenu" in r.json()["detail"]
    r = upload(c, token, "id_card", content=PDF, name="cni.exe")
    assert r.status_code == 400 and "Formats" in r.json()["detail"]


def test_unverified_applicant_cannot_log_in(referential, django_capture_on_commit_callbacks):
    c = Client()
    with django_capture_on_commit_callbacks(execute=True):
        c.post("/api/v1/recruitment/apply", apply_payload(), content_type="application/json")
    r = c.post("/api/v1/auth/tutor/login", {"identifier": "690112233", "pin": "1234"},
               content_type="application/json")
    assert r.status_code == 400


def test_reject_needs_reason_and_suspended_tutor_is_locked_out(referential, django_capture_on_commit_callbacks):
    c = Client()
    out = apply_and_confirm(c, django_capture_on_commit_callbacks)
    tutor = TutorProfile.objects.get(user__phone="+237690112233")
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    with pytest.raises(services.RecruitmentError):
        services.reject(actor=admin, tutor=tutor, reason=" ")
    services.reject(actor=admin, tutor=tutor, reason="Diplôme non vérifiable")
    me = c.get("/api/v1/recruitment/me", HTTP_AUTHORIZATION=f"Bearer {out['token']}").json()
    assert me["validation_status"] == "rejected" and me["rejection_reason"] == "Diplôme non vérifiable"

    suspend_tutor(actor=admin, tutor=tutor.user, reason="Absences répétées")
    assert c.get("/api/v1/recruitment/me", HTTP_AUTHORIZATION=f"Bearer {out['token']}").status_code == 401
    r = c.post("/api/v1/auth/tutor/login", {"identifier": "690112233", "pin": out["pin"]},
               content_type="application/json")
    assert r.status_code == 403


def test_documents_are_only_served_to_staff(referential, django_capture_on_commit_callbacks):
    c = Client()
    token = apply_and_confirm(c, django_capture_on_commit_callbacks)["token"]
    upload(c, token, "id_card")
    doc = TutorProfile.objects.get(user__phone="+237690112233").documents.get()
    url = f"/admin/recruitment/document/{doc.pk}/fichier/"
    assert Client().get(url).status_code == 302  # redirigé vers la connexion admin
    User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    staff = Client()
    staff.login(username="root", password="x" * 12)
    r = staff.get(url)
    assert r.status_code == 200 and b"".join(r.streaming_content).startswith(b"%PDF")


def test_admin_tutor_pages_and_dashboard(referential, django_capture_on_commit_callbacks):
    c = Client()
    apply_and_confirm(c, django_capture_on_commit_callbacks)
    tutor = TutorProfile.objects.get(user__phone="+237690112233")
    User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    staff = Client()
    staff.login(username="root", password="x" * 12)
    assert staff.get(f"/admin/profiles/tutorprofile/{tutor.pk}/change/").status_code == 200
    r = staff.get("/admin/")
    assert r.status_code == 200 and "Candidatures tuteurs" in r.content.decode()
    for url in ("/admin/recruitment/tutordocument/", "/admin/diagnostics/question/", "/admin/diagnostics/question/add/",
                "/admin/catalog/offer/", "/admin/referential/exam/"):
        assert staff.get(url).status_code == 200, url
