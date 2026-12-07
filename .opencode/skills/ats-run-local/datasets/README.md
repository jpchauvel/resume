# Known datasets

Small, factual inputs with known expected behavior, used to validate the two
Docker ATS engines **before** they score the résumé PDFs. A validation run
(`score_docker.py --validate`) must pass on these before any real score is
trusted.

## VeriWorkly ats-engine (MIT)

- `veriworkly-sample-resume.md` + `veriworkly-sample-job.txt` — the sample
  resume and job posting shipped in the upstream repository
  (`action/test/` in [VeriWorkly/ats-engine](https://github.com/VeriWorkly/ats-engine),
  MIT, engine 0.22.0). The engine's own CI scores this pair; the runner checks
  that the container reproduces a parse with a readiness score in 0–100, a job
  match score, recovered name "Priya Raman", and no integrity penalties.

## OpenATS (SonnyAu/OpenATS, MIT)

OpenATS scores a resume by the fraction of a job description's *known
technical keywords* (a fixed ~100-term list) that appear in the resume text —
fully deterministic, so exact scores are known in advance:

- `openats-selftest-jd.txt` — a Python backend job description whose
  technical terms (python, django, flask, postgresql, redis, aws, lambda, s3,
  terraform, docker, kubernetes, rest, api, microservices, ci, cd, agile,
  scrum, git) all belong to the engine's keyword list.
- `openats-selftest-resume-full.txt` — an accountant-free backend resume that
  contains **every** keyword above → expected score **100**.
- `openats-selftest-resume-empty.txt` — an accountant resume with **no**
  technical keyword → expected score **0**.

Both OpenATS fixtures are synthetic (placeholder names, example.com emails)
and live only in this directory. OpenATS reads plain text; PDFs are converted
with pypdf before upload. The keyword list is English-only — Spanish CVs will
score low by design; never "fix" the Spanish documents to please it.
