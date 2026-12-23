# AGENTS.md

LaTeX résumé repo: five documents (EN short/full, ATS-native, ES short/full)
built with `make`. PDFs are build artifacts: `.gitignore` lists `*.pdf` and
**no PDF is tracked in git** — only the `.tex` sources are committed; the
README says the same (reconciled by the `update-readme` skill).

## Build

- `make` builds all PDFs (two `pdflatex -interaction=nonstopmode` passes per
  doc so hyperref settles). `make <file>.pdf` builds a single one. `make
  clean` removes intermediates only; `make distclean` also removes PDFs.
  Build before committing if any `.tex` changed.
- Extract PDF text with **pypdf** (`pip3/uv`), never `pdftotext` (not
  installed here).

## Hard constraints (owner decisions — do not undo)

- **Never fabricate** metrics, employers, dates, or certifications. Only the
  owner supplies numbers. Real metrics: 500M records/month, 99.99% uptime,
  ~100K USD AWS+Splunk savings, 50K users / 2K daily engagements (MPACT),
  team sizes 5/7/11/15, 4 AWS accounts / 4 environments / 10 services
  (Terraform). Verified 2026-12-07 (owner-supplied): 4 major COM components
  (SMTP/IMAP, COM+/CA Plex bridge, DirectX 2D histograms) at Applisys,
  team of 7; single-handed FoxPro→PHP 3 port serving ~1K users (OyM);
  team of 8 at Grupo TLI; UPC job board ~10K users / 1K peak monthly
  (Bit Zeppelin); ICTEC Orion radio system ~10K users (Armed Forces);
  El Comercio platforms ~100K combined users, 95% availability (Aureal).
  Note: "500 mil" means 500 thousand; the EDM figure is
  owner-corrected to 500 **million** (ES files say "500 millones").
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
- Scorer A hallucinates (e.g. claims "missing Education" on files that have
  it); cross-check every finding against the actual PDF before acting.
  Taleo pins ~58 for every layout; don't chase it.
- Known Scorer B traps: removing the Key Projects section drops it to 92;
  inline dates drop formatting 95→80. Both tested — current layout is the
  verified best (93/100). Scorer B experience_clarity is bound to its
  year-only date parser (63–87 across runs); month dates are rejected by
  the owner.
- Spanish readiness ceiling: CV es dropped 83→79 when the 2002–2006
  entries pushed word count past the engine's length check — by design;
  don't cut experience to please the length warning.
- moderncv header/footer artifact: ats-engine ("1 term or line is
  repeated…", contact line ×5–×11) and ats-xray ("Encabezado o pie
  repetido") flag the moderncv contact line repeating in extracted text
  on the four moderncv documents — a template extraction artifact, not a
  content bug; the ATS-native variant extracts it exactly once. Don't
  restructure the moderncv layout to silence it.
- Python scripts bootstrap deps lazily via uv (PEP 723); external engines
  (npm CLIs, HTTP scorer APIs) are reached through `npx -y`/HTTP by
  `score.py` itself — no manual installs.
- Federated run 2026-12-07 (ATS-native PDF, JD "Senior Python Backend
  Software Engineer"): Scorer B 93 ("Excellent", the verified target —
  reached with zero edits), ats-engine readiness 100/100 (34/34), Scorer A
  avg 69, local LoRA 51. Scorer A re-hallucinated "missing Education" on
  the ATS-native file — the EDUCATION section is verifiably present in the
  extracted PDF text; its other suggestions (keyword stuffing, Taleo
  variants) are noise.
- Federated run 2026-12-23 (all five PDFs, default JD): Scorer B 93/90/86
  (ats/short/full) — the short version moved 89→90 after an honest fix
  round; ats-engine readiness 100 (ats), 84 (short), 80 (full); ES docs
  steady at 79 readiness; Scorer A avg 73.5–76.8; local LoRA again 51–52
  on all five. Scorer A hallucinated "missing Education" on **all three**
  English files (verified present via pypdf) and a "truncated work
  entry" on the ATS-native file whose full sentence exists in the PDF —
  both noise. Fixes applied (mirrored in Spanish): the full version's 21
  first-person bullets rewritten to action-verb style (ats-engine
  first-person/weak-verb findings cleared; over-long bullets 12→4;
  readiness 79→80), and the Applisys single mega-bullet split into its
  three factual components in all four short/full variants (Scorer B
  experience_clarity 63→68 on the short version). Full version remains
  at its honest Scorer B ceiling (~86; experience_clarity bound to the
  year-only date parser).
- Docker ATS engines (added 2026-12-07): `ats-run-local` also drives two
  FLOSS MIT engines in containers via
  `.opencode/skills/ats-run-local/docker-compose.yml` — VeriWorkly
  ats-engine 0.22.0 (CLI in `docker/veriworkly/Dockerfile`) and OpenATS
  (SonnyAu/OpenATS @ 1831338, Next.js on 127.0.0.1:3111). Run
  `score_docker.py`; it validates against known datasets
  (`datasets/README.md`) first and aborts on failure. Verified baseline
  (default JD): Resume.ats 100/100 readiness (35/35 checks) + OpenATS
  100; ES docs scored with `--lang es`. Version pins in the compose file
  are deliberate — bump and re-validate.

## Skills & docs

- Five project skills: `ats-run` (HTTP/deterministic scoring, wizard-driven),
  `ats-run-local` (offline scoring: Docker engines — VeriWorkly ats-engine +
  OpenATS, validated against known datasets first — or the Mistral LoRA model
  on `mps`), `ats-run-main`
  (federates `ats-run` + `ats-run-local` into one preflight/scoring/fix
  loop — use it when scoring with every engine at once, instead of running
  the two skills' wizards back-to-back), `update-readme` (reconcile
  README's Documents table/page counts with rebuilt PDFs), and
  `find-jobs-and-apply` (job discovery + gated applications). Use them
  rather than reimplementing.
- Both `ats-run` and `ats-run-local` drive fixes through an **iterative
  findings wizard**: target score chosen up front, per-finding
  multiple-choice questions with free text, a dedicated wizard for any
  missing/inconsistent work-experience period (verified against the PDF
  first — the scorers hallucinate such findings), then rebuild + re-score
  rounds until the target score is reached or the findings are exhausted.
  Never fabricate: owner-supplied data only, per the hard constraints above.
- `ats-run-local` downloads a ~14 GB Mistral-7B base on first run and runs
  a community LoRA adapter on the Mac's `mps` device — experimental
  signal only; its scores never override the `ats-run` engine results,
  and Spanish CVs are outside its training distribution. Adapter trap:
  it was saved with PEFT 0.8.2 in a legacy key format that modern PEFT
  silently drops (runs the bare base model); `score_local.py` remaps
  and verifies the weights, and aborts if they fail to land. Its
  "findings" are one generic alignment paragraph (verified 2026-12-07,
  all five documents 51–52) — the wizard supplements them with its own
  JD-vs-PDF gap analysis.
- `find-jobs-and-apply` state lives in `.opencode/skills/find-jobs-and-apply/data/`
  (`db.json`, `profile.json`, `drafts/`, `settings.json`) — **gitignored and
  must never be committed** (real profile data). Same for `.playwright-mcp/`
  (browser session artifacts capture application pages).
- `harvest.py` walks only "Who is hiring?" HN threads via the HN Algolia
  API (the old filter was dead code and polluted `db.json` with
  job-seeker posts — fixed 2026-12-07; don't reintroduce bare-`re.match`
  title filters). Remote-board lanes (added 2026-12-23, `--remote` or
  individual `--remotive/--wwr/--django/--nodesk/--getonbrd/--remoteyeah/
  --remoteco`): Remotive JSON API, GetOnBoard search API (strict-AND
  full-text — query one keyword per request and merge), WWR/Django Job
  Board/NoDesk RSS, remoteyeah sitemap + SSR pages (sitemap keeps expired
  URLs that answer 410), remote.co via the Lightpanda render lane only
  (Akamai bot check — never bypass; needs `lightpanda serve` on :9222).
  LinkedIn/FlexJobs are not script-harvested. LinkedIn blocks anonymous
  access at the edge (HTTP 429 on both direct fetch and a fresh browser);
  searching it requires the owner's logged-in session; don't try to work
  around it.
- Beware `.get(key, "")` default values inside dedupe/matching logic:
  `upsert()`'s URL sets always contained `""`, so every upsert into a
  non-empty `db.json` silently returned False and nothing was registered
  (fixed 2026-12-23). When a harvest run reports "0 new" against hits,
  suspect dedupe before feed drift — verify with an empty temp `DB_PATH`.
- README page counts and score claims must match reality; update scores only
  after a second confirming run.

## CI / publishing (`.github/workflows/release.yml`)

- Runs on pushed tags (release attach, tag-only step) and
  `workflow_dispatch`. After the build, `publish-google-docs` publishes
  each PDF as a Google Docs document via `scripts/publish_google_docs.py`
  (pypdf text extraction → Docs API `documents.create` + `batchUpdate`
  insertText; the Docs API cannot convert PDFs).
- Auth is a 3-legged OAuth refresh token (secrets `GOOGLE_OAUTH_*`),
  minted once with `scripts/google_oauth_token.py` (PKCE, localhost:8080,
  `documents` scope only). Never print or commit those secrets.
- **Consumer-account constraint (verified 2026-12-08)**: service accounts
  on `gmail.com` projects cannot create Drive content (403 / "no storage
  quota"); shared drives are Workspace-only. OAuth delegation is the
  supported path. Consent screens in "Testing" issue 7-day refresh
  tokens — keep the app in production.
- **LinkedIn cannot be automated** for profile sections: Publications is
  editable only via the compliance-only Profile Edit API; the self-serve
  Profile API is read-only and `w_member_social` covers feed posts only.
  The "My Résumé" publication link is updated manually, pointing at
  `releases/latest/download/Jean-Pierre.Chauvel.Resume.pdf`.
- The GCP project also has a WIF pool/provider (`github-pool`/
  `github-provider`, scoped to `jpchauvel/resume`) and
  `iam.workloadIdentityUser` on `github-actions-sa@my-resume-517100` —
  currently unused by the workflow; deletable if not wanted.

## Git

- Commit/push **only when the owner asks**. Remote is
  `git@github.com:jpchauvel/resume.git`.
- Never commit `find-jobs-and-apply/data/`, `.playwright-mcp/`, or any
  file containing personal profile data.
