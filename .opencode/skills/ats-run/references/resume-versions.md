# Resume Versions

All paths are relative to the repository root. PDFs are built with `make`
(two `pdflatex` passes each). Text extraction uses `pypdf`
(`pip3 install pypdf`); `pdftotext` is NOT available on this machine.

| Label | Source | PDF | Pages |
|-------|--------|-----|-------|
| `Resume` | `Jean-Pierre.Chauvel.Resume.tex` | `Jean-Pierre.Chauvel.Resume.pdf` | 4 |
| `Resume.full` | `Jean-Pierre.Chauvel.Resume.full.tex` | `Jean-Pierre.Chauvel.Resume.full.pdf` | 9 |
| `Resume.ats` | `Jean-Pierre.Chauvel.Resume.ats.tex` | `Jean-Pierre.Chauvel.Resume.ats.pdf` | 2 |
| `CV espanol` | `Jean-Pierre.Chauvel.CV.español.tex` | `Jean-Pierre.Chauvel.CV.español.pdf` | 6 |
| `CV espanol.full` | `Jean-Pierre.Chauvel.CV.español.full.tex` | `Jean-Pierre.Chauvel.CV.español.full.pdf` | 10 |

## Known constraints per version

- **`Resume.ats`** — the flagship ATS-native variant. Single-column
  `article` class, title-first entries with right-aligned dates
  (`\entry{Title}{Company -- Location}{YYYY--YYYY}`), Key Projects section,
  Languages and Community section. Must stay **exactly 2 pages**; if an
  edit pushes it to 3, tighten `\parskip`/margins before cutting content.
  Historical best: **93/100** on Scorer B ("Excellent"), keyword coverage 100%.
- **moderncv variants** — month-level dates are deliberately NOT used
  (they wrap badly in moderncv's narrow year column; owner decision).
  Year-only ranges (`2024--2026`) are the convention everywhere.
- **Spanish versions** — scored exclusively by the Spanish-dedicated
  engines (VeriWorkly ats-engine with `--lang es`, ats-resume-xray with
  `--language es`); the English HTTP scorers are skipped for them because
  their keyword dictionaries are English-only (they used to cap at
  53–56 there no matter what). ats-engine's Spanish reading of the
  current versions: readiness 83/100.
- **Taleo (Scorer A)** is structurally pinned near ~58 for all versions; it
  demands contradictory layout changes. Don't chase it.

## Date conventions (all verified against LinkedIn)

- Globant: 2024–2026 · Encora: 2017–2023 · Aureal: 2006–2009
- Full month-precision history lives in LinkedIn; owner declined putting
  months in the documents (year-only, per owner decision 2026).

## Real metrics already in the documents (never alter without owner data)

- Autodesk EDM: 500M records/month peak, 99.99% uptime, 5-person team
- Autodesk DBCo: ~100K USD AWS+Splunk savings, 7-person team
- MPACT: 50K users, ~2K daily engagements, 90% uptime, 11-person team
- Scotiabank (Encora): 15-person team
