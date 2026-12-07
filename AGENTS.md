# AGENTS.md

LaTeX résumé repo: five documents (EN short/full, ATS-native, ES short/full)
built with `make`, PDFs committed to git and kept in sync with sources.

## Build

- `make` builds all PDFs (two `pdflatex -interaction=nonstopmode` passes each
  so hyperref settles). `make clean` removes intermediates only; `make
  distclean` also removes PDFs. Build before committing if any `.tex` changed.
- Extract PDF text with **pypdf** (`pip3/uv`), never `pdftotext` (not
  installed here).

## Hard constraints (owner decisions — do not undo)

- **Never fabricate** metrics, employers, dates, or certifications. Only the
  owner supplies numbers. Real metrics in the documents: 500M records/month,
  99.99% uptime, ~100K USD AWS+Splunk savings, 50K users / 2K daily
  engagements (MPACT), team sizes 5/7/11/15, 4 AWS accounts / 4 environments /
  10 services (Terraform). Note: "500 mil" means 500 thousand; the EDM figure
  was owner-corrected to 500 **million**.
- **Year-only dates everywhere** (`2024--2026`). Month-level dates exist on
  LinkedIn but the owner explicitly rejected them in documents (they also
  crash Scorer B's experience_clarity).
- **`Jean-Pierre.Chauvel.Resume.ats.tex` must stay exactly 2 pages.** If an
  edit overflows, tighten `\parskip`/margins/`topsep` before cutting content.
- Keep `\nopagenumbers` in the moderncv files — footer page numbers leak
  "1/9"-style artifacts into ATS text extraction.
- Spanish files mirror every English content change, translated with the
  existing conventions ("X de Y", "Herramientas:", "Experiencia Laboral").

## ATS scoring (`.opencode/skills/ats-run/`)

- `score.py` routes by language: English → HTTP scorers A/B + ats-engine;
  Spanish → **only** VeriWorkly ats-engine `--lang es` + ats-resume-xray
  `--language es`. The HTTP scorers' keyword dictionaries are English-only —
  never "fix" Spanish CVs to please them.
- Scorer A hallucinates (claims "missing Education" on files that have it);
  cross-check every finding against the actual PDF before acting. Taleo pins
  ~58 for every layout; don't chase it.
- Known Scorer B traps: removing the Key Projects section drops it to 92;
  inline dates drop formatting 95→80. Both tested — current layout is the
  verified best (93/100).
- Python scripts bootstrap deps lazily via uv (PEP 723); external engines
  run through `npx -y` / `uvx`. No manual installs.

## Skills & docs

- Three project skills: `ats-run` (scoring, wizard-driven), `update-readme`
  (reconcile README's Documents table/page counts with rebuilt PDFs), and
  `find-jobs-and-apply` (job-board search + assisted applications; its
  `data/` dir is gitignored and must never be committed). Use them rather
  than reimplementing.
- README page counts and score claims must match reality; update scores only
  after a second confirming run.

## Git

- Commit/push **only when the owner asks**. Remote is
  `git@github.com:jpchauvel/resume.git` (repo moved from `hellhovnd/`).
- `.gitignore` lists `*.pdf`, but PDFs are deliberately tracked — force-add
  is never needed since they were added before the ignore rule.
