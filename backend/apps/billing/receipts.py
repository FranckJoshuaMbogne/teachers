"""Reçu PDF émis quand une facture est entièrement réglée."""
from django.utils import timezone
from fpdf import FPDF

BLUE = (31, 94, 59)  # vert forêt de la charte

_SUBST = str.maketrans({"—": "-", "–": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "\u202f": " ", "\u00a0": " "})


class SafePDF(FPDF):
    """Police standard (latin-1) : les caractères hors latin-1 (tirets longs, noms avec ŋ, ɛ…) ne font plus planter."""

    def normalize_text(self, text):
        text = text.translate(_SUBST).encode("latin-1", "replace").decode("latin-1")
        return super().normalize_text(text)


def _xaf(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " FCFA"


def build_receipt(invoice) -> bytes:
    pdf = SafePDF(format="A4")
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(*BLUE)
    pdf.cell(0, 12, "Teachers", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(90, 100, 120)
    pdf.cell(0, 6, "Cours à domicile - Cameroun", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)
    pdf.set_text_color(20, 33, 61)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, f"Reçu de paiement n° {invoice.number}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    parent = invoice.parent.user
    paid = timezone.localtime(invoice.paid_at) if invoice.paid_at else timezone.localtime()
    for label, value in (("Parent", parent.get_full_name()), ("Mois réglé", invoice.period_label()),
                         ("Date de validation", paid.strftime("%d/%m/%Y à %H:%M"))):
        pdf.cell(45, 7, f"{label} :")
        pdf.cell(0, 7, value, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_fill_color(232, 238, 251)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(130, 9, "Détail", fill=True)
    pdf.cell(0, 9, "Montant", fill=True, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for line in invoice.lines.all():
        pdf.cell(130, 8, line.label[:70])
        pdf.cell(0, 8, _xaf(line.amount), align="R", new_x="LMARGIN", new_y="NEXT")
    if invoice.penalty_due:
        pdf.cell(130, 8, "Amende de retard")
        pdf.cell(0, 8, _xaf(invoice.penalty_due), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(130, 10, "Total réglé")
    pdf.cell(0, 10, _xaf(invoice.amount_paid), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 10)
    for proof in invoice.proofs.filter(status="approved"):
        ref = f" - réf. {proof.transaction_ref}" if proof.transaction_ref else ""
        pdf.cell(0, 6, f"{proof.method.label} : {_xaf(proof.amount_received or 0)}{ref}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)
    pdf.set_text_color(90, 100, 120)
    pdf.multi_cell(0, 5, "Reçu émis après vérification du transfert par l'administration Teachers. "
                         "Conservez-le comme justificatif.")
    return bytes(pdf.output())
