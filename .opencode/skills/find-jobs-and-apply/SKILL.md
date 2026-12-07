---
name: Find Jobs and Apply
description: Search job boards for remote senior Python positions, keep a persistent database of boards/jobs/applications, and run assisted or semi-automated applications with browser auth handoff. Use when the user asks to find jobs, apply to postings, or add a new job board.
---

# Find Jobs and Apply

Search job boards for **remote Senior Python Backend Engineer** openings
with **LLM/RAG/AI exposure**, keep everything in a persistent SQLite
database, and apply with the repository's résumé versions. Standing
owner mandates (2026-12-06):

1. **Every turn: deepsearch for new boards with APIs** — use the best
   web indexer available, probe candidate boards live, and extend the
   `boards` table with findings before searching.
2. **API-first**: search every board that has a public JSON API directly.
   Application submission stays with the browser engine — see the honest
   ceiling in `references/job-boards.md` (verified live: Greenhouse,
   Ashby and SmartRecruiters all require org-level API keys or
   browser-minted tokens for *applying*; no major ATS has an open apply
   API).
3. **Volume: at least 25 applications per turn** (hard cap 25 = the
   ceiling; never exceed).
4. **Never fabricate** any answer in an application. Real data only —
   from the owner's `data/profile.json` or by asking the owner.
5. Bot-hostile boards (LinkedIn) carry real risk: low volume, visible
   browser, owner logged in. Never disable the rate caps.

## Layout

```text
.opencode/skills/find-jobs-and-apply/
├── SKILL.md                      # this file
├── scripts/
│   ├── job_search.py             # search public-API boards → SQLite DB
│   └── apply_browser.py          # Playwright assisted/semi-auto apply + auth handoff
├── references/
│   ├── job-boards.md             # board registry doc: access mode, auth, quirks
│   └── profile.example.json      # template for the owner's application answers
└── data/                         # GITIGNORED: jobs.db, browser profiles, screenshots
                                   # (profile.json lives in <repo>/data/profile.json)
```

## Database (data/jobs.db, SQLite — created on first use)

- `boards` — every job board tried so far: name, adapter, auth mode
  (`public` / `browser`), status (`active` / `auth-needed` / `blocked`),
  notes. **The DB is the memory of which boards exist and work.** When a new
  board is added (by wizard or script), record it here — the skill must be
  open to any future board.
- `jobs` — every posting found: board, title, company, location, remote
  flag, URL (unique — dedupes across runs), match score, found date.
- `applications` — one row per apply attempt: job, résumé version used,
  status (`prepared` / `submitted` / `failed` / `skipped`), timestamp, note.

## Verified ATS job APIs (discovery — all open, no auth)

| ATS | Endpoint | Boards verified live |
|---|---|---|
| Ashby | `api.ashbyhq.com/posting-api/job-board/{slug}` | perplexity (143), cerebras (111), elevenlabs (95), cohere (112), fireworks (104), modal (54) |
| Greenhouse | `boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` | anthropic (666), databricks (846), togetherai (82) |
| Workable | `apply.workable.com/api/v1/widget/accounts/{slug}?details=true` | huggingface (9) |
| Recruitee | `{slug}.recruitee.com/api/offers/` | — |
| SmartRecruiters | `api.smartrecruiters.com/v1/companies/{slug}/postings` | — |
| Lever | `api.lever.co/v0/postings/{slug}?mode=json` | — |
| RemoteOK / Remotive / Arbeitnow | public aggregators | active |

**Apply-via-API ceiling (verified live 2026-12-06):** submitting
applications programmatically is *not* possible without company-issued
keys — Greenhouse `POST .../jobs/{id}` needs a Job Board API key
(Basic Auth) plus a browser-minted reCAPTCHA token; Ashby
`applicationForm.submit` needs `candidatesWrite`; SmartRecruiters Apply
API returns 401 "Authentication data missing" without a partner token.
→ Submission goes through `apply_browser.py` (visible browser, real
form flow, proven end-to-end with real submissions).

## Target profile (owner-set)

**Senior Python Backend Engineer with LLM/RAG/AI knowledge.** Filter =
remote AND senior/staff/lead/principal AND python AND backend AND
AI-keywords (LLM|RAG|GenAI|machine learning|NLP|transformers|GPT|embedding)
— each 25 points, all required (score 100 or rejected).

## Workflow

### 1. Per-turn deepsearch (owner mandate)

Before searching, use the best web indexer available to find candidate
boards (AI companies' careers pages especially), probe their ATS API
live (curl the endpoint pattern above), and register hits with
`--add-board`. Log misses in `references/job-boards.md` too.

### 2. Preflight wizard

Ask in one batch (`question` tool):

1. **Résumé versions** — which of the five to use for which board/language
   (EN boards get EN versions, Spanish/LatAm boards may want ES versions).
2. **Boards** — which to search this run (show `data/jobs.db` board table
   plus `references/job-boards.md`).
3. **Volume cap** — applications this run (owner mandate: **at least 25**;
   hard cap 25).
4. **Submit policy** — the owner's standing mandate is script-submits for
   API-discovered ATS boards; browser boards (LinkedIn) stay
   prepare-only unless the owner approves the exact list.
4. **Submit policy** — "prepare only" (everything up to the final click,
   owner reviews each) vs. "submit approved batch" (requires the owner to
   explicitly approve the exact job list in a follow-up wizard).
5. **Profile data** — if `<repo>/data/profile.json` is missing or still
   has `<ANSWER …>` placeholders, run the
   profile wizard: years of experience, salary expectation, notice period,
   work authorization, LinkedIn URL, location. Real answers only.

### 2. Search

```bash
python3 .opencode/skills/find-jobs-and-apply/scripts/job_search.py            # all active boards
python3 .../job_search.py --boards remotive,remoteok --keywords "python"      # subset
python3 .../job_search.py --add-board "GetOnBoard|browser|https://www.getonboard.dev"
```

Public-API boards (RemoteOK, Remotive, Arbeitsnow, and any Greenhouse/Lever
company boards added later) are queried directly; results are filtered
(remote + senior + python), scored, deduped against the DB, and shown as a
table with `--new` highlighting. Boards with `browser` auth status are
skipped by search and handled by the apply script instead.

### 3. Present matches and get approval

Render the found jobs as a table (title | company | board | score | URL)
and **always** run a follow-up wizard with the job list for the owner to
select which ones to apply to — unless the owner's standing mandate for
this run type (API-discovered ATS boards, script-submits) is in force,
in which case show the list and proceed.

### 4. Apply — recon → AI steering → execute (the twist)

The application flow is a **three-phase hand-off** — the script never
guesses at a form's structure; the AI agent reads the actual DOM:

```bash
# Phase A — RECON (read-only): open each job, follow the apply flow,
# dump every visible control (page + iframes) to data/recon/<slug>.json
python3 .../apply_browser.py --board public --recon --jobs-from-db --cap 25 --resume ats

# Phase B — AI STEERING (agent, not script): read data/recon/*.json —
# the real field ids, labels, radio groups, select options, required
# markers — and author a fill plan per job in data/plans/<slug>.json:
#
#   {"url": "...", "actions": [
#     {"action": "fill",   "frame": 0, "selector": "#email",  "value": "<from profile>"},
#     {"action": "click",  "frame": 1, "selector": "label[for='q1_yes']"},
#     {"action": "upload", "frame": 0, "selector": "input[type=file]", "file": "Jean-Pierre.Chauvel.Resume.ats.pdf"},
#     {"action": "submit", "frame": 0, "selector": "button[type=submit]"}]}
#
# Values come ONLY from data/profile.json. Unknown/ambiguous fields
# get "SKIP" — reported back to the owner, never invented.

# Phase C — EXECUTE: run the plan, screenshot, optionally submit
python3 .../apply_browser.py --board public --plan data/plans/<slug>.json --resume ats [--submit]
```

- Auth-walled boards (LinkedIn): one-time `--login` handoff first — the
  script opens a visible browser and waits (default 5 min) for the
  owner's manual login; the profile persists in `data/browser/<board>/`.
- The legacy auto-filler (`--url` / `--jobs-from-db` without `--plan`)
  still exists as a fallback, but the plan path is preferred: it is
  auditable (the plan is a reviewed artifact) and steered by real DOM
  evidence instead of heuristics.
- Screening questions with no truthful answer in `profile.json` are left
  blank and reported — never guessed, never invented.
- Every run is rate-limited (cap from the wizard) and sleeps between
  applications (default 45–90 s jitter) to keep volume human-like.

### 5. Report and close

Print: new jobs found, selected, prepared, submitted, failed (with
reasons), and the DB totals. Suggest archiving dead postings. Committing
the repo (README changes only) happens only when the owner asks.

## Adding a new job board (the "future boards" requirement)

1. Probe the board: public JSON API? RSS? Or browser-only?
2. Implement a small adapter in `scripts/job_search.py` (a function
   `search_<board>() -> list[dict]`: title, company, location, remote, url)
   or classify it `browser` if only the web UI exists.
3. Register it: `job_search.py --add-board "Name|adapter|https://url"`
   (goes into `boards` in the DB) and document it in
   `references/job-boards.md` with its access mode and quirks.
4. Never store credentials in the repo: sessions live in `data/browser/`
   (gitignored); cookies/profiles stay on this machine only.

## References

- `references/job-boards.md` — known boards, access modes, auth status,
  quirks, and what worked/what got throttled (update it after each run).
- `references/profile.example.json` — shape of the owner's answers file.
