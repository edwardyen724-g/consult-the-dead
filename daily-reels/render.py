"""Animation, made entirely in code (Pillow draws each frame, ffmpeg encodes).

Look: painted portrait that "breathes" with the voice, slam-in headline, bold
word-by-word captions, a parchment "REAL HISTORY" card, a permanent
"AI PARODY" label, and a follow end card. 1080x1920, 30 fps, Instagram Reels safe zones.
"""
from __future__ import annotations

import math
import random
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
FONTS = HERE / "assets" / "fonts"
W, H, FPS = 1080, 1920, 30
AMBER = (245, 166, 35)
CREAM = (245, 236, 220)
INK = (32, 22, 14)
RED = (190, 38, 38)
END_CARD = 1.6


def _font(name: str, size: int, variation: str | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / name), size)
    if variation:
        try:
            f.set_variation_by_name(variation)
        except Exception:
            pass
    return f


F_TITLE = _font("Anton-Regular.ttf", 112)
F_TITLE_SM = _font("Anton-Regular.ttf", 64)
F_CAP = _font("Anton-Regular.ttf", 104)
F_MONO = _font("JetBrainsMono.ttf", 30, "Bold")
F_MONO_SM = _font("JetBrainsMono.ttf", 26, "Bold")
F_CARD = _font("PlayfairDisplay.ttf", 46, "SemiBold")
F_STAMP = _font("JetBrainsMono.ttf", 30, "ExtraBold")
F_END = _font("Anton-Regular.ttf", 120)


def ease_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def ease_back(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


# ---------- static layers ----------

def _background() -> Image.Image:
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(-1, 1, W)[None, :]
    top = np.array([28, 17, 9], np.float32)
    bot = np.array([6, 4, 3], np.float32)
    base = top * (1 - y[..., None]) + bot * y[..., None]
    glow = np.exp(-((x * 1.1) ** 2 + ((y - 0.42) * 2.4) ** 2))[..., None] * np.array([70, 38, 10], np.float32)
    img = np.clip(base + glow, 0, 255).astype(np.uint8)
    return Image.fromarray(np.broadcast_to(img, (H, W, 3)).copy())


def _vignette() -> Image.Image:
    y = np.linspace(-1, 1, H)[:, None]
    x = np.linspace(-1, 1, W)[None, :]
    d = np.sqrt(x ** 2 * 0.9 + y ** 2 * 0.6)
    a = np.clip((d - 0.55) * 1.6, 0, 1) * 200
    return Image.fromarray(a.astype(np.uint8), "L")


def _grain(n: int = 6) -> list[Image.Image]:
    rng = np.random.default_rng(7)
    return [Image.fromarray(rng.integers(0, 255, (H // 2, W // 2), dtype=np.uint8), "L").resize((W, H))
            for _ in range(n)]


def _portrait_mask(size: int) -> Image.Image:
    y = np.linspace(0, 1, size)[:, None]
    x = np.linspace(0, 1, size)[None, :]
    fade_b = np.clip((1 - y) / 0.28, 0, 1)
    fade_t = np.clip(y / 0.20, 0, 1) ** 1.5
    fade_s = np.clip(np.minimum(x, 1 - x) / 0.10, 0, 1)
    return Image.fromarray((fade_b * fade_t * fade_s * 255).astype(np.uint8), "L")


# ---------- helpers ----------

def _text_size(font, text):
    l, t, r, b = font.getbbox(text)
    return r - l, b - t, l, t


def _draw_center(draw, cx, y, text, font, fill, stroke=0, stroke_fill=(0, 0, 0)):
    w, h, l, t = _text_size(font, text)
    draw.text((cx - w / 2 - l, y - t), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return w, h


def _wrap(text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if _text_size(font, trial)[0] <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def _envelope(wav_path: Path, n_frames: int) -> np.ndarray:
    with wave.open(str(wav_path)) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    hop = sr // FPS
    env = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(n_frames)])
    env = env / (env.max() or 1)
    # smooth
    k = np.array([0.25, 0.5, 0.25])
    return np.convolve(env, k, mode="same")


def _word_timeline(lines: list[str], spans: list[tuple[float, float]]):
    """Split each line into caption chunks of up to 3 words, with per-word timings."""
    chunks = []  # (start, end, [ (word, ws, we) ])
    for line, (a, b) in zip(lines, spans):
        words = line.split()
        weights = [len(w) + 2 for w in words]
        total = sum(weights)
        t = a
        timed = []
        for w, wt in zip(words, weights):
            d = (b - a) * wt / total
            timed.append((w, t, t + d))
            t += d
        group = []
        for item in timed:
            group.append(item)
            text = " ".join(g[0] for g in group)
            if len(group) == 3 or len(text) > 14 or item[0][-1] in ".?!,;:":
                chunks.append(group)
                group = []
        if group:
            chunks.append(group)
    out = []
    for i, g in enumerate(chunks):
        end = chunks[i + 1][0][1] if i + 1 < len(chunks) else g[-1][2] + 0.4
        out.append((g[0][1], min(end, g[-1][2] + 0.5), g))
    return out


# ---------- main ----------

def render(script: dict, fig: dict, portrait: Path, wav: Path, spans, out_mp4: Path, lines: list[str]):
    duration = spans[-1][1] + END_CARD
    n = int(duration * FPS)
    env = _envelope(wav, n)
    bg = _background()
    vig = _vignette()
    black = Image.new("RGB", (W, H), (0, 0, 0))
    grains = _grain()
    psize = 940
    src = Image.open(portrait).convert("RGB")
    src = src.resize((int(psize * 1.25), int(psize * 1.25)), Image.LANCZOS)
    pmask = _portrait_mask(psize)
    captions = _word_timeline(lines, spans)
    fact_idx = len(lines) - 2
    fact_a, fact_b = spans[fact_idx][0], spans[fact_idx][1] + 0.7
    punch_a = spans[-1][0]
    line_starts = [a for a, _ in spans]
    end_t = spans[-1][1] + 0.15

    title = script["title"].upper().strip()
    name_part = fig["name"].upper()
    if title.startswith(name_part):
        t1, t2 = name_part, title[len(name_part):].strip()
    else:
        parts = title.split(" ON ", 1)
        t1, t2 = (parts[0], "ON " + parts[1]) if len(parts) == 2 else (title, "")
    t2 = t2 if t2 else ""
    era = fig["era"].upper()

    card_lines = _wrap(script["card"], F_CARD, 820)
    rnd = random.Random(3)

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "19",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_mp4)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    for i in range(n):
        t = i / FPS
        frame = bg.copy()
        draw = ImageDraw.Draw(frame)

        # --- portrait: slow push-in + bump on each new line + breathing with the voice ---
        bump = 0.0
        for ls in line_starts:
            if 0 <= t - ls < 0.5:
                bump = max(bump, 0.035 * (1 - (t - ls) / 0.5) ** 2)
        punch_zoom = 0.06 * ease_out((t - punch_a) / 0.35) if t >= punch_a else 0
        scale = 1.0 + 0.10 * (t / duration) + bump + 0.018 * env[i] + punch_zoom
        shake = (rnd.uniform(-6, 6), rnd.uniform(-6, 6)) if 0 <= t - punch_a < 0.25 else (0, 0)
        crop = src.width / (1.1 * scale)
        cx = src.width / 2 + 18 * math.sin(t * 0.35)
        cy = src.height / 2 + 20 - 40 * (t / duration)
        half = crop / 2
        cx = min(max(cx, half), src.width - half)
        cy = min(max(cy, half), src.height - half)
        box = (cx - half, cy - half, cx + half, cy + half)
        p = src.resize((psize, psize), Image.BILINEAR, box=box)
        flicker = 0.93 + 0.05 * math.sin(t * 7.3) * math.sin(t * 3.1) + 0.06 * env[i]
        p = Image.eval(p, lambda v, f=flicker: min(255, int(v * f)))
        fade_in = ease_out(t / 0.6)
        m = pmask if fade_in >= 1 else Image.eval(pmask, lambda v, f=fade_in: int(v * f))
        frame.paste(p, (int((W - psize) / 2 + shake[0]), int(560 + shake[1])), m)

        # --- end card darkening ---
        if t >= end_t:
            k = ease_out((t - end_t) / 0.4)
            frame = Image.blend(frame, black, 0.72 * k)
            draw = ImageDraw.Draw(frame)

        frame = Image.composite(black, frame, vig)
        g = grains[i % len(grains)]
        frame = Image.composite(Image.new("RGB", (W, H), (255, 240, 220)), frame,
                                Image.eval(g, lambda v: 14 if v > 245 else 0))
        draw = ImageDraw.Draw(frame)

        # --- header ---
        _draw_center(draw, W / 2, 150, "CONSULT THE DEAD", F_MONO, AMBER)
        pill = "AI PARODY · NOT REAL QUOTES"
        pw, ph, _, _ = _text_size(F_MONO_SM, pill)
        draw.rounded_rectangle((W / 2 - pw / 2 - 22, 196, W / 2 + pw / 2 + 22, 196 + ph + 22), radius=22,
                               fill=(0, 0, 0), outline=(120, 100, 80), width=2)
        _draw_center(draw, W / 2, 207, pill, F_MONO_SM, (230, 220, 205))

        # title slam
        k = ease_back(t / 0.45)
        if t > 0.05:
            size = max(10, int(112 * (1.5 - 0.5 * k)))
            ft = _font("Anton-Regular.ttf", size)
            _draw_center(draw, W / 2, 268, t1, ft, AMBER, stroke=4)
            if t2:
                k2 = ease_back((t - 0.18) / 0.45)
                if t > 0.2:
                    ft2 = _font("Anton-Regular.ttf", max(10, int(112 * (1.5 - 0.5 * k2))))
                    fit = ft2
                    while _text_size(fit, t2)[0] > 980 and fit.size > 40:
                        fit = _font("Anton-Regular.ttf", fit.size - 6)
                    _draw_center(draw, W / 2, 392, t2, fit, CREAM, stroke=4)
        if t > 0.6:
            a = ease_out((t - 0.6) / 0.4)
            _draw_center(draw, W / 2, 512, era, F_MONO_SM, tuple(int(c * a) for c in (200, 185, 160)))

        # --- REAL HISTORY card ---
        if fact_a - 0.1 <= t <= fact_b + 0.35:
            kin = ease_back((t - fact_a + 0.1) / 0.4)
            kout = ease_out((t - fact_b) / 0.35) if t > fact_b else 0
            line_h = 60
            card_h = 110 + line_h * len(card_lines) + 30
            y0 = int(1440 - card_h + (1 - kin) * 260 - kout * 60)
            x0, x1 = 90, W - 90
            card = Image.new("RGBA", (x1 - x0, card_h), (0, 0, 0, 0))
            cd = ImageDraw.Draw(card)
            cd.rounded_rectangle((0, 0, x1 - x0 - 1, card_h - 1), radius=26, fill=CREAM + (245,), outline=(150, 120, 80, 255), width=3)
            cd.rounded_rectangle((34, 30, 34 + 300, 30 + 52), radius=8, fill=RED + (255,))
            cd.text((50, 38), "REAL HISTORY", font=F_STAMP, fill=(255, 255, 255))
            for j, ln in enumerate(card_lines):
                cd.text((36, 104 + j * line_h), ln, font=F_CARD, fill=INK)
            if kout > 0:
                card.putalpha(Image.eval(card.getchannel("A"), lambda v, k=kout: int(v * (1 - k))))
            rot = card.rotate(-1.2, resample=Image.BICUBIC, expand=True)
            frame.paste(rot, (x0 - 6, y0), rot)
            draw = ImageDraw.Draw(frame)

        # --- captions ---
        if t < end_t:
            for (ca, cb, words) in captions:
                if ca <= t < cb:
                    pop = ease_back((t - ca) / 0.18)
                    texts = [w for w, _, _ in words]
                    full = " ".join(texts).upper()
                    font = F_CAP
                    while _text_size(font, full)[0] > 960 and font.size > 50:
                        font = _font("Anton-Regular.ttf", font.size - 6)
                    if pop < 1:
                        font = _font("Anton-Regular.ttf", max(10, int(font.size * (0.75 + 0.25 * pop))))
                    total_w = _text_size(font, full)[0]
                    x = W / 2 - total_w / 2
                    y = 1505
                    space = _text_size(font, "A A")[0] - 2 * _text_size(font, "A")[0]
                    for w, ws, we in words:
                        up = w.upper()
                        active = ws <= t < we + 0.05
                        col = AMBER if active else (255, 255, 255)
                        l, tp, r, b = font.getbbox(up)
                        draw.text((x - l, y - tp), up, font=font, fill=col, stroke_width=7, stroke_fill=(0, 0, 0))
                        x += (r - l) + space
                    break

        # --- end card ---
        if t >= end_t:
            k = ease_back((t - end_t) / 0.45)
            f1 = _font("Anton-Regular.ttf", max(10, int(120 * (0.6 + 0.4 * k))))
            _draw_center(draw, W / 2, 760, "FOLLOW FOR MORE", f1, CREAM, stroke=4)
            _draw_center(draw, W / 2, 900, "OPINIONS FROM", f1, CREAM, stroke=4)
            _draw_center(draw, W / 2, 1040, "THE DEAD", f1, AMBER, stroke=4)
            _draw_center(draw, W / 2, 1220, "@consultthedead", F_MONO, (230, 220, 205))

        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed")
