#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "playwright>=1.49",
# ]
# ///
"""Assisted / semi-automated job applications through a real browser.

Auth handoff (owner requirement): the first run for an auth-walled board
(LinkedIn, GetOnBoard, ...) opens a VISIBLE browser at the board's login
page and waits for the owner to log in; the browser profile then persists
under data/browser/<board>/ (gitignored) so later runs reuse the session.

Per job: open the posting, detect the apply flow, fill fields from
data/profile.json, upload the chosen résumé PDF, screenshot the filled
form, then either stop before submit (prepare-only, default) or click
submit (only with --submit, which must correspond to an owner-approved
batch chosen in the wizard).

Screening questions with no truthful answer in profile.json are left
blank and reported. NOTHING is ever fabricated. Rate-limited by default.

Usage (run from the repository root):
  ./apply_browser.py --board linkedin --login
  ./apply_browser.py --board linkedin --jobs-from-db --cap 10 [--submit]
  ./apply_browser.py --board linkedin --url <posting-url> [--submit]

First browser install (one-time): uvx playwright install chromium
"""

import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import time
from datetime import date
from urllib.parse import urlparse

# --- lazy dependency bootstrap (uv) -----------------------------------------


def _bootstrap_dependencies():
    try:
        import playwright  # noqa: F401
        return
    except ImportError:
        pass
    uv = shutil.which("uv")
    if not uv:
        print("apply_browser: bootstrapping uv (one-time, user-local)...",
              file=sys.stderr)
        subprocess.run(
            "curl -LsSf https://astral.sh/uv/install.sh | sh", shell=True, check=True
        )
        uv = os.path.expanduser("~/.local/bin/uv") if os.path.exists(
            os.path.expanduser("~/.local/bin/uv")) else shutil.which("uv")
        if not uv:
            sys.exit("apply_browser: could not bootstrap uv; install it and re-run.")
    os.execvp(uv, [uv, "run", "--quiet", __file__, *sys.argv[1:]])


_bootstrap_dependencies()

from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout  # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(SKILL_DIR)
DB_PATH = os.path.join(SKILL_DIR, "data", "jobs.db")
PROFILE_PATH = os.path.join(REPO, "data", "profile.json")
SHOTS_DIR = os.path.join(SKILL_DIR, "data", "screenshots")
PROFILE_DIR = os.path.join(SKILL_DIR, "data", "browser")

LOGIN_URLS = {
    "linkedin": "https://www.linkedin.com/login",
    "getonboard": "https://www.getonboard.dev/es/users/sign_in",
}

RESUME_VERSIONS = {
    "short": "Jean-Pierre.Chauvel.Resume.pdf",
    "full": "Jean-Pierre.Chauvel.Resume.full.pdf",
    "ats": "Jean-Pierre.Chauvel.Resume.ats.pdf",
    "es": "Jean-Pierre.Chauvel.CV.español.pdf",
    "es-full": "Jean-Pierre.Chauvel.CV.español.full.pdf",
}

# Field-filling heuristics per board: label substring -> profile.json key
FIELD_MAP = {
    "phone": "phone", "teléfono": "phone", "tel": "phone",
    "email": "email", "correo": "email",
    "years": "years_experience", "años": "years_experience",
    "salary": "salary_expectation", "salario": "salary_expectation",
    "notice": "notice_period", "preaviso": "notice_period",
    "authorized": "work_authorization", "authorized to work":
    "work_authorization", "work permit": "work_authorization",
    "linkedin": "linkedin_url",
    "location": "location", "ciudad": "location",
    "first name": "first_name", "last name": "last_name",
    "nombre": "first_name", "apellido": "last_name",
}


def load_profile():
    if not os.path.exists(PROFILE_PATH):
        sys.exit(
            f"Missing {PROFILE_PATH}.\nCopy references/profile.example.json to "
            "data/profile.json and fill it with REAL answers "
            "(the skill's wizard will ask). Nothing is fabricated."
        )
    with open(PROFILE_PATH) as f:
        return json.load(f)


def answer_for(label, profile, unanswered):
    low = label.lower().strip()
    # exact/substring match in screening_answers wins (longest key first).
    # A matching key with a placeholder/blank value is the owner's explicit
    # "leave blank" decision — do NOT fall through to the generic fields.
    sa = profile.get("screening_answers") or {}
    for key in sorted(sa, key=len, reverse=True):
        if key.lower() in low:
            val = str(sa[key]).strip()
            if val and not val.startswith("<") and \
                    val.upper() != "LEAVE BLANK":
                return val
            return None
    for needle, key in FIELD_MAP.items():
        if needle in low and profile.get(key) not in (None, ""):
            v = str(profile[key]).strip()
            if not v.startswith("<"):
                return v
    unanswered.append(label)
    return None  # never guess


def human_pause(lo=45, hi=90):
    time.sleep(random.uniform(lo, hi))  # keep volume human-like


def record(db, job_url, resume_version, status, note=""):
    db.execute(
        "INSERT INTO applications (job_url,resume_version,status,note,applied_on)"
        " VALUES (?,?,?,?,?)",
        (job_url, resume_version, status, note, date.today().isoformat()))
    db.commit()


def open_apply_flow(page, board, url):
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if board == "linkedin":
        btn = page.locator("button:has-text('Easy Apply'), "
                           "button:has-text('Aplicar fácilmente')").first
        btn.click(timeout=15000)
        return "easy-apply-modal"
    # Greenhouse/Lever/GetOnBoard style: an apply link/button
    link = page.locator(
        "a:has-text('Apply'), button:has-text('Apply'), "
        "a:has-text('Postular'), button:has-text('Postular')").first
    if link.count():
        link.click(timeout=15000)
    return "form"


def fill_form(page, profile):
    unanswered = []
    filled = 0
    for field in page.locator("input:visible, textarea:visible").all():
        label = ""
        try:
            fid = field.get_attribute("id")
            if fid:
                loc = page.locator(f"label[for='{fid}']")
                if loc.count():
                    label = loc.first.inner_text()
            if not label:
                label = (field.get_attribute("name")
                         or field.get_attribute("placeholder") or "")
        except Exception:  # noqa: BLE001
            continue
        if not label or field.input_value():
            continue
        ftype = (field.get_attribute("type") or "text").lower()
        if ftype in ("file", "hidden", "checkbox", "radio", "submit"):
            continue
        val = answer_for(label, profile, unanswered)
        if val:
            try:
                field.fill(val)
                filled += 1
            except Exception:  # noqa: BLE001
                pass
    return filled, unanswered


def upload_resume(page, resume_version):
    path = os.path.join(REPO, RESUME_VERSIONS.get(resume_version,
                                                  RESUME_VERSIONS["ats"]))
    if not os.path.exists(path):
        return False
    inputs = page.locator("input[type=file]:visible").all()
    if inputs:
        inputs[0].set_input_files(path)
        return True
    return False


def process_job(page, board, job_url, profile, resume_version, submit,
                db, cap_left):
    print(f"\n--- {job_url}")
    try:
        flow = open_apply_flow(page, board, job_url)
        filled, unanswered = fill_form(page, profile)
        upload_resume(page, resume_version)
        os.makedirs(SHOTS_DIR, exist_ok=True)
        shot = os.path.join(
            SHOTS_DIR,
            f"{board}_{int(time.time())}.png")
        page.screenshot(path=shot, full_page=True)

        if not submit:
            record(db, job_url, resume_version, "prepared",
                   f"flow={flow} filled={filled} shot={shot}")
            print(f"    prepared (NOT submitted): filled {filled} fields; "
                  f"form screenshot: {shot}")
        else:
            # Approved-batch mode: final submit click
            sbtn = page.locator(
                "button:has-text('Submit'), button:has-text('Enviar'), "
                "button:has-text('Submit application'), "
                "button:has-text('Review')").first
            sbtn.click(timeout=15000)
            time.sleep(3)
            record(db, job_url, resume_version, "submitted",
                   f"flow={flow} filled={filled}")
            print("    submitted.")
        if unanswered:
            print("    LEFT BLANK (no truthful answer in profile.json — "
                  "answer these with the owner):")
            for q in unanswered[:8]:
                print(f"      - {q}")
        return True
    except PWTimeout:
        record(db, job_url, resume_version, "failed", "timeout")
        print("    FAILED: page timeout")
    except Exception as exc:  # noqa: BLE001
        record(db, job_url, resume_version, "failed", str(exc)[:200])
        print(f"    FAILED: {str(exc)[:200]}")
    return False


def main():
    args = sys.argv[1:]

    def opt(name, default=None):
        return args[args.index(name) + 1] if name in args else default

    board = opt("--board")
    if not board:
        sys.exit("--board <name> is required (use job_search.py --list-boards)")
    board = board.lower()

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)

    if "--login" in args:
        url = LOGIN_URLS.get(board) or opt("--login-url",
                                           "https://www.google.com")
        prof = os.path.join(PROFILE_DIR, board)
        os.makedirs(prof, exist_ok=True)
        print(f"AUTH HANDOFF: opening a visible browser for '{board}'.\n"
              f"  Log in MANUALLY in that window (2FA if asked).\n"
              f"  The session persists in {prof} (gitignored).\n"
              f"  The script waits until you are logged in (max 5 min)…")
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(prof, headless=False)
            page = ctx.new_page()
            page.goto(url, timeout=60000)
            try:
                page.wait_for_url(
                    lambda u: "login" not in u and "signin" not in u
                    and "sign_in" not in u, timeout=300_000)
            except PWTimeout:
                print("Timed out waiting for login; run again when ready.")
            ctx.close()
        db.execute("UPDATE boards SET status='active' WHERE lower(name)=?",
                   (board,))
        db.commit()
        print(f"Session saved; board '{board}' marked active.")
        return

    profile = load_profile()
    resume_version = opt("--resume", "ats")
    submit = "--submit" in args  # only with an owner-approved batch
    cap = int(opt("--cap", "10"))

    jobs = []
    if "--url" in args:
        jobs = [opt("--url")]
    elif "--jobs-from-db" in args:
        min_score = int(opt("--min-score", "60"))
        rows = db.execute(
            "SELECT url FROM jobs WHERE match_score >= ? "
            "AND url NOT IN (SELECT job_url FROM applications "
            "WHERE status IN ('submitted','prepared')) "
            "ORDER BY match_score DESC LIMIT ?", (min_score, cap)).fetchall()
        jobs = [r[0] for r in rows]
    else:
        sys.exit("Nothing to do: pass --login, --url <url>, "
                 "or --jobs-from-db")

    if submit:
        print(f"SUBMIT MODE for {len(jobs)} job(s) — this only happens with "
              "an owner-approved batch from the wizard.\n")
    else:
        print("PREPARE-ONLY mode: forms are filled and screenshotted, "
              "NOT submitted.\n")

    ok = 0
    with sync_playwright() as p:
        prof = os.path.join(PROFILE_DIR, board)
        os.makedirs(prof, exist_ok=True)
        browser = p.chromium.launch_persistent_context(
            prof, headless=False, slow_mo=250)  # visible + slowed: auditable
        page = browser.new_page()
        for i, url in enumerate(jobs):
            if i >= cap:
                break
            if process_job(page, board, url, profile, resume_version,
                           submit, db, cap - i):
                ok += 1
            if i < len(jobs) - 1:
                human_pause()
        browser.close()

    print(f"\nDone: {ok}/{min(len(jobs), cap)} processed "
          f"({'submitted' if submit else 'prepared'}). "
          f"Log: {DB_PATH} applications table.")
    if not submit:
        print("Review the screenshots in data/screenshots/ and submit each "
              "one manually, or re-run with --submit for an approved batch.")


if __name__ == "__main__":
    main()
