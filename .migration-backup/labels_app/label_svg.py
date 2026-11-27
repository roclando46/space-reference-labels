"""Draws one space reference label as SVG, sized in mm.

Same layout as the Windows program (label_render.py). The layout scales from the
80 x 35 mm Pharmacy label, so other sizes keep the same look: title along the top,
number and SCAN ME QR code side by side, centred as one group, with the middle of
the QR level with the middle of the number. Everything is black on white.
"""
from xml.sax.saxutils import escape

import segno

BASE_W, BASE_H = 80.0, 35.0
FONT = "Arial, Helvetica, 'Liberation Sans', sans-serif"

# Arial advance widths per 1000 units of font size. Used to centre the group
# without needing the font on the server.
_ARIAL = {**{d: 556 for d in "0123456789"},
          "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278,
          "J": 500, "K": 667, "L": 556, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722,
          "S": 667, "T": 611, "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611, "-": 333}


def text_width(text, size):
    return sum(_ARIAL.get(ch, 600) for ch in text.upper()) / 1000.0 * size


def qr_matrix(url):
    qr = segno.make(url, error="m", boost_error=False, micro=False)
    return [list(row) for row in qr.matrix]


def _qr_path(matrix, x0, y0, side):
    """One SVG path for all dark modules, joined along each row."""
    n = len(matrix)
    m = side / n
    parts = []
    for r, row in enumerate(matrix):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                parts.append(f"M{x0 + start * m:.3f} {y0 + r * m:.3f}h{(c - start) * m:.3f}v{m:.3f}h{-(c - start) * m:.3f}z")
            else:
                c += 1
    return "".join(parts)


def layout(ref, width_mm=80.0, height_mm=35.0):
    k = min(width_mm / BASE_W, height_mm / BASE_H)
    title_mm = 3.2 * k
    title_base = 4.6 * k + title_mm * 0.75
    qr_side, inset, tab, stroke, radius = 14.5 * k, 1.3 * k, 4.2 * k, 0.55 * k, 1.4 * k
    fw, fh = qr_side + 2 * inset, qr_side + 2 * inset + tab
    gap = 3 * k
    num_mm = 7.8 * k
    nw = text_width(ref, num_mm)
    max_w = width_mm - 2 * 5 * k
    if nw + gap + fw > max_w:
        num_mm *= (max_w - gap - fw) / nw
        nw = text_width(ref, num_mm)
    group_w = nw + gap + fw
    gx = (width_mm - group_w) / 2
    area_top, area_bot = title_base + 1.6 * k, height_mm - 1.6 * k
    fy = area_top + (area_bot - area_top - fh) / 2
    qr_cy = fy + inset + qr_side / 2
    return dict(k=k, title_mm=title_mm, title_base=title_base, qr_side=qr_side, inset=inset, tab=tab,
                stroke=stroke, radius=radius, fw=fw, fh=fh, gap=gap, num_mm=num_mm, nw=nw, gx=gx,
                fx=gx + nw + gap, fy=fy, qr_cy=qr_cy)


def render_svg(ref, url, width_mm=80.0, height_mm=35.0, title="Space Reference Number"):
    L = layout(ref, width_mm, height_mm)
    k, fx, fy, fw, fh, r, tab, s = L["k"], L["fx"], L["fy"], L["fw"], L["fh"], L["radius"], L["tab"], L["stroke"]
    h = s / 2  # keep the outline inside the frame box
    # Solid tab along the bottom with rounded bottom corners
    ty = fy + fh - tab
    tab_path = (f"M{fx:.3f} {ty:.3f}H{fx + fw:.3f}V{fy + fh - r:.3f}"
                f"A{r:.3f} {r:.3f} 0 0 1 {fx + fw - r:.3f} {fy + fh:.3f}H{fx + r:.3f}"
                f"A{r:.3f} {r:.3f} 0 0 1 {fx:.3f} {fy + fh - r:.3f}Z")
    qr = _qr_path(qr_matrix(url), fx + L["inset"], fy + L["inset"], L["qr_side"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width_mm:g}mm" height="{height_mm:g}mm" '
        f'viewBox="0 0 {width_mm:g} {height_mm:g}" role="img" aria-label="Label {escape(ref)}">'
        f'<rect width="{width_mm:g}" height="{height_mm:g}" fill="#fff"/>'
        f'<text x="{width_mm / 2:.3f}" y="{L["title_base"]:.3f}" font-family="{FONT}" font-size="{L["title_mm"]:.3f}" '
        f'text-anchor="middle" fill="#000">{escape(title)}</text>'
        f'<text x="{L["gx"]:.3f}" y="{L["qr_cy"] + L["num_mm"] * 0.36:.3f}" font-family="{FONT}" '
        f'font-size="{L["num_mm"]:.3f}" fill="#000" textLength="{L["nw"]:.3f}" lengthAdjust="spacingAndGlyphs">{escape(ref)}</text>'
        f'<rect x="{fx + h:.3f}" y="{fy + h:.3f}" width="{fw - s:.3f}" height="{fh - s:.3f}" rx="{r - h:.3f}" '
        f'fill="none" stroke="#000" stroke-width="{s:.3f}"/>'
        f'<path d="{tab_path}" fill="#000"/>'
        f'<text x="{fx + fw / 2:.3f}" y="{ty + tab / 2:.3f}" font-family="{FONT}" font-weight="bold" '
        f'font-size="{2.9 * k:.3f}" text-anchor="middle" dominant-baseline="central" fill="#fff">SCAN ME</text>'
        f'<path d="{qr}" fill="#000" shape-rendering="crispEdges"/>'
        f'</svg>'
    )


def label_info(url, width_mm=80.0, height_mm=35.0):
    k = min(width_mm / BASE_W, height_mm / BASE_H)
    n = len(qr_matrix(url))
    side = 14.5 * k
    return f"{width_mm:g} x {height_mm:g} mm label. QR {side:.1f} mm, {n} x {n} modules, {side / n:.2f} mm each."
