# Job Board Registry

Living document — the authoritative board list is the `boards` table in
`data/jobs.db` (gitignored), but record every board here too with its
quirks. Update after each run (throttling, dead boards, new adapters).

Verified 2026-12-06 with live probes from this machine.

## Target profile

Remote **Senior Python Backend Engineer with LLM/RAG/AI**. Filter: remote
AND senior/staff/lead/principal AND python AND backend AND AI-keyword —
all required.

## Discovery — open ATS job APIs (verified live)

| ATS | Endpoint | Verified boards (open jobs) |
|---|---|---|
| Ashby | `api.ashbyhq.com/posting-api/job-board/{slug}` | perplexity (143), cerebras (111), cohere (112), fireworks (104), elevenlabs (95), modal (54) |
| Greenhouse | `boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` | databricks (846), anthropic (666), togetherai (82) |
| Workable | `apply.workable.com/api/v1/widget/accounts/{slug}?details=true` | huggingface (9) |
| Lever | `api.lever.co/v0/postings/{slug}?mode=json` | — |
| Recruitee | `{slug}.recruitee.com/api/offers/` (trailing slash!) | — |
| SmartRecruiters | `api.smartrecruiters.com/v1/companies/{slug}/postings` | BoschGroup (pages, 100/req) |

Misses probed (404): openai-Ashby (200 but 0 listed), anthropic-Ashby,
mistralai (Ashby/Lever), groq, xai, deepseek, together-Ashby,
modallabs, fireworks-Greenhouse, cohere-Greenhouse. OpenAI uses Workday.

## Apply-via-API ceiling — the honest finding (verified live)

**No major ATS allows unauthenticated programmatic application
submission.** Probed 2026-12-06:

- Greenhouse `POST boards-api.greenhouse.io/v1/boards/{t}/jobs/{id}` —
  official docs require Basic Auth with an org-level Job Board API key;
  the modern board renderer also mints a reCAPTCHA token in-browser.
- Ashby `applicationForm.submit` — requires `candidatesWrite` permission
  (org API key). The public form is browser-only.
- SmartRecruiters Apply API `POST /postings/{uuid}/candidates` — live
  probe: **401 "Authentication data missing"** without a partner token.
- Lever — postings API needs a company key; hosted form is client-side.

→ Submission stays with `apply_browser.py` (visible browser, frame-aware
form filling, proven end-to-end with real submissions on Greenhouse-
and Ashby-backed boards). If an org ever grants an API key, add an
`apply_api.py` adapter — the DB schema already records the channel.

## Public JSON APIs — searched directly by `scripts/job_search.py`

| Board | Endpoint | Notes / quirks |
|---|---|---|
| RemoteOK | `https://remoteok.com/api` | Remote-only by construction. First JSON element is site metadata — skip it. Requires a browser-y User-Agent. |
| Remotive | `https://remotive.com/api/remote-jobs?search=python&limit=50` | `candidate_required_location` is the location field; all remote. |
| Arbeitsnow | `https://www.arbeitnow.com/api/job-board-api` | 300 jobs/page, pagination via `meta.url`. Mix of DE + remote. |
| Greenhouse (any company) | `https://boards-api.greenhouse.io/v1/boards/<token>/jobs?content=true` | Register with the company board URL; adapter extracts the token. |
| Lever (any company) | `https://api.lever.co/v0/postings/<handle>?mode=json` | Same idea; `workplaceType` may carry `remote`. |

## Browser-auth boards — no public API; use `scripts/apply_browser.py --login`

| Board | Login URL | Quirks |
|---|---|---|
| LinkedIn | `https://www.linkedin.com/login` | Guest job-search endpoint returns **429** unauthenticated (tested). Easy Apply lives in a modal; weekly apply quotas apply on the account. ToS risk — low volume only, never remove the rate caps. |
| GetOnBoard | `https://www.getonboard.dev/es/users/sign_in` | LatAm-focused (Chile/Peru/Mexico heavy, good for ES versions). Probed: no public JSON (connection reset). Search is server-rendered — browser flow. |

## Known boards not yet integrated

- **Indeed** — aggressive bot detection (Cloudflare), no public API. Only
  viable through the browser flow, and fragile. Try last.
- **Wellfound (AngelList Talent)** — requires account; API is private.
- **WeWorkRemotely** — RSS feeds per category exist
  (`https://weworkremotely.com/categories/remote-programming-jobs.rss`);
  good future adapter candidate (RSS, no auth).
- **Hacker News Who's Hiring** — monthly Ask HN thread; text scraping,
  no API. Good candidate for a monthly script.

## Adapter conventions

Each adapter is `search_<name>(keywords, base_url) -> list[dict]` with keys
`title, company, location, url, remote (0/1), snippet`. Register the board
with `job_search.py --add-board "Name|adapter|url"`; unknown adapters are
reported as errors, never silently skipped. Filter before insert:
remote + senior/staff/lead/principal + python, `match_score >= 60`
(remote 40 + seniority 30 + python 30).
