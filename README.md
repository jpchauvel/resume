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
| `Jean-Pierre.Chauvel.Resume.tex` | English résumé, short version | 5 |
| `Jean-Pierre.Chauvel.Resume.full.tex` | English résumé, full version | 11 |
| `Jean-Pierre.Chauvel.Resume.ats.tex` | English résumé, ATS-native 2-page condensed version | 2 |
| `Jean-Pierre.Chauvel.CV.español.tex` | Spanish CV, short version | 6 |
| `Jean-Pierre.Chauvel.CV.español.full.tex` | Spanish CV, full version | 11 |

The generated PDFs are build artifacts: they are not tracked in git
(`.gitignore` lists `*.pdf`), so after cloning, build them once with
`make`. Each document opens with a professional summary and carries
verified performance metrics. Experience now spans 2002–2026 (early
COM/FoxPro/PHP-era roles through current AWS/Python work). The
ATS-native variant was validated
against automated ATS scoring engines (93/100, "Excellent"; the moderncv
variants score 86–89) and typeset to parse cleanly: no hyphenation, no
icon glyphs, no font expansion, no footer page-number artifacts,
standard section headers, and title-first entry format.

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
**`ats-run`**, that automates scoring the résumés against four ATS scoring
engines, routing by language:

**English versions** (`Resume*`):

- **Scorer A** (`ats-screener.vercel.app`) — LLM-based, text-in, simulates
  Workday / Taleo / iCIMS / Greenhouse / Lever / SAP / Oracle.
- **Scorer B** (`resume-ats-mu.vercel.app`) — PDF multipart upload, returns a
  0–100 score with a per-dimension breakdown and keyword gap analysis.
- **VeriWorkly ats-engine** (MIT, local CLI) — deterministic published
  rubric, no network calls; third opinion for English versions too. The
  ATS-native variant scores **100/100 readiness** on this engine.

**Spanish versions** (`CV.español*`) run exclusively through
Spanish-dedicated engines — the HTTP scorers use English-only keyword
dictionaries, so they are skipped by design:

- **VeriWorkly ats-engine `--lang es`** (MIT, local npm CLI) — reads
  Spanish resumes natively with Spanish/LatAm region conventions.
  Current readiness: 79/100 (short and full — the full 2002–2026
  experience record pushed the short version past the engine's
  document-length check; see `ats-run` findings).
- **ats-resume-xray** (MIT, local Python CLI) — parse-failure rule engine
  reported in Spanish; it caught a real issue the other engines missed
  (the moderncv repeated contact footer on every page).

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
2. **Score** every requested PDF through its language-routed engines
   (`scripts/score.py`) and print a formatted summary table:

   ```text
   ATS SCORE SUMMARY
   ──────────────────────────────────────────────────────────────────
   Resume      Scorer A   Scorer B        ats-engine (es/en)          ats-xray (es)
   Resume.ats  avg 73     93 Excellent    readiness 100/100 (34/34)   n/a (en)
   CV es       n/a (es)   n/a (es)        readiness 79/100 (20/24)    1 finding(s)
   ...
   ```

3. **Iterate over every finding** — missing keywords, unparsed sections,
   suggestions — with a follow-up question wizard (multiple choice plus
   free text) whenever a fix needs information only you can supply, and
   re-score after each fix round. The loop runs until the target score
   from the preflight wizard is reached or every finding is exhausted.
   If a finding claims missing or inconsistent work experience, it is
   verified against the actual PDF first (the scorers can hallucinate
   this), and a dedicated period-by-period wizard collects employer,
   role, dates, and achievements from you.
4. **Report honestly**: known ceilings (the ATS-native variant's
   experience_clarity and project_impact dimensions are bound to Scorer
   B's date/project parser; Taleo on Scorer A pins near ~58 for every
   layout) are surfaced as noise, not chased. Spanish versions are only
   ever judged by the Spanish-dedicated engines — never "fixed" to please
   English-only keyword dictionaries.

You can also run the scorer directly without the agent:

```bash
python3 .opencode/skills/ats-run/scripts/score.py            # all PDFs
python3 .opencode/skills/ats-run/scripts/score.py Jean-Pierre.Chauvel.Resume.ats.pdf
```

Dependencies are handled transparently with [uv](https://docs.astral.sh/uv/):
the scripts carry PEP 723 inline metadata, and on first run they detect a
missing dependency, bootstrap `uv` itself if it's not installed, and
re-executes under `uv run`, which provisions an isolated local environment.
No manual `pip install` is ever needed. Raw JSON responses and extracted
text land in `/tmp/ats-run/`.

### The `ats-run-local` skill

A fourth project skill, **`ats-run-local`**, scores the résumés fully
offline, with two independent paths: two FLOSS MIT-licensed ATS engines
in Docker containers, and a local language model — the
[`SlyGoblin/mistral_ATSscore_generation`](https://huggingface.co/SlyGoblin/mistral_ATSscore_generation)
LoRA adapter (Apache-2.0) on top of
[`mistralai/Mistral-7B-Instruct-v0.2`](https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.2),
fine-tuned on résumé/job-description pairs to emit an ATS score. On a Mac
the model runs on the **MPS** (Metal) device.

Skill layout:

```text
.opencode/skills/ats-run-local/
├── SKILL.md                       # both paths, honesty rules, usage, wizard
├── docker-compose.yml             # the two Docker ATS engine services
├── docker/
│   └── veriworkly/
│       └── Dockerfile             # VeriWorkly ats-engine CLI (node:22-alpine)
├── datasets/                      # known datasets + provenance; validation pairs
│   └── README.md
└── scripts/
    ├── score_local.py             # PyTorch + transformers + peft inference, mps device
    └── score_docker.py            # drives both Docker engines, validates first
```

#### Path 1: Docker engines (`score_docker.py`)

Two FLOSS, MIT-licensed ATS engines run in containers defined by
`docker-compose.yml` — nothing is installed on the host beyond Docker and
pypdf:

- **VeriWorkly ats-engine** (`@veriworkly/ats-engine` 0.22.0) — the
  deterministic published-rubric CLI from the `ats-run` skill, here in a
  `node:22-alpine` container; readiness + requirement-by-requirement job
  match. The repo root is mounted read-only.
- **OpenATS** ([SonnyAu/OpenATS](https://github.com/SonnyAu/OpenATS) @
  `1831338`) — a Next.js resume scanner scoring keyword match against a
  job description, served on `127.0.0.1:3111` only.

Both are version-pinned in `docker-compose.yml` so a later upstream
release cannot silently change scores. `score_docker.py` **validates
both engines against the known datasets** (`datasets/README.md`) before
scoring anything real — OpenATS must score exactly 100/0 on the full/empty
self-test resumes, VeriWorkly must parse its own sample resume — and
aborts on failure. Raw JSON reports (every failed check with evidence)
land in `/tmp/ats-run-docker/`.

```bash
# validate the engines, then score all five PDFs (default JD, same as score_local.py)
python3 .opencode/skills/ats-run-local/scripts/score_docker.py

# validate only / one PDF / a real job description
python3 .opencode/skills/ats-run-local/scripts/score_docker.py --validate
python3 .opencode/skills/ats-run-local/scripts/score_docker.py \
    Jean-Pierre.Chauvel.Resume.ats.pdf --jd job_description.txt
```

Verified baseline (2026-12-07, default senior Python backend JD, two
identical runs): `Resume.ats` 100/100 readiness (35/35 checks) + OpenATS
100; `Resume` 84/31; `Resume.full` 79/28; `CV es` and `CV es.full` 79
readiness (scored with `--lang es`, ES locale detected). OpenATS is a
~100-term **English** keyword matcher over extracted text — its Spanish
scores are a weak signal by design, and no document is ever changed to
please it.

#### Path 2: the Mistral LoRA model (`score_local.py`)

Usage:

```bash
# all five résumés against a built-in generic senior Python backend JD
python3 .opencode/skills/ats-run-local/scripts/score_local.py

# one PDF against a specific job description
python3 .opencode/skills/ats-run-local/scripts/score_local.py \
    Jean-Pierre.Chauvel.Resume.ats.pdf --jd job_description.txt
```

Properties:

- **Lazy uv install** — the script carries PEP 723 metadata (`torch`,
  `transformers`, `peft`, `accelerate`, `pypdf`) and re-executes under
  `uv run` on first use, the same mechanism as `ats-run`. The ~14 GB base
  model is downloaded once into the Hugging Face cache.
- **MPS on macOS** — selects `mps` on Apple Silicon, CUDA elsewhere, CPU
  as fallback; greedy decoding for reproducible scores.
- **Full-justification capture** — generation runs to 512 new tokens and
  the complete score-plus-justification text is saved under
  `/tmp/ats-run-local/`, not just the table preview, so its findings can
  drive the improvement wizard.
- **Legacy adapter format** — the adapter was saved with PEFT 0.8.2 from
  a double-wrapped model, so modern PEFT silently drops every LoRA key
  and runs the bare base model. The script remaps the checkpoint keys
  and verifies a probe weight before scoring, aborting otherwise.
- **Experimental signal** — this is a community fine-tune trained on
  resume/JD pairs with sparse documentation. Treat its scores as one
  input next to the `ats-run` engines, not as ground truth; Spanish CVs
  are outside its training distribution. Verified runs (2026-12-07,
  generic senior-Python-backend JD, two consecutive runs agreeing):
  all five documents score 51–52 — the model scores every variant
  nearly identically, which limits its usefulness for *ranking* the
  variants (contrast with the `ats-run` engines' 85–93 spread).
- **Improvement wizard** — like `ats-run`, the skill iterates over the
  model's findings with a target-score wizard up front (you pick the
  goal), per-finding multiple-choice questions with free text, a
  dedicated wizard for any missing/inconsistent work-experience period,
  and rebuild + re-score rounds until the target is reached or the
  findings are exhausted. Verified caveat: this model emits one generic
  alignment paragraph rather than discrete findings, so the agent
  supplements it with its own JD-vs-PDF gap analysis.

### The `ats-run-main` skill

A fifth project skill, **`ats-run-main`**, federates `ats-run` and
`ats-run-local` into a **single loop**: one preflight wizard (scope,
per-engine-family target scores with honest ceilings, the job description
for the local model, one shared fix policy), one scoring pass that runs
both `score.py` and `score_local.py`, one merged findings table with
deduplicated findings (each finding cites every engine that flagged it,
hallucinations verified against the actual PDF, and the local model's
generic alignment paragraph supplemented by a JD-vs-PDF gap analysis), and
one fix loop that re-runs **both** scorers after each accepted round. It
replaces running the two skills' wizards back-to-back.

Skill layout:

```text
.opencode/skills/ats-run-main/
└── SKILL.md            # federation workflow: shared preflight → both scorers →
                        #   merged findings → single fix loop (no scripts of its own)
```

Usage — just ask naturally, or invoke it directly:

> *run all ATS scorers together* · *give me a combined score report* ·
> *@ats-run-main improve scores against every engine at once*

Beyond the scripted engines, the five most popular free English ATS
checkers — [Jobscan](https://www.jobscan.co), [Resume
Worded](https://resumeworded.com), [Enhancv](https://enhancv.com),
[Teal](https://www.tealhq.com) and [Rezi](https://www.rezi.ai) — are
documented in the skill's references as complementary *manual* checks:
they are account-walled web apps with no public API, so they cannot be
scripted.

### The `update-readme` skill

A second project skill, **`update-readme`**, keeps `README.md` truthful
whenever the LaTeX sources change, the PDFs are rebuilt, or new facts
emerge from a working session (new skills, scripts, tool decisions).

Skill layout:

```text
.opencode/skills/update-readme/
├── SKILL.md                     # workflow: rebuild → measure → reconcile → report
└── scripts/
    └── pdf_info.py              # actual File | Pages | Size | Generated table
                                  # + staleness check (non-zero exit on stale PDFs)
```

### Usage

Invoke it with `@update-readme`, or just ask naturally after a document or
tooling change:

> *refresh the README* · *@update-readme* · *the ATS version changed, sync
> the README*

The agent will then:

1. **Rebuild** — run `make` so every PDF matches its source.
2. **Measure** — run `scripts/pdf_info.py`, which prints the actual state
   of the built PDFs and flags any PDF older than its `.tex` source:

   ```text
   | File | Pages | Size | Generated |
   |------|-------|------|-----------|
   | `Jean-Pierre.Chauvel.Resume.ats.pdf` | 2 | 93 KB | 2026-12-07 |
   ...
   ```

3. **Reconcile** — fix every drift between that reality and the README:
   the Documents table (page counts, new or removed variants), prose
   descriptions that no longer match the content, and score claims (only
   ever updated with results confirmed on a re-run).
4. **Fold in session facts** — new OpenCode skills, new scripts and their
   usage, and repo-affecting decisions (date conventions, scorer ceilings).
5. **Report** — show a summary of the README changes. Committing and
   pushing happens only when you ask.

Everything it writes must be verifiable in the repository or in verified
results from the session — no invented metrics, scores, or facts. Like
`ats-run`, its helper script installs its dependencies lazily through
[uv](https://docs.astral.sh/uv/); no manual setup is required.

You can also run the measurement directly:

```bash
python3 .opencode/skills/update-readme/scripts/pdf_info.py
```

### The `find-jobs-and-apply` skill

A third project skill, **`find-jobs-and-apply`**, finds job openings
matching your target profile, keeps a persistent record of every posting
discovered, and prepares (and, with explicit per-application approval,
submits) tailored applications with the résumé version you choose
(short/full/ATS/ES).

Skill layout:

```text
.opencode/skills/find-jobs-and-apply/
├── SKILL.md                       # workflow: wizard → discovery → form plans → gated submits
├── agents/
│   └── openai.yaml                # agent interface metadata
├── scripts/
│   ├── harvest.py                 # discovery: curl_cffi → data/db.json
│   └── form_pilot.py              # executes an AI-authored form plan; submit is opt-in
├── references/
│   └── stack.md                   # verified commands and quirks (curl_cffi, Lightpanda, …)
├── assets/
│   ├── db.example.json            # starter record for data/db.json
│   ├── profile.example.json       # template for profile + screening answers (real data only)
│   └── settings.example.json      # optional settings (captcha solving pinned to false)
└── data/                          # gitignored: db.json, plans/, profile.json,
                                    #   settings.json, drafts/
```

Key properties:

- **Persistent posting database** (`data/db.json`) — every posting
  found, with its canonical URL, source, title, employer, location,
  date found, requirements, evidence, fit rationale, and status
  (`discovered` → `reviewed` → `drafted` → `ready_for_user_review` →
  `submitted_by_user`/`closed`). Deduplicated by canonical URL.
- **Discovery lanes, fastest first**: `curl_cffi` (Chrome TLS/JA3
  impersonation — plain `requests` fingerprints get blocked) for JSON
  APIs such as the HN Algolia API, the Remotive and GetOnBoard job
  APIs, the We Work Remotely / Django Job Board / NoDesk RSS feeds,
  the remoteyeah.com sitemap (newest-first, expired URLs skipped), and
  ATS job APIs (`greenhouse:org`, `ashby:org`, …) — HN harvesting walks
  only the monthly "Ask HN: Who is hiring?" threads; Lightpanda over CDP
  for JS-rendered pages (remote.co's job list is behind an Akamai bot
  check that is never bypassed — the render lane is best-effort);
  **LinkedIn** is AI-steered through the Playwright MCP with your own
  session rather than harvested by script (anonymous access is blocked
  at the edge with HTTP 429, in both direct fetches and a fresh
  browser), and **FlexJobs** is paywalled — neither is in `harvest.py`.
- **Plan-driven form filling** — the agent reads the real application
  form, authors a JSON plan (`data/plans/<id>.json`), and
  `form_pilot.py` executes it through Lightpanda or Chromium. Values
  starting with `$` are profile references (`$email`, `$resume:ats`,
  `$screen:<key>`); unknown values are skipped and reported, never
  invented. Submission requires an explicit `--submit` flag.
- **Human-in-the-loop by design** — every application stops at a review
  gate: you see the employer, role, canonical URL, and completed
  answers before approving that one submission. Batches are never
  submitted. CAPTCHAs and bot checks stop the automation; you complete
  them yourself, and `third_party_captcha_solving` stays `false`.
- **Provider-neutral** — the skill is a plain Agent Skill: it relies on
  whatever file-access and browser/network tools the harness exposes,
  not on any specific model or API. Optional tools it can use
  (Lightpanda, Playwright, Playwright MCP) are not installed by it; when
  a capability is missing it says so instead of assuming a tool exists.
- **Nothing fabricated** — answers come only from `data/profile.json`
  (copied from `assets/profile.example.json` and filled with real
  data); anything not covered is left blank and reported back.

Usage:

```bash
# discover postings from every remote board + HN (results persist in data/db.json)
uv run .opencode/skills/find-jobs-and-apply/scripts/harvest.py \
    --target "senior python backend engineer, LLM, RAG, AI" --remote --hn

# or individual lanes and ATS boards
uv run .opencode/skills/find-jobs-and-apply/scripts/harvest.py \
    --target "senior python backend engineer, LLM, RAG, AI" \
    greenhouse:anthropic ashby:cerebras

# execute a reviewed form plan (add --submit only after your approval)
uv run .opencode/skills/find-jobs-and-apply/scripts/form_pilot.py \
    --plan data/plans/x.json --resume ats
```

Or just ask naturally:

> *find remote senior python jobs* · *@find-jobs-and-apply prepare a
> draft for this posting* · *fill out the Greenhouse form for role X*

Releases and publishing (GitHub Actions)
----------------------------------------

The `Release PDFs` workflow (`.github/workflows/release.yml`) runs on
every pushed tag (and on manual `workflow_dispatch` for testing):

1. **Build** — all five PDFs, verified non-empty, attached to a GitHub
   Release (tag pushes only) with auto-generated notes. The stable
   `https://github.com/jpchauvel/resume/releases/latest/download/<file>`
   URLs always point at the newest release.
2. **Publish to Google Docs** — each résumé PDF is published as a
   Google Docs document in the account owner's Drive, titled
   `<document> (release <tag>)`, with the extracted text inserted via
   the Docs API (`scripts/publish_google_docs.py`; the Docs API cannot
   convert PDFs, so the documents carry the text while the typeset
   PDFs live on the Release). Links land in the run's step summary.

Authentication for the Google step is a 3-legged OAuth refresh token
stored as repo secrets (`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`,
`GOOGLE_OAUTH_REFRESH_TOKEN`), minted once with
`scripts/google_oauth_token.py` (local consent, PKCE, localhost:8080
redirect, `documents` scope only). Two constraints discovered and
verified the hard way (2026-12-08):

- **Service accounts on consumer (`gmail.com`) accounts cannot create
  Drive content** — `documents.create` fails with a bare 403 and Drive
  fails with "Service Accounts do not have storage quota". OAuth
  delegation (the refresh token) is the supported path; shared drives
  are Workspace-only.
- Refresh tokens from consent screens in **"Testing"** status expire
  after 7 days — the consent screen must be published to production
  (unverified is fine for a single user with the `documents` scope).

**LinkedIn is not automated.** The self-serve Profile API is read-only,
the Publications section is editable only through the compliance-only
Profile Edit API, and `w_member_social` covers feed posts only — so the
"My Résumé" publication link is updated manually, pointing at the
`releases/latest/download/` URL above.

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
