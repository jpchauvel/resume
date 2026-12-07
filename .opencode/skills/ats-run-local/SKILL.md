---
name: ATS Run Local
description: Score the resume PDFs locally with the Mistral ATS LoRA model on mps, present a formatted score table, and iterate over the model's findings with an interactive wizard. Use when the user asks to run the local ATS model, score resumes locally, or improve ATS scores offline.
---

# ATS Run Local


Score the résumé PDFs locally with a fine-tuned Mistral model
(SlyGoblin/mistral_ATSscore_generation, a PEFT/LoRA adapter on
`mistralai/Mistral-7B-Instruct-v0.2`) using PyTorch. Runs entirely on
this machine — no HTTP scorer APIs. On this Mac the model runs on the
`mps` device.

Use when the user asks to "run the local ATS model", "score the
resumes locally", or invokes `ats-run-local`.

## Before the first run, tell the owner

- **First run downloads ~14 GB** (the Mistral-7B-Instruct-v0.2 base)
  into the Hugging Face cache, plus the small adapter. Later runs are
  fully offline.
- 7B in fp16 on `mps` needs ~14-15 GB free RAM and is slow: expect
  roughly a minute or more per résumé on Apple Silicon.
- The adapter was trained on (résumé, job description) pairs, so a job
  description is required. Without `--jd` a generic senior Python
  backend job description is used. Pass `--jd <file-or-text>` for a
  real posting.

## Workflow

1. Ensure PDFs are current (`make` — the script refuses to run without
   PDFs and says so).
2. Run the scorer:

   ```bash
   python3 .opencode/skills/ats-run-local/scripts/score_local.py          # all PDFs
   python3 .opencode/skills/ats-run-local/scripts/score_local.py \
       Jean-Pierre.Chauvel.Resume.ats.pdf --jd posting.txt
   ```

   Dependencies are lazy: the script re-executes under `uv run` (PEP 723
   inline metadata) the first time torch/transformers/peft are missing,
   bootstrapping uv itself if needed. No manual installs.
3. Present the formatted table (one row per résumé: parsed 0-100 score +
   model output). Raw outputs land in `/tmp/ats-run-local/` — these files
   hold the model's **full score + justification**, which is the input to
   the improvement wizard below.

## Improvement wizard (iterative, findings-driven)

The model's justification text is the findings list. Drive it with the
`question` tool — never edit a document silently.

### 1. Target-score wizard (always first)

Ask the owner, in one batch:

1. **Target score** — what minimum score should the model reach for the
   scored versions? Multiple choice with sensible bands (e.g. 60 / 75 /
   90 / "just show me the findings") plus free text. Warn honestly:
   this model scored all five documents 51–52, nearly identically, so
   moving its score may take large document changes — and the score
   itself is a weak signal (see honesty rules).
2. **Scope** — which PDF(s) to iterate on.
3. **Fix policy** — same three options as `ats-run`: ask for real data
   (default), honest rephrasing only, or owner-approved interpolation
   of their history. Pure fabrication is never acceptable.

### 2. Per-finding questions

Parse the model's full raw output (from `/tmp/ats-run-local/`, not the
table preview) into discrete findings. **Observed behavior (verified
2026-12-07): the model emits one generic alignment paragraph** — e.g.
"the degree, skills, and experience of the candidate do not perfectly
align with the job requirements" — with no discrete, actionable items.
When that happens:

- Say so plainly, and treat the paragraph as one non-actionable finding.
- Fall back to a **structured gap analysis** you perform yourself:
  compare the `--jd` requirements line-by-line against the actual PDF
  text (skills present/absent, quantified vs. unquantified bullets,
  experience coverage), and turn each real gap into a wizard question.
- Cross-check with `ats-run` engine findings where available; they are
  the higher-quality signal.

For each actionable finding, present a multiple-choice `question` (with
free text always available):

- **Needs owner data** (e.g. a metric, a tool, a certification) → ask;
  options like "provide it", "skip", "rephrase instead". Record the
  answer verbatim and apply it to every affected version (ES mirror
  included).
- **Rephrasable** → propose the exact new bullet text, confirm before
  editing, never write anything not already true.
- **Noise / model quirk** → report it, don't change the document.

### 3. Work-experience gaps and inconsistencies

If a finding claims missing or inconsistent experience, **verify against
the actual PDF first** (the model, like Scorer A, can hallucinate). If
the gap is real, run a dedicated wizard for that period only:

- Which period (year range), employer, role, location?
- 2–4 key responsibilities or achievements (free text).
- Any tools/stack and metrics — only what the owner actually supplies.

Then update the affected `.tex` versions (both languages) and rebuild.

### 4. Loop

After each accepted fix round: `make`, re-run the scorer, re-present the
table. Stop when the target score is reached **or** every finding has
been exhausted (fixed, answered, or classified as noise) — report the
honest residue either way. Re-confirm any claimed score change on a
second run before recording it in the README.

## Honesty rules

- **Adapter-compat trap (verified 2026-12-07)**: the adapter was saved
  with PEFT 0.8.2 from a double-wrapped PeftModel, so modern PEFT loads
  it with **every LoRA key missing** and silently runs the bare base
  model (first run produced meaningless 95/85 scores this way). The
  script remaps the keys (`base_model.model.` prefix strip + `.default`
  segment) and aborts if a probe weight fails to land. If scores look
  suspiciously uniform, check the load warning first.
- This is an **experimental community fine-tune** (7 downloads/month on
  the Hub, training details "More information needed"). Its scores are a
  weak signal: present them alongside the `ats-run` engine scores, never
  as a replacement, and never treat parse-fails as a score.
- The model is English-trained (Mistral); Spanish CV scores are
  unreliable — say so when reporting them.
- The score is stochastic-free (greedy decoding) but the model itself is
  not deterministic across library versions; report the exact model,
  adapter, and device used.
- If a row shows `parse-fail`, re-check the raw output file before
  claiming anything about the score.
