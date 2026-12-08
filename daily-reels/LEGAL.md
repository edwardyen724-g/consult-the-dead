# Legal guardrails for daily reels

**Research, not legal advice.** Have a media/IP lawyer review this once before growing the account.

## The risks, in plain terms
1. **Right of publicity** (who can make money from a famous person's name and face). In the US it continues after death for a set time:
   70 years in California, 100 years in Indiana and Oklahoma, 40 years in New York (whose Dec 2025 law also covers AI "digital replicas" of people who died there). Our roster rule: green = died before 1926, beyond every one of those terms.
2. **Estates and companies that license names.** Einstein, MLK, Marilyn Monroe, Elvis, Amelia Earhart, Frida Kahlo and others are actively licensed and enforced, so they are **blocked** (see `roster.yaml`).
3. **Trademarks.** Some names are also brands (Tesla, Edison-named companies, Rockefeller Center). Those figures are "yellow": allowed, but the script can never mention or imply the company.
4. **Copyright in images and quotes.** We use only original painted portraits (made for this project, or generated as original paintings), never real photos or copies of famous paintings. Quotes must come from public-domain texts or be clearly paraphrased.
5. **False statements and endorsements.** Every video is labeled "AI PARODY · NOT REAL QUOTES" on screen, and every caption says "AI-generated parody. Not real quotes." Scripts can't name living people, brands or products, and can't touch elections or tragedies.
6. **Instagram's AI rules (updated Dec 2, 2026).** Realistic AI content that isn't labeled stops being recommended. Our painted style is "clearly stylized", but we still switch on Instagram's **AI info / "Made with AI"** label on every post anyway. It costs nothing and protects the account.

## How the pipeline enforces this
- Gemini can only choose from the approved roster. Anyone who died in 1956 or later is blocked in code.
- `guardrails.py` rejects scripts with banned words (politicians, brands, apps, tragedies, blocked figures).
- A second Gemini pass acts as a cautious "lawyer + editor" and fails anything risky, unfunny or with a shaky fact.
- If nothing passes after 3 tries, no video is made that day.

## Flag for a lawyer
- Whether the Indiana/Oklahoma 100-year statutes could ever reach a 1926–1955 death (our "yellow" figures: Curie, Tesla, Edison, Rockefeller).
- Whether AI-generated portraits need anything beyond our labels.
- Sponsorships: the moment a brand pays for a post, the "no products" rule and the disclaimers need a fresh review.
