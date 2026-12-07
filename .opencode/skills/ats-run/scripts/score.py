#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "pypdf>=4.0",
# ]
# ///
"""Score resume PDFs against ATS scoring engines, with language routing.

English versions run through the two public HTTP scorers:
  Scorer A (text, LLM):  POST JSON {"mode": "full-score", "resumeText": ...}
                         -> https://ats-screener.vercel.app/api/analyze
  Scorer B (PDF):        POST multipart file=<pdf>
                         -> https://resume-ats-mu.vercel.app/api/analyze

Spanish versions are routed to Spanish-dedicated engines (the HTTP
scorers use English-only keyword dictionaries and are meaningless for
Spanish):
  VeriWorkly ats-engine  (MIT, local npm CLI, Spanish locale pack,
                          deterministic rubric, `--lang es`)
  ats-resume-xray        (MIT, local Python CLI via uvx, rule-engine
                          report in Spanish, `--language es`)

VeriWorkly ats-engine also runs on the English versions as a
deterministic third opinion.

Usage (run from the repository root):
    python3 .opencode/skills/ats-run/scripts/score.py                     # all PDFs
    python3 .opencode/skills/ats-run/scripts/score.py path/to/one.pdf     # specific PDFs

Output: a formatted score table per resume version, followed by every
finding, grouped by resume. Raw JSON + extracted text under /tmp/ats-run/.

Dependencies are provisioned lazily with uv (PEP 723 metadata above):
if pypdf is missing the script re-executes itself under `uv run`,
bootstrapping uv first if needed. The external engines run through
`npx -y` (Node) and `uvx` (Python) with no manual installs.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid

# --- lazy dependency bootstrap (uv) ---------------------------------------


def _bootstrap_dependencies():
    """Re-exec under `uv run` (installing uv first if needed) when pypdf is absent."""
    try:
        import pypdf  # noqa: F401
        return
    except ImportError:
        pass

    uv = shutil.which("uv")
    if not uv:
        print("ats-run: uv not found — bootstrapping uv (one-time, user-local)...",
              file=sys.stderr)
        installer = "https://astral.sh/uv/install.sh"
        subprocess.run(f"curl -LsSf {installer} | sh", shell=True, check=True)
        uv = os.path.expanduser("~/.local/bin/uv")
        if not os.path.exists(uv):
            uv = shutil.which("uv")
        if not uv:
            sys.exit("ats-run: could not bootstrap uv; install it and re-run.")

    print("ats-run: installing dependencies with uv (one-time, local)...",
          file=sys.stderr)
    os.execvp(uv, [uv, "run", "--quiet", __file__, *sys.argv[1:]])


_bootstrap_dependencies()

from pypdf import PdfReader  # noqa: E402

SCORER_A_URL = "https://ats-screener.vercel.app/api/analyze"
SCORER_B_URL = "https://resume-ats-mu.vercel.app/api/analyze"
OUT_DIR = "/tmp/ats-run"
REQUEST_TIMEOUT = 180
PAUSE_BETWEEN_CALLS = 2  # be polite to the free APIs
ENGINE_TIMEOUT = 300
ATSXRAY_CMD = ["uvx", "--from",
               "git+https://github.com/volodymyr-holovan/ats-resume-xray",
               "atsxray"]
ATS_ENGINE_CMD = ["npx", "-y",
                  "-p", "@veriworkly/ats-engine",
                  "-p", "pdf-parse@2",
                  "-p", "pdfjs-dist@5.4.296",
                  "-p", "mammoth",
                  "ats-engine", "check"]


def label_for(pdf_path):
    base = os.path.basename(pdf_path)
    base = base.replace("Jean-Pierre.Chauvel.", "").replace(".pdf", "")
    return base.replace(".español", " es").replace("español", "es")


def is_spanish(pdf_path):
    name = os.path.basename(pdf_path)
    return "español" in name or "espanol" in name


# --- Scorer A (HTTP, English) ----------------------------------------------


def score_a(text):
    payload = json.dumps({"mode": "full-score", "resumeText": text}).encode()
    req = urllib.request.Request(
        SCORER_A_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as r:
        return json.load(r)


# --- Scorer B (HTTP, English) ----------------------------------------------


def score_b(pdf_path):
    boundary = uuid.uuid4().hex
    with open(pdf_path, "rb") as f:
        data = f.read()
    body = (
        f"--{boundary}\r\n"
        f"Content-Disposition: form-data; name=\"file\"; filename=\"{os.path.basename(pdf_path)}\"\r\n"
        f"Content-Type: application/pdf\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        SCORER_B_URL, data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as r:
        return json.load(r)


# --- VeriWorkly ats-engine (local CLI, es/en locale packs) ------------------


def run_ats_engine(pdf_path, spanish):
    lang = ["--lang", "es"] if spanish else []
    cmd = ATS_ENGINE_CMD + [pdf_path, "--json"] + lang
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=ENGINE_TIMEOUT)
    report = json.loads(proc.stdout)
    findings = []
    for fc in report.get("failedChecks", []):
        findings.append(f"[{fc.get('severity', '?')}] {fc.get('evidence', '')[:160]}")
    parsed = report.get("parsed", {})
    n_roles = len(parsed.get("roles") or [])
    findings.insert(0, f"Parsed: {n_roles} roles, "
                       f"languages={parsed.get('spokenLanguages') or '—'}")
    return (report.get("readinessScore"), report.get("checksPassed"),
            report.get("checksTotal"), findings)


# --- ats-resume-xray (local CLI, Spanish rule engine) -----------------------


def run_atsxray(pdf_path):
    cmd = ATSXRAY_CMD + [pdf_path, "--report", "--language", "es"]
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          timeout=ENGINE_TIMEOUT)
    out = proc.stdout
    findings = []
    for m in re.finditer(r"\[(RIESGO [A-Z]+)\]\s*(.+)", out):
        findings.append(f"[{m.group(1)}] {m.group(2).strip()[:160]}")
    if not findings and proc.returncode != 0:
        findings.append(f"ERROR: {proc.stderr.strip()[:200]}")
    return findings


def harvest_suggestions(obj, out, depth=0):
    """Recursively pull human-readable suggestion strings out of any shape."""
    if depth > 6:
        return
    if isinstance(obj, dict):
        text_bits = []
        for key in ("summary", "title", "description", "issue", "recommendation"):
            val = obj.get(key)
            if isinstance(val, str) and len(val) > 20:
                text_bits.append(val)
        if text_bits:
            out.append(" — ".join(text_bits))
        for val in obj.values():
            harvest_suggestions(val, out, depth + 1)
    elif isinstance(obj, list):
        for item in obj:
            harvest_suggestions(item, out, depth + 1)


def main():
    repo = os.getcwd()
    if len(sys.argv) > 1:
        pdfs = sys.argv[1:]
    else:
        pdfs = sorted(
            os.path.join(repo, f) for f in os.listdir(repo)
            if f.endswith(".pdf") and f.startswith("Jean-Pierre")
        )
    if not pdfs:
        sys.exit("No resume PDFs found.")
    os.makedirs(OUT_DIR, exist_ok=True)

    rows = []      # (label, a_summary, b_summary, engine_summary, xray_summary)
    findings = []  # (label, [(source, text)])

    for i, pdf in enumerate(pdfs):
        if not os.path.exists(pdf):
            print(f"!! skipping missing file: {pdf}", file=sys.stderr)
            continue
        label = label_for(pdf)
        spanish = is_spanish(pdf)
        print(f"\n=== {label} ({'Spanish routing' if spanish else 'English routing'}) ===",
              flush=True)
        sugg = []

        # Scorer A: extract text first (English files only)
        a_summary = "n/a (es)"
        if not spanish:
            try:
                reader = PdfReader(pdf)
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
                with open(os.path.join(OUT_DIR, label.replace(" ", "_") + ".txt"), "w") as f:
                    f.write(text)
                data_a = score_a(text)
                with open(os.path.join(OUT_DIR, f"scorerA_{label.replace(' ', '_')}.json"), "w") as f:
                    json.dump(data_a, f, indent=1)
                systems = data_a.get("results", [])
                scores = " · ".join(
                    f"{r.get('system', '?').split()[0]} {r.get('overallScore', '?')}"
                    for r in systems
                )
                avg = (sum(r.get("overallScore", 0) for r in systems) / len(systems)
                       if systems else 0)
                a_summary = f"avg {avg:.0f}  [{scores}]"
                a_sugg = []
                harvest_suggestions(data_a, a_sugg)
                sugg.extend(("Scorer A", s) for s in a_sugg)
            except Exception as exc:  # noqa: BLE001
                a_summary = f"ERROR: {exc}"
            time.sleep(PAUSE_BETWEEN_CALLS)

        # Scorer B (English files only — English-only keyword dictionaries)
        b_summary = "n/a (es)"
        if not spanish:
            try:
                data_b = score_b(pdf)
                with open(os.path.join(OUT_DIR, f"scorerB_{label.replace(' ', '_')}.json"), "w") as f:
                    json.dump(data_b, f, indent=1)
                breakdown = data_b.get("score_breakdown") or {}
                bd = " · ".join(f"{k.split('_')[0]} {v}" for k, v in breakdown.items())
                b_summary = f"{data_b.get('ats_score', '?')} {data_b.get('score_category', '')}  [{bd}]"
                ka = data_b.get("keywords_analysis") or {}
                if ka.get("missing"):
                    sugg.append(("Scorer B", f"Missing keywords: {', '.join(ka['missing'])}"))
                more = []
                harvest_suggestions(data_b.get("suggestions"), more)
                sugg.extend(("Scorer B", s) for s in more)
            except Exception as exc:  # noqa: BLE001
                b_summary = f"ERROR: {exc}"
            time.sleep(PAUSE_BETWEEN_CALLS)

        # VeriWorkly ats-engine (all versions; Spanish locale for es)
        engine_summary = "skipped"
        try:
            score, passed, total, engine_findings = run_ats_engine(pdf, spanish)
            with open(os.path.join(OUT_DIR, f"atsEngine_{label.replace(' ', '_')}.json"), "w") as f:
                json.dump({"readinessScore": score,
                           "checksPassed": passed, "checksTotal": total}, f, indent=1)
            engine_summary = f"readiness {score}/100 ({passed}/{total} checks)"
            sugg.extend(("ats-engine", s) for s in engine_findings)
        except Exception as exc:  # noqa: BLE001
            engine_summary = f"ERROR: {str(exc)[:80]}"

        # ats-resume-xray (Spanish rule engine — Spanish files only)
        xray_summary = "n/a (en)"
        if spanish:
            try:
                xray_findings = run_atsxray(pdf)
                xray_summary = f"{len(xray_findings)} finding(s)"
                sugg.extend(("ats-xray", s) for s in xray_findings)
            except Exception as exc:  # noqa: BLE001
                xray_summary = f"ERROR: {str(exc)[:80]}"

        rows.append((label, a_summary, b_summary, engine_summary, xray_summary))
        findings.append((label, sugg))
        if i < len(pdfs) - 1:
            time.sleep(PAUSE_BETWEEN_CALLS)

    # Final formatted table
    w = max(len(r[0]) for r in rows)
    print("\n" + "=" * 110)
    print("ATS SCORE SUMMARY")
    print("=" * 110)
    print(f"{'Resume':<{w}}  {'Scorer A':<12} {'Scorer B':<22} "
          f"{'ats-engine (es/en)':<30} {'ats-xray (es)'}")
    print("-" * 110)
    for label, a, b, e, x in rows:
        a_short = a.split("  [")[0] if "  [" in a else a
        b_short = b.split("  [")[0] if "  [" in b else b
        print(f"{label:<{w}}  {a_short:<12} {b_short:<22} {e:<30} {x}")
    print("=" * 110)

    # Findings report
    print("\nFINDINGS / ISSUES")
    print("-" * 110)
    for label, suggs in findings:
        print(f"\n[{label}]")
        if not suggs:
            print("  (no findings)")
        for source, s in suggs:
            print(f"  • [{source}] {s}")
    print(f"\nRaw JSON + extracted text saved under {OUT_DIR}/")


if __name__ == "__main__":
    main()
