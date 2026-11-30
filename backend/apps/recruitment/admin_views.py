from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404

from .models import TutorDocument


@staff_member_required
def download_document(request, pk: int):
    """Les pièces des tuteurs ne sont jamais publiques : seul le back-office les ouvre."""
    doc = get_object_or_404(TutorDocument, pk=pk)
    if not request.user.has_perm("recruitment.view_tutordocument"):
        raise Http404
    return FileResponse(doc.file.open("rb"), filename=doc.original_name, as_attachment=False)
