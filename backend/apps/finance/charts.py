"""Graphiques SVG du rapport financier (rendus côté serveur : aucun script, lisibles hors connexion).

Palette validée (contraste, daltonisme) : encaissé vert, reversé aux tuteurs bleu, marge nette orange.
Une seule échelle par graphique, étiquettes directes en fin de courbe, infobulle au survol (<title>).
"""
from datetime import date
from html import escape

from django.utils.safestring import mark_safe

IN, OUT, NET = "#1E8C4E", "#2F6BFF", "#E8730C"
NEUTRAL, WARN = "#8A94A3", "#F5A524"
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def short(v: float) -> str:
    a = abs(v)
    if a >= 1_000_000:
        s = f"{v / 1_000_000:.1f}".replace(".", ",").replace(",0", "") + " M"
    elif a >= 1_000:
        s = f"{round(v / 1_000)} k"
    else:
        s = f"{round(v)}"
    return s


def full(v: float) -> str:
    return f"{round(v):,}".replace(",", " ") + " FCFA"


def _nice_max(v: float) -> float:
    if v <= 0:
        return 1
    import math

    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 2.5, 5, 10):
        if v <= m * mag:
            return m * mag
    return 10 * mag


def trend(points: list[dict]) -> str:
    """points : [{"month": date, "received", "credits", "net"}] — 3 courbes sur une seule échelle."""
    W, H, L, R, T, B = 780, 280, 56, 150, 16, 34
    series = [("received", "Encaissé", IN), ("credits", "Tuteurs", OUT), ("net", "Marge nette", NET)]
    vals = [p[k] for p in points for k, _, _ in series]
    top, low = _nice_max(max(vals + [0])), min(vals + [0])
    low = -_nice_max(-low) if low < 0 else 0
    n = len(points)
    x = lambda i: L + (W - L - R) * (i / max(n - 1, 1))  # noqa: E731
    y = lambda v: T + (H - T - B) * (1 - (v - low) / (top - low))  # noqa: E731
    out = [f'<svg class="tch-chart" viewBox="0 0 {W} {H}" role="img" aria-label="Évolution sur 12 mois">']
    for k in range(5):  # grille discrète
        v = low + (top - low) * k / 4
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid{" zero" if v == 0 else ""}"/>'
                   f'<text x="{L - 8}" y="{y(v) + 4:.1f}" class="tick" text-anchor="end">{short(v)}</text>')
    for i, p in enumerate(points):
        if n <= 12 or i % 2 == 0:
            out.append(f'<text x="{x(i):.1f}" y="{H - 10}" class="tick" text-anchor="middle">{MONTHS[p["month"].month - 1]}</text>')
    ends = []
    for key, label, color in series:
        pts = " ".join(f"{x(i):.1f},{y(p[key]):.1f}" for i, p in enumerate(points))
        out.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
        for i, p in enumerate(points):
            out.append(f'<circle cx="{x(i):.1f}" cy="{y(p[key]):.1f}" r="4" fill="{color}" stroke="var(--body-bg)" stroke-width="2">'
                       f'<title>{escape(label)} — {MONTHS[p["month"].month - 1]} {p["month"].year} : {full(p[key])}</title></circle>')
        ends.append([y(points[-1][key]), label, color, points[-1][key]])
    ends.sort()
    for j in range(1, len(ends)):  # étiquettes directes sans chevauchement
        ends[j][0] = max(ends[j][0], ends[j - 1][0] + 15)
    for ly, label, color, v in ends:
        out.append(f'<rect x="{W - R + 8}" y="{ly - 4:.1f}" width="8" height="8" rx="2" fill="{color}"/>'
                   f'<text x="{W - R + 20}" y="{ly + 4:.1f}" class="lab">{escape(label)}</text>')
    out.append("</svg>")
    return mark_safe("".join(out))


def waterfall(received: float, credits: float, expenses: float) -> str:
    """Du montant encaissé à la marge nette du mois."""
    net = received - credits - expenses
    if not (received or credits or expenses):
        return mark_safe('<p class="tch-empty">Aucun mouvement enregistré sur ce mois.</p>')
    steps = [("Encaissé", 0, received, IN), ("Tuteurs", received - credits, received, OUT),
             ("Dépenses", received - credits - expenses, received - credits, NEUTRAL),
             ("Marge nette", min(0, net), max(0, net), NET)]
    W, H, L, T, B = 420, 240, 56, 22, 34
    top = _nice_max(max(received, 1))
    low = -_nice_max(-min(net, 0)) if net < 0 else 0
    y = lambda v: T + (H - T - B) * (1 - (v - low) / (top - low))  # noqa: E731
    bw, gap = 62, 30
    out = [f'<svg class="tch-chart" viewBox="0 0 {W} {H}" role="img" aria-label="De l\'encaissé à la marge nette">']
    for k in range(3):
        v = low + (top - low) * k / 2
        out.append(f'<line x1="{L}" x2="{W - 8}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
                   f'<text x="{L - 8}" y="{y(v) + 4:.1f}" class="tick" text-anchor="end">{short(v)}</text>')
    out.append(f'<line x1="{L}" x2="{W - 8}" y1="{y(0):.1f}" y2="{y(0):.1f}" class="grid zero"/>')
    for i, (label, a, b, color) in enumerate(steps):
        x0 = L + 14 + i * (bw + gap)
        h = max(abs(y(a) - y(b)), 1)
        amount = b - a if label not in ("Tuteurs", "Dépenses") else -(b - a)
        if label == "Marge nette":
            amount = net
        out.append(f'<rect x="{x0}" y="{min(y(a), y(b)):.1f}" width="{bw}" height="{h:.1f}" rx="4" fill="{color}">'
                   f'<title>{escape(label)} : {full(amount)}</title></rect>'
                   f'<text x="{x0 + bw / 2}" y="{min(y(a), y(b)) - 6:.1f}" class="val" text-anchor="middle">'
                   f'{"−" if amount < 0 else ""}{short(abs(amount))}</text>'
                   f'<text x="{x0 + bw / 2}" y="{H - 10}" class="tick" text-anchor="middle">{label}</text>')
        if i < 3:  # liaison entre marches
            level = b if i == 0 else a
            out.append(f'<line x1="{x0 + bw}" x2="{x0 + bw + gap}" y1="{y(level):.1f}" y2="{y(level):.1f}" class="link"/>')
    out.append("</svg>")
    return mark_safe("".join(out))


def collection(billed: float, unpaid: float) -> str:
    """Barre de recouvrement : payé / reste à encaisser sur le facturé du mois."""
    paid = max(billed - unpaid, 0)
    if billed <= 0:
        return mark_safe('<p class="tch-empty">Aucune facture sur ce mois.</p>')
    pct = round(100 * paid / billed)
    W = 100
    wp = W * paid / billed
    return mark_safe(
        f'<div class="tch-collect"><svg viewBox="0 0 {W} 10" preserveAspectRatio="none" role="img" aria-label="Recouvrement">'
        f'<rect x="0" y="0" width="{max(wp - .4, 0):.2f}" height="10" rx="1.5" fill="{IN}"><title>Payé : {full(paid)}</title></rect>'
        f'<rect x="{min(wp + .4, W):.2f}" y="0" width="{max(W - wp - .4, 0):.2f}" height="10" rx="1.5" fill="{WARN}">'
        f'<title>Reste à encaisser : {full(unpaid)}</title></rect></svg>'
        f'<div class="tch-collect-legend"><span><i style="background:{IN}"></i>Payé {short(paid)} ({pct} %)</span>'
        f'<span><i style="background:{WARN}"></i>⚠ Reste à encaisser {short(unpaid)}</span></div></div>')


def balances(rows: list[dict], limit: int = 10) -> str:
    rows = [r for r in rows if r["balance"] > 0][:limit]
    if not rows:
        return mark_safe('<p class="tch-empty">Aucun solde dû aux tuteurs.</p>')
    top = max(r["balance"] for r in rows)
    W, rowh, L = 520, 30, 170
    H = rowh * len(rows) + 6
    out = [f'<svg class="tch-chart" viewBox="0 0 {W} {H}" role="img" aria-label="Soldes dus aux tuteurs">']
    for i, r in enumerate(rows):
        yy = 4 + i * rowh
        w = (W - L - 80) * r["balance"] / top
        name = escape(r["tutor"].split(" (")[0])[:24]
        out.append(f'<text x="{L - 10}" y="{yy + 16}" class="lab" text-anchor="end">{name}</text>'
                   f'<rect x="{L}" y="{yy + 4}" width="{max(w, 2):.1f}" height="16" rx="4" fill="{OUT}">'
                   f'<title>{name} : {full(r["balance"])}</title></rect>'
                   f'<text x="{L + w + 8:.1f}" y="{yy + 16}" class="val">{short(r["balance"])}</text>')
    out.append("</svg>")
    return mark_safe("".join(out))
