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
   Warn honestly about ceilings: Spanish versions cap ~56 on Scorer B
   (English-only keyword dictionaries) and Taleo on Scorer A pins near 58
   for every version. Targets above ~95 are not reachable honestly.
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

Dependencies are managed by **uv** and provisioned lazily: on first run
the script detects that `pypdf` is missing and re-executes itself under
`uv run` (bootstrapping uv itself if absent), so no manual installs are
ever required — just let it run.

The script prints the formatted score table plus every finding, and saves
raw JSON + extracted text under `/tmp/ats-run/`. API details, payload
shapes, and parser quirks: `references/scorer-apis.md`.

### 3. Report

Render the script's summary table in the reply, then walk the findings:

```
ATS SCORE SUMMARY
──────────────────────────────────────────────────────
Resume          Scorer A (per-system / avg)        Scorer B
Resume          avg 77 [Workday 74 · ...]          80 Excellent [kw 69 · ...]
...
```

Group findings by severity: anything the scorer *proved* with parsed data
(missing keywords, unparsed sections) vs. LLM noise (contradictory or
hallucinated claims — cross-check against the actual PDF before relaying).

### 4. Fix loop with per-finding wizard

For each actionable finding, bring up the `question` tool again — do not
batch unrelated decisions silently:

- **Needs real owner data** (e.g. "add certifications", "add month-level
  dates", "JavaScript experience?") → ask the owner for it. Record the
  answer and apply it to every affected version.
- **Fixable by rephrasing** (e.g. missing action verb like `optimized`,
  `integrated`) → propose the exact new bullet text and confirm before
  editing; only propose wording that is already true.
- **Scorer quirk / noise** → report it, don't change the document. If a
  change would *lower* real quality to please one parser (as happened with
  inline dates dropping formatting 95→80), say so and keep the better
  document.

After each fix round: `make`, re-run the script, confirm the score change
on a second run before claiming it, and re-present the table. Stop when
targets from the preflight wizard are met or only noise remains — report
the honest residue either way.

### 5. Housekeeping

- The ATS-native variant must stay exactly 2 pages; if an edit overflows,
  tighten spacing (`\parskip`, margins, `topsep`) before removing content.
- Spanish versions receive the same content changes as English ones,
  translated per existing conventions ("X de Y", "Herramientas:", months
  never used in dates).
- The owner may ask to commit and push; do not commit unless asked.
