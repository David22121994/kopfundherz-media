#!/usr/bin/env python3
"""Kopf & Herz – Karussell-Renderer.

Liest eine Wochen-JSON (posts/<start-datum>.json) und rendert jede Folie
als JPEG (1080x1920, TikTok-Fotobeitrag) nach out/<post-id>/NN.jpg.
Zusätzlich: Profilbild (out/brand/profilbild.png) und eine Kontaktbogen-
Vorschau je Beitrag (out/<post-id>/_sheet.jpg) zur Sichtprüfung.

Aufruf:
  python3 render.py <wochen.json> <ausgabe-ordner> [--profile]
Benötigt: playwright (Python) + Google Chrome unter /usr/bin/google-chrome,
Schriften Inter, Inter Display, Lora, Noto Color Emoji.
"""
import json
import sys
import html
import asyncio
from pathlib import Path

from PIL import Image

INK = "#1E2A3A"
CREAM = "#F7F1E8"
CORAL = "#E8604C"
TEAL = "#2F7F86"
MIST = "#D9ECEA"
BLUSH = "#F3D6CC"

W, H = 1080, 1920
HEART = ("M50 86 C 22 66 4 50 4 30 C 4 15 15 5 28 5 C 38 5 46 11 50 20 "
         "C 54 11 62 5 72 5 C 85 5 96 15 96 30 C 96 50 78 66 50 86 Z")


def heart_svg(size_w, gap_color, uid="h"):
    """Zweifarbiges Herz: links Kopf (Türkis), rechts Herz (Koralle)."""
    return f"""<svg width="{size_w}" viewBox="0 0 100 92" xmlns="http://www.w3.org/2000/svg">
<defs><clipPath id="{uid}l"><rect x="0" y="0" width="50" height="92"/></clipPath>
<clipPath id="{uid}r"><rect x="50" y="0" width="50" height="92"/></clipPath></defs>
<path d="{HEART}" fill="{CORAL}"/>
<path d="{HEART}" fill="{TEAL}" clip-path="url(#{uid}l)"/>
</svg>"""


CSS = f"""
html,body{{margin:0;padding:0;width:{W}px;height:{H}px;}}
body{{font-family:'Inter',sans-serif;-webkit-font-smoothing:antialiased;}}
*{{box-sizing:border-box;}}
.slide{{position:relative;width:{W}px;height:{H}px;overflow:hidden;--s:1;}}
.ink{{background:{INK};color:{CREAM};}}
.cream{{background:{CREAM};color:{INK};}}
.brand{{position:absolute;top:232px;left:96px;display:flex;align-items:center;gap:18px;
  font-family:'Lora',serif;font-weight:600;font-size:38px;letter-spacing:.01em;}}
.pager{{position:absolute;top:240px;right:170px;font-size:30px;font-weight:600;opacity:.5;letter-spacing:.06em;}}
.content{{position:absolute;left:96px;right:170px;top:380px;bottom:500px;display:flex;flex-direction:column;justify-content:center;}}
.content.cover-c{{bottom:580px;}}
.inner{{width:100%;}}
.kicker{{display:inline-block;background:{CORAL};color:#fff;font-weight:700;font-size:calc(var(--s)*32px);
  letter-spacing:.14em;text-transform:uppercase;padding:14px 28px;border-radius:999px;margin-bottom:calc(var(--s)*48px);}}
h1{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*112px);line-height:1.04;
  letter-spacing:-0.028em;margin:0;text-wrap:balance;}}
h2,.sub,.cap{{text-wrap:balance;}}
.body,.fixtext,.tipbox .body,.note{{text-wrap:pretty;}}
h1 em,h2 em{{font-style:normal;color:{CORAL};}}
.sub{{font-size:calc(var(--s)*46px);line-height:1.36;margin-top:calc(var(--s)*48px);opacity:.78;font-weight:500;}}
.swipe{{position:absolute;left:96px;bottom:470px;font-size:34px;font-weight:600;opacity:.72;display:flex;align-items:center;gap:14px;}}
.swipe .arrow{{display:inline-block;width:64px;height:4px;background:currentColor;position:relative;border-radius:2px;}}
.swipe .arrow:after{{content:'';position:absolute;right:-2px;top:-9px;width:18px;height:18px;border-top:4px solid currentColor;
  border-right:4px solid currentColor;transform:rotate(45deg);}}
.label{{font-size:calc(var(--s)*32px);font-weight:700;letter-spacing:.13em;text-transform:uppercase;color:{TEAL};
  margin-bottom:calc(var(--s)*30px);}}
h2{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*82px);line-height:1.07;
  letter-spacing:-0.022em;margin:0 0 calc(var(--s)*40px);}}
.body{{font-size:calc(var(--s)*50px);line-height:1.4;font-weight:500;color:rgba(30,42,58,.86);}}
.num{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*200px);line-height:.85;
  color:{CORAL};margin-bottom:calc(var(--s)*18px);letter-spacing:-0.04em;}}
.fix{{margin-top:calc(var(--s)*52px);background:{MIST};border-radius:30px;padding:calc(var(--s)*38px) calc(var(--s)*44px);}}
.fixlabel{{font-size:calc(var(--s)*29px);font-weight:700;letter-spacing:.13em;text-transform:uppercase;color:{TEAL};
  margin-bottom:calc(var(--s)*14px);}}
.fixtext{{font-size:calc(var(--s)*46px);line-height:1.33;font-weight:650;color:{INK};}}
.stat{{margin:calc(var(--s)*22px) 0 calc(var(--s)*34px);}}
.stat .value{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*210px);line-height:.95;
  letter-spacing:-0.035em;}}
.stat.accent .value{{color:{CORAL};}}
.stat.muted .value{{color:rgba(30,42,58,.32);}}
.stat.strike .value{{color:rgba(30,42,58,.32);text-decoration:line-through;text-decoration-thickness:12px;
  text-decoration-color:rgba(232,96,76,.85);}}
.stat .cap{{font-size:calc(var(--s)*44px);line-height:1.32;font-weight:600;margin-top:calc(var(--s)*12px);}}
.note{{font-size:calc(var(--s)*40px);line-height:1.38;font-weight:500;opacity:.72;margin-top:calc(var(--s)*10px);}}
.tipbox{{background:{BLUSH};border-radius:40px;padding:calc(var(--s)*70px) calc(var(--s)*60px);}}
.tipbox .label{{color:#B5412F;}}
.tipbox .body{{color:{INK};font-size:calc(var(--s)*56px);line-height:1.36;font-weight:650;}}
ul.items{{list-style:none;padding:0;margin:0;}}
ul.items li{{font-size:calc(var(--s)*48px);line-height:1.3;font-weight:600;padding:calc(var(--s)*28px) 0 calc(var(--s)*28px) 70px;
  position:relative;border-bottom:3px solid rgba(30,42,58,.09);}}
ul.items li:last-child{{border-bottom:none;}}
ul.items li:before{{content:'';position:absolute;left:4px;top:calc(var(--s)*28px + 0.42em);width:30px;height:30px;border-radius:50%;
  background:{CORAL};}}
ul.items li:nth-child(even):before{{background:{TEAL};}}
.end .src{{font-size:calc(var(--s)*34px);line-height:1.42;opacity:.66;font-weight:500;margin-top:calc(var(--s)*70px);
  border-top:3px solid rgba(247,241,232,.18);padding-top:calc(var(--s)*40px);}}
.end .srclabel{{font-weight:700;letter-spacing:.12em;text-transform:uppercase;font-size:calc(var(--s)*28px);
  display:block;margin-bottom:12px;opacity:.9;}}
.end .follow{{font-family:'Inter Display','Inter',sans-serif;font-weight:800;font-size:calc(var(--s)*96px);line-height:1.05;
  letter-spacing:-0.025em;margin-top:calc(var(--s)*40px);}}
.end .follow em{{font-style:normal;color:{CORAL};}}
.end .cta{{font-size:calc(var(--s)*48px);line-height:1.36;font-weight:600;margin-top:calc(var(--s)*20px);}}
.end .ctalead{{font-size:calc(var(--s)*44px);line-height:1.36;font-weight:500;opacity:.8;margin-top:calc(var(--s)*30px);}}
.big-heart{{display:flex;}}
"""

FIT_JS = """
(() => {
  const slide = document.querySelector('.slide');
  const box = document.querySelector('.content');
  const inner = document.querySelector('.inner');
  if (!box || !inner) return 1;
  const sel = 'h1,h2,.sub,.body,.cap,.value,.fixtext,li,.follow,.cta,.ctalead,.note,.label';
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


def esc(t):
    """Text escapen, aber <em>…</em> als Hervorhebung erlauben."""
    t = html.escape(t or "", quote=False)
    return t.replace("&lt;em&gt;", "<em>").replace("&lt;/em&gt;", "</em>")


def brand(theme):
    gap = INK if theme == "ink" else CREAM
    return f'<div class="brand">{heart_svg(54, gap)}<span>Kopf &amp; Herz</span></div>'


def slide_html(s, idx, total):
    t = s["type"]
    theme = "ink" if t in ("cover", "end") else "cream"
    pager = f'<div class="pager">{idx}/{total}</div>'
    inner = ""
    extra = ""
    if t == "cover":
        inner = (f'<div class="kicker">{esc(s["kicker"])}</div>'
                 f'<h1>{esc(s["title"])}</h1>'
                 + (f'<div class="sub">{esc(s["sub"])}</div>' if s.get("sub") else ""))
        extra = '<div class="swipe">Wisch weiter <span class="arrow"></span></div>'
    elif t == "text":
        inner = (f'<div class="label">{esc(s.get("label",""))}</div>'
                 + (f'<h2>{esc(s["title"])}</h2>' if s.get("title") else "")
                 + f'<div class="body">{esc(s["body"])}</div>')
    elif t == "pair":
        inner = (f'<div class="num">{esc(s["num"])}</div>'
                 f'<h2>{esc(s["title"])}</h2>'
                 f'<div class="body">{esc(s["problem"])}</div>'
                 f'<div class="fix"><div class="fixlabel">{esc(s.get("fixlabel","Gegenmittel"))}</div>'
                 f'<div class="fixtext">{esc(s["fix"])}</div></div>')
    elif t == "stat":
        items = "".join(
            f'<div class="stat {esc(it.get("style","accent"))}"><div class="value">{esc(it["value"])}</div>'
            f'<div class="cap">{esc(it["caption"])}</div></div>' for it in s["items"])
        inner = (f'<div class="label">{esc(s.get("label",""))}</div>' + items
                 + (f'<div class="note">{esc(s["note"])}</div>' if s.get("note") else ""))
    elif t == "list":
        lis = "".join(f"<li>{esc(x)}</li>" for x in s["items"])
        inner = (f'<div class="label">{esc(s.get("label",""))}</div>'
                 + (f'<h2>{esc(s["title"])}</h2>' if s.get("title") else "")
                 + f'<ul class="items">{lis}</ul>')
    elif t == "tip":
        inner = (f'<div class="tipbox"><div class="label">{esc(s.get("label","Für den Alltag"))}</div>'
                 f'<div class="body">{esc(s["body"])}</div></div>')
    elif t == "end":
        lead = f'<div class="ctalead">{esc(s["lead"])}</div>' if s.get("lead") else ""
        inner = (f'<div class="big-heart">{heart_svg(150, INK, "e")}</div>'
                 f'<div class="follow">Folg <em>Kopf &amp; Herz</em></div>'
                 f'<div class="cta">{esc(s.get("cta","für mehr Psychologie, die im Alltag hilft."))}</div>'
                 + lead +
                 f'<div class="src"><span class="srclabel">Quelle</span>{esc(s["source"])}</div>')
        theme = "ink"
    else:
        raise ValueError(f"Unbekannter Folientyp: {t}")
    cls = f"slide {theme}" + (" end" if t == "end" else "")
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><style>{CSS}</style></head>'
            f'<body><div class="{cls}">{brand(theme)}{pager}'
            f'<div class="content{" cover-c" if t == "cover" else ""}"><div class="inner">{inner}</div></div>{extra}</div></body></html>')


def profile_html():
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;width:1080px;height:1080px;}}'
            f'body{{background:{INK};display:flex;align-items:center;justify-content:center;}}</style></head>'
            f'<body>{heart_svg(600, INK, "p")}</body></html>')


def contact_sheet(paths, out_path, thumb_w=270):
    thumbs = [Image.open(p).convert("RGB").resize((thumb_w, int(thumb_w * H / W))) for p in paths]
    gap = 12
    sheet = Image.new("RGB", (len(thumbs) * (thumb_w + gap) + gap, thumbs[0].height + 2 * gap), (200, 200, 200))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (gap + i * (thumb_w + gap), gap))
    sheet.save(out_path, quality=85)


async def main(week_json, out_dir, profile=False):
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
            await page.screenshot(path=str(out / "brand" / "profilbild.png"))
            await page.set_viewport_size({"width": W, "height": H})
        for post in data["posts"]:
            pdir = out / post["id"]
            pdir.mkdir(parents=True, exist_ok=True)
            paths = []
            n = len(post["slides"])
            for i, s in enumerate(post["slides"], 1):
                await page.set_content(slide_html(s, i, n))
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
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    asyncio.run(main(args[0], args[1], profile="--profile" in sys.argv))
