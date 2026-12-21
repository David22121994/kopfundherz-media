#!/usr/bin/env python3
"""Kopf & Herz – rendert ein animiertes Video aus einer Video-Spezifikation (JSON) mit kh_video.html.

  python3 kh_render.py <spec.json> <ausgabe.mp4> [--stills 1.5,8,15]

spec.json: {"scenes": [...], ...} (Szenentypen siehe kh_video.html). Mit --stills nur Standbilder (JPEG) neben die Ausgabe.
Ton: ruhige, warme Musik (E-Piano, Bass, leises Arpeggio) plus dezente Klicks/Wischer an den Szenenwechseln.
Benötigt: playwright, Chrome unter /usr/bin/google-chrome, ffmpeg (libx264, aac), numpy, scipy.
"""
import argparse
import asyncio
import base64
import json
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


def note(f, dur, amp=1.0, decay=1.4, bright=0.35):
    n = int(dur * SR)
    t = np.arange(n) / SR
    env = np.minimum(1, t / 0.012) * np.exp(-t / decay)
    x = np.sin(2 * np.pi * f * t) + bright * np.sin(2 * np.pi * 2 * f * t) * np.exp(-t / (decay * 0.4)) \
        + 0.08 * np.sin(2 * np.pi * 3 * f * t) * np.exp(-t / (decay * 0.25))
    return amp * env * x


def add(buf, x, start, pan=0.5):
    a = int(start * SR)
    if a >= len(buf):
        return
    b = min(len(buf), a + len(x))
    buf[a:b, 0] += x[:b - a] * (1 - pan) * 2 * 0.5
    buf[a:b, 1] += x[:b - a] * pan * 2 * 0.5


def soundtrack(dur, events, seed=5):
    rng = np.random.default_rng(seed)
    n = int(dur * SR) + SR
    out = np.zeros((n, 2))
    bpm = 82
    beat = 60 / bpm
    bar = 4 * beat
    # Fmaj7 – Dm7 – Bbmaj7 – C(add9)
    prog = [[174.61, 220.0, 261.63, 329.63], [146.83, 174.61, 220.0, 261.63],
            [116.54, 146.83, 174.61, 220.0], [130.81, 164.81, 196.0, 293.66]]
    roots = [87.31, 73.42, 58.27, 65.41]
    k = 0
    while k * bar < dur + bar:
        t0 = k * bar
        ch = prog[k % 4]
        for i, f in enumerate(ch):
            add(out, note(f, bar + 1.5, 0.16, 1.8, 0.25), t0 + i * 0.012, 0.35 + 0.1 * i)
            add(out, note(f, beat * 2 + 1, 0.07, 1.0, 0.25), t0 + 2 * beat + 0.01, 0.65 - 0.1 * i)
        add(out, note(roots[k % 4], bar, 0.30, 2.2, 0.15), t0, 0.5)
        add(out, note(roots[k % 4], beat * 1.5, 0.18, 0.8, 0.15), t0 + 2.5 * beat, 0.5)
        # Arpeggio (Achtel, sehr leise)
        arp = [ch[1] * 2, ch[2] * 2, ch[3] * 2, ch[2] * 2]
        for j in range(8):
            if rng.random() < 0.72:
                add(out, note(arp[j % 4], 0.9, 0.035, 0.35, 0.1), t0 + j * beat / 2 + 0.004, rng.uniform(0.25, 0.75))
        # weicher Shaker
        for j in range(8):
            m = int(0.06 * SR)
            sh = rng.standard_normal(m) * np.exp(-np.linspace(0, 9, m)) * (0.012 if j % 2 else 0.006)
            add(out, sh, t0 + j * beat / 2, 0.55)
        k += 1
    bh, ah = butter(2, 5200 / (SR / 2), 'low')
    out[:, 0] = lfilter(bh, ah, out[:, 0])
    out[:, 1] = lfilter(bh, ah, out[:, 1])
    # Effekte
    sfx = np.zeros_like(out)
    bb, ab = butter(2, [400 / (SR / 2), 4000 / (SR / 2)], 'band')
    for t, kind in events:
        if kind == 'swish':
            m = int(0.38 * SR)
            x = lfilter(bb, ab, rng.standard_normal(m))
            tt = np.linspace(0, 1, m)
            x *= np.where(tt < 0.4, (tt / 0.4) ** 2, ((1 - tt) / 0.6) ** 2) * 0.10
            add(sfx, x, t - 0.22, 0.5)
        elif kind == 'pop':
            m = int(0.16 * SR)
            tt = np.arange(m) / SR
            f = 660 + 500 * np.exp(-tt * 40)
            x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 28) * 0.16
            add(sfx, x, t, 0.5)
        elif kind == 'rise':
            m = int(1.0 * SR)
            tt = np.arange(m) / SR
            f = 330 * (1 + tt * 0.9)
            x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / 1.0) ** 2 * 0.05
            add(sfx, x, t, 0.5)
        elif kind == 'chime':
            for i, f in enumerate([1046.5, 1318.5, 1568.0]):
                add(sfx, note(f, 1.2, 0.06, 0.5, 0.05), t + i * 0.07, 0.3 + 0.2 * i)
    ir_len = int(1.6 * SR)
    ir = rng.standard_normal(ir_len) * np.exp(-np.linspace(0, 7, ir_len))
    ir /= np.sqrt(np.sum(ir ** 2))
    mix = out * 1.0
    for c in range(2):
        mix[:, c] = mix[:, c] + 0.28 * fftconvolve(out[:, c], ir if c == 0 else ir[::-1].copy())[:n]
    mix += sfx
    mix = mix[:int(dur * SR)]
    m = len(mix)
    fade = np.ones(m)
    fi, fo = int(0.6 * SR), int(1.8 * SR)
    fade[:fi] = np.linspace(0, 1, fi)
    fade[-fo:] = np.linspace(1, 0, fo)
    mix *= fade[:, None]
    mix /= np.max(np.abs(mix)) / 0.86
    return (mix * 32767).astype(np.int16)


async def frames(spec, times_fn, sink):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path="/usr/bin/google-chrome",
                                          args=["--no-sandbox", "--font-render-hinting=none"])
        page = await browser.new_page(viewport={"width": 1080, "height": 1920})
        await page.goto((HERE / "kh_video.html").as_uri())
        await page.evaluate("""Promise.all(['800 100px "Inter Display"','500 40px "Inter"','600 40px "Inter"','700 40px "Inter"','650 40px "Inter"','600 34px "Lora"']
            .map(f => document.fonts.load(f))).then(() => document.fonts.ready).then(() => true)""")
        dur = await page.evaluate("spec => setVideo(spec)", spec)
        events = await page.evaluate("window.EVENTS")
        for t in times_fn(dur):
            data = await page.evaluate(f"renderFrame({t:.5f})")
            sink(t, base64.b64decode(data.split(",", 1)[1]))
        await browser.close()
        return dur, events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--stills")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    spec = spec.get("video", spec)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if a.stills:
        ts = [float(x) for x in a.stills.split(",")]

        def save(t, jpg):
            (out.parent / f"still_{t:05.1f}.jpg").write_bytes(jpg)
        dur, ev = asyncio.run(frames(spec, lambda d: ts, save))
        print(f"Standbilder gespeichert ({dur:.1f} s Gesamtdauer)")
        return
    silent = out.with_name(out.stem + ".noaudio.tmp.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                           "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                           "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    dur, events = asyncio.run(frames(spec, lambda d: [i / FPS for i in range(int(round(d * FPS)))],
                                     lambda t, jpg: ff.stdin.write(jpg)))
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg (Video) fehlgeschlagen")
    wav = out.with_name(out.stem + ".wav")
    wavfile.write(wav, SR, soundtrack(dur, events))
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
