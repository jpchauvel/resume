---
name: Find Jobs and Apply
description: Search job boards for remote senior Python positions, keep a persistent database of boards/jobs/applications, and run assisted or semi-automated applications with browser auth handoff. Use when the user asks to find jobs, apply to postings, or add a new job board.
---

# Find Jobs and Apply

Search job boards for **remote Senior Python Software Engineer** openings,
track everything in a persistent SQLite database, and apply with the
repository's résumé versions. Two hard rules above everything else:

1. **Never fabricate** any answer in an application (years of experience,
   salary, screening questions, certifications). Real data only — from the
   owner's `profile.json` or by asking the owner.
2. **Bot-hostile boards carry real risk.** Automating LinkedIn (and similar)
   violates their ToS and can get the account restricted or banned. The
   skill is built for low volume, human-in-the-loop review, and honest
   answers — the owner accepted the ToS risk when asking for this. Never
   disable the rate caps, and never auto-submit without the owner's
   explicit batch approval.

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

## Workflow

### 1. Preflight wizard (always)

Ask in one batch (`question` tool):

1. **Résumé versions** — which of the five to use for which board/language
   (EN boards get EN versions, Spanish/LatAm boards may want ES versions).
2. **Boards** — which to search this run (show `data/jobs.db` board table
   plus `references/job-boards.md`).
3. **Volume cap** — max applications this run (default **10**; hard cap 25).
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
select which ones to apply to. Never apply to a job the owner has not
seen and selected.

### 4. Apply (auth handoff when required)

```bash
# One-time per auth-walled board: browser auth handoff
python3 .opencode/skills/find-jobs-and-apply/scripts/apply_browser.py \
    --board linkedin --login           # opens a real browser window; owner logs in;
                                       # script waits for the session cookie, then saves profile

# Then apply to approved jobs
python3 .../apply_browser.py --board linkedin --jobs-from-db --cap 10
```

- First run for an auth-walled board **pauses exactly as the owner asked**:
  the script opens a visible browser at the board's login URL and waits
  (default 5 min) for the session cookie; the owner logs in once, the
  profile persists in `data/browser/<board>/` (gitignored), and later runs
  reuse it. Report the login URL to the owner and wait.
- For each job the script: opens the posting, detects the apply flow
  (Easy Apply modal, Greenhouse/Lever form), fills fields from
  `profile.json`, uploads the chosen résumé PDF, **screenshots the filled
  form**, and:
  - *prepare-only mode*: leaves the final submit to the owner, records
    `status=prepared`, prints the URL.
  - *submit-approved mode*: clicks submit, records `status=submitted`
    (or `failed` with the reason), then moves on.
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
