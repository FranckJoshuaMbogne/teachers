from apps.billing.receipts import SafePDF


def test_receipt_font_accepts_non_latin_characters():
    pdf = SafePDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, "Maths — Ŋgo Bayiha · ‘ok’ …")
    assert bytes(pdf.output()).startswith(b"%PDF")
