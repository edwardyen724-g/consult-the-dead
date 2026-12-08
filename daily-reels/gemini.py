"""Tiny Gemini API client (plain HTTPS, no SDK) used for:
  - picking today's topic   (with Google Search so it can see what's current)
  - writing the script      (JSON)
  - a second "legal & tone reviewer" pass on the script
  - text-to-speech voiceover
  - generating a painted portrait when a figure doesn't have one yet

Needs the environment variable GEMINI_API_KEY (get one at https://aistudio.google.com/apikey).
Model names can be overridden with GEMINI_TEXT_MODEL / GEMINI_TTS_MODEL / GEMINI_IMAGE_MODEL.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time

import httpx

API = "https://generativelanguage.googleapis.com/v1beta/models"
TEXT_MODEL = os.environ.get("GEMINI_TEXT_MODEL", "gemini-3.8-flash")
TTS_MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
IMAGE_MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")


class GeminiError(RuntimeError):
    pass


def available() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def _post(model: str, body: dict, retries: int = 3) -> dict:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise GeminiError("GEMINI_API_KEY is not set")
    url = f"{API}/{model}:generateContent"
    last = None
    for attempt in range(retries):
        try:
            r = httpx.post(url, json=body, headers={"x-goog-api-key": key}, timeout=180)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:500]}"
            if r.status_code < 500 and r.status_code != 429:
                break
        except httpx.HTTPError as e:  # network blip
            last = str(e)
        time.sleep(2 ** attempt * 3)
    raise GeminiError(f"Gemini call to {model} failed: {last}")


def _text_of(resp: dict) -> str:
    try:
        parts = resp["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        raise GeminiError(f"Unexpected Gemini response: {json.dumps(resp)[:500]}")
    return "".join(p.get("text", "") for p in parts)


def _parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise GeminiError(f"No JSON object in Gemini reply: {text[:300]}")
    return json.loads(text[start : end + 1])


def generate_json(prompt: str, system: str = "", use_search: bool = False, temperature: float = 1.0) -> dict:
    body: dict = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if use_search:
        # Search grounding can't be combined with forced-JSON mode, so we ask for JSON in the prompt.
        body["tools"] = [{"google_search": {}}]
    else:
        body["generationConfig"]["responseMimeType"] = "application/json"
    return _parse_json(_text_of(_post(TEXT_MODEL, body)))


def tts(text: str, voice: str, style: str) -> bytes:
    """Returns raw 16-bit mono PCM at 24 kHz."""
    body = {
        "contents": [{"parts": [{"text": f"Say this in a {style} voice, with comic timing: {text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }
    resp = _post(TTS_MODEL, body)
    for part in resp["candidates"][0]["content"]["parts"]:
        data = part.get("inlineData") or part.get("inline_data")
        if data:
            return base64.b64decode(data["data"])
    raise GeminiError("TTS reply had no audio")


def image(prompt: str) -> bytes:
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    resp = _post(IMAGE_MODEL, body)
    for part in resp["candidates"][0]["content"]["parts"]:
        data = part.get("inlineData") or part.get("inline_data")
        if data:
            return base64.b64decode(data["data"])
    raise GeminiError("Image reply had no image")
