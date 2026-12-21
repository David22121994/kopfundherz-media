# kopfundherz-media

Bilder und Videos für zwei automatisch betreute TikTok-Accounts. Alles wird
automatisch erstellt und über Metricool geplant; die Dateien liegen hier
öffentlich, damit Metricool sie abrufen kann.

## Kopf & Herz (Psychologie & Beziehungen)

- `posts/<datum>-<thema>/NN.jpg` – Karussell-Folien (1080×1920, JPEG)
- `data/<wochenstart>.json` – Texte, Beschreibungen, Hashtags und Quellen einer Woche
- `data/history.json` – alle bisherigen Themen
- `tools/render.py` – erzeugt die Folien aus der Wochen-JSON
- `brand/profilbild.png` – Profilbild

## AllWissen (Weltall & Größenvergleiche)

- `allwissen/posts/<datum>-<thema>/video.mp4` – animierte Videos (1080×1920, 30 fps, mit Musik)
- `allwissen/posts/<datum>-<thema>/NN.jpg` – Karussell-Folien (1080×1920, JPEG)
- `allwissen/data/<wochenstart>.json` – Texte, Beschreibungen, Hashtags und Quellen einer Woche
- `allwissen/data/history.json` – alle bisherigen Themen
- `allwissen/tools/video.html` – Animationen (Canvas), `render_video.py` filmt sie und legt Musik darunter
- `allwissen/tools/render_slides.py` – erzeugt die Karussell-Folien aus der Wochen-JSON
- `allwissen/tools/build_site.py` + `site_index.html` – stellen die Vorschau-Seite zur Freigabe zusammen
- `allwissen/brand/profilbild.png` – Profilbild

## Cocktails & Drinks (Cocktail-Rezepte als Videos)

- `cocktails/posts/<id>/post.json` – Rezept, Szenen (Fotos/Clips von Pexels per ID), Bildtexte, Beschreibung, Hashtags, Quellen
- `cocktails/posts/<id>/video.mp4` – fertiges Video (1080×1920, 30 fps, mit Musik)
- `cocktails/data/history.json` – alle bisherigen Cocktails und benutzte Pexels-IDs
- `cocktails/tools/render_cocktail.py` – Textebenen (und Karussell-Folien) aus der post.json
- `cocktails/tools/make_video.py` – schneidet das Video aus Fotos (sanfter Zoom) und Clips, legt Musik darunter
- `cocktails/brand/profilbild.jpg` – Profilbild
- Fotos und Clips: Pexels (Pexels-Lizenz, kostenlose kommerzielle Nutzung). Sie werden bei Bedarf über ihre ID geladen und nicht im Repo gespeichert.
