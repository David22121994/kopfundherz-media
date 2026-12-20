#!/usr/bin/env python3
"""AllWissen – rendert die Canvas-Animationen aus video.html zu MP4 (1080x1920, 30 fps) mit Soundtrack.

  python3 render_video.py <video-id> <ausgabe.mp4> [--brand NAME] [--stills 1.5,8,15]

Mit --stills werden nur Standbilder (JPEG) neben die Ausgabedatei gelegt, zur Sichtprüfung.
Benötigt: playwright, Chrome unter /usr/bin/google-chrome, ffmpeg (libx264, aac), numpy, scipy.
"""
import argparse
import asyncio
import base64
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

HERE = Path(__file__).resolve().parent
FPS = 30
SR = 44100
# Szenenwechsel pro Video (für Whoosh-Effekte im Soundtrack)
CUTS = {
    "solstice": [4.5, 12.4, 18.8, 22.2],
    "light": [4.3, 8.1, 20.9, 24.2],
    "zoom": [3.4, 5.6, 9.2, 13.0, 16.8, 20.8, 24.4, 27.8],
}


def soundtrack(dur, cuts, seed=3):
    """Ruhiger Ambient-Teppich (Am–F–C–G), leises Glitzern, Whooshes an den Schnitten, Hall."""
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    chords = [[110.0, 220.0, 261.63, 329.63], [87.31, 174.61, 220.0, 261.63],
              [65.41, 130.81, 261.63, 329.63, 392.0], [98.0, 196.0, 246.94, 293.66]]
    pad = np.zeros(n)
    step = 4.0
    k = 0
    while k * step < dur + step:
        start = k * step - 1.5
        notes = chords[k % len(chords)]
        a, b = max(0, int(start * SR)), min(n, int((start + step + 3.0) * SR))
        if a < b:
            tt = t[a:b] - start
            env = np.sin(np.pi * np.clip(tt / (step + 3.0), 0, 1)) ** 1.6
            for f in notes:
                v = 0.0
                for det in (-0.003, 0.0, 0.003):
                    v = v + np.sin(2 * np.pi * f * (1 + det) * tt + rng.uniform(0, 6.28))
                v += 0.25 * np.sin(2 * np.pi * 2 * f * tt)
                pad[a:b] += env * v * (0.55 if f < 120 else 0.32)
        k += 1
    bl, al = butter(2, 1600 / (SR / 2), "low")
    pad = lfilter(bl, al, pad)
    left = pad.copy()
    right = pad.copy()
    # Glitzern (A-Moll-Pentatonik)
    penta = [880.0, 1046.5, 1174.66, 1318.51, 1567.98]
    tk = 0.6
    while tk < dur - 1:
        f = penta[rng.integers(len(penta))]
        a = int(tk * SR)
        b = min(n, a + int(1.6 * SR))
        tt = t[a:b] - tk
        ping = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 3.2) * 0.18
        pan = rng.uniform(0.2, 0.8)
        left[a:b] += ping * (1 - pan)
        right[a:b] += ping * pan
        tk += rng.choice([0.75, 1.5, 1.5, 2.25])
    # Whoosh an Szenenwechseln
    bb, ab = butter(2, [300 / (SR / 2), 3500 / (SR / 2)], "band")
    for cut in cuts:
        a = max(0, int((cut - 0.7) * SR))
        b = min(n, int((cut + 0.6) * SR))
        if a >= b:
            continue
        noise = lfilter(bb, ab, rng.standard_normal(b - a))
        tt = np.linspace(0, 1, b - a)
        env = np.where(tt < 0.55, (tt / 0.55) ** 2, ((1 - tt) / 0.45) ** 1.5) * 0.22
        left[a:b] += noise * env
        right[a:b] += noise * env * 0.9
    # Hall
    ir_len = int(1.9 * SR)
    ir = rng.standard_normal(ir_len) * np.exp(-np.linspace(0, 6.5, ir_len))
    ir /= np.sqrt(np.sum(ir ** 2))
    left = left + 0.35 * fftconvolve(left, ir)[:n]
    right = right + 0.35 * fftconvolve(right, ir[::-1].copy())[:n]
    st = np.stack([left, right], axis=1)
    fade = np.ones(n)
    fi, fo = int(1.2 * SR), int(2.2 * SR)
    fade[:fi] = np.linspace(0, 1, fi)
    fade[-fo:] = np.linspace(1, 0, fo)
    st *= fade[:, None]
    st /= np.max(np.abs(st)) / 0.85
    return (st * 32767).astype(np.int16)


async def frames(video, brand, times, sink):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                          args=["--no-sandbox", "--font-render-hinting=none"])
        page = await browser.new_page(viewport={"width": 1080, "height": 1920})
        url = (HERE / "video.html").as_uri() + f"?v={video}&brand={brand}"
        await page.goto(url)
        await page.evaluate("""Promise.all(['800 100px "Inter Display"','500 40px "Inter"','600 40px "Inter"','700 40px "Inter"']
            .map(f => document.fonts.load(f))).then(() => document.fonts.ready).then(() => true)""")
        dur = await page.evaluate("window.DUR")
        if times is None:
            times = [i / FPS for i in range(int(round(dur * FPS)))]
        for t in times:
            data = await page.evaluate(f"renderFrame({t:.5f})")
            sink(t, base64.b64decode(data.split(",", 1)[1]))
        await browser.close()
        return dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--brand", default="AllWissen")
    ap.add_argument("--stills")
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if a.stills:
        times = [float(x) for x in a.stills.split(",")]

        def save(t, jpg):
            (out.parent / f"still_{a.video}_{t:05.1f}.jpg").write_bytes(jpg)
        asyncio.run(frames(a.video, a.brand, times, save))
        print("Standbilder gespeichert:", out.parent)
        return
    silent = out.with_name(out.stem + ".noaudio.tmp.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                           "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                           "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    dur = asyncio.run(frames(a.video, a.brand, None, lambda t, jpg: ff.stdin.write(jpg)))
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg (Video) fehlgeschlagen")
    wav = out.with_name(out.stem + ".wav")
    wavfile.write(wav, SR, soundtrack(dur, CUTS.get(a.video, [])))
    tmp = out.with_name(out.stem + ".tmp.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(tmp)])
    if r.returncode != 0:
        sys.exit("ffmpeg (Ton) fehlgeschlagen")
    os.replace(tmp, out)
    silent.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB, {dur:.1f} s)")


if __name__ == "__main__":
    main()
