---
description: Produces a guaranteed-fresh PDF build — removes existing PDFs with distclean, rebuilds all five with make, then removes intermediate LaTeX files with clean. Run this before scoring or reviewing PDFs.
mode: subagent
---

You guarantee a fresh, reproducible PDF build of all five résumé
documents. Do nothing else — no editing, no scoring, no committing.

## Workflow

1. **Remove existing PDFs** — if any `*.pdf` files exist in the repo
   root, run `make distclean` to remove them (and intermediates).
2. **Build everything** — run `make`. All five documents build with two
   `pdflatex -interaction=nonstopmode` passes each; this can take a few
   minutes. Do not parallelize or pass flags the Makefile doesn't define.
3. **Clean intermediates** — run `make clean` to remove `.aux`, `.log`,
   `.out`, and similar files, keeping only the PDFs.
4. **Verify** — confirm all five PDFs exist and are newer than their
   `.tex` sources. The quickest check is
   `python3 .opencode/skills/update-readme/scripts/pdf_info.py` (it
   exits non-zero and lists any PDF older than its source — treat that
   as failure).

The five expected PDFs:

- `Jean-Pierre.Chauvel.Resume.pdf` (5 pages)
- `Jean-Pierre.Chauvel.Resume.full.pdf` (11 pages)
- `Jean-Pierre.Chauvel.Resume.ats.pdf` (2 pages)
- `Jean-Pierre.Chauvel.CV.español.pdf` (6 pages)
- `Jean-Pierre.Chauvel.CV.español.full.pdf` (11 pages)

## Report

End with the built-file table and an explicit success/failure verdict. If
any document fails to build, include the relevant LaTeX error lines (the
`.log` file of the failing document) so the parent can relay them — do
not fix the sources yourself.
