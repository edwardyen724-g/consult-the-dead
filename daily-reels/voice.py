"""Voiceover: one clip per spoken line, so the animation knows exactly when each line starts.

Engines:
  creatify - Creatify's voice library (already paid for). Needs CREATIFY_API_ID and
            CREATIFY_API_KEY from Creatify's settings page. Optional: put a voice name in
            the figure's `creatify_voice` in roster.yaml to pick a specific voice.
  gemini  - Gemini TTS (same GEMINI_API_KEY). Most expressive.
  kokoro  - Kokoro, free and offline (Apache-2.0 model). Needs `pip install kokoro-onnx`
            and the two model files (see README). Good fallback.

We never clone or imitate a real person's recorded voice: every figure gets a stock
synthetic voice plus a style direction.
"""
from __future__ import annotations

import hashlib
import os
import wave
from pathlib import Path

import numpy as np

import gemini

SR = 24000
GAP = 0.28  # seconds of silence between lines
KOKORO_DIR = Path(os.environ.get("KOKORO_DIR", Path(__file__).parent / "assets" / "kokoro"))


def _kokoro(text: str, voice: str) -> np.ndarray:
    from kokoro_onnx import Kokoro  # imported lazily: optional dependency

    global _K
    try:
        _K
    except NameError:
        _K = Kokoro(str(KOKORO_DIR / "kokoro-v1.0.onnx"), str(KOKORO_DIR / "voices-v1.0.bin"))
    lang = "en-gb" if voice.startswith("b") else "en-us"
    samples, sr = _K.create(text, voice=voice, speed=1.05, lang=lang)
    assert sr == SR
    return samples.astype(np.float32)


_CREATIFY_VOICES = None


def _creatify_headers() -> dict:
    return {"X-API-ID": os.environ["CREATIFY_API_ID"], "X-API-KEY": os.environ["CREATIFY_API_KEY"],
            "Content-Type": "application/json"}


def _creatify_accent(fig: dict) -> str:
    """Pick a Creatify accent id for this figure: named voice if set, else by gender (+British if fitting)."""
    import httpx

    global _CREATIFY_VOICES
    if _CREATIFY_VOICES is None:
        r = httpx.get("https://api.creatify.ai/api/voices/", headers=_creatify_headers(), timeout=60)
        r.raise_for_status()
        _CREATIFY_VOICES = r.json()
    kv = fig.get("kokoro_voice", "am_")
    gender = "female" if kv[1:2] == "f" else "male"
    british = kv.startswith("b")
    wanted = (fig.get("creatify_voice") or "").lower()
    best, best_score = None, -1
    for v in _CREATIFY_VOICES:
        for a in v.get("accents", []):
            score = 0
            if wanted and wanted in v.get("name", "").lower():
                score += 100
            if v.get("gender") == gender:
                score += 10
            name = a.get("accent_name", "").lower()
            if british and ("brit" in name or "english" in name and "american" not in name):
                score += 5
            if not british and "american" in name:
                score += 5
            # stable but varied choice per figure
            score += (int(hashlib.md5((fig["name"] + a["id"]).encode()).hexdigest(), 16) % 3) * 0.1
            if score > best_score:
                best, best_score = a["id"], score
    if not best:
        raise RuntimeError("No Creatify voices available")
    return best


def _creatify(text: str, fig: dict) -> np.ndarray:
    import subprocess
    import time

    import httpx

    accent = fig.get("_creatify_accent") or _creatify_accent(fig)
    fig["_creatify_accent"] = accent
    r = httpx.post("https://api.creatify.ai/api/text_to_speech/", headers=_creatify_headers(),
                   json={"script": text, "accent": accent}, timeout=60)
    r.raise_for_status()
    job = r.json()["id"]
    for _ in range(120):
        time.sleep(3)
        s = httpx.get(f"https://api.creatify.ai/api/text_to_speech/{job}/", headers=_creatify_headers(), timeout=60).json()
        if s.get("status") == "done" and s.get("output"):
            mp3 = httpx.get(s["output"], timeout=120).content
            pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1",
                                  "-ar", str(SR), "pipe:1"], input=mp3, capture_output=True, check=True).stdout
            return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        if s.get("status") in ("failed", "error"):
            raise RuntimeError(f"Creatify TTS failed: {s.get('failed_reason')}")
    raise RuntimeError("Creatify TTS timed out")


def _gemini(text: str, voice: str, style: str) -> np.ndarray:
    pcm = gemini.tts(text, voice, style)
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


def _trim(x: np.ndarray, thresh: float = 0.01) -> np.ndarray:
    idx = np.where(np.abs(x) > thresh)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(0.03 * SR))
    b = min(len(x), idx[-1] + int(0.08 * SR))
    return x[a:b]


def synthesize(lines: list[str], fig: dict, engine: str, out_wav: Path) -> list[tuple[float, float]]:
    """Writes the full voiceover WAV and returns (start, end) seconds for each line."""
    lead_in = 0.35
    chunks = [np.zeros(int(lead_in * SR), np.float32)]
    t = lead_in
    spans = []
    for line in lines:
        if engine == "creatify":
            audio = _creatify(line, fig)
        elif engine == "gemini":
            audio = _gemini(line, fig["voice"], fig.get("voice_style", "expressive"))
        else:
            audio = _kokoro(line, fig.get("kokoro_voice", "am_michael"))
        audio = _trim(audio)
        peak = float(np.max(np.abs(audio))) or 1.0
        audio = audio / peak * 0.89
        dur = len(audio) / SR
        spans.append((t, t + dur))
        chunks += [audio, np.zeros(int(GAP * SR), np.float32)]
        t += dur + GAP
    chunks.append(np.zeros(int(1.6 * SR), np.float32))  # room for the end card
    full = np.concatenate(chunks)
    pcm = (np.clip(full, -1, 1) * 32767).astype("<i2")
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return spans
