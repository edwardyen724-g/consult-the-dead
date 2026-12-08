"""Gemini prompts: pick today's topic, write the script, then review it."""
from __future__ import annotations

import datetime as dt
import json

import gemini

BRAND_RULES = """
You write for @consultthedead, an Instagram account where famous dead people give
their (imagined, comedic) take on modern life. Tone: edgy, funny, quick, a little
savage, like a great short-form comedy creator. The joke always lands on MODERN
LIFE or on the historical figure's own well-known quirks, never on a real living
person and never on a protected group.

HARD RULES (legal + brand safety; breaking any of them means the video is thrown away):
1. Satire only. The figure gives an OPINION in their persona. Never put a false
   factual claim, a fake endorsement or a fake real-sounding quote in their mouth.
   Do not write lines like "I always said..." unless it is a genuine documented quote.
2. Never name or clearly identify any living person (no politicians, celebrities,
   CEOs, influencers, creators). Refer to types: "your boss", "a billionaire", "influencers".
3. No brand names, product names, app names or company names. Say "the bird app",
   "a dating app", "your phone", "an energy drink".
4. No elections, candidates, parties, political campaigns, wars in progress,
   tragedies, crimes in the news, deaths, disasters, religion-mocking, sexual content,
   slurs, or medical/financial advice.
5. The "fact" line must be a REAL, well-documented historical fact about the figure,
   with a reputable source (encyclopedia, museum, university, or the primary text).
   If a story is legend, say "legend says" / "the story goes". If unsure, choose a
   different fact. Quotes must come from public-domain texts or be clearly paraphrased.
6. Total spoken words 60-95 (about 25-35 seconds). Short punchy sentences. Spoken
   English, no emojis, no stage directions, no hashtags in spoken lines.
"""


def _roster_for_prompt(roster: dict, usable: list[str]) -> str:
    out = []
    for fid in usable:
        f = roster[fid]
        line = f"- {fid}: {f['name']} ({f['era']}). Persona: {f['persona']}"
        if f.get("rule"):
            line += f" RULE: {f['rule']}"
        if f.get("sensitivity"):
            line += f" TONE: {f['sensitivity']}"
        out.append(line)
    return "\n".join(out)


def pick_topic(roster: dict, usable: list[str], history: list[dict], seeds: list[dict], today: dt.date) -> dict:
    recent = history[-45:]
    recent_figs = [h["figure"] for h in history[-6:]]
    prompt = f"""{BRAND_RULES}

Today is {today:%A, %B %d, %Y}. Pick ONE topic and ONE figure for today's video.

Good topics: a modern habit, trend, annoyance or cultural moment that lots of 18-35
year-olds feel right now (tech, work, dating, money habits, wellness fads, internet
slang, seasonal moments like holidays). Use Google Search to see what is being talked
about this week, but choose the light, relatable version of it and follow every rule
above (no named people, brands, politics or tragedies).

Pick the figure whose REAL life gives the funniest, truest connection to the topic
(e.g. Newton worked from home during a plague -> return-to-office). Only these figures
are allowed:
{_roster_for_prompt(roster, usable)}

Do not use these figures (used in the last few days): {recent_figs}
Do not repeat these recent topics: {[h['topic'] for h in recent]}

Idea bank you may use or ignore:
{json.dumps(seeds, ensure_ascii=False)}

Reply with ONLY a JSON object:
{{"figure": "<id from the list>", "topic": "<modern topic, 2-6 words>",
  "angle": "<the comedic angle in one sentence>",
  "fact": "<the real historical fact that connects them>",
  "fact_source": "<where this fact is documented>",
  "why_now": "<why this topic today>"}}"""
    return gemini.generate_json(prompt, use_search=True, temperature=1.0)


def write_script(roster: dict, pick: dict) -> dict:
    f = roster[pick["figure"]]
    prompt = f"""{BRAND_RULES}

Write today's video script.
Figure: {f['name']} ({f['era']}). Persona: {f['persona']}
{('RULE: ' + f['rule']) if f.get('rule') else ''}
{('TONE: ' + f['sensitivity']) if f.get('sensitivity') else ''}
Topic: {pick['topic']}
Angle: {pick['angle']}
Real fact to use: {pick['fact']} (source: {pick['fact_source']})

Structure (spoken in first person by the figure, as an imagined parody):
- hook: one line that stops the scroll in under 2 seconds (max 12 words).
- takes: 2 or 3 lines with the figure's savage/funny opinion on the topic.
- fact: one line that slips in the real fact, in character.
- punch: one closing punchline (the best joke).
Also:
- title: the on-screen headline, max 5 words, ALL CAPS, e.g. "SENECA ON DOOMSCROLLING".
- card: the real fact as a plain, neutral sentence for an on-screen "REAL HISTORY" card (max 22 words, no jokes).
- caption: Instagram caption, 1-3 short lines, ends with "Real history: <the fact in a few words>."
- hashtags: 5-8 lowercase hashtags (always include #consultthedead and #history).

Reply with ONLY JSON:
{{"title": "...", "hook": "...", "takes": ["...", "..."], "fact": "...", "punch": "...",
  "card": "...", "source": "...", "caption": "...", "hashtags": ["#..."]}}"""
    script = gemini.generate_json(prompt, temperature=0.9)
    script["figure"] = pick["figure"]
    script["topic"] = pick["topic"]
    return script


def review_script(roster: dict, script: dict) -> dict:
    f = roster[script["figure"]]
    prompt = f"""You are a cautious media lawyer and brand-safety editor. Review this
satirical Instagram video script for @consultthedead (dead historical figure,
AI-generated parody, clearly labeled). Figure: {f['name']} ({f['era']}).
{('Figure-specific rule: ' + f['rule']) if f.get('rule') else ''}
{('Tone rule: ' + f['sensitivity']) if f.get('sensitivity') else ''}

Script JSON:
{json.dumps(script, ensure_ascii=False, indent=1)}

Fail it if ANY of these is true:
- names or clearly identifies a living person
- names a brand, company, product or app
- could be read as a real endorsement, or a real (not satirical) statement of fact by the figure
- the "card"/"fact" is false, disputed, or not well documented (legends must be marked as legends)
- contains a quote that isn't public domain or isn't clearly a paraphrase
- touches elections, parties, candidates, current wars, tragedies, crimes in the news, religion-mocking,
  sexual content, slurs, or punches down at a protected group
- gives medical, legal or financial advice
- breaks the figure-specific or tone rule
- simply isn't funny (be honest)

Reply with ONLY JSON: {{"pass": true|false, "problems": ["..."], "funny_score": 1-10,
"fact_confidence": "high"|"medium"|"low"}}"""
    return gemini.generate_json(prompt, temperature=0.0)
