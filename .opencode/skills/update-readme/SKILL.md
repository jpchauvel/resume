---
name: Update README
description: Reconcile README.md with the actual state of the repository — rebuild PDFs, refresh the Documents table (page counts, sizes), sync content claims and session-relevant info. Use whenever LaTeX sources change, PDFs are rebuilt, or new facts (scores, tools, skills) emerged in the session.
---

# Update README

Keep `README.md` truthful. Whenever the LaTeX sources changed, PDFs were
rebuilt, or something session-relevant happened (new tools, scores, skill
changes), reconcile the README before wrapping up.

## Workflow

### 1. Ensure PDFs are current

```bash
make          # rebuild everything (two pdflatex passes per document)
```

### 2. Measure reality

```bash
python3 .opencode/skills/update-readme/scripts/pdf_info.py
```

Prints the actual `File | Pages | Size | Generated` table and exits
non-zero listing any PDF older than its `.tex` source. Dependencies are
provisioned lazily by uv (same mechanism as `ats-run`).

### 3. Reconcile the README

Compare against the README's **Documents** table and fix every drift:

- Page counts and the set of documents (new/removed variants).
- Descriptions that no longer match the content (new sections added to
  the documents, changed targets, changed formats).
- Score claims in the prose (e.g. the ATS-native variant's validation
  score) — only update with scores confirmed on a re-run.
- Build/requirements sections if the toolchain or dependencies changed
  (new scripts, new package needs, uv workflow changes).

### 4. Session-relevant information

Fold in anything from the current session the owner would want documented:

- New OpenCode skills or changes to existing ones (layout, usage).
- New scripts and how to run them.
- Decisions that affect users of the repo (date conventions, licensing,
  ceilings/quirks of the scorers).

Never invent metrics, scores, or facts — everything written must be
verifiable in the repo or in this session's verified results.

### 5. Finish

Show the owner a diff summary of what changed in the README. Commit and
push only if asked (the owner usually asks explicitly).

## References

- Current scorer capabilities and ceilings: see
  `.opencode/skills/ats-run/references/scorer-apis.md`.
- Version-specific constraints: `.opencode/skills/ats-run/references/resume-versions.md`.
