#!/usr/bin/env python3
"""form_pilot.py — execute an AI-authored form plan and submit.

Pipeline position: the AI agent (via Playwright MCP or a recon dump) reads
the real form, authors data/plans/<id>.json, and this script executes it
through Lightpanda (CDP) or Chromium — opening the Apply flow FIRST,
waiting for JS-rendered forms, never inventing values.

Plan format:
  {"url": "...", "settle_seconds": 4, "actions": [
     {"action": "click",  "selector": "text=Apply for this Job", "phase": "open"},
     {"action": "fill",   "selector": "#email",    "value": "$email"},
     {"action": "select", "selector": "#country", "value": "PE"},
     {"action": "radio",  "group": "aabbcc", "label": "not a U.S. person"},
     {"action": "upload", "selector": "input[type=file]", "value": "$resume:ats"},
     {"action": "click",  "selector": "button[type=submit]"}]}

Values starting with $ are profile references: $email, $name, $phone,
$linkedin_url, $resume:<version>, $screen:<key> (longest-key match against
profile screening_answers). Unknown/empty -> skipped and reported.

Usage:
  python3 form_pilot.py --plan data/plans/x.json --resume ats [--submit] [--engine lightpanda|chromium]
  python3 form_pilot.py --plans-dir data/plans --resume ats --submit [--shard 0 --of 3] [--cdp ws://127.0.0.1:9222]

PEP 723: run with `uv run form_pilot.py`.
"""
# /// script
# dependencies = ["playwright"]
# ///

import fcntl
import json
import os
import random
import re
import sys
import time

from playwright.sync_api import sync_playwright
from playwright.sync_api import TimeoutError as PWTimeout

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(SKILL_DIR)))
DB_PATH = os.path.join(SKILL_DIR, "data", "db.json")
PROFILE_PATH = os.path.join(REPO, "data", "profile.json")
SHOTS_DIR = os.path.join(SKILL_DIR, "data", "screenshots")
RESUMES = {
    "short": "Jean-Pierre.Chauvel.Resume.pdf",
    "full": "Jean-Pierre.Chauvel.Resume.full.pdf",
    "ats": "Jean-Pierre.Chauvel.Resume.ats.pdf",
    "es": "Jean-Pierre.Chauvel.Resume.es.pdf",
    "es-full": "Jean-Pierre.Chauvel.Resume.full.es.pdf",
}

APPLY_BUTTON = ("a:has-text('Apply for this job'), "
                "button:has-text('Apply for this job'), "
                "a:has-text('Apply'), button:has-text('Apply'), "
                "a:has-text('Apply now')")


# --- profile + db -----------------------------------------------------------

def load_profile() -> dict:
    with open(PROFILE_PATH) as f:
        p = json.load(f)
    p.setdefault("full_name",
                 f"{p.get('first_name', '')} {p.get('last_name', '')}".strip())
    return p


def resolve(value, profile, resume_version):
    """$refs -> real values. $resume:<v> overrides --resume for this field."""
    if not isinstance(value, str):
        return value
    if value.startswith("$resume:"):
        return os.path.join(REPO, RESUMES[value.split(":", 1)[1]])
    if value == "$resume":
        return os.path.join(REPO, RESUMES[resume_version])
    mapping = {"$name": profile.get("full_name"), "$email": profile.get("email"),
               "$phone": profile.get("phone"), "$first": profile.get("first_name"),
               "$last": profile.get("last_name"),
               "$linkedin_url": profile.get("linkedin_url"),
               "$github_url": profile.get("github_url"),
               "$website": profile.get("website"),
               "$location": profile.get("location")}
    if value in mapping:
        return mapping[value] or ""
    if value.startswith("$screen:"):
        key = value.split(":", 1)[1].lower()
        sa = profile.get("screening_answers", {})
        for k in sorted(sa, key=len, reverse=True):
            if k.lower() in key:
                return str(sa[k])
        return ""
    return value


def load_db():
    with open(DB_PATH) as f:
        return json.load(f)


def save_status(job_url, status, note, resume_version):
    db = load_db()
    for j in db["jobs"]:
        if j["url"] == job_url:
            j["status"] = status
            j.setdefault("attempts", []).append(
                {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "status": status,
                 "resume": resume_version, "note": note[:200]})
            break
    with open(DB_PATH + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tmp = DB_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(db, f, indent=1, ensure_ascii=False)
        os.replace(tmp, DB_PATH)


# --- the open-the-form problem (v1's #1 failure) ----------------------------

def open_apply_flow(page, timeout_ms=15000):
    """Job pages are listings; the form hides behind an Apply button that
    may open a new tab. Returns the page the form lives on."""
    for sel in ("text=Apply for this job", "text=Apply for this Job",
                "text=Apply now", "text=Apply"):
        loc = page.locator(sel).first
        if loc.count():
            try:
                with page.context.expect_page(timeout=6000):
                    loc.click(timeout=8000)
                page = page.context.pages[-1]
            except PWTimeout:
                pass  # same-tab flow
            page.wait_for_load_state("domcontentloaded", timeout=30000)
            break
    return page


def wait_for_form(page, timeout_s=20):
    """Ashby/Greenhouse inject their forms async — wait for any control."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        for frame in page.frames:
            try:
                if frame.locator(
                        "input, textarea, select, button[type=submit]"
                ).count():
                    return True
            except Exception:  # noqa: BLE001
                continue
        time.sleep(1)
    return False


# --- plan execution ---------------------------------------------------------

def execute_plan(page, plan, profile, resume_version, submit):
    filled, notes = 0, []
    for a in plan.get("actions", []):
        act, sel = a.get("action"), a.get("selector", "")
        value = resolve(a.get("value", ""), profile, resume_version)
        if act == "fill" and value == "":
            continue
        try:
            if act == "fill":
                frame = page.frames[a.get("frame", 0)]
                frame.locator(sel).first.fill(value, timeout=8000)
                filled += 1
            elif act == "type":  # human-ish typing for typeaheads
                frame = page.frames[a.get("frame", 0)]
                frame.locator(sel).first.click(timeout=8000)
                frame.locator(sel).first.type(value, delay=60, timeout=8000)
                filled += 1
            elif act == "select":
                frame = page.frames[a.get("frame", 0)]
                frame.locator(sel).first.select_option(value, timeout=8000)
                filled += 1
            elif act == "click" and a.get("phase") != "open":
                page.frames[a.get("frame", 0)].locator(sel).first.click(
                    timeout=8000)
                filled += 1
            elif act == "radio":
                # match by visible label text inside the group (name prefix)
                clicked = page.frames[a.get("frame", 0)].evaluate(
                    """([grp, lab]) => {
                        for (const r of document.querySelectorAll(
                                'input[type=radio]')) {
                            if (grp && !(r.name || '').startsWith(grp)) continue;
                            let l = r.id
                                ? document.querySelector(`label[for='${r.id}']`)
                                : null;
                            l = l || r.closest('label');
                            const txt = ((l ? l.innerText : '') || r.value
                                         || '').trim().toLowerCase();
                            if (txt.includes(lab)) { (l || r).click(); return 1; }
                        }
                        return 0;
                    }""", [a.get("group", ""), str(a.get("label", "")).lower()])
                filled += int(bool(clicked))
            elif act == "upload":
                path = value if value.startswith("/") else os.path.join(REPO, value)
                for frame in page.frames:
                    loc = frame.locator(sel)
                    if loc.count():
                        loc.first.set_input_files(path, timeout=8000)
                        filled += 1
                        break
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{act}:{str(exc)[:60]}")
    time.sleep(plan.get("settle_seconds", 4))
    shot = os.path.join(SHOTS_DIR, f"fill_{int(time.time())}.png")
    try:
        page.screenshot(path=shot, full_page=True)
    except Exception:  # noqa: BLE001
        shot = ""
    return filled, shot, notes


def click_submit(page):
    for sel in ("button[type=submit]", "button:has-text('Submit')",
                "input[type=submit]", "button:has-text('Submit Application')"):
        for frame in page.frames:
            loc = frame.locator(sel)
            if loc.count():
                try:
                    loc.first.click(timeout=8000)
                    time.sleep(5)
                    return True
                except Exception:  # noqa: BLE001
                    continue
    return False


# --- main loop --------------------------------------------------------------

def run_one(page, plan, profile, resume_version, submit):
    url = plan["url"]
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page = open_apply_flow(page)
        wait_for_form(page)
        filled, shot, notes = execute_plan(page, plan, profile,
                                           resume_version, submit)
        if not submit:
            save_status(url, "prepared",
                        f"filled={filled} shot={shot} {';'.join(notes)}",
                        resume_version)
            return True
        ok = click_submit(page)
        save_status(url, "submitted" if ok else "failed",
                    f"filled={filled} shot={shot} {';'.join(notes)}"
                    + ("" if ok else ": submit not found"), resume_version)
        return ok
    except Exception as exc:  # noqa: BLE001
        save_status(url, "failed", f"{str(exc)[:180]}", resume_version)
        return False


def main():
    argv = sys.argv[1:]

    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    engine = opt("--engine", "lightpanda")
    cdp = opt("--cdp", "ws://127.0.0.1:9222")
    resume_version = opt("--resume")
    if not resume_version:
        sys.exit("--resume short|full|ats|es|es-full (owner's explicit choice)")
    submit = "--submit" in argv
    plans = []
    if opt("--plan"):
        with open(opt("--plan")) as f:
            plans.append(json.load(f))
    elif opt("--plans-dir"):
        d = opt("--plans-dir")
        shard, of = int(opt("--shard", "0")), int(opt("--of", "1"))
        done_urls = {j["url"] for j in load_db()["jobs"]
                     if j.get("status") in ("submitted", "challenge")}
        plans = [json.load(open(os.path.join(d, f)))
                 for f in sorted(os.listdir(d)) if f.endswith(".json")]
        plans = [p for p in plans if p["url"] not in done_urls]
        plans = plans[shard::of] if of > 1 else plans
    else:
        sys.exit("--plan <file> or --plans-dir <dir> required")

    profile = load_profile()
    with sync_playwright() as p:
        if engine == "lightpanda":
            browser = p.chromium.connect_over_cdp(cdp)
            context = browser.new_context()
        else:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
        done = 0
        for plan in plans:
            page = context.new_page()
            ok = run_one(page, plan, profile, resume_version, submit)
            done += ok
            page.close()
            print(f'  {"OK " if ok else "ERR"} {plan["url"][:80]}', flush=True)
            if plan is not plans[-1]:
                time.sleep(30 + (40 * (os.getpid() % 7)))  # human pacing
        context.close()
        if engine != "lightpanda":
            browser.close()
    print(f"{done}/{len(plans)} done (submit={'on' if submit else 'off'})")


if __name__ == "__main__":
    main()
