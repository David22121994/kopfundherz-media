#!/usr/bin/env python3
"""AllWissen – Vorschau-Seite (Artifact) zusammenstellen.

Kopiert Profilbild, Videos (+ Vorschaubild) und Karussell-Folien einer Woche in
den Seitenordner und schreibt week.json. index.html kommt aus tools/site_index.html.

Aufruf: python3 build_site.py <wochen.json> <render-ausgabe> <seiten-ordner>
  <render-ausgabe> enthält <post-id>/video.mp4 bzw. <post-id>/NN.jpg und brand/profilbild.png
"""
import json, shutil, subprocess, sys
from pathlib import Path

week, out, site = map(Path, sys.argv[1:4])
w = json.loads(week.read_text(encoding="utf-8"))
if site.exists():
    shutil.rmtree(site)
(site / "brand").mkdir(parents=True)
shutil.copy(Path(__file__).with_name("site_index.html"), site / "index.html")
shutil.copy(out / "brand" / "profilbild.png", site / "brand" / "profilbild.png")
data = {k: w[k] for k in ("brand", "handle", "week_label", "profile")}
data["posts"] = []
for p in w["posts"]:
    d = site / "posts" / p["id"]
    d.mkdir(parents=True)
    q = {k: p[k] for k in ("id", "type", "date", "weekday", "time", "topic", "status", "caption", "hashtags", "sources")}
    if p.get("tiktok_url"): q["tiktok_url"] = p["tiktok_url"]
    if p["type"] == "video":
        shutil.copy(out / p["id"] / "video.mp4", d / "video.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.8", "-i", str(d / "video.mp4"), "-frames:v", "1",
                        "-vf", "scale=540:960", "-q:v", "4", str(d / "poster.jpg")], check=True)
        q.update(video=f"posts/{p['id']}/video.mp4", poster=f"posts/{p['id']}/poster.jpg", duration=p["duration"])
    else:
        imgs = []
        for i in range(1, len(p["slides"]) + 1):
            shutil.copy(out / p["id"] / f"{i:02d}.jpg", d / f"{i:02d}.jpg")
            imgs.append(f"posts/{p['id']}/{i:02d}.jpg")
        q.update(images=imgs, tiktok_title=p["tiktok_title"])
    data["posts"].append(q)
(site / "week.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"Seite mit {len(data['posts'])} Beiträgen in {site}")
