#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "pypdf>=4.0",
# ]
# ///
"""Report the current state of the built resume PDFs as a markdown table.

Used by the `update-readme` skill to reconcile the README's Documents
table against reality (page counts, file sizes, freshness vs. sources).

Usage (any directory):
    python3 .opencode/skills/update-readme/scripts/pdf_info.py

Dependencies are lazily provisioned with uv exactly like
ats-run/scripts/score.py — no manual installs.
"""

import datetime
import os
import sys


def _bootstrap_dependencies():
    try:
        import pypdf  # noqa: F401
        return
    except ImportError:
        pass

    import shutil
    uv = shutil.which("uv")
    if not uv:
        print("update-readme: bootstrapping uv (one-time, user-local)...",
              file=sys.stderr)
        subprocess.run(
            "curl -LsSf https://astral.sh/uv/install.sh | sh",
            shell=True, check=True,
        )
        uv = os.path.expanduser("~/.local/bin/uv")
        if not os.path.exists(uv):
            uv = shutil.which("uv")
        if not uv:
            sys.exit("could not bootstrap uv; install it and re-run.")
    print("update-readme: installing dependencies with uv (one-time, local)...",
          file=sys.stderr)
    os.execvp(uv, [uv, "run", "--quiet", __file__, *sys.argv[1:]])


_bootstrap_dependencies()

from pypdf import PdfReader  # noqa: E402


def main():
    root = os.getcwd()
    pdfs = sorted(f for f in os.listdir(root) if f.endswith(".pdf"))
    print("| File | Pages | Size | Generated |")
    print("|------|-------|------|-----------|")
    for pdf in pdfs:
        path = os.path.join(root, pdf)
        try:
            pages = len(PdfReader(path).pages)
        except Exception as exc:  # noqa: BLE001
            print(f"!! unreadable: {pdf}: {exc}", file=sys.stderr)
            continue
        size_kb = os.path.getsize(path) / 1024
        mtime = datetime.datetime.fromtimestamp(
            os.path.getmtime(path), datetime.timezone.utc
        ).strftime("%Y-%m-%d")
        print(f"| `{pdf}` | {pages} | {size_kb:.0f} KB | {mtime} |")

    # Freshness check: source newer than its PDF?
    stale = [
        pdf for pdf in pdfs
        if os.path.exists(pdf[:-4] + ".tex")
        and os.path.getmtime(pdf[:-4] + ".tex") > os.path.getmtime(pdf)
    ]
    if stale:
        print("\nSTALE (source newer than PDF — run `make`):")
        for s in stale:
            print(f"  {s}")
        sys.exit(1)


if __name__ == "__main__":
    main()
