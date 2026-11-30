from datetime import date, timedelta
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.accounts.models import User
from apps.billing import services as billing
from apps.billing.models import Invoice, PaymentMethod
from apps.finance import services as finance
from apps.finance.models import Expense, LedgerEntry, TutorPayout
from apps.matching import services as matching
from apps.notifications.models import Notification
from apps.referential.models import Subject
from apps.scheduling.tests.test_lot3 import api, make_learner, make_parent, make_tutor, token_for

pytestmark = pytest.mark.django_db(transaction=True)

PNG = b"\x89PNG\r\n\x1a\n" + b"capture"


def png(tag=b"1"):
    return SimpleUploadedFile("capture.png", PNG + tag, content_type="image/png")


@pytest.fixture
def ctx(referential):
    admin = User.objects.create_superuser("root", password="x" * 12, role=User.Role.ADMIN)
    parent = make_parent()
    learner = make_learner(parent, subjects=("maths", "physique"), mode="per_subject")
    paul, _ = make_tutor(admin, "677000001", "Paul")
    anne, _ = make_tutor(admin, "677000002", "Anne", skills=(("physique", "upper_secondary"),))
    [maths] = matching.assign(actor=admin, learner=learner, tutor=paul, subjects=[Subject.objects.get(code="maths")])
    [phys] = matching.assign(actor=admin, learner=learner, tutor=anne, subjects=[Subject.objects.get(code="physique")])
    maths.monthly_amount_xaf, phys.monthly_amount_xaf, phys.share_percent = 40000, 30000, 60
    maths.save()
    phys.save()
    om = PaymentMethod.objects.create(kind="orange_money", label="Orange Money", account_number="690 00 00 00",
                                      beneficiary_name="TEACHERS SARL", instructions="Composez #150#\nChoisissez Transfert")
    return {"admin": admin, "parent": parent, "learner": learner, "paul": paul, "anne": anne, "om": om}


def nov(day):
    return date(2026, 11, day)


def test_invoice_per_family_with_one_line_per_assignment(ctx):
    assert billing.generate_invoices(today=nov(1)) == 1
    assert billing.generate_invoices(today=nov(2)) == 0  # pas de doublon
    inv = Invoice.objects.get()
    assert inv.base_amount == 70000 and inv.lines.count() == 2
    assert inv.due_date == date(2026, 12, 5)  # novembre se paie au plus tard le 5 décembre
    assert inv.number == "TCH-2026-11-0001"


def test_reminders_on_25_last_day_and_due_date(ctx):
    billing.generate_invoices(today=nov(1))
    sent = [billing.send_reminders(today=d) for d in (nov(24), nov(25), nov(25), nov(30), date(2026, 12, 5))]
    assert sent == [0, 1, 0, 1, 1]
    assert Notification.objects.filter(user=ctx["parent"], event_type="PAYMENT_REMINDER").count() == 3


def test_extension_then_penalty_then_waiver(ctx):
    billing.generate_invoices(today=nov(1))
    inv = Invoice.objects.get()
    c, tok = Client(), token_for(ctx["parent"])
    with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 12, 3)):
        assert api(c, "post", f"/billing/invoices/{inv.pk}/extension", tok, {"days": 7}).status_code == 400
        r = api(c, "post", f"/billing/invoices/{inv.pk}/extension", tok, {"days": 10})
        assert r.status_code == 200 and r.json()["effective_due"] == "2026-12-15"
        assert api(c, "post", f"/billing/invoices/{inv.pk}/extension", tok, {"days": 5}).status_code == 400
    assert billing.apply_penalties(today=date(2026, 12, 15)) == 0
    assert billing.send_reminders(today=date(2026, 12, 14)) == 1  # veille de fin de dérogation
    assert billing.apply_penalties(today=date(2026, 12, 16)) == 1
    inv.refresh_from_db()
    assert inv.penalty_amount == 17500 and inv.total_due == 87500
    assert Notification.objects.filter(user=ctx["paul"].user, event_type="PARENT_OVERDUE").exists()
    with mock.patch("django.utils.timezone.localdate", return_value=date(2026, 12, 16)):
        families = billing.overdue_families_for(ctx["paul"])
    assert families[0]["family"] == "M" and families[0]["learners"] == ["Léa"] and families[0]["days_late"] == 1
    billing.waive_penalty(actor=ctx["admin"], invoice=inv, reason="Hospitalisation du parent")
    inv.refresh_from_db()
    assert inv.total_due == 70000


def test_proof_upload_validation_and_duplicates(ctx):
    billing.generate_invoices(today=nov(1))
    inv = Invoice.objects.get()
    c, tok = Client(), token_for(ctx["parent"])
    url = f"/billing/invoices/{inv.pk}/proofs"
    fake = SimpleUploadedFile("capture.png", b"not an image", content_type="image/png")
    r = c.post(f"/api/v1{url}", {"method_id": ctx["om"].pk, "amount": 70000, "file": fake},
               HTTP_AUTHORIZATION=f"Bearer {tok}")
    assert r.status_code == 400
    r = c.post(f"/api/v1{url}", {"method_id": ctx["om"].pk, "amount": 70000, "transaction_ref": "MP261130.1",
                                 "file": png()}, HTTP_AUTHORIZATION=f"Bearer {tok}")
    assert r.status_code == 201 and r.json()["proofs"][0]["status"] == "submitted"
    assert Notification.objects.filter(user=ctx["admin"], title="Preuve de paiement à vérifier").exists()
    r = c.post(f"/api/v1{url}", {"method_id": ctx["om"].pk, "amount": 70000, "file": png()},
               HTTP_AUTHORIZATION=f"Bearer {tok}")
    assert r.status_code == 400 and "déjà été envoyée" in r.json()["detail"]


def test_approval_issues_receipt_and_credits_tutors_by_share(ctx):
    billing.generate_invoices(today=nov(1))
    inv = Invoice.objects.get()
    proof = billing.submit_proof(parent_user=ctx["parent"], invoice=inv, method_id=ctx["om"].pk, amount=70000,
                                 transaction_ref="MP1", uploaded=png())
    billing.approve_proof(actor=ctx["admin"], proof=proof)
    inv.refresh_from_db()
    assert inv.status == "paid" and inv.receipt
    assert inv.receipt.open("rb").read(4) == b"%PDF"
    # Paul : 40 000 × 70 % ; Anne : 30 000 × 60 %
    assert finance.tutor_balance(ctx["paul"]) == 28000
    assert finance.tutor_balance(ctx["anne"]) == 18000
    assert Notification.objects.filter(user=ctx["parent"], event_type="PAYMENT_CONFIRMED").exists()
    assert Notification.objects.filter(user=ctx["paul"].user, event_type="TUTOR_CREDITED").exists()
    with pytest.raises(billing.BillingError):
        billing.approve_proof(actor=ctx["admin"], proof=proof)

    c = Client()
    r = c.get(f"/api/v1/billing/invoices/{inv.pk}/receipt", HTTP_AUTHORIZATION=f"Bearer {token_for(ctx['parent'])}")
    assert r.status_code == 200 and b"".join(r.streaming_content).startswith(b"%PDF")
    bal = api(c, "get", "/billing/tutor/balance", token_for(ctx["paul"].user)).json()
    assert bal["balance"] == 28000 and bal["credits"][0]["amount"] == 28000


def test_partial_payment_then_rest_and_penalty_kept_by_teachers(ctx):
    billing.generate_invoices(today=nov(1))
    billing.apply_penalties(today=date(2026, 12, 6))
    inv = Invoice.objects.get()
    assert inv.total_due == 87500
    p1 = billing.submit_proof(parent_user=ctx["parent"], invoice=inv, method_id=ctx["om"].pk, amount=50000,
                              transaction_ref="A", uploaded=png(b"a"))
    billing.approve_proof(actor=ctx["admin"], proof=p1)
    inv.refresh_from_db()
    assert inv.status == "open" and inv.remaining == 37500
    p2 = billing.submit_proof(parent_user=ctx["parent"], invoice=inv, method_id=ctx["om"].pk, amount=37500,
                              transaction_ref="B", uploaded=png(b"b"))
    billing.approve_proof(actor=ctx["admin"], proof=p2)
    inv.refresh_from_db()
    assert inv.status == "paid"
    assert finance.tutor_balance(ctx["paul"]) + finance.tutor_balance(ctx["anne"]) == 28000 + 18000
    today = timezone.localdate()
    rep = finance.report(today.year, today.month)
    assert rep["received"] == 87500 and rep["penalties"] == 17500
    assert rep["tutor_credits"] == 46000 and rep["gross_margin"] == 41500


def test_reject_requires_reason_and_notifies(ctx):
    billing.generate_invoices(today=nov(1))
    inv = Invoice.objects.get()
    proof = billing.submit_proof(parent_user=ctx["parent"], invoice=inv, method_id=ctx["om"].pk, amount=70000,
                                 transaction_ref="", uploaded=png())
    with pytest.raises(billing.BillingError):
        billing.reject_proof(actor=ctx["admin"], proof=proof, reason="")
    billing.reject_proof(actor=ctx["admin"], proof=proof, reason="Montant introuvable sur notre relevé")
    n = Notification.objects.get(user=ctx["parent"], event_type="PAYMENT_REJECTED")
    assert "introuvable" in n.body


def test_payout_cannot_exceed_balance_and_net_margin(ctx):
    billing.generate_invoices(today=nov(1))
    inv = Invoice.objects.get()
    proof = billing.submit_proof(parent_user=ctx["parent"], invoice=inv, method_id=ctx["om"].pk, amount=70000,
                                 transaction_ref="X", uploaded=png())
    billing.approve_proof(actor=ctx["admin"], proof=proof)
    with pytest.raises(ValueError):
        finance.record_payout(actor=ctx["admin"], payout=TutorPayout(tutor=ctx["paul"], amount=30000, method="OM",
                                                                       paid_at=timezone.now()))
    finance.record_payout(actor=ctx["admin"], payout=TutorPayout(tutor=ctx["paul"], amount=28000, method="OM",
                                                                   paid_at=timezone.now()))
    finance.record_expense(actor=ctx["admin"], expense=Expense(date=timezone.localdate(), category="transfer_fees",
                                                               amount=1500, memo="Frais OM"))
    assert finance.tutor_balance(ctx["paul"]) == 0
    today = timezone.localdate()
    rep = finance.report(today.year, today.month)
    assert rep["net_margin"] == 70000 - 46000 - 1500 and rep["payouts"] == 28000
    with pytest.raises(ValueError):
        entry = LedgerEntry.objects.first()
        entry.amount = 1
        entry.save()


def test_methods_follow_parent_choice_and_admin_pages(ctx):
    PaymentMethod.objects.create(kind="wave", label="Wave", account_number="77 000", beneficiary_name="TEACHERS",
                                 instructions="Ouvrez Wave")
    pp = ctx["parent"].parent_profile
    pp.preferred_payment_methods = ["wave"]
    pp.save()
    c = Client()
    methods = api(c, "get", "/billing/methods", token_for(ctx["parent"])).json()
    assert [m["label"] for m in methods] == ["Wave"] and methods[0]["beneficiary_name"] == "TEACHERS"
    billing.generate_invoices(today=nov(1))
    c.login(username="root", password="x" * 12)
    for url in ("/admin/billing/invoice/", "/admin/billing/paymentproof/", "/admin/billing/paymentmethod/",
                "/admin/finance/ledgerentry/", "/admin/finance/tutorpayout/add/", "/admin/finance/expense/add/",
                "/admin/finance/rapport/", "/admin/finance/rapport/?format=csv", "/admin/support/ticket/", "/admin/"):
        assert c.get(url).status_code == 200, url
