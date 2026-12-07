---
name: ATS Run
description: Score the resume PDFs against the ATS scorer APIs, present a formatted score table, and iterate over findings with an interactive wizard. Use when the user asks to score, re-score, or improve ATS/resume scores.
---

# ATS Run

Score the résumé PDFs against the two public ATS scoring APIs, report
results in a clean table, and drive every fix through an interactive
wizard. Absolute rule: **never fabricate metrics, employers, dates,
certifications, or experience.** If a fix would require invented data,
present it as an explicit option and let the owner decide — and if the
owner picks fabrication, refuse and offer honest alternatives instead.

## Workflow

### 1. Preflight wizard (always, before any scoring)

Use the `question` tool to ask, in one batch:

1. **Scope** — which versions to score: all five, or a subset?
   (See `references/resume-versions.md` for the version list.)
2. **Target** — what minimum score should each scored version reach?
   Warn honestly about ceilings: the English versions are capped by Scorer
   B's parser quirks around ~93–86, Taleo on Scorer A pins near 58 for
   every version, and Spanish versions are judged only by the Spanish
   engines (ats-engine readiness was 83/100 on first measurement).
   Targets above ~95 are not reachable honestly.
3. **Fix policy** — when a finding can only be fixed with information the
   documents don't contain, should the agent:
   - stop and ask the owner for the real data (recommended, default),
   - propose honest rephrasings of what is already true, or
   - (explicitly requested only) interpolate plausible content from the
     owner's history — and even then, every invented item must be shown
     to the owner for approval before it enters any document. Pure
     fabrication from thin air is never acceptable.

### 2. Build and score

```bash
make                                    # rebuild PDFs if sources changed
python3 .opencode/skills/ats-run/scripts/score.py          # all PDFs
python3 .opencode/skills/ats-run/scripts/score.py path.pdf # or a subset
```

**Language routing is automatic** (see `references/scorer-apis.md`):

- English versions → Scorer A (`ats-screener.vercel.app`) + Scorer B
  (`resume-ats-mu.vercel.app`) + VeriWorkly ats-engine (`en`).
- Spanish versions → the Spanish-dedicated engines only:
  **VeriWorkly ats-engine `--lang es`** (deterministic rubric, es locale
  pack) and **ats-resume-xray `--language es`** (Spanish rule-engine
  report). The English HTTP scorers are skipped for Spanish files — their
  keyword dictionaries are English-only, so those scores are noise.

The local engines run through `npx -y` (Node 22.12+) and `uvx` (Python,
installed on demand from git) — no accounts, no API keys, no manual
installs. Script dependencies (pypdf) are provisioned lazily by uv.

The script prints the formatted score table plus every finding, and saves
raw JSON + extracted text under `/tmp/ats-run/`. Engine details, payload
shapes, and parser quirks: `references/scorer-apis.md`.

### 3. Report

Render the script's summary table in the reply, then walk the findings:

```
ATS SCORE SUMMARY
──────────────────────────────────────────────────────────────────
Resume      Scorer A   Scorer B            ats-engine (es/en)         ats-xray (es)
Resume.ats  avg 74     93 Excellent        readiness 97/100 (32/35)   n/a (en)
CV es       n/a (es)   n/a (es)            readiness 83/100 (21/24)   2 finding(s)
...
```

Group findings by severity: anything the scorer *proved* with parsed data
(missing keywords, unparsed sections) vs. LLM noise (contradictory or
hallucinated claims — cross-check against the actual PDF before relaying).

### 4. Fix loop with per-finding wizard

For each actionable finding, bring up the `question` tool again — do not
batch unrelated decisions silently. Every question offers multiple
choices **plus free text** (the owner can always type a fuller answer);
if the owner supplies more data, use it to enrich the resume:

- **Needs real owner data** (e.g. "add certifications", "add month-level
  dates", "JavaScript experience?") → ask the owner for it. Record the
  answer verbatim and apply it to every affected version.
- **Fixable by rephrasing** (e.g. missing action verb like `optimized`,
  `integrated`) → propose the exact new bullet text and confirm before
  editing; only propose wording that is already true.
- **Scorer quirk / noise** → report it, don't change the document. If a
  change would *lower* real quality to please one parser (as happened with
  inline dates dropping formatting 95→80), say so and keep the better
  document.

### 4b. Work-experience gaps and inconsistencies

If a finding claims missing or inconsistent work experience, **verify
against the actual PDF first** — Scorer A hallucinates these. If the gap
is real (a period not covered, overlapping or contradictory dates), run
a dedicated wizard for that specific period and ask, one question at a
time:

1. Which period (year range — documents use year-only dates)?
2. Employer, role, and location.
3. 2–4 key responsibilities or achievements (free text).
4. Tools/stack and any metrics — only what the owner actually supplies.

Then apply the new entry to every affected version (English and the
Spanish mirror), rebuild, and re-score.

### 4c. Loop

After each accepted fix round: `make`, re-run the script, confirm the
score change on a second run before claiming it, and re-present the
table. Stop when the target score from the preflight wizard is reached
**or** every finding is exhausted (fixed, answered, or classified as
noise) — report the honest residue either way.

### 5. Housekeeping

- The ATS-native variant must stay exactly 2 pages; if an edit overflows,
  tighten spacing (`\parskip`, margins, `topsep`) before removing content.
- Spanish versions receive the same content changes as English ones,
  translated per existing conventions ("X de Y", "Herramientas:", months
  never used in dates).
- The owner may ask to commit and push; do not commit unless asked.
