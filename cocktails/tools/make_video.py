#!/usr/bin/env python3
"""Cocktail-Account – schneidet ein Hochkant-Video (1080x1920, 30 fps) aus echten Fotos und Clips.

  python3 make_video.py <beitrag.json> <overlay-ordner> <ausgabe.mp4>

Szenen aus post["video"]["scenes"]: kind "photo" (sanfter Zoom, "zoom": [start, ende], "focus": [x, y])
oder "clip" (Ausschnitt "start"/"dur" aus einem Pexels-Video). Darüber die transparente Textebene
ov_NN.png aus render_cocktail.py --overlays (blendet ein), weiche Überblendung zwischen den Szenen.
Dazu eine selbst erzeugte, lizenzfreie Lounge-Musik.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

W, H, FPS, SR = 1080, 1920, 30, 44100
XF = 0.3  # Überblendung in Sekunden


def ensure_media(path):
    """Lädt fehlende Pexels-Dateien nach: <ordner>/<ID>.jpg (Foto) bzw. <ordner>/<ID>.mp4 (Video, hochkant)."""
    path = Path(path)
    if path.exists() or not path.stem.isdigit():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    pid = path.stem
    if path.suffix == ".jpg":
        urls = [f"https://images.pexels.com/photos/{pid}/pexels-photo-{pid}.jpeg?auto=compress&cs=tinysrgb&w=1600"]
    else:
        urls = [f"https://videos.pexels.com/video-files/{pid}/{pid}-{q}_{f}fps.mp4"
                for q in ("hd_1080_1920", "uhd_2160_3840", "hd_720_1280") for f in (30, 25, 24, 60, 50)]
    for u in urls:
        r = subprocess.run(["curl", "-sfL", "-o", str(path), u])
        if r.returncode == 0 and path.exists() and path.stat().st_size > 10000:
            return path
    path.unlink(missing_ok=True)
    sys.exit(f"Konnte {path.name} nicht von Pexels laden")


def photo_frames(path, n, zoom, focus, darken=0.0):
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    h, w = img.shape[:2]
    s0 = max(W / w, H / h)
    fx, fy = focus
    for i in range(n):
        p = i / max(1, n - 1)
        p = p * p * (3 - 2 * p)
        z = zoom[0] + (zoom[1] - zoom[0]) * p
        s = s0 * z
        # Bildpunkt (fx*w, fy*h) möglichst in die Bildmitte, ohne Ränder zu zeigen
        cx, cy = fx * w * s, fy * h * s
        tx = min(0, max(W - w * s, W / 2 - cx))
        ty = min(0, max(H - h * s, H / 2 - cy))
        M = np.float32([[s, 0, tx], [0, s, ty]])
        f = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        if darken:
            f = cv2.convertScaleAbs(f, alpha=1 - darken)
        yield f


def clip_frames(path, start, n):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", str(path), "-t", f"{n / FPS + 0.5:.3f}",
           "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    last = None
    for _ in range(n):
        buf = pr.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            buf = last
        last = buf
        yield np.frombuffer(buf, np.uint8).reshape(H, W, 3)
    pr.kill()


def load_overlay(path):
    if not path.exists():
        return None
    ov = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    a = ov[:, :, 3:4].astype(np.float32) / 255.0
    return ov[:, :, :3].astype(np.float32), a


def composite(frame, ov, k):
    if ov is None or k <= 0:
        return frame
    rgb, a = ov
    a = a * k
    out = frame.astype(np.float32) * (1 - a) + rgb * a
    return out.astype(np.uint8)


def music(dur, seed=5):
    """Ruhiger Lounge-Groove (98 BPM): E-Piano-Akkorde, Bass, weiche Kick, Rimshot, Hi-Hats."""
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    t = np.arange(n) / SR
    beat = 60 / 98
    out = np.zeros(n)
    def add(sig, start, gain=1.0):
        a = int(start * SR)
        if a >= n:
            return
        b = min(n, a + len(sig))
        out[a:b] += sig[: b - a] * gain
    # Akkorde (Am9, Dm9, G13, Cmaj9) als Frequenzen
    chords = [[220.0, 261.63, 329.63, 392.0, 493.88], [146.83, 174.61, 220.0, 261.63, 329.63],
              [196.0, 246.94, 349.23, 440.0, 329.63], [130.81, 164.81, 196.0, 246.94, 293.66]]
    roots = [55.0, 73.42, 49.0, 65.41]
    bar = 4 * beat
    k = 0
    while k * bar < dur:
        ch = chords[k % 4]
        for hit in (0, 2.5):  # E-Piano: Schlag auf 1 und synkopiert auf 3+
            st = k * bar + hit * beat
            ln = int(2.2 * beat * SR)
            tt = np.arange(ln) / SR
            env = np.exp(-tt * 1.6) * (1 - np.exp(-tt * 60))
            sig = np.zeros(ln)
            for f in ch:
                sig += np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt) * np.exp(-tt * 4)
            sig *= env * (1 + 0.15 * np.sin(2 * np.pi * 5.2 * tt))
            add(sig, st, 0.09)
        for b_, f in ((0, roots[k % 4]), (2, roots[k % 4]), (3.5, roots[k % 4] * 1.5)):
            st = k * bar + b_ * beat
            ln = int(0.9 * beat * SR)
            tt = np.arange(ln) / SR
            env = np.exp(-tt * 3) * (1 - np.exp(-tt * 200))
            add((np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * env, st, 0.42)
        for b_ in range(4):
            st = k * bar + b_ * beat
            if b_ in (0, 2):
                ln = int(0.35 * SR); tt = np.arange(ln) / SR
                f = 50 + 70 * np.exp(-tt * 30)
                kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 9)
                add(kick, st, 0.55)
            else:
                ln = int(0.12 * SR)
                nz = rng.standard_normal(ln)
                bb, ab = butter(2, [900 / (SR / 2), 4000 / (SR / 2)], "band")
                add(lfilter(bb, ab, nz) * np.exp(-np.arange(ln) / SR * 40), st, 0.18)
            for half in (0.5,):
                ln = int(0.05 * SR)
                hb, ha = butter(2, 7000 / (SR / 2), "high")
                add(lfilter(hb, ha, rng.standard_normal(ln)) * np.exp(-np.arange(ln) / SR * 90), st + half * beat, 0.07)
        k += 1
    ir_len = int(1.2 * SR)
    ir = rng.standard_normal(ir_len) * np.exp(-np.linspace(0, 7, ir_len))
    ir /= np.sqrt(np.sum(ir ** 2))
    wet = fftconvolve(out, ir)[:n]
    left = out + 0.18 * wet
    right = out + 0.18 * np.roll(wet, 400)
    st = np.stack([left, right], 1)
    fade = np.ones(n)
    fi, fo = int(0.8 * SR), int(2.0 * SR)
    fade[:fi] = np.linspace(0, 1, fi)
    fade[-fo:] = np.linspace(1, 0, fo)
    st *= fade[:, None]
    st /= np.max(np.abs(st)) / 0.89
    return (st * 32767).astype(np.int16)


def main(post_json, ov_dir, out):
    post = json.loads(Path(post_json).read_text(encoding="utf-8"))
    base = Path(post_json).resolve().parent
    scenes = post["video"]["scenes"]
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    silent = out.with_name(out.stem + ".noaudio.tmp.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                           "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
    xf = int(XF * FPS)
    tail = []  # letzte Bilder der vorigen Szene für die Überblendung
    total = 0
    for i, sc in enumerate(scenes, 1):
        n = int(round(sc["dur"] * FPS))
        src = ensure_media(base / sc["src"])
        gen = (photo_frames(src, n, sc.get("zoom", [1.0, 1.06]), sc.get("focus", [0.5, 0.5]), sc.get("darken", 0.0))
               if sc["kind"] == "photo" else clip_frames(src, sc.get("start", 0.0), n))
        ov = load_overlay(Path(ov_dir) / f"ov_{i:02d}.png")
        frames = []
        for j, f in enumerate(gen):
            k = min(1.0, max(0.0, (j - 4) / (0.45 * FPS)))  # Text blendet kurz nach Szenenbeginn ein
            frames.append(composite(f, ov, k))
        if tail:
            for j in range(min(xf, len(tail), len(frames))):
                a = (j + 1) / (xf + 1)
                frames[j] = cv2.addWeighted(tail[j], 1 - a, frames[j], a, 0)
        keep = frames[:-xf] if i < len(scenes) else frames
        for f in keep:
            ff.stdin.write(f.tobytes())
        total += len(keep)
        tail = frames[-xf:] if i < len(scenes) else []
    ff.stdin.close()
    if ff.wait() != 0:
        sys.exit("ffmpeg (Video) fehlgeschlagen")
    dur = total / FPS
    wav = out.with_name(out.stem + ".wav")
    wavfile.write(wav, SR, music(dur))
    tmp = out.with_name(out.stem + ".tmp.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(tmp)])
    if r.returncode != 0:
        sys.exit("ffmpeg (Ton) fehlgeschlagen")
    os.replace(tmp, out)
    silent.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB, {dur:.1f} s)")


if __name__ == "__main__":
    main(*sys.argv[1:4])
