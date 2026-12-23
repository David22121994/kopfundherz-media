#!/usr/bin/env python3
"""AllWissen – Vorschau-Seite (Artifact) zusammenstellen.

Kopiert Profilbild, Videos (+ Vorschaubild) und Karussell-Folien in den Seitenordner und schreibt week.json.
index.html kommt aus tools/site_index.html.

Aufruf: python3 build_site.py <wochen.json>[,<wochen2.json>...] <render-ausgabe> <seiten-ordner> [--ab JJJJ-MM-TT] [--titel TEXT]
  <render-ausgabe> enthält <post-id>/video.mp4 (oder posts/<post-id>/video.mp4) bzw. <post-id>/NN.jpg und
  brand/profilbild.png – der allwissen-Ordner selbst passt also auch.
  Mehrere Wochen-Dateien (durch Komma getrennt) werden zusammengeführt; --ab zeigt nur Beiträge ab diesem Datum.
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
          "November", "Dezember"]


def zeitraum(d0, d1):
    y0, m0, t0 = map(int, d0.split("-"))
    y1, m1, t1 = map(int, d1.split("-"))
    if (y0, m0) == (y1, m1):
        return f"{t0}. {MONATE[m0 - 1]} {y0}" if t0 == t1 else f"{t0}.–{t1}. {MONATE[m0 - 1]} {y0}"
    if y0 == y1:
        return f"{t0}. {MONATE[m0 - 1]} – {t1}. {MONATE[m1 - 1]} {y0}"
    return f"{t0}. {MONATE[m0 - 1]} {y0} – {t1}. {MONATE[m1 - 1]} {y1}"


def quelle(out, pid, name):
    for base in (out / pid, out / "posts" / pid):
        if (base / name).exists():
            return base / name
    raise SystemExit(f"Datei fehlt: {pid}/{name}")


ap = argparse.ArgumentParser()
ap.add_argument("weeks")
ap.add_argument("out", type=Path)
ap.add_argument("site", type=Path)
ap.add_argument("--ab")
ap.add_argument("--titel")
a = ap.parse_args()

weeks = [json.loads(Path(f).read_text(encoding="utf-8")) for f in a.weeks.split(",")]
posts = sorted((p for w in weeks for p in w["posts"] if not a.ab or p["date"] >= a.ab),
               key=lambda p: (p["date"], p["time"]))
if not posts:
    raise SystemExit("Keine Beiträge für die Seite")
if a.site.exists():
    shutil.rmtree(a.site)
(a.site / "brand").mkdir(parents=True)
shutil.copy(Path(__file__).with_name("site_index.html"), a.site / "index.html")
shutil.copy(a.out / "brand" / "profilbild.png", a.site / "brand" / "profilbild.png")
data = {k: weeks[-1][k] for k in ("brand", "handle", "profile")}
data["week_label"] = weeks[0]["week_label"] if len(weeks) == 1 and not a.ab else zeitraum(posts[0]["date"], posts[-1]["date"])
if a.titel:
    data["title"] = a.titel
data["posts"] = []
for p in posts:
    d = a.site / "posts" / p["id"]
    d.mkdir(parents=True)
    q = {k: p[k] for k in ("id", "type", "date", "weekday", "time", "topic", "status", "caption", "hashtags", "sources")}
    if p.get("tiktok_url"):
        q["tiktok_url"] = p["tiktok_url"]
    if p["type"] == "video":
        shutil.copy(quelle(a.out, p["id"], "video.mp4"), d / "video.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.8", "-i", str(d / "video.mp4"), "-frames:v", "1",
                        "-vf", "scale=540:960", "-q:v", "4", str(d / "poster.jpg")], check=True)
        q.update(video=f"posts/{p['id']}/video.mp4", poster=f"posts/{p['id']}/poster.jpg", duration=p["duration"],
                 tiktok_title=p.get("tiktok_title", ""))
    else:
        imgs = []
        for i in range(1, len(p["slides"]) + 1):
            shutil.copy(quelle(a.out, p["id"], f"{i:02d}.jpg"), d / f"{i:02d}.jpg")
            imgs.append(f"posts/{p['id']}/{i:02d}.jpg")
        q.update(images=imgs, tiktok_title=p["tiktok_title"])
    data["posts"].append(q)
(a.site / "week.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"Seite mit {len(data['posts'])} Beiträgen ({data['week_label']}) in {a.site}")
