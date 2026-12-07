# Scorer APIs

Two free, public, unauthenticated HTTP APIs. Both are somewhat noisy and
LLM-based; never treat a single run as ground truth — re-run to confirm
before acting on a score change.

## Scorer A — `ats-screener.vercel.app` (text-based, LLM)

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

## Scorer B — `resume-ats-mu.vercel.app` (PDF multipart)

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
  dictionaries (this is why Spanish PDFs cap at ~55)
- `suggestions`: `[{category, title, description, priority, examples}]`
- `experience`: `{positions: [...], total_years}` — its date parser is
  quirky: right-aligned dates score better but parse as `total_years: 0`;
  month-level dates parse (positions/years appear) yet *lower*
  `experience_clarity`. Owner chose right-aligned year-only dates.

## Operating rules learned the hard way

1. Pause ~2s between API calls; timeouts at 180s.
2. Extract PDF text with pypdf, not pdftotext (not installed here).
3. A score is only "real" once reproduced on a second run.
4. Never add keywords or metrics that aren't true (see SKILL.md policy).
