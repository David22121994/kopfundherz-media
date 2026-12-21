#!/usr/bin/env python3
"""Cocktail-Account – Karussell-Folien und Text-Ebenen für Videos aus echten Fotos.

  python3 render_cocktail.py <beitrag.json> <ausgabe-ordner> [--brand NAME] [--overlays]

Jede Folie: Foto randlos (object-fit cover, "focus" = Bildausschnitt), Verlauf für Lesbarkeit,
Text unten oder oben. Fotos liegen lokal (Feld "photo": Pfad) und stammen von Pexels
(Pexels-Lizenz: kostenlose, auch kommerzielle Nutzung und Bearbeitung erlaubt).
Mit --overlays entstehen zusätzlich transparente PNG-Textebenen (ohne Foto) für den Video-Schnitt.
"""
import asyncio
import base64
import os
import html
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

W, H = 1080, 1920
LIME, GOLD, CREAM, INK = "#C8E66B", "#E9C46A", "#FBF6EC", "#0E1411"
BRAND = "Cocktails & Drinks"


def esc(t):
    t = html.escape(t or "", quote=False)
    for tag in ("em", "b"):
        t = t.replace(f"&lt;{tag}&gt;", f"<{tag}>").replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return t.replace("\n", "<br>")


CSS = f"""
html,body{{margin:0;padding:0;width:{W}px;height:{H}px;background:transparent;}}
body{{font-family:'Inter',sans-serif;-webkit-font-smoothing:antialiased;color:{CREAM};}}
*{{box-sizing:border-box;}}
.slide{{position:relative;width:{W}px;height:{H}px;overflow:hidden;--s:1;background:{INK};}}
.slide.ov{{background:transparent;}}
.photo{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;}}
.shade-b{{position:absolute;left:0;right:0;bottom:0;height:1250px;
  background:linear-gradient(to bottom,rgba(8,12,10,0) 0%,rgba(8,12,10,.55) 38%,rgba(8,12,10,.86) 70%,rgba(8,12,10,.92) 100%);}}
.shade-t{{position:absolute;left:0;right:0;top:0;height:900px;
  background:linear-gradient(to top,rgba(8,12,10,0) 0%,rgba(8,12,10,.6) 45%,rgba(8,12,10,.85) 100%);}}
.shade-all{{position:absolute;inset:0;background:rgba(8,12,10,.58);}}
.topfade{{position:absolute;left:0;right:0;top:0;height:460px;background:linear-gradient(to bottom,rgba(8,12,10,.55),rgba(8,12,10,0));}}
.brand{{position:absolute;top:220px;left:96px;font-family:'Lora',serif;font-weight:600;font-size:38px;letter-spacing:.02em;
  display:flex;align-items:center;gap:14px;text-shadow:0 2px 14px rgba(0,0,0,.45);}}
.brand .dot{{width:16px;height:16px;border-radius:50%;background:{LIME};box-shadow:0 0 0 5px rgba(200,230,107,.25);}}
.pager{{position:absolute;top:226px;right:170px;font-size:30px;font-weight:600;opacity:.75;text-shadow:0 2px 10px rgba(0,0,0,.5);}}
.box{{position:absolute;left:96px;right:170px;}}
.box.bottom{{bottom:520px;}}
.box.top{{top:330px;}}
.kicker{{display:inline-block;background:{LIME};color:{INK};font-weight:700;font-size:calc(var(--s)*30px);letter-spacing:.14em;
  text-transform:uppercase;padding:12px 26px;border-radius:999px;margin-bottom:calc(var(--s)*34px);}}
h1{{font-family:'Lora',serif;font-weight:600;font-size:calc(var(--s)*118px);line-height:1.02;letter-spacing:-.01em;margin:0;
  text-wrap:balance;text-shadow:0 4px 30px rgba(0,0,0,.35);}}
h2{{font-family:'Lora',serif;font-weight:600;font-size:calc(var(--s)*78px);line-height:1.08;margin:0;text-wrap:balance;
  text-shadow:0 3px 24px rgba(0,0,0,.35);}}
h1 em,h2 em{{font-style:italic;color:{LIME};}}
.sub{{font-size:calc(var(--s)*44px);line-height:1.34;margin-top:calc(var(--s)*30px);font-weight:500;color:rgba(251,246,236,.9);
  text-wrap:balance;}}
.step{{font-family:'Inter',sans-serif;font-weight:700;font-size:calc(var(--s)*30px);letter-spacing:.16em;text-transform:uppercase;
  color:{LIME};margin-bottom:calc(var(--s)*22px);}}
.body{{font-size:calc(var(--s)*46px);line-height:1.38;font-weight:500;margin-top:calc(var(--s)*26px);color:rgba(251,246,236,.92);
  text-wrap:pretty;}}
.tip{{margin-top:calc(var(--s)*34px);border-left:6px solid {GOLD};padding:6px 0 6px 28px;font-size:calc(var(--s)*40px);line-height:1.36;
  color:rgba(251,246,236,.9);font-weight:500;}}
.tip b{{color:{GOLD};font-weight:700;}}
.card{{background:rgba(10,14,12,.82);border-radius:36px;padding:calc(var(--s)*54px) calc(var(--s)*54px);
  box-shadow:0 20px 60px rgba(0,0,0,.35);backdrop-filter:blur(6px);}}
ul.ing{{list-style:none;margin:calc(var(--s)*26px) 0 0;padding:0;}}
ul.ing li{{display:flex;gap:26px;align-items:baseline;font-size:calc(var(--s)*44px);line-height:1.3;padding:calc(var(--s)*14px) 0;
  border-bottom:2px solid rgba(251,246,236,.12);}}
ul.ing li:last-child{{border-bottom:none;}}
ul.ing .amt{{flex:0 0 calc(var(--s)*190px);font-weight:700;color:{LIME};}}
ul.ing .what{{font-weight:500;}}
.swipe{{position:absolute;left:96px;bottom:470px;font-size:32px;font-weight:600;display:flex;align-items:center;gap:14px;opacity:.9;
  text-shadow:0 2px 10px rgba(0,0,0,.5);}}
.swipe .arrow{{display:inline-block;width:60px;height:4px;background:currentColor;position:relative;border-radius:2px;}}
.swipe .arrow:after{{content:'';position:absolute;right:-2px;top:-9px;width:18px;height:18px;border-top:4px solid currentColor;
  border-right:4px solid currentColor;transform:rotate(45deg);}}
.follow{{font-family:'Lora',serif;font-weight:600;font-size:calc(var(--s)*96px);line-height:1.04;}}
.follow em{{font-style:italic;color:{LIME};}}
.cta{{font-size:calc(var(--s)*46px);line-height:1.34;font-weight:600;margin-top:calc(var(--s)*22px);}}
.fine{{font-size:calc(var(--s)*32px);line-height:1.45;color:rgba(251,246,236,.75);margin-top:calc(var(--s)*56px);
  border-top:2px solid rgba(251,246,236,.2);padding-top:calc(var(--s)*34px);}}
.fine b{{color:rgba(251,246,236,.95);}}
"""

FIT_JS = """
(() => {
  const slide = document.querySelector('.slide');
  const box = document.querySelector('.box');
  if (!box) return 1;
  const limitTop = 300, limitBottom = 1920 - 470;
  const over = () => {
    const r = box.getBoundingClientRect();
    if (r.top < limitTop || r.bottom > limitBottom) return true;
    for (const el of box.querySelectorAll('h1,h2,.sub,.body,.tip,li,.follow,.cta,.fine')) {
      if (el.scrollWidth > el.clientWidth + 1) return true;
    }
    return false;
  };
  let s = 1;
  while (over() && s > 0.6) { s = Math.round((s - 0.02) * 100) / 100; slide.style.setProperty('--s', s); }
  return s;
})()
"""


def slide_html(s, idx, total, base, overlay=False):
    t = s["type"]
    photo = ""
    if not overlay and s.get("photo"):
        import base64
        from make_video import ensure_media
        data = base64.b64encode(ensure_media((base / s["photo"]).resolve()).read_bytes()).decode()
        src = f"data:image/jpeg;base64,{data}"
        photo = f'<img class="photo" src="{src}" style="object-position:{s.get("focus", "50% 50%")}">'
    shade = {"bottom": '<div class="shade-b"></div>', "top": '<div class="shade-t"></div>',
             "all": '<div class="shade-all"></div>', "none": ""}[s.get("shade", "bottom")]
    pager = "" if t in ("end",) else f'<div class="pager">{idx}/{total}</div>'
    pos = s.get("pos", "bottom")
    extra = ""
    if t == "cover":
        inner = (f'<div class="kicker">{esc(s["kicker"])}</div><h1>{esc(s["title"])}</h1>'
                 + (f'<div class="sub">{esc(s["sub"])}</div>' if s.get("sub") else ""))
        extra = '' if overlay else '<div class="swipe">Wisch für das Rezept <span class="arrow"></span></div>'
        pos = "bottom-cover"
    elif t == "ingredients":
        lis = "".join(f'<li><span class="amt">{esc(a)}</span><span class="what">{esc(b)}</span></li>' for a, b in s["items"])
        inner = f'<div class="card"><div class="step">{esc(s.get("label", "Das brauchst du"))}</div><h2>{esc(s["title"])}</h2><ul class="ing">{lis}</ul></div>'
    elif t == "step":
        inner = (f'<div class="step">{esc(s["label"])}</div><h2>{esc(s["title"])}</h2>'
                 + (f'<div class="body">{esc(s["body"])}</div>' if s.get("body") else "")
                 + (f'<div class="tip">{esc(s["tip"])}</div>' if s.get("tip") else ""))
    elif t == "end":
        inner = (f'<div class="follow">Folg <em>{html.escape(BRAND)}</em></div>'
                 f'<div class="cta">{esc(s.get("cta", "für Drinks, die zu Hause gelingen."))}</div>'
                 f'<div class="fine">{esc(s["fine"])}</div>')
    else:
        raise ValueError(t)
    box_cls = "box top" if pos == "top" else "box bottom"
    style = ' style="bottom:560px"' if pos == "bottom-cover" else ""
    cls = "slide ov" if overlay else "slide"
    brand = f'<div class="brand"><span class="dot"></span>{html.escape(BRAND)}</div>'
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="{cls}">{photo}{shade}<div class="topfade"></div>{brand}{"" if overlay else pager}'
            f'<div class="{box_cls}"{style}>{inner}</div>{extra}</div></body></html>')


def sheet(paths, out):
    th = [Image.open(p).convert("RGB").resize((270, 480)) for p in paths]
    s = Image.new("RGB", (len(th) * 282 + 12, 504), (90, 90, 90))
    for i, t in enumerate(th):
        s.paste(t, (12 + i * 282, 12))
    s.save(out, quality=85)


async def main(post_json, out_dir, overlays=False):
    from playwright.async_api import async_playwright
    post = json.loads(Path(post_json).read_text(encoding="utf-8"))
    base = Path(post_json).resolve().parent
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    report = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--font-render-hinting=none"])
        page = await b.new_page(viewport={"width": W, "height": H})
        slides = post.get("slides", [])
        paths = []
        for i, s in enumerate(slides, 1):
            await page.set_content(slide_html(s, i, len(slides), base), wait_until="load")
            await page.evaluate("document.fonts.ready.then(() => true)")
            sc = await page.evaluate(FIT_JS)
            fp = out / f"{i:02d}.jpg"
            await page.screenshot(path=str(fp), type="jpeg", quality=92)
            paths.append(fp)
            if sc < 1:
                report.append(f"Folie {i}: Text auf {sc:.2f} verkleinert")
        if paths:
            sheet(paths, out / "_sheet.jpg")
        if overlays:
            for i, s in enumerate(post.get("video", {}).get("scenes", []), 1):
                if not s.get("text"):
                    continue
                await page.set_content(slide_html(s["text"], i, 0, base, overlay=True), wait_until="load")
                await page.evaluate("document.fonts.ready.then(() => true)")
                await page.evaluate(FIT_JS)
                await page.screenshot(path=str(out / f"ov_{i:02d}.png"), omit_background=True)
        await b.close()
    print("\n".join(report) or "Alle Folien ohne Verkleinerung.")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--brand" in a:
        k = a.index("--brand"); BRAND = a[k + 1]; del a[k:k + 2]
    ov = "--overlays" in a
    a = [x for x in a if not x.startswith("--")]
    asyncio.run(main(a[0], a[1], overlays=ov))
