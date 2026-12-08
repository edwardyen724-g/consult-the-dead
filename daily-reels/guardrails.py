"""Hard-coded checks that run on every script, whoever wrote it.
These don't depend on Gemini behaving: if a check fails, no video is made."""
from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).parent
PORTRAIT_DIRS = [HERE / "assets" / "portraits", HERE.parent / "website" / "public" / "portraits"]

# Words that signal politics, tragedies or other no-go areas. Matching is whole-word, case-insensitive.
GLOBAL_BANNED = [
    "election", "elections", "vote for", "ballot", "candidate", "democrat", "democrats",
    "republican", "republicans", "gop", "maga", "liberal", "conservative", "congressman",
    "senator", "president", "prime minister", "trump", "biden", "harris", "obama", "putin",
    "zelensky", "netanyahu", "musk", "elon", "bezos", "zuckerberg", "taylor swift", "kardashian",
    "instagram", "tiktok", "facebook", "twitter", "snapchat", "youtube", "tinder", "hinge",
    "bumble", "netflix", "amazon", "iphone", "google", "chatgpt", "openai", "starbucks",
    "red bull", "nike", "shooting", "terrorist", "suicide", "rape", "genocide", "holocaust",
    "n-word", "sponsored", "endorse", "endorses", "buy this", "stock tip", "diagnose",
    "i really said", "i actually said", "true story",
]

MIN_WORDS, MAX_WORDS = 50, 105


def portrait_path(fig: dict) -> Path | None:
    name = fig.get("portrait")
    if not name:
        return None
    for d in PORTRAIT_DIRS:
        p = d / name
        if p.exists():
            return p
    return None


def usable_figures(roster: dict) -> list[str]:
    out = []
    for fid, f in roster["figures"].items():
        if f.get("status") not in ("green", "yellow"):
            continue
        died = int(f.get("died", 9999))
        if died >= 1956:  # automatic block, whatever the YAML says
            continue
        out.append(fid)
    return out


def spoken_lines(script: dict) -> list[str]:
    return [script["hook"], *script["takes"], script["fact"], script["punch"]]


def check(script: dict, roster: dict) -> list[str]:
    """Returns a list of problems. Empty list = OK."""
    problems: list[str] = []
    for key in ("figure", "title", "hook", "takes", "fact", "punch", "card", "caption", "hashtags"):
        if not script.get(key):
            problems.append(f"missing field: {key}")
    if problems:
        return problems

    fid = script["figure"]
    figs = roster["figures"]
    if fid not in figs or fid not in usable_figures(roster):
        return [f"figure '{fid}' is not on the approved roster"]
    fig = figs[fid]

    if not (2 <= len(script["takes"]) <= 4):
        problems.append("takes must have 2-4 lines")

    everything = " ".join([script["title"], *spoken_lines(script), script["card"], script["caption"],
                           " ".join(script["hashtags"])])
    low = everything.lower()

    def has(term: str) -> bool:
        return re.search(r"(?<![a-z])" + re.escape(term.lower()) + r"(?![a-z])", low) is not None

    for term in GLOBAL_BANNED + fig.get("banned_terms", []):
        if has(term):
            problems.append(f"contains banned term: '{term}'")
    for b in roster.get("blocked", []):
        if b.get("name") and has(b["name"]):
            problems.append(f"mentions blocked figure: {b['name']}")
        if b.get("name") and has(b["name"].split()[-1]) and len(b["name"].split()[-1]) > 4:
            problems.append(f"may mention blocked figure: {b['name']}")

    words = len(" ".join(spoken_lines(script)).split())
    if not (MIN_WORDS <= words <= MAX_WORDS):
        problems.append(f"spoken length {words} words (want {MIN_WORDS}-{MAX_WORDS})")
    if len(script["title"].split()) > 6:
        problems.append("title longer than 6 words")
    if "#consultthedead" not in [h.lower() for h in script["hashtags"]]:
        script["hashtags"].append("#consultthedead")
    return problems
