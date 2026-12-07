# Job Board Registry

Living document — the authoritative board list is the `boards` table in
`data/jobs.db` (gitignored), but record every board here too with its
quirks. Update after each run (throttling, dead boards, new adapters).

Verified 2026-12-06 with live probes from this machine.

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
