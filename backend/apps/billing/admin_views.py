from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404

from .models import Invoice, PaymentProof


@staff_member_required
def proof_file(request, pk: int):
    proof = get_object_or_404(PaymentProof, pk=pk)
    if not request.user.has_perm("billing.view_paymentproof"):
        raise Http404
    return FileResponse(proof.screenshot.open("rb"), filename=proof.screenshot.name.rsplit("/", 1)[-1])


@staff_member_required
def receipt_file(request, pk: int):
    inv = get_object_or_404(Invoice, pk=pk)
    if not inv.receipt:
        raise Http404
    return FileResponse(inv.receipt.open("rb"), filename=f"{inv.number}.pdf", content_type="application/pdf")
