#!/usr/bin/env python3
"""AllWissen – Karussell-Renderer im Weltall-Design.

Liest eine Wochen-JSON (posts/<start-datum>.json) und rendert jede Folie der
Karussell-Beiträge (type "carousel") als JPEG (1080x1920, TikTok-Fotobeitrag)
nach <ausgabe>/<post-id>/NN.jpg, dazu je Beitrag einen Kontaktbogen _sheet.jpg.
Mit --profile entsteht zusätzlich das Profilbild <ausgabe>/brand/profilbild.png.
Videos rendert tools/render_video.py.

Aufruf:
  python3 render_slides.py <wochen.json> <ausgabe-ordner> [--profile] [--brand NAME]

Folientypen: cover, text, compare, stat, scale, route, orbits, tip, end.
Grafiken ("vis"): circles, arc, orbits, football, scale, route.
<em>…</em> im Text wird gold hervorgehoben.
Benötigt: playwright (Python) + Google Chrome unter /usr/bin/google-chrome,
Schriften Inter und Inter Display.
"""
import asyncio
import html
import json
import math
import random
import sys
from pathlib import Path

from PIL import Image

W, H = 1080, 1920
VW = 814  # Breite des Inhaltsbereichs (links 96 px, rechts 170 px Rand)
GOLD, BLUE, VIOLET, TEAL = "#FFC55C", "#6FB7FF", "#8E7BFF", "#45D0C9"
WHITE, RED, NIGHT = "#F5F7FF", "#FF8A65", "#0B1026"
SUN_KM = 1391400  # Sonnendurchmesser (NASA Sun Fact Sheet, 2 x 695.700 km)

BODIES = {  # Farbverlauf hell -> mittel -> dunkel
    "earth": ("#C4E6FF", "#4C9BEF", "#1D4FA6"),
    "jupiter": ("#F8DDB5", "#D9A46E", "#9C6438"),
    "sun": ("#FFF4C4", "#FFC55C", "#F08A24"),
    "betel": ("#FFC2A0", "#FF6E40", "#A8301A"),
    "neptune": ("#BDF1FF", "#4FA3E8", "#2850B0"),
    "moon": ("#F2F2F5", "#C9C9D2", "#8C8C99"),
}

BRAND = "AllWissen"


def esc(t):
    """Text escapen, aber <em>…</em> als Hervorhebung erlauben."""
    t = html.escape(t or "", quote=False)
    return t.replace("&lt;em&gt;", "<em>").replace("&lt;/em&gt;", "</em>")


# ---------------------------------------------------------------- SVG-Bausteine

def logo_svg(size, uid="lg"):
    """Ringplanet (Gold -> Blau): hinterer Ringteil, Planet, vorderer Ringteil (wie im Video)."""
    r, rx, ry, lw = 20, 36, 9.2, 2.8
    ring = "rgba(245,247,255,0.94)"
    return (f'<svg width="{size}" height="{size}" viewBox="-40 -40 80 80" aria-hidden="true">'
            f'<defs><linearGradient id="{uid}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{GOLD}"/><stop offset="1" stop-color="{BLUE}"/></linearGradient></defs>'
            f'<g transform="rotate(-20)" fill="none" stroke-linecap="round">'
            f'<path d="M{-rx} 0 A{rx} {ry} 0 0 1 {rx} 0" stroke="{ring}" stroke-width="{lw}"/>'
            f'<circle r="{r}" fill="url(#{uid})" stroke="none" transform="rotate(20)"/>'
            f'<clipPath id="{uid}c"><circle r="{r}"/></clipPath>'
            f'<path d="M{rx} 0 A{rx} {ry} 0 0 1 {-rx} 0" stroke="#0B1030" stroke-opacity="0.5" stroke-width="{lw + 3}" '
            f'clip-path="url(#{uid}c)"/>'
            f'<path d="M{rx} 0 A{rx} {ry} 0 0 1 {-rx} 0" stroke="{ring}" stroke-width="{lw}"/>'
            f'</g></svg>')


def stars_svg(seed, n=430):
    rnd = random.Random(seed)
    dots = []
    for _ in range(n):
        x, y = rnd.random() * W, rnd.random() * H
        r = rnd.random() ** 3 * 2.3 + 0.4
        a = rnd.random() * 0.6 + 0.25
        dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.2f}" fill-opacity="{a:.2f}"/>')
    return f'<svg class="stars" width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="#fff">{"".join(dots)}</svg>'


def grad(uid, key):
    a, b, c = BODIES[key]
    return (f'<radialGradient id="{uid}" cx="0.36" cy="0.32" r="0.78">'
            f'<stop offset="0" stop-color="{a}"/><stop offset="0.55" stop-color="{b}"/>'
            f'<stop offset="1" stop-color="{c}"/></radialGradient>')


GLOW = ('<filter id="glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="16"/></filter>'
        '<filter id="glowbig" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="30"/></filter>')


def body(uid, key, cx, cy, r, glow=False):
    out = [f'<defs>{grad(uid, key)}</defs>']
    if glow:
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{max(r * 1.08, 6):.1f}" fill="{BODIES[key][1]}" '
                   f'opacity="0.6" filter="url(#glow)"/>')
    out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.2f}" fill="url(#{uid})"/>')
    if key == "jupiter" and r > 12:
        out.append(f'<defs><clipPath id="{uid}c"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}"/></clipPath></defs>'
                   f'<g clip-path="url(#{uid}c)" opacity="0.4">')
        for fy, fh, col in [(-0.62, 0.1, "#FFF3DE"), (-0.36, 0.13, "#8E5A33"), (-0.08, 0.09, "#FFF3DE"),
                            (0.16, 0.15, "#8E5A33"), (0.46, 0.1, "#FFF3DE")]:
            out.append(f'<rect x="{cx - r:.1f}" y="{cy + fy * r:.1f}" width="{2 * r:.1f}" height="{fh * r:.1f}" fill="{col}"/>')
        out.append('</g>')
    return "".join(out)


def marker(cx, cy, rr=24):
    return (f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{rr}" fill="none" stroke="{WHITE}" '
            f'stroke-opacity="0.6" stroke-width="2.5"/>')


def stext(x, y, s, size=30, weight=700, fill=WHITE, anchor="start", opacity=1.0, halo=False):
    h = (' paint-order="stroke" stroke="#070B1F" stroke-opacity="0.85" stroke-width="8" stroke-linejoin="round"'
         if halo else "")
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="Inter" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" fill-opacity="{opacity}" text-anchor="{anchor}"{h}>{html.escape(s)}</text>')


def football(cx, cy, r, uid="fb"):
    """Sonne als Fußball: goldene Kugel mit angedeuteten Fünfecken und Nähten."""
    def pent(px, py, pr, rot):
        pts = [(px + pr * math.cos(math.radians(rot + k * 72)), py + pr * math.sin(math.radians(rot + k * 72)))
               for k in range(5)]
        return pts
    out = [body(uid, "sun", cx, cy, r, glow=True),
           f'<defs><clipPath id="{uid}k"><circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}"/></clipPath></defs>',
           f'<g clip-path="url(#{uid}k)" fill="#B8611A" fill-opacity="0.42" stroke="#B8611A" stroke-opacity="0.5" '
           f'stroke-width="{max(1.2, r * 0.018):.1f}">']
    centre = pent(cx, cy, r * 0.27, -90)
    out.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in centre) + '"/>')
    for k in range(5):
        ang = math.radians(-90 + k * 72)
        ox, oy = cx + r * 0.86 * math.cos(ang), cy + r * 0.86 * math.sin(ang)
        outer = pent(ox, oy, r * 0.25, -90 + k * 72 + 180)
        out.append('<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in outer) + '"/>')
        vx, vy = centre[k]
        ix, iy = outer[0]
        out.append(f'<line x1="{vx:.1f}" y1="{vy:.1f}" x2="{ix:.1f}" y2="{iy:.1f}" fill="none"/>')
    out.append('</g>')
    # Glanzlicht
    out.append(f'<ellipse cx="{cx - r * 0.32:.1f}" cy="{cy - r * 0.4:.1f}" rx="{r * 0.28:.1f}" ry="{r * 0.16:.1f}" '
               f'fill="#fff" fill-opacity="0.22" transform="rotate(-30 {cx - r * 0.32:.1f} {cy - r * 0.4:.1f})"/>')
    return "".join(out)


def svg_wrap(inner, h, bleed=False, fade=False):
    """bleed: Grafik darf seitlich bis an den Folienrand laufen. fade: unten weich ausblenden."""
    defs = GLOW
    if bleed:
        defs += (f'<clipPath id="bl"><rect x="-400" y="0" width="{VW + 800}" height="{h}"/></clipPath>')
        if fade:
            defs += ('<linearGradient id="fg" x1="0" y1="0" x2="0" y2="1"><stop offset="0.74" stop-color="#fff"/>'
                     '<stop offset="1" stop-color="#000"/></linearGradient>'
                     f'<mask id="fm" maskUnits="userSpaceOnUse" x="-400" y="0" width="{VW + 800}" height="{h}">'
                     f'<rect x="-400" y="0" width="{VW + 800}" height="{h}" fill="url(#fg)"/></mask>')
        inner = f'<g clip-path="url(#bl)"{" mask=\"url(#fm)\"" if fade else ""}>{inner}</g>'
    style = f"height:calc(var(--s)*{h}px)" + (";overflow:visible" if bleed else "")
    return (f'<svg class="vsvg" viewBox="0 0 {VW} {h}" style="{style}" '
            f'xmlns="http://www.w3.org/2000/svg"><defs>{defs}</defs>{inner}</svg>')


# ---------------------------------------------------------------- Grafiken

def vis_circles(v):
    """Himmelskörper maßstabsgetreu nebeneinander auf einer Grundlinie."""
    h = v.get("h", 560)
    items = v["items"]
    big = v.get("max", min(h - 120, 560))
    scale = big / max(it["d"] for it in items)
    gap = v.get("gap", 80)
    ds = [it["d"] * scale for it in items]
    widths = [max(d, 48) for d in ds]
    x = (VW - (sum(widths) + gap * (len(ds) - 1))) / 2
    base = h - 100
    out = []
    for i, (it, d, w) in enumerate(zip(items, ds, widths)):
        cx = x + w / 2
        r = max(d / 2, 2.5)
        cy = base - r
        out.append(body(f"c{i}", it["body"], cx, cy, r, glow=it["body"] in ("sun", "betel")))
        if d < 14:
            out.append(marker(cx, cy, 22))
        out.append(stext(cx, base + 52, it["name"], 32, 700, anchor="middle"))
        if it.get("sub"):
            out.append(stext(cx, base + 88, it["sub"], 26, 500, anchor="middle", opacity=0.66))
        x += w + gap
    return svg_wrap("".join(out), h)


def vis_arc(v):
    """Kleiner Körper über dem Rand eines riesigen (z. B. Sonne vs. Beteigeuze)."""
    h = v.get("h", 600)
    small_px = v.get("small_px", 6)
    R = v["ratio"] * small_px / 2
    top = v.get("top", 330)
    cx = VW / 2
    cy = top + R
    out = [f'<defs><linearGradient id="ag" gradientUnits="userSpaceOnUse" x1="0" y1="{top}" x2="0" y2="{h}">'
           f'<stop offset="0" stop-color="#FFB894"/><stop offset="0.3" stop-color="#FF7446"/>'
           f'<stop offset="1" stop-color="#B9341C"/></linearGradient></defs>',
           f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R + 10:.1f}" fill="#FF6E40" opacity="0.55" filter="url(#glowbig)"/>',
           f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{R:.1f}" fill="url(#ag)"/>',
           stext(cx, top + 118, v["big"], 42, 800, fill=NIGHT, anchor="middle", opacity=0.9)]
    sy = top - 150
    out.append(body("sm", v.get("small_body", "sun"), cx, sy, small_px / 2, glow=True))
    out.append(marker(cx, sy, 24))
    out.append(stext(cx + 40, sy + 11, v["small"], 32, 700, halo=True))
    return svg_wrap("".join(out), h, bleed=True, fade=True)


def vis_orbits(v):
    """Beteigeuze an der Stelle der Sonne, darüber die Planetenbahnen."""
    h = v.get("h", 640)
    cx, cy = VW / 2, h / 2
    rpx = v.get("star_px", 300)
    au = rpx / v.get("star_au", 3.255)
    out = [f'<defs><radialGradient id="og" cx="0.5" cy="0.5" r="0.5">'
           f'<stop offset="0" stop-color="#FFC9A8"/><stop offset="0.55" stop-color="#FF7446"/>'
           f'<stop offset="1" stop-color="#C23A1E"/></radialGradient></defs>']
    rj = 5.203 * au
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{rj:.1f}" fill="none" stroke="{TEAL}" stroke-width="3" '
               f'stroke-dasharray="10 12" stroke-opacity="0.85"/>')
    a = math.radians(-160)
    out.append(stext(cx + rj * math.cos(a) + 16, cy + rj * math.sin(a) + 9, "Jupiter", 31, 700, fill=TEAL, halo=True))
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{rpx + 8}" fill="#FF6E40" opacity="0.5" filter="url(#glowbig)"/>')
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{rpx}" fill="url(#og)"/>')
    for name, r_au, ang, anchor in [("Merkur", 0.387, -150, "end"), ("Venus", 0.723, -70, "start"),
                                    ("Erde", 1.0, -15, "start"), ("Mars", 1.524, 35, "start")]:
        r = r_au * au
        out.append(f'<circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="none" stroke="{WHITE}" stroke-width="2.6" '
                   f'stroke-opacity="0.9"/>')
        px, py = cx + r * math.cos(math.radians(ang)), cy + r * math.sin(math.radians(ang))
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{WHITE}"/>')
        dx = -12 if anchor == "end" else 12
        out.append(stext(px + dx, py + 11, name, 31, 700, anchor=anchor, halo=True))
    out.append(stext(cx, cy + rpx - 40, v.get("star", "Beteigeuze"), 34, 800, fill=NIGHT, anchor="middle",
                     opacity=0.85))
    return svg_wrap("".join(out), h, bleed=True)


def vis_football(v):
    h = v.get("h", 470)
    r = v.get("r", 175)
    cx, cy = VW / 2, h - r - 20
    y = cy - r - 42
    out = [f'<line x1="{cx - r}" y1="{y}" x2="{cx + r}" y2="{y}" stroke="{WHITE}" stroke-width="3" stroke-opacity="0.7"/>',
           f'<line x1="{cx - r}" y1="{y - 14}" x2="{cx - r}" y2="{y + 14}" stroke="{WHITE}" stroke-width="3" stroke-opacity="0.7"/>',
           f'<line x1="{cx + r}" y1="{y - 14}" x2="{cx + r}" y2="{y + 14}" stroke="{WHITE}" stroke-width="3" stroke-opacity="0.7"/>',
           stext(cx, y - 22, v.get("label", "22 cm"), 38, 800, fill=GOLD, anchor="middle"),
           football(cx, cy, r)]
    return svg_wrap("".join(out), h)


def vis_scale(v):
    """Fußball-Sonne und ein Körper im selben Maßstab nebeneinander."""
    h = v.get("h", 430)
    sd = v.get("sun_px", 320)
    scx, scy = sd / 2 + 8, 30 + sd / 2
    d = sd * v["d"] / SUN_KM
    ocx = v.get("x", 620)
    out = [stext(VW, 20, "maßstabsgetreu", 24, 600, anchor="end", opacity=0.55),
           football(scx, scy, sd / 2),
           body("ob", v["body"], ocx, scy, max(d / 2, 1.6), glow=False)]
    if d < 14:
        out.append(marker(ocx, scy, 24))
    ly = scy + sd / 2 + 56
    out.append(stext(scx, ly, "Sonne · 22 cm", 30, 700, anchor="middle"))
    out.append(stext(ocx, ly, v["name"], 30, 700, anchor="middle"))
    return svg_wrap("".join(out), h)


def vis_route(v):
    """Bogen von Berlin (Fußball-Sonne) nach New York (nächster Stern)."""
    h = v.get("h", 430)
    x1, y1, x2, y2, qy = 690, 290, 124, 290, 40
    out = [f'<path d="M{x1} {y1} Q{(x1 + x2) / 2} {qy} {x2} {y2}" fill="none" stroke="{GOLD}" stroke-width="4" '
           f'stroke-dasharray="14 12" stroke-linecap="round"/>',
           football(x1, y1, 30, "rf"),
           body("px", "betel", x2, y2, 13, glow=True)]
    apex = 0.25 * y1 + 0.5 * qy + 0.25 * y2
    out.append(stext((x1 + x2) / 2, apex - 26, v.get("dist", "≈ 6.350 km"), 42, 800, fill=GOLD, anchor="middle"))
    out.append(stext(x1, y1 + 78, v.get("from", "Berlin"), 34, 800, anchor="middle"))
    out.append(stext(x1, y1 + 114, v.get("from_sub", "Fußball = Sonne"), 26, 500, anchor="middle", opacity=0.68))
    out.append(stext(x2, y2 + 78, v.get("to", "New York"), 34, 800, anchor="middle"))
    out.append(stext(x2, y2 + 114, v.get("to_sub", "Proxima Centauri"), 26, 500, anchor="middle", opacity=0.68))
    return svg_wrap("".join(out), h)


VIS = {"circles": vis_circles, "arc": vis_arc, "orbits": vis_orbits, "football": vis_football,
       "scale": vis_scale, "route": vis_route}


def vis_html(v):
    return f'<div class="vis">{VIS[v["kind"]](v)}</div>' if v else ""


def deco_html(kind):
    if kind == "redgiant":
        return (f'<svg class="deco" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs>{GLOW}'
                f'<linearGradient id="dg" gradientUnits="userSpaceOnUse" x1="0" y1="1390" x2="0" y2="1920">'
                f'<stop offset="0" stop-color="#FFB894"/><stop offset="0.3" stop-color="#FF7446"/>'
                f'<stop offset="1" stop-color="#9E2C17"/></linearGradient></defs>'
                f'<circle cx="540" cy="2560" r="1180" fill="#FF6E40" opacity="0.5" filter="url(#glowbig)"/>'
                f'<circle cx="540" cy="2560" r="1170" fill="url(#dg)"/>'
                f'<circle cx="842" cy="1236" r="5" fill="{BLUE}"/>'
                f'<circle cx="842" cy="1236" r="20" fill="none" stroke="{WHITE}" stroke-opacity="0.55" stroke-width="2.5"/>'
                f'</svg>')
    if kind == "football":
        return (f'<svg class="deco" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs>{GLOW}</defs>'
                f'{football(830, 1470, 215, "dc")}</svg>')
    return ""


# ---------------------------------------------------------------- HTML

CSS = f"""
html,body{{margin:0;padding:0;width:{W}px;height:{H}px;}}
body{{font-family:'Inter',sans-serif;-webkit-font-smoothing:antialiased;color:{WHITE};}}
*{{box-sizing:border-box;}}
.slide{{position:relative;width:{W}px;height:{H}px;overflow:hidden;--s:1;
  background:radial-gradient(ellipse 1500px 1500px at 50% 42%,#121b42 0%,#080c22 55%,#020309 100%);}}
.neb1{{position:absolute;left:-400px;top:-180px;width:1120px;height:1120px;
  background:radial-gradient(circle,rgba(142,123,255,.13),rgba(0,0,0,0) 68%);}}
.neb2{{position:absolute;left:300px;top:740px;width:1300px;height:1300px;
  background:radial-gradient(circle,rgba(69,208,201,.085),rgba(0,0,0,0) 68%);}}
.stars,.deco{{position:absolute;left:0;top:0;}}
.brand{{position:absolute;top:226px;left:88px;display:flex;align-items:center;gap:10px;font-weight:700;font-size:36px;
  letter-spacing:-.005em;}}
.pager{{position:absolute;top:240px;right:170px;font-size:30px;font-weight:600;opacity:.55;letter-spacing:.06em;}}
.content{{position:absolute;left:96px;right:170px;top:370px;bottom:500px;display:flex;flex-direction:column;
  justify-content:center;}}
.content.cover-c{{bottom:600px;}}
.inner{{width:100%;}}
.kicker{{display:inline-block;background:{GOLD};color:{NIGHT};font-weight:700;font-size:calc(var(--s)*32px);
  letter-spacing:.12em;text-transform:uppercase;padding:14px 28px;border-radius:999px;margin-bottom:calc(var(--s)*44px);}}
h1{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*114px);line-height:1.03;
  letter-spacing:-.028em;margin:0;text-wrap:balance;}}
h2{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*80px);line-height:1.07;
  letter-spacing:-.022em;margin:0;text-wrap:balance;}}
h1 em,h2 em,.value em,.body em{{font-style:normal;color:{GOLD};}}
.sub{{font-size:calc(var(--s)*46px);line-height:1.34;margin-top:calc(var(--s)*44px);color:rgba(245,247,255,.78);
  font-weight:500;text-wrap:balance;}}
.label{{font-size:calc(var(--s)*32px);font-weight:700;letter-spacing:.13em;text-transform:uppercase;color:{TEAL};
  margin-bottom:calc(var(--s)*28px);}}
.body{{font-size:calc(var(--s)*48px);line-height:1.4;font-weight:500;color:rgba(245,247,255,.86);
  margin-top:calc(var(--s)*34px);text-wrap:pretty;}}
.vis{{margin-top:calc(var(--s)*52px);}}
.vsvg{{display:block;width:100%;}}
.note{{font-size:calc(var(--s)*36px);line-height:1.38;font-weight:500;color:rgba(245,247,255,.66);
  margin-top:calc(var(--s)*30px);text-wrap:pretty;}}
.swipe{{position:absolute;left:96px;bottom:520px;font-size:34px;font-weight:600;opacity:.75;display:flex;
  align-items:center;gap:14px;}}
.swipe .arrow{{display:inline-block;width:64px;height:4px;background:currentColor;position:relative;border-radius:2px;}}
.swipe .arrow:after{{content:'';position:absolute;right:-2px;top:-9px;width:18px;height:18px;
  border-top:4px solid currentColor;border-right:4px solid currentColor;transform:rotate(45deg);}}
.stat{{margin:calc(var(--s)*18px) 0 calc(var(--s)*40px);}}
.stat .value{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*190px);
  line-height:.95;letter-spacing:-.035em;}}
.stat.blue .value em{{color:{BLUE};}}
.stat .cap{{font-size:calc(var(--s)*46px);line-height:1.3;font-weight:600;margin-top:calc(var(--s)*12px);
  text-wrap:balance;}}
.stats-row{{display:flex;gap:calc(var(--s)*56px);}}
.stats-row .stat{{flex:1;margin-bottom:0;}}
.stats-row .stat .value{{font-size:calc(var(--s)*120px);}}
.stats-row .stat .cap{{font-size:calc(var(--s)*38px);}}
.tipbox{{background:rgba(111,183,255,.12);border:2px solid rgba(111,183,255,.35);border-radius:40px;
  padding:calc(var(--s)*64px) calc(var(--s)*56px);}}
.tipbox .label{{color:{BLUE};}}
.tipbody{{font-size:calc(var(--s)*54px);line-height:1.36;font-weight:650;text-wrap:pretty;}}
.end .follow{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*100px);
  line-height:1.04;letter-spacing:-.025em;margin-top:calc(var(--s)*34px);}}
.end .follow em{{font-style:normal;color:{GOLD};}}
.end .cta{{font-size:calc(var(--s)*48px);line-height:1.34;font-weight:600;margin-top:calc(var(--s)*20px);}}
.end .src{{font-size:calc(var(--s)*33px);line-height:1.42;color:rgba(245,247,255,.66);font-weight:500;
  margin-top:calc(var(--s)*64px);border-top:3px solid rgba(245,247,255,.18);padding-top:calc(var(--s)*38px);}}
.end .srclabel{{font-weight:700;letter-spacing:.12em;text-transform:uppercase;font-size:calc(var(--s)*27px);
  display:block;margin-bottom:12px;color:rgba(245,247,255,.85);}}
"""

FIT_JS = """
(() => {
  const slide = document.querySelector('.slide');
  const box = document.querySelector('.content');
  const inner = document.querySelector('.inner');
  if (!box || !inner) return 1;
  const sel = 'h1,h2,.sub,.body,.cap,.value,.follow,.cta,.note,.label,.tipbody,.kicker';
  const over = () => {
    if (inner.getBoundingClientRect().height > box.clientHeight) return true;
    for (const el of inner.querySelectorAll(sel)) {
      if (el.scrollWidth > el.clientWidth + 1) return true;
    }
    return false;
  };
  let s = 1;
  while (over() && s > 0.6) {
    s = Math.round((s - 0.02) * 100) / 100;
    slide.style.setProperty('--s', s);
  }
  return s;
})()
"""


def stat_html(it):
    return (f'<div class="stat {esc(it.get("style", ""))}"><div class="value">{esc(it["value"])}</div>'
            f'<div class="cap">{esc(it["caption"])}</div></div>')


def slide_html(s, idx, total, seed):
    t = s["type"]
    pager = f'<div class="pager">{idx}/{total}</div>' if t != "end" else ""
    label = f'<div class="label">{esc(s["label"])}</div>' if s.get("label") else ""
    title = f'<h2>{esc(s["title"])}</h2>' if s.get("title") else ""
    bodytxt = f'<div class="body">{esc(s["body"])}</div>' if s.get("body") else ""
    note = f'<div class="note">{esc(s["note"])}</div>' if s.get("note") else ""
    vis = vis_html(s.get("vis"))
    extra, deco = "", ""
    if t == "cover":
        inner = (f'<div class="kicker">{esc(s["kicker"])}</div><h1>{esc(s["title"])}</h1>'
                 + (f'<div class="sub">{esc(s["sub"])}</div>' if s.get("sub") else ""))
        extra = '<div class="swipe">Wisch weiter <span class="arrow"></span></div>'
        deco = deco_html(s.get("deco"))
    elif t in ("text", "compare", "orbits", "route"):
        inner = label + title + bodytxt + vis + note
    elif t == "stat":
        items = "".join(stat_html(it) for it in s["items"])
        inner = label + title + items + note + vis
    elif t == "scale":
        items = "".join(stat_html(it) for it in s["items"])
        inner = label + title + f'<div class="stats-row">{items}</div>' + vis + note
    elif t == "tip":
        inner = (f'<div class="tipbox"><div class="label">{esc(s.get("label", "So findest du ihn"))}</div>'
                 f'<div class="tipbody">{esc(s["body"])}</div></div>' + vis)
    elif t == "end":
        inner = (f'<div>{logo_svg(150, "le")}</div>'
                 f'<div class="follow">Folg <em>{html.escape(BRAND)}</em></div>'
                 f'<div class="cta">{esc(s.get("cta", "für jeden Tag ein Staunen über das Weltall."))}</div>'
                 f'<div class="src"><span class="srclabel">Quelle</span>{esc(s["source"])}</div>')
    else:
        raise ValueError(f"Unbekannter Folientyp: {t}")
    cls = "slide end" if t == "end" else "slide"
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="{cls}"><div class="neb1"></div><div class="neb2"></div>{stars_svg(seed)}{deco}'
            f'<div class="brand">{logo_svg(50)}<span>{html.escape(BRAND)}</span></div>{pager}'
            f'<div class="content{" cover-c" if t == "cover" else ""}"><div class="inner">{inner}</div></div>'
            f'{extra}</div></body></html>')


def profile_html():
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;width:1080px;height:1080px;}}'
            f'body{{background:radial-gradient(circle at 50% 46%,#1b2560 0%,#0b1030 52%,#03040c 100%);'
            f'display:flex;align-items:center;justify-content:center;overflow:hidden;position:relative}}'
            f'svg.st{{position:absolute;left:0;top:0}}</style></head><body>'
            f'{stars_svg(99, 160).replace(f"width=\"{W}\" height=\"{H}\"", "width=\"1080\" height=\"1080\"").replace("class=\"stars\"", "class=\"st\"")}'
            f'<div style="position:relative">{logo_svg(760, "pp")}</div></body></html>')


def contact_sheet(paths, out_path, thumb_w=270):
    thumbs = [Image.open(p).convert("RGB").resize((thumb_w, int(thumb_w * H / W))) for p in paths]
    gap = 12
    sheet = Image.new("RGB", (len(thumbs) * (thumb_w + gap) + gap, thumbs[0].height + 2 * gap), (90, 90, 90))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (gap + i * (thumb_w + gap), gap))
    sheet.save(out_path, quality=85)


async def main(week_json, out_dir, profile=False, only=None):
    from playwright.async_api import async_playwright
    data = json.loads(Path(week_json).read_text(encoding="utf-8"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                          args=["--no-sandbox", "--font-render-hinting=none"])
        page = await browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        if profile:
            (out / "brand").mkdir(exist_ok=True)
            await page.set_viewport_size({"width": 1080, "height": 1080})
            await page.set_content(profile_html())
            await page.evaluate("document.fonts.ready.then(() => true)")
            await page.screenshot(path=str(out / "brand" / "profilbild.png"))
            await page.set_viewport_size({"width": W, "height": H})
        for n_post, post in enumerate(data["posts"]):
            if post.get("type") != "carousel" or (only and post["id"] not in only):
                continue
            pdir = out / post["id"]
            pdir.mkdir(parents=True, exist_ok=True)
            paths = []
            n = len(post["slides"])
            for i, s in enumerate(post["slides"], 1):
                await page.set_content(slide_html(s, i, n, seed=1000 + n_post * 50 + i))
                await page.evaluate("document.fonts.ready.then(() => true)")
                scale = await page.evaluate(FIT_JS)
                fp = pdir / f"{i:02d}.jpg"
                await page.screenshot(path=str(fp), type="jpeg", quality=90)
                paths.append(fp)
                if scale < 1:
                    report.append(f"{post['id']} Folie {i}: Text auf {scale:.2f} verkleinert")
            contact_sheet(paths, pdir / "_sheet.jpg")
        await browser.close()
    print("\n".join(report) if report else "Alle Folien ohne Verkleinerung.")


if __name__ == "__main__":
    argv = sys.argv[1:]
    if "--brand" in argv:
        i = argv.index("--brand")
        BRAND = argv[i + 1]
        del argv[i:i + 2]
    only = None
    if "--only" in argv:
        i = argv.index("--only")
        only = set(argv[i + 1].split(","))
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    asyncio.run(main(args[0], args[1], profile="--profile" in argv, only=only))
