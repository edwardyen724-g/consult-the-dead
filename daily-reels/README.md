# Daily reels: "Consult the Dead"

Every morning this makes one 25–35 second vertical video: a famous dead person gives their (imagined, comedic) take on a modern topic.

**How it works**
1. **Gemini picks today's topic** (it searches what people are talking about) and a figure from the legally vetted list in `roster.yaml`.
2. **Gemini writes the script**: hook, 2–3 savage takes, one *real* history fact, a punchline.
3. **Safety checks**: hard-coded rules (`guardrails.py`) plus a second Gemini "lawyer + editor" review. Fail = rewrite; 3 fails = no video that day. See `LEGAL.md`.
4. **Voice**: Creatify voices (already paid for). Falls back to Gemini's voices, then a free offline voice.
5. **Animation in code** (`render.py`): painted portrait that moves with the voice, slam-in headline, word-by-word captions, "REAL HISTORY" card, "AI PARODY" label, follow card.
6. Output in `out/<date>-<figure>/`: `video.mp4`, `caption.txt` (ready to paste), the script and the reviewer's notes.

**Run it automatically**: the GitHub workflow `.github/workflows/daily-reel.yml` runs at 6 AM Pacific. Add these repository secrets (Settings → Secrets and variables → Actions):
- `GEMINI_API_KEY` (from https://aistudio.google.com/apikey)
- `CREATIFY_API_ID` and `CREATIFY_API_KEY` (Creatify → Settings → API)

Then open the run under the Actions tab and download the video from "Artifacts".

**Run it by hand**
```
pip install -r requirements.txt          # plus ffmpeg
python daily.py                          # Gemini does everything
python daily.py --script samples/newton-return-to-office.json --voice kokoro   # no keys needed*
```
*The free voice needs its two model files in `assets/kokoro/` (links in the workflow file).

**Posting checklist (each day)**: watch the video once; paste `caption.txt`; turn on Instagram's AI label (Advanced settings → "Add AI label"); post or schedule.
