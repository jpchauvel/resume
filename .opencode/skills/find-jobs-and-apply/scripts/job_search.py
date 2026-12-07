#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "requests>=2.31",
# ]
# ///
"""Search job boards for remote Senior Python positions into a SQLite DB.

Boards live in the `boards` table of data/jobs.db — the DB is the memory of
every board tried so far and how it is accessed:

  adapter    what search_<adapter>() queries
  auth       public   — queried directly by this script
             browser  — auth-walled; skipped here, handled by apply_browser.py

Public adapters implemented: remoteok, remotive, arbeitnow, greenhouse
(any company board), lever (any company board). Adding a board:

  ./job_search.py --add-board "GetOnBoard|browser|https://www.getonboard.dev"
  ./job_search.py --add-board "Stripe|greenhouse|https://boards.greenhouse.io/stripe"

Usage (run from the repository root):
  ./job_search.py                                  # search all active public boards
  ./job_search.py --boards remotive,remoteok       # subset
  ./job_search.py --keywords "python devops"       # extra filter terms
  ./job_search.py --list-boards                    # show the board registry
  ./job_search.py --new                            # only jobs not seen before

Dependencies are provisioned lazily by uv (PEP 723 block above); the script
re-executes itself under `uv run`, bootstrapping uv first if needed.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import date

# --- lazy dependency bootstrap (uv) -----------------------------------------


def _bootstrap_dependencies():
    try:
        import requests  # noqa: F401
        return
    except ImportError:
        pass
    uv = shutil.which("uv")
    if not uv:
        print("job_search: bootstrapping uv (one-time, user-local)...", file=sys.stderr)
        subprocess.run(
            "curl -LsSf https://astral.sh/uv/install.sh | sh", shell=True, check=True
        )
        uv = os.path.expanduser("~/.local/bin/uv") if os.path.exists(
            os.path.expanduser("~/.local/bin/uv")) else shutil.which("uv")
        if not uv:
            sys.exit("job_search: could not bootstrap uv; install it and re-run.")
    os.execvp(uv, [uv, "run", "--quiet", __file__, *sys.argv[1:]])


_bootstrap_dependencies()

import requests  # noqa: E402

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(SKILL_DIR, "data", "jobs.db")
TIMEOUT = 30
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}

SENIOR_RE = re.compile(r"\b(senior|sr\.?|staff|lead|principal)\b", re.I)
PYTHON_RE = re.compile(r"\bpython\b", re.I)
BACKEND_RE = re.compile(
    r"\b(backend|back-end|server|platform|infrastructure|data)\b", re.I)
AI_RE = re.compile(
    r"\b(LLM|LLMs|RAG|AI|A\.I\.|machine learning|ML|GenAI|generative|"
    r"NLP|deep learning|transformers?|GPT|embedding)\b", re.I)
REMOTE_RE = re.compile(
    r"\b(remote|anywhere|worldwide|global|distribu|home ?office|100% remoto)\b", re.I
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS boards (
    name TEXT PRIMARY KEY,
    adapter TEXT NOT NULL,
    base_url TEXT,
    auth TEXT NOT NULL DEFAULT 'public',   -- public | browser
    status TEXT NOT NULL DEFAULT 'active', -- active | auth-needed | blocked
    notes TEXT,
    added_on TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    url TEXT PRIMARY KEY,
    board TEXT NOT NULL REFERENCES boards(name),
    title TEXT, company TEXT, location TEXT,
    remote INTEGER, match_score INTEGER,
    description_snippet TEXT,
    found_on TEXT,
    UNIQUE(board, url)
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_url TEXT NOT NULL REFERENCES jobs(url),
    resume_version TEXT, status TEXT, note TEXT, applied_on TEXT
);
"""

SEED_BOARDS = [
    ("RemoteOK", "remoteok", "https://remoteok.com", "public", "active",
     "JSON at /api; first element is metadata (skip it). Politeness: 1 req/run."),
    ("Remotive", "remotive", "https://remotive.com", "public", "active",
     "JSON at /api/remote-jobs?search=..."),
    ("Arbeitnow", "arbeitnow", "https://www.arbeitnow.com", "public", "active",
     "JSON at /api/job-board-api; paginated via 'meta.url'."),
    ("LinkedIn", "browser", "https://www.linkedin.com/jobs/search/", "browser",
     "auth-needed", "No public API; guest scraping gets 429. Auth via "
     "apply_browser.py --login (owner browser session). Easy Apply flow."),
    ("GetOnBoard", "browser", "https://www.getonboard.dev", "browser",
     "auth-needed", "LatAm-focused; no public API (endpoints return 000). "
     "Auth via apply_browser.py --login."),
]


# --- adapters: each returns list of dict(title, company, location, url, remote, snippet)


def _strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "").replace("&amp;", "&")
    return re.sub(r"\s+", " ", s).strip()


def search_remoteok(keywords, base_url=None):
    r = requests.get("https://remoteok.com/api", headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for j in r.json():
        if not isinstance(j, dict) or not j.get("position"):
            continue  # first element is legal/meta
        loc = j.get("location") or ""
        out.append({
            "title": j["position"], "company": j.get("company") or "",
            "location": loc, "url": j.get("url") or "",
            "remote": 1,  # RemoteOK is remote-only
            "snippet": _strip_html(j.get("description", ""))[:400],
            "fulltext": _strip_html(j.get("description", "")) + " "
                        + " ".join(j.get("tags") or []),
        })
    return out


def search_remotive(keywords, base_url=None):
    q = keywords or "python"
    r = requests.get("https://remotive.com/api/remote-jobs",
                     params={"search": q, "limit": 50},
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j["title"], "company": j.get("company_name") or "",
        "location": j.get("candidate_required_location") or "",
        "url": j["url"],
        "remote": 1,
        "snippet": _strip_html(j.get("description", ""))[:400],
        "fulltext": _strip_html(j.get("description", "")),
    } for j in r.json().get("jobs", [])]


def search_arbeitnow(keywords, base_url=None):
    r = requests.get("https://www.arbeitnow.com/api/job-board-api",
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("title") or "", "company": j.get("company_name") or "",
        "location": j.get("location") or "",
        "url": j.get("url") or "",
        "remote": int(bool(j.get("remote"))),
        "snippet": _strip_html(j.get("description", ""))[:400],
        "fulltext": _strip_html(j.get("description", "")),
    } for j in r.json().get("data", [])]


def search_greenhouse(keywords, base_url=None):
    # base_url like https://boards.greenhouse.io/stripe -> token = stripe
    m = re.search(r"greenhouse\.io/([A-Za-z0-9_-]+)/?$", base_url or "")
    if not m:
        raise ValueError(f"greenhouse board needs a company URL: {base_url}")
    token = m.group(1)
    r = requests.get(
        f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true",
        headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("title") or "", "company": token,
        "location": j.get("location", {}).get("name", "") if isinstance(
            j.get("location"), dict) else (j.get("location") or ""),
        "url": j.get("absolute_url") or "",
        "remote": int(bool(REMOTE_RE.search(j.get("location", {}).get(
            "name", "") if isinstance(j.get("location"), dict)
            else (j.get("location") or "")))),
        "snippet": _strip_html(j.get("content", ""))[:400],
        "fulltext": _strip_html(j.get("content", "")),
    } for j in r.json().get("jobs", [])]


def search_lever(keywords, base_url=None):
    # base_url like https://jobs.lever.co/company -> company handle
    m = re.search(r"jobs\.lever\.co/([A-Za-z0-9_-]+)/?$", base_url or "")
    if not m:
        raise ValueError(f"lever board needs a company URL: {base_url}")
    handle = m.group(1)
    r = requests.get(f"https://api.lever.co/v0/postings/{handle}?mode=json",
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("text") or "", "company": handle,
        "location": (j.get("categories") or {}).get("location", ""),
        "url": j.get("hostedUrl") or j.get("applyUrl") or "",
        "remote": int("remote" in ((j.get("categories") or {})
                                   .get("location", "") or "").lower()
                      or j.get("workplaceType") == "remote"),
        "snippet": _strip_html(((j.get("descriptionPlain") or j.get("description")
                                 or "")))[:400],
        "fulltext": _strip_html(j.get("descriptionPlain")
                                or j.get("description") or ""),
    } for j in r.json()]


def search_ashby(keywords, base_url=None):
    m = re.search(r"ashbyhq\.com/([A-Za-z0-9_-]+)/?$", base_url or "")
    if not m:
        raise ValueError(f"ashby board needs a company URL: {base_url}")
    slug = m.group(1)
    r = requests.get(
        f"https://api.ashbyhq.com/posting-api/job-board/{slug}",
        headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("title") or "", "company": slug,
        "location": j.get("location") or "",
        "url": j.get("jobUrl") or j.get("applyUrl") or "",
        "remote": int(bool(j.get("isRemote"))
                      or j.get("workplaceType") in ("Remote", "remote")),
        "snippet": (j.get("descriptionPlain") or "")[:400],
        "fulltext": j.get("descriptionPlain") or "",
    } for j in r.json().get("jobs", []) if j.get("isListed", True)]


def search_workable(keywords, base_url=None):
    m = re.search(r"workable\.com/([A-Za-z0-9_-]+)/?$", base_url or "")
    if not m:
        raise ValueError(f"workable board needs a company URL: {base_url}")
    slug = m.group(1)
    r = requests.get(
        f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true",
        headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("title") or "", "company": slug,
        "location": " ".join(x for x in (j.get("city"), j.get("state"),
                                         j.get("country")) if x),
        "url": f"https://apply.workable.com/{slug}/j/{j.get('shortcode')}/",
        "remote": int(bool(j.get("telecommuting"))),
        "snippet": _strip_html(j.get("description", ""))[:400],
        "fulltext": _strip_html(j.get("description", "")),
    } for j in r.json().get("jobs", [])]


def search_recruitee(keywords, base_url=None):
    m = re.search(r"([A-Za-z0-9_-]+)\.recruitee\.com", base_url or "")
    if not m:
        raise ValueError(f"recruitee board needs a company URL: {base_url}")
    slug = m.group(1)
    r = requests.get(f"https://{slug}.recruitee.com/api/offers/",
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("title") or "", "company": slug,
        "location": j.get("location") or j.get("city") or "",
        "url": j.get("careers_url") or "",
        "remote": int(bool(j.get("remote"))),
        "snippet": _strip_html(j.get("description", ""))[:400],
        "fulltext": _strip_html((j.get("description") or "") + " "
                                + (j.get("requirements") or "")),
    } for j in r.json().get("offers", [])]


def search_smartrecruiters(keywords, base_url=None):
    m = re.search(r"/companies/([A-Za-z0-9_-]+)", base_url or "")
    if not m:
        raise ValueError(f"smartrecruiters board needs a company URL: {base_url}")
    slug = m.group(1)
    r = requests.get(
        f"https://api.smartrecruiters.com/v1/companies/{slug}/postings"
        "?limit=100", headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return [{
        "title": j.get("name") or "", "company": slug,
        "location": (j.get("location") or {}).get("city", ""),
        "url": f"https://jobs.smartrecruiters.com/{slug}/{j.get('id')}",
        "remote": int(bool((j.get("location") or {}).get("remote"))),
        "snippet": "", "fulltext": j.get("name", ""),
    } for j in r.json().get("content", [])]


ADAPTERS = {
    "remoteok": search_remoteok,
    "remotive": search_remotive,
    "arbeitnow": search_arbeitnow,
    "greenhouse": search_greenhouse,
    "lever": search_lever,
    "ashby": search_ashby,
    "workable": search_workable,
    "recruitee": search_recruitee,
    "smartrecruiters": search_smartrecruiters,
}


def match_score(job):
    """0-100 heuristic for the target profile: remote Senior Python Backend
    Engineer with LLM/RAG/AI exposure. Each criterion is 25 points; a job
    missing ANY criterion scores 0 and is filtered out. Python and AI are
    matched against the full description (`fulltext`), not just the title."""
    text = " ".join([job["title"], job.get("fulltext") or job.get("snippet") or ""])
    remote = bool(job.get("remote") or REMOTE_RE.search(job.get("location") or ""))
    senior = bool(SENIOR_RE.search(job["title"]))
    python = bool(PYTHON_RE.search(text))
    backend = bool(BACKEND_RE.search(job["title"]))
    ai = bool(AI_RE.search(text))
    if not (remote and senior and python and backend and ai):
        return 0
    return 100


def main():
    args = sys.argv[1:]
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA)
    db.executemany(
        "INSERT OR IGNORE INTO boards VALUES (?,?,?,?,?,?,?)",
        [(n, a, u, au, st, note, date.today().isoformat())
         for n, a, u, au, st, note in SEED_BOARDS])

    if "--list-boards" in args:
        print(f"{'Board':<14} {'adapter':<11} {'auth':<8} {'status':<12} notes")
        for row in db.execute("SELECT name,adapter,auth,status,notes FROM boards "
                              "ORDER BY name"):
            print(f"{row[0]:<14} {row[1]:<11} {row[2]:<8} {row[3]:<12} "
                  f"{(row[4] or '')[:70]}")
        return

    add = None
    if "--add-board" in args:
        add = args[args.index("--add-board") + 1]
    if add:
        name, adapter, url = add.split("|")
        auth = "browser" if adapter == "browser" else "public"
        db.execute("INSERT OR REPLACE INTO boards VALUES (?,?,?,?,?,?,?)",
                   (name, adapter, url, auth,
                    "auth-needed" if auth == "browser" else "active",
                    "added via --add-board", date.today().isoformat()))
        db.commit()
        print(f"Board registered: {name} (adapter={adapter}, auth={auth})")
        return

    only = None
    if "--boards" in args:
        only = [b.strip().lower() for b in
                args[args.index("--boards") + 1].split(",")]
    keywords = None
    if "--keywords" in args:
        keywords = args[args.index("--keywords") + 1]

    new_count = total = 0
    rows = []
    for name, adapter, base_url, auth, status in db.execute(
            "SELECT name,adapter,base_url,auth,status FROM boards "
            "WHERE status != 'blocked' ORDER BY name").fetchall():
        if only and name.lower() not in only:
            continue
        if auth == "browser":
            rows.append((name, "— browser-auth board (use apply_browser.py) —",
                         "", "", "", ""))
            continue
        fn = ADAPTERS.get(adapter)
        if not fn:
            rows.append((name, f"ERROR: unknown adapter '{adapter}'", "", "", "", ""))
            continue
        try:
            jobs = fn(keywords, base_url)
        except Exception as exc:  # noqa: BLE001
            rows.append((name, f"ERROR: {str(exc)[:90]}", "", "", "", ""))
            continue
        for j in jobs:
            if not j.get("url"):
                continue
            j["match_score"] = match_score(j)
            if j["match_score"] < 60:  # not remote-senior-python enough
                continue
            cur = db.execute("SELECT 1 FROM jobs WHERE url = ?", (j["url"],))
            is_new = cur.fetchone() is None
            db.execute(
                "INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                (j["url"], name, j["title"], j["company"], j["location"],
                 j.get("remote", 0), j["match_score"], j.get("snippet", ""),
                 date.today().isoformat()))
            total += 1
            if is_new:
                new_count += 1
            rows.append((name, j["title"], j["company"], j["location"],
                         j["match_score"], j["url"]))
    db.commit()

    print(f"{'Board':<12} {'Score':<6} {'Title':<44} {'Company':<22} URL")
    print("-" * 120)
    for b, t, c, l, s, u in rows:
        print(f"{b:<12} {str(s):<6} {t[:44]:<44} {c[:22]:<22} {u[:40]}")
    print("-" * 120)
    print(f"{total} matching jobs ({new_count} new). DB: {DB_PATH}")
    print("Filter: remote + senior/staff/lead + python, score >= 60. "
          "Lower with --min-score N.")


if __name__ == "__main__":
    main()
