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

import hashlib
import json
import os
import random
import re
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
# skill base = <repo>/.opencode/skills/find-jobs-and-apply → repo is 3 up
REPO = os.path.dirname(os.path.dirname(os.path.dirname(SKILL_DIR)))
RECON_DIR = os.path.join(SKILL_DIR, "data", "recon")
PLANS_DIR = os.path.join(SKILL_DIR, "data", "plans")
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
    "full name": "full_name", "name": "full_name",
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
        profile = json.load(f)
    # Convenience: derive full_name from first/last if not explicitly set.
    if not profile.get("full_name"):
        parts = [profile.get(k, "") for k in ("first_name", "last_name")]
        if any(parts):
            profile["full_name"] = " ".join(p for p in parts if p)
    return profile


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


def _find_apply_control(page):
    """Find an Apply entry point, searching the main page and all iframes."""
    selectors = ("a:has-text('Apply'), button:has-text('Apply'), "
                 "a:has-text('Postular'), button:has-text('Postular'), "
                 "a:has-text('apply now'), button:has-text('apply now')")
    for frame in page.frames:
        loc = frame.locator(selectors).first
        try:
            if loc.count():
                return loc
        except Exception:  # noqa: BLE001
            continue
    return None


def open_apply_flow(page, board, url):
    """Navigate to the posting and reach the actual application form.

    Returns (page_to_use, flow_name). Handles the two common traps:
    apply buttons that open a NEW TAB, and forms embedded in IFRAMES
    (Greenhouse). Form filling itself is frame-aware; a new tab simply
    becomes the page we operate on."""
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    if board == "linkedin":
        btn = page.locator("button:has-text('Easy Apply'), "
                           "button:has-text('Aplicar fácilmente')").first
        btn.click(timeout=15000)
        return page, "easy-apply-modal"
    link = _find_apply_control(page)
    if link is None:
        return page, "no-apply-control"
    try:
        # Click; if a new tab opens, expect_page catches it.
        with page.context.expect_page(timeout=8000) as popup:
            link.click(timeout=10000)
        new_page = popup.value
        new_page.wait_for_load_state("domcontentloaded", timeout=45000)
        return new_page, "new-tab"
    except PWTimeout:
        # No new tab: either same-tab navigation or an inline form.
        page.wait_for_load_state("domcontentloaded", timeout=20000)
        return page, "form"


def wait_for_form(page, timeout_s=20):
    """Wait until at least one visible input/textarea appears in the page
    or any iframe (Ashby/Greenhouse forms load asynchronously)."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for frame in page.frames:
            try:
                if frame.locator("input:visible, textarea:visible").count():
                    return True
            except Exception:  # noqa: BLE001
                continue
        time.sleep(1)
    return False


def fill_form(page, profile):
    """Fill visible text inputs across the page AND all iframes."""
    unanswered = []
    filled = 0
    for frame in page.frames:
        try:
            fields = frame.locator("input:visible, textarea:visible").all()
        except Exception:  # noqa: BLE001
            continue
        for field in fields:
            label = ""
            try:
                fid = field.get_attribute("id")
                if fid:
                    loc = frame.locator(f"label[for='{fid}']")
                    if loc.count():
                        label = loc.first.inner_text()
                if not label:
                    label = (field.get_attribute("name")
                             or field.get_attribute("placeholder")
                             or field.get_attribute("aria-label") or "")
            except Exception:  # noqa: BLE001
                continue
            if not label or field.input_value():
                continue
            ftype = (field.get_attribute("type") or "text").lower()
            if ftype in ("file", "hidden", "checkbox", "radio", "submit"):
                continue
            ph = (field.get_attribute("placeholder") or "").lower()
            # Generic typeahead placeholders ("Start typing...") on ATS
            # forms are the location combobox in practice.
            if "start typing" in label.lower() or "start typing" in ph:
                label = "location"
            val = answer_for(label, profile, unanswered)
            if val:
                try:
                    field.fill(val)
                    filled += 1
                    # Typeahead fields (location etc.) need a suggestion
                    # selected, not just a value typed.
                    if "start typing" in ph or "type to search" in ph:
                        try:
                            field.press("ArrowDown")
                            field.press("Enter")
                        except Exception:  # noqa: BLE001
                            pass
                except Exception:  # noqa: BLE001
                    pass
    return filled, unanswered


def handle_radios(page, profile, unanswered):
    """Try to answer required radio groups (Yes/No, single-choice) from
    screening_answers. The question text is taken from the group's
    container; only clicks a radio when the owner's answer clearly
    matches an option label. Everything else is reported, never guessed."""
    for frame in page.frames:
        try:
            radios = frame.locator("input[type=radio]:visible").all()
        except Exception:  # noqa: BLE001
            continue
        groups = {}
        for r in radios:
            try:
                name = r.get_attribute("name") or r.get_attribute("id") or ""
                groups.setdefault(name, []).append(r)
            except Exception:  # noqa: BLE001
                continue
        for name, rs in groups.items():
            try:
                if rs[0].is_checked():
                    continue
                rid = rs[0].get_attribute("id") or ""
                q_text = ""
                if rid:
                    q_text = rs[0].evaluate(
                        """(el) => {
                            const group = el.closest('fieldset')
                                || el.closest('[role=radiogroup]')
                                || el.closest('div');
                            if (!group) return '';
                            const t = group.innerText.trim().split('\\n');
                            return t.length ? t[0] : '';
                        }""")
                val = answer_for(q_text, profile, unanswered)
                if not val:
                    continue
                for r in rs:
                    rid2 = r.get_attribute("id") or ""
                    opt = ""
                    if rid2:
                        loc = frame.locator(f"label[for='{rid2}']")
                        if loc.count():
                            opt = loc.first.inner_text().strip().lower()
                    if not opt:
                        continue
                    if opt == val.lower() or val.lower() in opt:
                        r.check()
                        break
            except Exception:  # noqa: BLE001
                continue


def upload_resume(page, resume_version):
    path = os.path.join(REPO, RESUME_VERSIONS.get(resume_version,
                                                  RESUME_VERSIONS["ats"]))
    if not os.path.exists(path):
        return False
    for frame in page.frames:
        try:
            inputs = frame.locator("input[type=file]").all()
        except Exception:  # noqa: BLE001
            continue
        if inputs:
            try:
                inputs[0].set_input_files(path)
                return True
            except Exception:  # noqa: BLE001
                pass
    return False


def click_submit(page):
    """Click the final submit button wherever it lives (page or iframe)."""
    selectors = ("button:has-text('Submit'), input[type='submit'], "
                 "button:has-text('Enviar'), "
                 "button:has-text('Submit application'), "
                 "a:has-text('Submit Application')")
    for frame in page.frames:
        loc = frame.locator(selectors).first
        try:
            if loc.count():
                loc.click(timeout=10000)
                return True
        except Exception:  # noqa: BLE001
            continue
    return False


def process_job(page, board, job_url, profile, resume_version, submit,
                db, cap_left):
    print(f"\n--- {job_url}", flush=True)
    try:
        work_page, flow = open_apply_flow(page, board, job_url)
        wait_for_form(work_page)
        filled, unanswered = fill_form(work_page, profile)
        upload_resume(work_page, resume_version)
        handle_radios(work_page, profile, unanswered)
        time.sleep(3)  # let resume parsing / React state settle
        os.makedirs(SHOTS_DIR, exist_ok=True)
        shot = os.path.join(
            SHOTS_DIR,
            f"{board}_{int(time.time())}.png")
        work_page.screenshot(path=shot, full_page=True)

        if not submit:
            record(db, job_url, resume_version, "prepared",
                   f"flow={flow} filled={filled} shot={shot}")
            print(f"    prepared (NOT submitted): flow={flow} filled={filled} "
                  f"fields; form screenshot: {shot}", flush=True)
        else:
            # Approved-batch mode: final submit click
            if click_submit(work_page):
                time.sleep(3)
                record(db, job_url, resume_version, "submitted",
                       f"flow={flow} filled={filled}")
                print("    submitted.", flush=True)
            else:
                record(db, job_url, resume_version, "failed",
                       f"flow={flow} filled={filled}: no submit button found")
                print("    FAILED: no submit button found", flush=True)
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


def job_slug(url):
    """Stable filename slug for a job URL."""
    tail = re.sub(r"[^A-Za-z0-9]+", "_", urlparse(url).path)[-60:].strip("_")
    return tail or hashlib.md5(url.encode()).hexdigest()[:12]


def dump_form_structure(page, url):
    """RECON: dump every visible form control (page + iframes) to JSON so
    the AI agent can read the real DOM and steer the fill plan."""
    dump = {"url": url, "title": page.title()[:120], "frames": [],
            "controls": [], "radio_groups": []}
    for fi, frame in enumerate(page.frames):
        try:
            els = frame.locator(
                "input, textarea, select, button[type=submit]").all()
        except Exception:  # noqa: BLE001
            continue
        for el in els:
            try:
                if not el.is_visible():
                    continue
            except Exception:  # noqa: BLE001
                continue
            try:
                tag = el.evaluate("e => e.tagName.toLowerCase()")
                fid = el.get_attribute("id") or ""
                label = ""
                if fid:
                    loc = frame.locator(f"label[for='{fid}']")
                    if loc.count():
                        label = loc.first.inner_text().strip()[:100]
                c = {"frame": fi, "tag": tag,
                     "type": el.get_attribute("type"),
                     "id": fid[:80],
                     "name": (el.get_attribute("name") or "")[:80],
                     "label": label,
                     "placeholder": (el.get_attribute("placeholder")
                                     or "")[:60],
                     "aria": (el.get_attribute("aria-label") or "")[:60],
                     "required": el.get_attribute("required") is not None
                                 or el.get_attribute("aria-required") == "true",
                     "current": (el.input_value() or "")[:40]
                     if tag in ("input", "textarea") else None}
                if tag == "select":
                    c["options"] = [t[:40] for t in
                                    el.locator("option").all_inner_texts()[:15]]
                dump["controls"].append(c)
            except Exception:  # noqa: BLE001
                continue
        # radio groups with their question text
        try:
            radios = frame.locator("input[type=radio]").all()
        except Exception:  # noqa: BLE001
            radios = []
        groups = {}
        for r in radios:
            try:
                if not r.is_visible():
                    continue
                name = r.get_attribute("name") or r.get_attribute("id") or ""
                groups.setdefault(name, []).append(r)
            except Exception:  # noqa: BLE001
                continue
        for name, rs in groups.items():
            rid = rs[0].get_attribute("id") or ""
            q = ""
            if rid:
                try:
                    q = rs[0].evaluate(
                        """(el) => {
                            const g = el.closest('fieldset')
                                || el.closest('[role=radiogroup]')
                                || el.closest('div');
                            return g ? g.innerText.trim().split('\\n')[0]
                                      .slice(0, 160) : '';
                        }""") or ""
                except Exception:  # noqa: BLE001
                    pass
            opts = []
            for r in rs[:8]:
                rid2 = r.get_attribute("id") or ""
                opt = ""
                if rid2:
                    loc = frame.locator(f"label[for='{rid2}']")
                    if loc.count():
                        opt = loc.first.inner_text().strip()[:60]
                opts.append(opt)
            dump["radio_groups"].append(
                {"frame": fi, "name": name[:80], "question": q,
                 "options": opts,
                 "required": rs[0].get_attribute("required") is not None
                 or any("required" in (q or "").lower() for _ in [0])
                 and q.rstrip().endswith("*")})
    os.makedirs(RECON_DIR, exist_ok=True)
    out = os.path.join(RECON_DIR, job_slug(url) + ".json")
    with open(out, "w") as f:
        json.dump(dump, f, indent=1, ensure_ascii=False)
    return out


def execute_plan(page, plan, db, job_url, resume_version, submit):
    """Execute an AI-authored fill plan. Actions:
    fill / click / select / upload / submit — each with frame + selector.
    Unknown values are NEVER invented: the plan's values come from the
    owner's profile or 'SKIP'."""
    filled = 0
    shot = os.path.join(SHOTS_DIR,
                        f"plan_{int(time.time())}.png")
    for a in plan.get("actions", []):
        act = a.get("action")
        try:
            frame = page.frames[a.get("frame", 0)]
        except IndexError:
            continue
        sel = a.get("selector", "")
        if act == "upload":
            path = os.path.join(REPO, a.get("file", ""))
            for f2 in page.frames:
                try:
                    loc = f2.locator(sel)
                    if loc.count():
                        loc.first.set_input_files(path)
                        filled += 1
                        break
                except Exception:  # noqa: BLE001
                    continue
        elif act in ("fill", "select"):
            val = str(a.get("value", ""))
            if not val or val == "SKIP":
                continue
            try:
                loc = frame.locator(sel)
                if not loc.count():
                    continue
                if act == "fill":
                    loc.first.fill(val)
                else:
                    loc.first.select_option(val)
                filled += 1
            except Exception:  # noqa: BLE001
                continue
        elif act == "click":
            try:
                loc = frame.locator(sel)
                if loc.count():
                    loc.first.click(timeout=8000)
                    filled += 1
            except Exception:  # noqa: BLE001
                continue
        elif act == "radio":
            # Click the radio in group `group` (name prefix) whose visible
            # label contains `label` (case-insensitive). The recon dump
            # truncates radio ids, so label text is the reliable key.
            grp = a.get("group", "")
            lab = str(a.get("label", "")).lower()
            if not lab:
                continue
            try:
                clicked = frame.evaluate(
                    """([grp, lab]) => {
                        for (const r of document.querySelectorAll(
                                'input[type=radio]')) {
                            const n = r.name || '';
                            if (grp && !n.startsWith(grp)) continue;
                            let l = null;
                            if (r.id) {
                                for (const lb of document.querySelectorAll(
                                        `label[for='${r.id}']`)) {
                                    l = lb; break;
                                }
                            }
                            if (!l) l = r.closest('label');
                            const txt = ((l ? l.innerText : '')
                                         || r.value || '').trim().toLowerCase();
                            if (txt.includes(lab)) {
                                (l || r).click();
                                return true;
                            }
                        }
                        return false;
                    }""", [grp, lab])
                if clicked:
                    filled += 1
            except Exception:  # noqa: BLE001
                continue
    try:
        work = plan.get("settle_seconds", 3)
        time.sleep(work)
        page.screenshot(path=shot, full_page=True)
    except Exception:  # noqa: BLE001
        pass
    if submit:
        ok = click_submit(page)
        record(db, job_url, resume_version,
               "submitted" if ok else "failed",
               f"plan filled={filled} shot={shot}"
               + ("" if ok else ": no submit button"))
        return ok
    record(db, job_url, resume_version, "prepared",
           f"plan filled={filled} shot={shot}")
    return True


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
    # Résumé version is ALWAYS the user's choice — no silent default.
    resume_version = opt("--resume")
    if not resume_version:
        sys.exit("Résumé version required (owner's choice): "
                 "--resume short|full|ats|es|es-full")
    cap = int(opt("--cap", "10"))

    # --- RECON mode: dump form structures for AI steering, fill nothing ---
    if "--recon" in args:
        min_score = int(opt("--min-score", "60"))
        rows = db.execute(
            "SELECT url FROM jobs WHERE match_score >= ? "
            "AND url NOT IN (SELECT job_url FROM applications "
            "WHERE status = 'submitted') "
            "ORDER BY match_score DESC LIMIT ?", (min_score, cap)
        ).fetchall() if "--jobs-from-db" in args else []
        if "--url" in args:
            rows = [(opt("--url"),)]
        jobs = [r[0] for r in rows]
        print(f"RECON: dumping form structure of {len(jobs)} job(s) — "
              "no filling, no submitting.\n")
        with sync_playwright() as p:
            prof = os.path.join(PROFILE_DIR, board)
            os.makedirs(prof, exist_ok=True)
            browser = p.chromium.launch_persistent_context(prof, headless=False)
            page = browser.new_page()
            for i, url in enumerate(jobs):
                print(f"[recon {i+1}/{len(jobs)}] {url}", flush=True)
                try:
                    page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    link = _find_apply_control(page)
                    if link is not None:
                        try:
                            with page.context.expect_page(timeout=8000):
                                link.click(timeout=10000)
                            page = page.context.pages[-1]
                            page.wait_for_load_state(
                                "domcontentloaded", timeout=45000)
                        except PWTimeout:
                            pass
                    wait_for_form(page, timeout_s=15)
                    out = dump_form_structure(page, url)
                    n = len(json.load(open(out))["controls"])
                    print(f"    -> {out} ({n} controls)", flush=True)
                except Exception as exc:  # noqa: BLE001
                    print(f"    RECON FAILED: {str(exc)[:120]}", flush=True)
                time.sleep(3)  # polite, read-only
            browser.close()
        print(f"\nRecon complete. AI agent: read {RECON_DIR}/*.json, "
              f"author plans in {PLANS_DIR}/, then run with --plan.")
        return

    # --- PLAN mode: execute an AI-authored fill plan for one job ---
    if "--plan" in args:
        plan_path = opt("--plan")
        with open(plan_path) as f:
            plan = json.load(f)
        job_url = plan["url"]
        submit = "--submit" in args
        with sync_playwright() as p:
            prof = os.path.join(PROFILE_DIR, board)
            os.makedirs(prof, exist_ok=True)
            browser = p.chromium.launch_persistent_context(prof, headless=False)
            page = browser.new_page()
            ok = False
            try:
                page.goto(job_url, wait_until="domcontentloaded", timeout=45000)
                link = _find_apply_control(page)
                if link is not None:
                    try:
                        with page.context.expect_page(timeout=8000):
                            link.click(timeout=10000)
                        page = page.context.pages[-1]
                        page.wait_for_load_state(
                            "domcontentloaded", timeout=45000)
                    except PWTimeout:
                        pass
                wait_for_form(page, timeout_s=20)
                execute_plan(page, plan, db, job_url, resume_version,
                             submit)
                ok = True
            except Exception as exc:  # noqa: BLE001
                record(db, job_url, resume_version, "failed",
                       f"plan: {str(exc)[:150]}")
                print(f"FAILED: {str(exc)[:150]}")
            browser.close()
        print("plan executed." if ok else "plan failed.")
        return

    submit = "--submit" in args  # only with an owner-approved batch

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
