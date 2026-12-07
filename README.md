Jean-Pierre Chauvel's Résumé
============================

My LaTeX résumés and CVs. The English variants use the
[moderncv](https://github.com/moderncv/moderncv) LaTeX package; the
ATS-native variant uses plain LaTeX (`article` class) for maximum
parser compatibility.

Documents
---------

| File | Description | Pages |
|------|-------------|-------|
| `Jean-Pierre.Chauvel.Resume.tex` | English résumé, short version | 4 |
| `Jean-Pierre.Chauvel.Resume.full.tex` | English résumé, full version | 9 |
| `Jean-Pierre.Chauvel.Resume.ats.tex` | English résumé, ATS-native 2-page condensed version | 2 |
| `Jean-Pierre.Chauvel.CV.español.tex` | Spanish CV, short version | 6 |
| `Jean-Pierre.Chauvel.CV.español.full.tex` | Spanish CV, full version | 10 |

Pre-built PDFs are included in the repository and kept in sync with the
sources. The ATS-native variant was validated against automated ATS
scoring engines (93/100, "Excellent") and typeset to parse cleanly:
no hyphenation, no icon glyphs, no font expansion, standard section
headers, and title-first entry format.

Building
--------

A `Makefile` is provided. All targets build each document with two
`pdflatex` passes so cross-references and hyperlinks settle.

```bash
make            # build every PDF
make Jean-Pierre.Chauvel.Resume.ats.pdf   # build a single PDF
make clean      # remove intermediate files (.aux, .log, .out, ...), keep PDFs
make distclean  # also remove the generated PDFs
make help       # list targets
```

Requirements
------------

Any TeX distribution from roughly TeX Live 2020 onwards works. The
documents need: `moderncv`, `fontawesome5`, `microtype`, `titlesec`,
`enumitem`, `geometry`, and `hyperref` — all included in a full
TeX Live install.

### macOS (Homebrew)

```bash
brew install --cask mactex        # full TeX Live (large download)
# or, for a lighter install with on-demand packages:
brew install --cask basictex
```

If you use BasicTeX, install the extra packages once with:

```bash
sudo tlmgr update --self
sudo tlmgr install moderncv fontawesome5 titlesec enumitem collection-fontsrecommended
```

<details>
<summary>macOS (MacPorts) — legacy instructions</summary>

```bash
sudo port install texlive +full
```

</details>

### Linux (Debian/Ubuntu, apt)

```bash
sudo apt update
sudo apt install texlive-full        # everything, large download
```

or a leaner set that covers these documents:

```bash
sudo apt install texlive-latex-extra texlive-fonts-extra texlive-fonts-recommended texlive-science
```

### Linux (Fedora, dnf)

```bash
sudo dnf install texlive-scheme-full
```

### Linux (Arch, pacman)

```bash
sudo pacman -S texlive-basic texlive-latexextra texlive-fontsextra
```

### Verify the toolchain

```bash
pdflatex --version
kpsewhich moderncv.cls   # should print a path
```

Then build everything with `make` as shown above.

The `ats-run` skill (OpenCode)
------------------------------

This repository ships a project-scoped [OpenCode](https://opencode.ai) skill,
**`ats-run`**, that automates scoring the résumés against the two public ATS
scoring engines used during development:

- **Scorer A** (`ats-screener.vercel.app`) — LLM-based, text-in, simulates
  Workday / Taleo / iCIMS / Greenhouse / Lever / SAP / Oracle.
- **Scorer B** (`resume-ats-mu.vercel.app`) — PDF multipart upload, returns a
  0–100 score with a per-dimension breakdown and keyword gap analysis.

Skill layout:

```text
.opencode/skills/ats-run/
├── SKILL.md                       # workflow: preflight wizard → score → report → fix loop
├── scripts/
│   └── score.py                   # scores PDFs against both APIs, prints table + findings
└── references/
    ├── resume-versions.md         # the five versions, known ceilings, date/metric conventions
    └── scorer-apis.md             # endpoints, payloads, response shapes, parser quirks
```

### Usage

With OpenCode running in this repository, just ask naturally — the skill is
advertised automatically:

> *score the resumes against the ATS scorers* · *re-run ats-run and push the
> scores above 90* · *@ats-run check what's holding the Spanish CVs back*

The agent will then:

1. **Run a preflight wizard** asking which versions to score, the target
   score for each, and how findings requiring missing information should be
   handled (real data from you vs. honest rephrasing — fabrication is
   refused outright).
2. **Score** every requested PDF with both APIs (`scripts/score.py`) and
   print a formatted summary table:

   ```text
   ATS SCORE SUMMARY
   ──────────────────────────────────────────────────────
   Resume      Scorer A (per-system / avg)          Scorer B
   Resume.ats  avg 72 [Workday 72 · Taleo 58 · …]   93 Excellent [keyword 100 · …]
   ```

3. **Iterate over every finding** — missing keywords, unparsed sections,
   suggestions — with a follow-up question wizard whenever a fix needs
   information only you can supply, and re-score after each fix round.
4. **Report honestly**: known ceilings (Spanish versions cap ~56 on
   Scorer B because its keyword dictionaries are English-only; Taleo pins
   near ~58 for every layout) are surfaced as noise, not chased.

You can also run the scorer directly without the agent:

```bash
python3 .opencode/skills/ats-run/scripts/score.py            # all PDFs
python3 .opencode/skills/ats-run/scripts/score.py Jean-Pierre.Chauvel.Resume.ats.pdf
```

Dependencies are handled transparently with [uv](https://docs.astral.sh/uv/):
the scripts carry PEP 723 inline metadata, and on first run they detect a
missing dependency, bootstrap `uv` itself if it's not installed, and
re-execute under `uv run`, which provisions an isolated local environment.
No manual `pip install` is ever needed. Raw JSON responses and extracted
text land in `/tmp/ats-run/`.

### The `update-readme` skill

A second project skill, **`update-readme`**, keeps `README.md` truthful:
rebuild the PDFs, measure the actual built artifacts (page counts, sizes,
staleness vs. sources via a helper script), reconcile the Documents table
and all content claims (including validated ATS scores), and fold in
session-relevant facts such as new skills or scripts. Invoke it with
`@update-readme` or by asking to *refresh the README* after any document
or tooling change. Everything it writes must be verifiable — no invented
metrics or scores.

License
-------

This project is licensed under the **GNU General Public License v3.0**
(GPL-3.0) — see the [LICENSE](LICENSE) file for the full license text.

Résumé content Copyright © 2016-2026 Jean-Pierre Chauvel
&lt;jean.pierre@chauvel.org&gt;.

In short: you are free to copy, redistribute, and adapt this material,
provided you credit the original author, license your derivative works
under GPL-3.0 as well, and make the corresponding sources (the LaTeX
files) available. This repository's Makefile and documentation are also
released under GPL-3.0.

Note that the [moderncv](https://github.com/moderncv/moderncv) LaTeX
class this project builds upon is distributed separately under the
LPPL license.
