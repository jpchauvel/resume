# Scorer APIs and Engines

Two public HTTP scorers (English) plus two local open-source engines with
dedicated Spanish support. All are somewhat noisy or rubric-based; never
treat a single run as ground truth — re-run to confirm before acting on a
score change.

## Language routing (implemented in `scripts/score.py`)

| Version | Engines |
|---------|---------|
| English (`Resume*`) | Scorer A + Scorer B (HTTP) + VeriWorkly ats-engine (`en`) |
| Spanish (`CV.español*`) | **VeriWorkly ats-engine (`--lang es`)** + **ats-resume-xray (`--language es`)** — Scorer A/B are skipped: their keyword dictionaries are English-only, so Spanish results there are noise by construction |

## Scorer A — `ats-screener.vercel.app` (text-based, LLM, English)

```
POST https://ats-screener.vercel.app/api/analyze
Content-Type: application/json

{"mode": "full-score", "resumeText": "<full extracted text>"}
```

Response: `{"results": [{"system": "Workday Recruiting", "overallScore": 74,
"suggestions": [...]}, ...]}` — one entry per simulated ATS
(Workday, Taleo, iCIMS, Greenhouse, Lever, SAP/SuccessFactors, Oracle…).

Notes:
- LLM-generated: the same input can score ±3 points between runs, and it
  hallucinates findings (e.g. "Education missing" on resumes with a parsed
  Education section). Verify claims against the actual document.
- `suggestions` shape varies (`summary`, `title`, `description` fields);
  `scripts/score.py` harvests them defensively.

## Scorer B — `resume-ats-mu.vercel.app` (PDF multipart, English)

```
POST https://resume-ats-mu.vercel.app/api/analyze
Content-Type: multipart/form-data; boundary=<uuid>

--<uuid>
Content-Disposition: form-data; name="file"; filename="x.pdf"
Content-Type: application/pdf

<raw pdf bytes>
--<uuid>--
```

Response highlights:
- `ats_score` (0–100) + `score_category` (e.g. "Excellent")
- `score_breakdown`: `{keyword_relevance, section_completeness,
  formatting_score, skill_relevance, experience_clarity, project_impact}`
- `keywords_analysis`: `{found, missing, recommended}` — English-only
  dictionaries (this is exactly why Spanish PDFs are routed away from it)
- `suggestions`: `[{category, title, description, priority, examples}]`
- `experience`: `{positions: [...], total_years}` — its date parser is
  quirky: right-aligned dates score better but parse as `total_years: 0`;
  month-level dates parse (positions/years appear) yet *lower*
  `experience_clarity`. Owner chose right-aligned year-only dates.

## VeriWorkly ats-engine — local CLI (MIT, deterministic, es/en)

- Package: `@veriworkly/ats-engine` (npm) — https://github.com/VeriWorkly/ats-engine
- Run: `npx -y -p @veriworkly/ats-engine -p pdf-parse@2 -p pdfjs-dist@5.4.296 -p mammoth ats-engine check <pdf> --json [--lang es]`
- Deterministic published rubric (no network calls, no account): readiness
  0–100 across parse/contact/structure/content/format/writing minus
  integrity penalties; every failed check carries severity, evidence, fix.
- Spanish support: reads Spanish resumes natively (es locale pack) and
  applies Spanish/LatAm region conventions (ES, MX, AR, CO, CL…).
  English-only writing-style rules are skipped for non-English resumes.
- Report fields used by score.py: `readinessScore`, `checksPassed`,
  `failedChecks[{severity, evidence, fix}]`, `parsed.roles`,
  `parsed.spokenLanguages`, `locale`.
- Requires Node 22.12+ (present on this machine).

## ats-resume-xray — local CLI (MIT, Spanish rule engine)

- Source: https://github.com/volodymyr-holovan/ats-resume-xray
- Run: `uvx --from git+https://github.com/volodymyr-holovan/ats-resume-xray atsxray <pdf> --report --language es`
- Shows the raw text a parser extracts, then applies documented
  resume-parsing failure rules, reported in Spanish (`[RIESGO ALTO]…`,
  with evidence and source citations).
- Spanish UI and Spanish section headings supported; interface language
  and CV language are independent.
- **Known upstream bug**: `--score` crashes (TypeError in i18n formatting,
  Python 3.13+). Use `--report` mode only until fixed upstream.
- **Real find on this repo**: flags the moderncv repeated footer
  ("Lima, Perú / email / tel" on every page) as a header/footer discard
  risk — the other scorers never caught this.

## Popular English free ATS checkers (manual, not scriptable)

These are the five most popular free English ATS/scoring services. All are
account-walled or browser-interactive web apps — no public, unauthenticated
API — so they are documented here as complementary manual checks, not wired
into `score.py`:

| Tool | URL | Free tier |
|------|-----|-----------|
| Jobscan | https://www.jobscan.co | 5 resume scans/month, resume-vs-JD match rate |
| Resume Worded | https://resumeworded.com | Free Score My Resume + top issues |
| Enhancv | https://enhancv.com | Free ATS compatibility check, no signup |
| Teal | https://www.tealhq.com | Free resume analysis + top-5 keyword insights |
| Rezi | https://www.rezi.ai | Free ATS score with free account |

## Operating rules learned the hard way

1. Pause ~2s between HTTP API calls; timeouts at 180s (300s for local CLIs).
2. Extract PDF text with pypdf, not pdftotext (not installed here).
3. A score is only "real" once reproduced on a second run.
4. Never add keywords or metrics that aren't true (see SKILL.md policy).
5. Spanish versions are judged by ats-engine + atsxray only — never
   "fix" them to please English-only dictionaries.
