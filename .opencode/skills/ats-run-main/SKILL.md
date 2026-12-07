---
name: ATS Run Main
description: Federated ATS run — score the resume PDFs with both the public scorer APIs (ats-run) and the local Mistral LoRA model (ats-run-local) in a single loop, merge their findings into one deduplicated list, and drive fixes through one shared interactive wizard. Use when the user asks to run all ATS scorers together, get a combined score report, or improve scores against every engine at once.
---

# ATS Run Main

Federates the two scoring skills — `ats-run` (public HTTP scorer APIs +
deterministic engines) and `ats-run-local` (Mistral-7B LoRA on `mps`) — into
**one** preflight, **one** scoring pass, **one** merged findings table, and
**one** fix loop. Do not run the two skills' wizards back-to-back; everything
below replaces their separate workflows.

Absolute rule inherited from both: **never fabricate metrics, employers,
dates, certifications, or experience.** If a fix would require invented data,
present it as an explicit option and let the owner decide — and if the owner
picks fabrication, refuse and offer honest alternatives instead.

## Before the first run, tell the owner

- The local model's **first run downloads ~14 GB** (Mistral-7B-Instruct-v0.2
  base) plus the small adapter; later runs are fully offline. 7B in fp16 on
  `mps` needs ~14–15 GB free RAM and is slow (≈1 min or more per résumé).
- The local model is trained on (résumé, job description) pairs, so it needs
  a JD: **ask for one in the preflight wizard**. Without one, a generic
  senior Python backend JD is used.
- The local model is English-trained; its Spanish CV scores are unreliable —
  say so when reporting them.

## Workflow

### 1. Federated preflight wizard (always, before any scoring)

Use the `question` tool to ask, in one batch:

1. **Scope** — which versions to score: all five, or a subset?
   (See `../ats-run/references/resume-versions.md` for the version list.)
2. **Target scores** — minimum scores for each engine family:
   - HTTP/deterministic engines (`ats-run`): warn honestly about ceilings —
     Scorer B caps the English versions around ~93–86, Taleo on Scorer A
     pins ~58 for every version, Spanish versions are judged only by the
     Spanish engines. Targets above ~95 are not reachable honestly.
   - Local model (`ats-run-local`): offer sensible bands (e.g. 60 / 75 / 90
     / "just show me the findings") plus free text. Warn that this model
     scored all five documents 51–52 nearly identically, so moving its
     score may take large document changes — and it is a weak signal.
3. **Job description for the local model** — free text or a file path
   (`--jd <file-or-text>`), or accept the generic default.
4. **Fix policy** — shared by both engines:
   - stop and ask the owner for the real data (recommended, default),
   - propose honest rephrasings of what is already true, or
   - (explicitly requested only) interpolate plausible content from the
     owner's history — every invented item shown to the owner for approval
     first. Pure fabrication from thin air is never acceptable.

### 2. Build and score with both engines

```bash
make                                                                    # rebuild if sources changed
python3 .opencode/skills/ats-run/scripts/score.py [pdf...]              # HTTP + deterministic engines
python3 .opencode/skills/ats-run-local/scripts/score_local.py [pdf...] --jd <jd-file-or-text>
```

Both scripts refuse to run without current PDFs; `make` first. Dependencies
are lazy (`npx -y`, `uvx`, and PEP 723 `uv run` bootstrapping) — no manual
installs. Language routing is automatic: English versions go to Scorers A/B
+ ats-engine `en`; Spanish versions go **only** to ats-engine `--lang es` and
ats-resume-xray `--language es` (the English HTTP scorers' keyword
dictionaries make their Spanish scores noise — never "fix" Spanish CVs to
please them). Engine details and parser quirks:
`../ats-run/references/scorer-apis.md`.

Raw outputs land in `/tmp/ats-run/` and `/tmp/ats-run-local/`. The local
raw files hold the model's **full score + justification** — the input to
the merged findings step.

### 3. Merged report

Render one combined table, e.g.:

```
ATS SCORE SUMMARY (federated)
──────────────────────────────────────────────────────────────────────────────
Resume      Scorer A   Scorer B            ats-engine (es/en)        ats-xray (es)   Local LoRA (vs JD)
Resume.ats  avg 74     93 Excellent        readiness 97/100 (32/35)  n/a (en)        52/100
CV es       n/a (es)   n/a (es)            readiness 83/100 (21/24)  2 finding(s)    52/100 (unreliable — en model)
```

Then merge findings from all engines into a single list:

- **Deduplicate**: the same underlying issue often surfaces from several
  engines (e.g. the local model's generic alignment paragraph overlaps
  ats-engine readiness findings). Merge them into one finding that cites
  every engine which flagged it.
- **Group by evidence**: (a) proven with parsed data (missing keywords,
  unparsed sections), (b) hallucinated (Scorer A invents missing
  experience/education claims — cross-check against the actual PDF before
  relaying), (c) noise/quirks (report, don't change the document).
- **Local model caveat**: it emits one generic alignment paragraph with no
  discrete items. Treat that paragraph as one non-actionable finding, then
  fall back to a structured JD-vs-PDF gap analysis of your own (skills
  present/absent, quantified vs. unquantified bullets, experience
  coverage), turning each real gap into a wizard question. Cross-check with
  the `ats-run` engine findings — they are the higher-quality signal.
- The local scores are an **experimental weak signal**: present them
  alongside the engine scores, never as a replacement, and never treat
  parse-fails as a score.

### 4. Single fix loop over the merged findings

One wizard pass serves both engines. For each actionable finding, use the
`question` tool — multiple choices **plus free text**, never silent edits:

- **Needs real owner data** → ask; record the answer verbatim and apply it
  to every affected version (ES mirror included).
- **Fixable by rephrasing** → propose the exact new bullet text and confirm
  before editing; only propose wording that is already true.
- **Scorer/model quirk or noise** → report it, don't change the document. If
  a change would lower real quality to please one parser (e.g. inline dates
  dropped Scorer B formatting 95→80), say so and keep the better document.

**Work-experience gaps and inconsistencies**: if any engine claims a missing
or inconsistent period, **verify against the actual PDF first** — both
Scorer A and the local model hallucinate these. If the gap is real, run a
dedicated wizard for that specific period, one question at a time: period
(year range — documents use year-only dates), employer/role/location, 2–4
responsibilities or achievements, tools/stack and metrics (only what the
owner supplies). Apply to every affected version, both languages.

### 5. Loop

After each accepted fix round: `make`, re-run **both** scorers, re-present
the merged table. Confirm any claimed score change on a second run before
recording it (e.g. in the README). Stop when the preflight targets are
reached **or** every merged finding is exhausted (fixed, answered, or
classified as noise) — report the honest residue either way.

## Housekeeping and honesty rules

- The ATS-native variant must stay exactly 2 pages; if an edit overflows,
  tighten spacing (`\parskip`, margins, `topsep`) before removing content.
- Spanish versions mirror every English change, translated per existing
  conventions ("X de Y", "Herramientas:"); months never appear in dates.
- Known `ats-run` traps (verified, don't undo the current layout): removing
  Key Projects drops Scorer B to 92; inline dates drop formatting 95→80;
  Scorer B experience_clarity (63) is bound to its year-only date parser;
  Taleo pins ~58. Spanish readiness ceiling: the length warning at ~word
  count is by design — don't cut experience for it.
- Local-model trap: the PEFT 0.8.2 legacy adapter silently runs the bare
  base model if keys fail to remap; `score_local.py` aborts on a failed
  probe. If scores look suspiciously uniform (all 51–52), check the load
  warning first. Report the exact model, adapter, and device used.
- The owner may ask to commit and push; do not commit unless asked.
