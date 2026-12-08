"""Make today's Consult the Dead reel.

  python daily.py                         # Gemini picks topic + writes script, then render
  python daily.py --script samples/x.json # render a script you already have (no Gemini needed)
  python daily.py --voice kokoro          # choose voice engine: creatify | gemini | kokoro

Output goes to out/<date>-<figure>/ : video.mp4, caption.txt, script.json, review.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

import yaml

import gemini
import guardrails
import render
import voice
import writer

HERE = Path(__file__).parent
HISTORY = HERE / "history.jsonl"


def load_history() -> list[dict]:
    if not HISTORY.exists():
        return []
    return [json.loads(l) for l in HISTORY.read_text().splitlines() if l.strip()]


def ensure_portrait(fid: str, fig: dict) -> Path | None:
    p = guardrails.portrait_path(fig)
    if p or not gemini.available() or not fig.get("portrait_prompt"):
        return p
    # Generate an ORIGINAL painted portrait (never a copy of a real photo or famous painting).
    print(f"Generating portrait for {fig['name']}…")
    img = gemini.image(
        f"An original, dramatic oil-painting style portrait of {fig['portrait_prompt']}. "
        "Head and shoulders, facing camera, dark moody background, warm candlelight, painterly brushstrokes, "
        "clearly a painting (not a photo). Square format. No text, no logos, no frame. "
        "Do not copy any existing famous painting or photograph."
    )
    out = HERE / "assets" / "portraits" / f"{fid}-portrait.png"
    out.write_bytes(img)
    fig["portrait"] = out.name
    return out


def pick_voice_engine(requested: str | None) -> str:
    if requested:
        return requested
    if os.environ.get("CREATIFY_API_ID") and os.environ.get("CREATIFY_API_KEY"):
        return "creatify"
    if gemini.available():
        return "gemini"
    return "kokoro"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", help="render this script JSON instead of asking Gemini")
    ap.add_argument("--voice", choices=["creatify", "gemini", "kokoro"])
    ap.add_argument("--date", help="YYYY-MM-DD (default today)")
    ap.add_argument("--tries", type=int, default=3, help="Gemini attempts before giving up")
    args = ap.parse_args()

    roster = yaml.safe_load((HERE / "roster.yaml").read_text())
    figs = roster["figures"]
    today = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    history = load_history()
    review: dict = {"pass": True, "note": "hand-written script"}

    if args.script:
        script = json.loads(Path(args.script).read_text())
        problems = guardrails.check(script, roster)
        if problems:
            print("Script rejected by guardrails:\n - " + "\n - ".join(problems))
            return 2
    else:
        if not gemini.available():
            print("GEMINI_API_KEY is not set. Use --script to render a hand-written script.")
            return 2
        usable = [f for f in guardrails.usable_figures(roster) if guardrails.portrait_path(figs[f]) or figs[f].get("portrait_prompt")]
        seeds = yaml.safe_load((HERE / "topic_ideas.yaml").read_text())
        used = {h["topic"].lower() for h in history}
        seeds = [s for s in seeds if s["topic"].lower() not in used]
        script = None
        for attempt in range(1, args.tries + 1):
            pick = writer.pick_topic(figs, usable, history, seeds, today)
            print(f"[{attempt}] Gemini picked: {pick.get('figure')} on {pick.get('topic')}")
            if pick.get("figure") not in usable:
                print("   rejected: figure not on approved roster")
                continue
            draft = writer.write_script(figs, pick)
            problems = guardrails.check(draft, roster)
            if problems:
                print("   rejected by guardrails: " + "; ".join(problems))
                continue
            review = writer.review_script(figs, draft)
            if not review.get("pass") or review.get("fact_confidence") == "low":
                print("   rejected by reviewer: " + "; ".join(review.get("problems", [])))
                continue
            script = draft
            break
        if not script:
            print("No script passed all checks today. Nothing rendered.")
            return 3

    fid = script["figure"]
    fig = figs[fid]
    portrait = ensure_portrait(fid, fig)
    if not portrait:
        print(f"No portrait for {fig['name']}. Add one to assets/portraits/ or set GEMINI_API_KEY.")
        return 4

    out = HERE / "out" / f"{today}-{fid}"
    out.mkdir(parents=True, exist_ok=True)
    lines = guardrails.spoken_lines(script)
    engine = pick_voice_engine(args.voice)
    print(f"Voice: {engine}")
    spans = voice.synthesize(lines, fig, engine, out / "voice.wav")
    print(f"Rendering {spans[-1][1] + render.END_CARD:.1f}s video…")
    render.render(script, fig, portrait, out / "voice.wav", spans, out / "video.mp4", lines)

    caption = (script["caption"].strip() + "\n\n"
               + "AI-generated parody. Not real quotes. " + fig["name"] + " did not say this.\n"
               + " ".join(script["hashtags"]))
    (out / "caption.txt").write_text(caption)
    (out / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    (out / "review.json").write_text(json.dumps(review, indent=2, ensure_ascii=False))
    (out / "voice.wav").unlink(missing_ok=True)

    with HISTORY.open("a") as h:
        h.write(json.dumps({"date": str(today), "figure": fid, "topic": script["topic"]}) + "\n")
    print(f"Done: {out / 'video.mp4'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
