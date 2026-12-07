#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "pypdf>=4.0",
# ]
# ///
"""Score resume PDFs against the two ATS scoring APIs used in this repo.

Dependencies are managed with **uv** and installed lazily and transparently:
if `pypdf` is not importable, the script re-executes itself through
`uv run` (which provisions an isolated local environment from the PEP 723
metadata block above). If `uv` itself is missing, it is bootstrapped first
via the official installer. No manual `pip install` step is ever needed.

Scorer A (text-based, LLM):  POST JSON {"mode": "full-score", "resumeText": ...}
                             -> https://ats-screener.vercel.app/api/analyze
Scorer B (PDF multipart):    POST file=<pdf>
                             -> https://resume-ats-mu.vercel.app/api/analyze

Usage (run from the repository root):
    python3 .opencode/skills/ats-run/scripts/score.py                     # all PDFs
    python3 .opencode/skills/ats-run/scripts/score.py path/to/one.pdf     # specific PDFs
    # equivalently: uv run .opencode/skills/ats-run/scripts/score.py

Output: a formatted score table per resume version, followed by every
finding/suggestion the APIs returned, grouped by resume. Raw JSON responses
are saved under /tmp/ats-run/ for follow-up inspection.
"""

import json
import os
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


def label_for(pdf_path):
    base = os.path.basename(pdf_path)
    base = base.replace("Jean-Pierre.Chauvel.", "").replace(".pdf", "")
    return base.replace(".español", " es").replace("español", "es")


def score_a(text):
    payload = json.dumps({"mode": "full-score", "resumeText": text}).encode()
    req = urllib.request.Request(
        SCORER_A_URL, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as r:
        return json.load(r)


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
        SCORER_B_URL, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as r:
        return json.load(r)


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

    rows = []  # (label, a_summary, b_summary)
    findings = []  # (label, [strings])

    for i, pdf in enumerate(pdfs):
        if not os.path.exists(pdf):
            print(f"!! skipping missing file: {pdf}", file=sys.stderr)
            continue
        label = label_for(pdf)
        print(f"\n=== {label} ({os.path.basename(pdf)}) ===", flush=True)

        # Scorer A: extract text first
        try:
            reader = PdfReader(pdf)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            txt_path = os.path.join(OUT_DIR, label.replace(" ", "_") + ".txt")
            with open(txt_path, "w") as f:
                f.write(text)
            data_a = score_a(text)
            with open(os.path.join(OUT_DIR, f"scorerA_{label.replace(' ', '_')}.json"), "w") as f:
                json.dump(data_a, f, indent=1)
            systems = data_a.get("results", [])
            scores = " · ".join(
                f"{r.get('system', '?').split()[0]} {r.get('overallScore', '?')}" for r in systems
            )
            avg = (
                sum(r.get("overallScore", 0) for r in systems) / len(systems) if systems else 0
            )
            a_summary = f"avg {avg:.0f}  [{scores}]"
            sugg_a = []
            harvest_suggestions(data_a, sugg_a)
        except Exception as exc:  # noqa: BLE001
            a_summary = f"ERROR: {exc}"
            sugg_a = []
        time.sleep(PAUSE_BETWEEN_CALLS)

        # Scorer B: multipart PDF
        try:
            data_b = score_b(pdf)
            with open(os.path.join(OUT_DIR, f"scorerB_{label.replace(' ', '_')}.json"), "w") as f:
                json.dump(data_b, f, indent=1)
            breakdown = data_b.get("score_breakdown") or {}
            bd = " · ".join(f"{k.split('_')[0]} {v}" for k, v in breakdown.items())
            b_summary = f"{data_b.get('ats_score', '?')} {data_b.get('score_category', '')}  [{bd}]"
            sugg_b = []
            ka = data_b.get("keywords_analysis") or {}
            if ka.get("missing"):
                sugg_b.append(f"Missing keywords: {', '.join(ka['missing'])}")
            harvest_suggestions(data_b.get("suggestions"), sugg_b)
            ex = data_b.get("experience") or {}
            if ex:
                sugg_b.append(
                    f"Parser saw {len(ex.get('positions') or [])} positions, "
                    f"total_years={ex.get('total_years')}"
                )
        except Exception as exc:  # noqa: BLE001
            b_summary = f"ERROR: {exc}"
            sugg_b = []

        rows.append((label, a_summary, b_summary))
        all_sugg = [("Scorer A", s) for s in sugg_a] + [("Scorer B", s) for s in sugg_b]
        findings.append((label, all_sugg))
        if i < len(pdfs) - 1:
            time.sleep(PAUSE_BETWEEN_CALLS)

    # Final formatted table
    w = max(len(r[0]) for r in rows)
    print("\n" + "=" * 100)
    print("ATS SCORE SUMMARY")
    print("=" * 100)
    print(f"{'Resume':<{w}}  {'Scorer A (per-system / avg)':<55}  Scorer B")
    print("-" * 100)
    for label, a, b in rows:
        print(f"{label:<{w}}  {a:<55}  {b}")
    print("=" * 100)

    # Findings report
    print("\nFINDINGS / ISSUES")
    print("-" * 100)
    for label, suggs in findings:
        print(f"\n[{label}]")
        if not suggs:
            print("  (no findings)")
        for source, s in suggs:
            print(f"  • [{source}] {s}")
    print(f"\nRaw JSON + extracted text saved under {OUT_DIR}/")


if __name__ == "__main__":
    main()
