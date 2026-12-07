#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf>=4.0"]
# ///
"""Docker-based ATS scoring with two FLOSS, MIT-licensed engines.

Scores the résumé PDFs with:

  - VeriWorkly ats-engine (@veriworkly/ats-engine 0.22.0, MIT) — the CLI runs
    in a container built from .opencode/skills/ats-run-local/docker/veriworkly/
  - OpenATS (SonnyAu/OpenATS @ 1831338, MIT) — the Next.js resume scanner runs
    as a service on 127.0.0.1:3111 and scores keyword match against a job
    description via POST /api/analyze (text resumes; PDFs are converted here
    with pypdf first).

Both are driven by .opencode/skills/ats-run-local/docker-compose.yml — no
host installs beyond Docker. Before scoring anything real, the engines are
validated against the known datasets in .opencode/skills/ats-run-local/datasets/
(see datasets/README.md): OpenATS must score 100/0 on the full/empty
self-test resumes, and VeriWorkly must parse its own sample resume
("Priya Raman") with a readiness score. A failed validation aborts the run —
never report scores from a misbehaving engine.

Usage (run from the repository root):
    python3 .opencode/skills/ats-run-local/scripts/score_docker.py           # all PDFs
    python3 .../score_docker.py Jean-Pierre.Chauvel.Resume.ats.pdf           # one PDF
    python3 .../score_docker.py --validate                                   # known datasets only
    python3 .../score_docker.py --jd posting.txt                             # real posting

Without `--jd` a generic senior Python backend job description is used —
the same default as score_local.py, so results are comparable across
the two local runners.

Output: one table row per résumé (VeriWorkly readiness + job match,
OpenATS keyword score). Raw JSON under /tmp/ats-run-docker/.
"""

import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
import uuid
import urllib.error
import urllib.request

DEFAULT_JD = """Job Title: Senior Python Backend Software Engineer

We are looking for a Senior Python Software Engineer with 7+ years of
experience designing and delivering enterprise backend solutions on
high-traffic cloud platforms. Requirements: expert Python (Django,
Flask, SQLAlchemy, asyncio, Celery), advanced PostgreSQL, AWS
(Lambda, ECS/EKS, RDS), Docker, Terraform, CI/CD (CircleCI/Jenkins),
TDD with high test coverage, REST APIs, microservices, and agile
practices (Scrum, XP). Experience leading teams of engineers and
communicating with non-technical stakeholders is required."""

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPOSE_FILE = os.path.join(SKILL_DIR, "docker-compose.yml")
DATASETS = os.path.join(SKILL_DIR, "datasets")
RUN_DIR = os.environ.setdefault("RUN_DIR", "/tmp/ats-run-docker")
OPENATS_URL = "http://127.0.0.1:3111"
COMPOSE = ["docker", "compose", "-f", COMPOSE_FILE]

PREFIX = "ats-run-docker"


def compose(*args, check=True):
    return subprocess.run([*COMPOSE, *args], capture_output=True,
                          text=True, check=check)


def bootstrap_pypdf():
    """Re-exec under `uv run` when pypdf is missing (same trick as score_local.py)."""
    try:
        import pypdf  # noqa: F401
        return
    except ImportError:
        pass
    uv = os.path.expanduser("~/.local/bin/uv") if not shutil_which("uv") else shutil_which("uv")
    if not uv or not os.path.exists(uv):
        sys.exit(f"{PREFIX}: pypdf missing and uv not found — `pip3 install pypdf` and re-run.")
    print(f"{PREFIX}: installing pypdf with uv (one-time)...", file=sys.stderr)
    os.execvp(uv, [uv, "run", "--quiet", __file__, *sys.argv[1:]])


def shutil_which(name):
    return subprocess.run(["which", name], capture_output=True,
                          text=True).stdout.strip() or None


def pdf_text(path):
    from pypdf import PdfReader
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def label_for(path):
    base = os.path.basename(path)
    return (base.replace("Jean-Pierre.Chauvel.", "")
                .replace(".pdf", "")
                .replace(".español", " es").replace("español", "es"))


def is_spanish(path):
    return "español" in os.path.basename(path)


def container_path(path):
    """Map a host path to its mount inside the veriworkly container."""
    path = os.path.abspath(path)
    if path.startswith(DATASETS):
        return "/datasets/" + os.path.relpath(path, DATASETS)
    repo_root = os.path.dirname(os.path.dirname(SKILL_DIR))  # repo root
    if path.startswith(repo_root + os.sep):
        return "/work/resume/" + os.path.relpath(path, repo_root)
    # outside the repo: copy into the writable run dir, mounted at /run
    local = os.path.join(RUN_DIR, "resume-" + uuid.uuid4().hex[:8] + os.path.splitext(path)[1])
    with open(path, "rb") as src, open(local, "wb") as dst:
        dst.write(src.read())
    return "/run/" + os.path.basename(local)


def veriworkly_check(resume_path, jd_container_path, lang=None):
    """Run the VeriWorkly CLI in its container; return the parsed JSON report."""
    args = ["run", "--rm", "--no-deps", "veriworkly-ats-engine", "check",
            container_path(resume_path), "--job", jd_container_path, "--json"]
    if lang:
        args += ["--lang", lang]
    proc = compose(*args)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        sys.exit(f"{PREFIX}: veriworkly returned non-JSON output:\n{proc.stdout[:500]}\n{proc.stderr[:500]}")


def ensure_openats():
    """Start the OpenATS container and wait until it serves requests."""
    try:
        with urllib.request.urlopen(OPENATS_URL + "/", timeout=2) as resp:
            if resp.status == 200:
                return
    except (urllib.error.URLError, OSError):
        pass
    print(f"{PREFIX}: starting the OpenATS container...", file=sys.stderr)
    compose("up", "-d", "openats")
    deadline = time.time() + 180
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(OPENATS_URL + "/", timeout=2) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(2)
    sys.exit(f"{PREFIX}: OpenATS did not come up on {OPENATS_URL} — check "
             "`docker compose -f .opencode/skills/ats-run-local/docker-compose.yml logs openats`.")


def openats_analyze(resume_text, jd_text, tag):
    """POST a text resume + JD to OpenATS /api/analyze; return parsed JSON."""
    boundary = "----atsrundocker" + uuid.uuid4().hex
    payload = b""
    payload += (f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="resume"; '
                f'filename="{tag}.txt"\r\n'
                f"Content-Type: text/plain\r\n\r\n").encode() + resume_text.encode() + b"\r\n"
    payload += (f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="jobDescription"\r\n\r\n'
                ).encode() + jd_text.encode() + b"\r\n"
    payload += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        OPENATS_URL + "/api/analyze", data=payload, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def write_jd_file(jd_text):
    os.makedirs(RUN_DIR, exist_ok=True)
    path = os.path.join(RUN_DIR, "jd.txt")
    with open(path, "w") as f:
        f.write(jd_text)
    return path


def validate():
    """Factual self-tests on the known datasets. Returns True when all pass."""
    ok = True

    print(f"{PREFIX}: validating against known datasets "
          f"(.opencode/skills/ats-run-local/datasets/)...", file=sys.stderr)

    # --- OpenATS: deterministic keyword matcher, exact expected scores -------
    # The self-tests are scored against datasets/openats-selftest-jd.txt —
    # their expected 100/0 only holds for that specific pairing.
    ensure_openats()
    with open(os.path.join(DATASETS, "openats-selftest-jd.txt")) as f:
        selftest_jd = f.read()
    cases = [
        ("openats-selftest-resume-full", 100),
        ("openats-selftest-resume-empty", 0),
    ]
    for name, expected in cases:
        with open(os.path.join(DATASETS, name + ".txt")) as f:
            text = f.read()
        report = openats_analyze(text, selftest_jd, name)
        score = report.get("overallScore")
        good = score == expected
        ok &= good
        print(f"  OpenATS    {name:<34} score={score} expected={expected} "
              f"{'OK' if good else 'FAIL'}", file=sys.stderr)
        with open(os.path.join(RUN_DIR, f"validate-{name}.json"), "w") as f:
            json.dump(report, f, indent=1)

    # --- VeriWorkly: its own sample resume must parse and score -------------
    report = veriworkly_check(os.path.join(DATASETS, "veriworkly-sample-resume.md"),
                              "/datasets/veriworkly-sample-job.txt")
    name = (report.get("parsed") or {}).get("name")
    readiness = report.get("readinessScore")
    good = name == "Priya Raman" and isinstance(readiness, int) and 0 <= readiness <= 100
    ok &= good
    print(f"  VeriWorkly {'veriworkly-sample-resume':<34} parsed={name!r} "
          f"readiness={readiness} {'OK' if good else 'FAIL'}", file=sys.stderr)
    with open(os.path.join(RUN_DIR, "validate-veriworkly-sample.json"), "w") as f:
        json.dump(report, f, indent=1)

    if not ok:
        sys.exit(f"{PREFIX}: validation FAILED — not scoring résumés with a "
                 "misbehaving engine. Inspect " + RUN_DIR)
    print(f"{PREFIX}: validation passed.", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("pdfs", nargs="*", help="resume PDFs (default: all in repo root)")
    ap.add_argument("--jd", help="job description: a file path or literal text")
    ap.add_argument("--validate", action="store_true",
                    help="run the known-dataset validation only")
    ap.add_argument("--no-validate", action="store_true",
                    help="skip the known-dataset validation before scoring")
    args = ap.parse_args()

    bootstrap_pypdf()
    os.makedirs(RUN_DIR, exist_ok=True)

    jd_text = (open(args.jd).read() if os.path.exists(args.jd) else args.jd) \
        if args.jd else DEFAULT_JD
    write_jd_file(jd_text)

    validate()
    if args.validate:
        return

    pdfs = args.pdfs or sorted(glob.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"{PREFIX}: no PDFs found — run `make` first.")

    ensure_openats()
    rows = []
    for pdf in pdfs:
        label = label_for(pdf)
        lang = "es" if is_spanish(pdf) else None

        vw = veriworkly_check(pdf, "/run/jd.txt", lang=lang)
        with open(os.path.join(RUN_DIR, f"{PREFIX}-{label}-veriworkly.json"), "w") as f:
            json.dump(vw, f, indent=1)

        text = pdf_text(pdf)
        oa = openats_analyze(text, jd_text, label)
        with open(os.path.join(RUN_DIR, f"{PREFIX}-{label}-openats.json"), "w") as f:
            json.dump(oa, f, indent=1)

        rows.append((label, vw, oa))
        print(f"{PREFIX}: scored {label} (veriworkly {vw.get('readinessScore')}, "
              f"openats {oa.get('overallScore')})", file=sys.stderr)

    print(f"\nDOCKER ATS SCORES  (VeriWorkly ats-engine 0.22.0 + OpenATS "
          f"SonnyAu@1831338, docker)")
    print(f"job description: {'--jd' if args.jd else 'default senior Python backend'}"
          + ("  [es files scored with --lang es]" if any(is_spanish(p) for p in pdfs) else ""))
    print("─" * 78)
    print(f'{"Resume":<16}{"VW ready":>9}{"VW match":>10}{"VW checks":>11}'
          f'{"OpenATS":>9}')
    print("─" * 78)
    for label, vw, oa in rows:
        ready = vw.get("readinessScore")
        match = vw.get("jobMatchScore")
        checks = f"{vw.get('checksPassed')}/{vw.get('checksTotal')}"
        print(f"{label:<16}{ready!s:>9}{match!s:>10}{checks:>11}"
              f"{oa.get('overallScore')!s:>9}")
    print("─" * 78)
    print(f"Raw JSON: {RUN_DIR}/")
    print("Caveats: OpenATS is an English keyword-match engine (Spanish CVs score")
    print("low by design — do not fix the Spanish documents for it). VeriWorkly job")
    print("match is keyword-based; its readiness score is the deterministic rubric.")


if __name__ == "__main__":
    main()
