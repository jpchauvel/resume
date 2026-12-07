#!/usr/bin/env python3
"""Harvest job offers into data/db.json.

Discovery lanes, fastest first:
  1. curl_cffi (Chrome TLS/JA3 impersonation) — HN Algolia API, ATS job
     APIs, any JSON endpoint. Fast and quiet; plain `requests` fingerprints
     get blocked, this doesn't.
  2. Lightpanda over CDP (`LP.dump`) — for JS-rendered pages curl_cffi
     can't read.
  3. LinkedIn is NOT harvested here: it is AI-steered through the
     Playwright MCP with the owner's own session (see SKILL.md).

Usage:
  python3 harvest.py --target "senior python backend engineer, LLM, RAG, AI" \
                     [--min-score 70] [--hn] [--max-hn-threads 3] \
                     [greenhouse:anthropic] [ashby:cerebras] ...

PEP 723: run with `uv run harvest.py`.
"""
# /// script
# dependencies = ["curl_cffi"]
# ///

import datetime
import fcntl
import json
import os
import re
import sys
import time

import curl_cffi

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(SKILL_DIR, "data", "db.json")
HN = "https://hn.algolia.com/api/v1"
IMPERSONATE = "chrome"


# --- target profile ---------------------------------------------------------

def compile_profile(target: str) -> dict:
    """Split the wizard's target string into seniority/title/skill regexes.

    Comma-separated phrases are decomposed into words: role words go to
    the title dimension, everything else is an individually required
    skill keyword (word-boundary matched)."""
    ROLE = re.compile(r"^(engineer|developer|manager|scientist|architect)$",
                      re.I)
    title_kw, skill_kw = [], []
    for phrase in re.split(r"[,;]", target):
        for word in phrase.lower().split():
            w = word.strip(".,;:")
            if len(w) < 3:
                continue
            (title_kw if ROLE.search(w) else skill_kw).append(w)
    OR_SETS = {
        "backend": r"(backend|back[- ]end|platform|infrastructure|server)",
        "back-end": r"(backend|back[- ]end|platform|infrastructure|server)",
        "llm": r"(llm|llms|large language model)",
        "rag": r"(rag|retrieval[- ]augmented)",
        "ai": r"(ai|a\.i\.|artificial intelligence|machine learning|ml|genai)",
    }
    return {
        "require_ai": bool(re.search(r"\b(llm|rag|ai|machine learning|genai)\b",
                                     target, re.I)),
        "senior": re.compile(
            r"\b(senior|sr\.?|staff|lead|principal|head of)", re.I),
        "title": re.compile("|".join(title_kw), re.I) if title_kw
                 else re.compile(r"."),
        "skills": [re.compile(OR_SETS.get(k, rf"\b{re.escape(k)}\b"), re.I)
                   for k in skill_kw],
        "ai": re.compile(r"\b(llm|llms|rag|ai|a\.i\.|artificial intelligence"
                         r"|machine learning|genai|generative)\b", re.I),
        "remote": re.compile(r"\b(remote|anywhere|worldwide|distribu)", re.I),
    }


def match_score(job: dict, prof: dict) -> int:
    text = f'{job["title"]} {job.get("text", "")}'
    required = [bool(prof["title"].search(text)),
                bool(prof["senior"].search(text))]
    if prof.get("require_ai"):
        required.append(bool(prof["ai"].search(text)))
    required += [bool(rx.search(text)) for rx in prof["skills"]]
    if not all(required):
        return 0
    return 100 if prof["remote"].search(text) else 80


# --- HTTP (curl_cffi, Chrome fingerprint) -----------------------------------

def http_get(url: str, **kw):
    r = curl_cffi.get(url, impersonate="chrome", timeout=30, **kw)
    r.raise_for_status()
    return r


TAG = re.compile(r"<[^>]+>")


# --- Hacker News: monthly Who-is-hiring threads -----------------------------

def harvest_hn(profile_text: str, max_threads: int = 3) -> list[dict]:
    prof = compile_profile(profile_text)
    out = []
    r = http_get(f"{HN}/search_by_date", params={
        "tags": "ask_hn", "query": "who is hiring", "hitsPerPage": 20})
    hits = [h for h in r.json().get("hits", [])
            if re.search(r"who is hiring", h.get("title", ""), re.I)][:max_threads]
    for hit in hits:
        item = http_get(f"{HN}/items/{hit['objectID']}").json()
        for comment in item.get("children", []):
            html, cid = comment.get("text") or "", comment.get("id")
            if not html:
                continue
            m = re.search(r'href="(https?://[^")]+)"', html)
            text = TAG.sub(" ", html)
            chunks = [t.strip() for t in re.split(r"\s*[|–—]", text,
                                                  maxsplit=6)]
            if chunks and re.match(r"location", chunks[0], re.I):
                chunks = chunks[1:]  # 'Location: X | Company | ...'
            company = next((c.split(":", 1)[-1].strip() if i == 0 else c
                            for i, c in enumerate(chunks) if c), "HN")[:60]
            job = {
                "title": text[:90], "company": company,
                 "url": m.group(1) if m else
                     f"https://news.ycombinator.com/item?id={cid}",
                 "hn_item": f"https://news.ycombinator.com/item?id={cid}",
                 "source": "hn", "text": text[:3000],
            }
            job["match_score"] = match_score(job, prof)
            if job["match_score"]:
                out.append(job)
        time.sleep(1.5)  # polite
    return out


# --- ATS board APIs ---------------------------------------------------------

def harvest_greenhouse(slug: str, profile_text: str) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    out = []
    for j in r.json().get("jobs", []):
        job = {"title": j.get("title", ""), "company": slug,
               "url": f"https://boards.greenhouse.io/{slug}/jobs/{j['id']}",
               "source": "greenhouse",
               "text": TAG.sub(" ", j.get("content", ""))[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


def harvest_ashby(slug: str, profile_text: str) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    out = []
    for j in r.json().get("jobs", []):
        if not j.get("isListed", True):
            continue
        job = {"title": j.get("title", ""), "company": slug,
               "url": j.get("jobUrl") or
                      f"https://jobs.ashbyhq.com/{slug}/{j.get('id')}",
               "source": "ashby",
               "text": f'{j.get("location", "")} {j.get("descriptionPlain", "")}'[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


# --- lightpanda render lane (JS-rendered boards) ----------------------------

def render(url: str, wait_ms: int = 2500) -> dict:
    """Render a JS-heavy page through a running `lightpanda serve`
    (ws://127.0.0.1:9222) and return {"title", "markdown"}."""
    import subprocess
    code = f"""
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("ws://127.0.0.1:9222")
    ctx = b.new_context(); page = ctx.new_page()
    page.goto({url!r}, timeout=45000)
    page.wait_for_timeout({int(wait_ms)})
    c = ctx.new_cdp_session(page)
    print(repr((page.title(), c.send("LP.dump", {{"format": "markdown"}})["content"])))
    page.close(); ctx.close(); b.close()
"""
    r = subprocess.run(["uv", "run", "--quiet", "--with", "playwright",
                        "python", "-c", code],
                       capture_output=True, text=True, timeout=120)
    title, md = eval(r.stdout)  # noqa: S307 (own trusted output)
    return {"title": title, "markdown": md}


# --- db.json: the registry (exclusive-locked JSON) --------------------------

def load_db() -> dict:
    if os.path.exists(DB_PATH):
        with open(DB_PATH) as f:
            return json.load(f)
    return {"meta": {"created": datetime.date.today().isoformat()}, "jobs": []}


def save_db(db: dict) -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with open(DB_PATH + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tmp = DB_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(db, f, indent=1, ensure_ascii=False)
        os.replace(tmp, DB_PATH)


def upsert(db: dict, job: dict) -> bool:
    """Dedupe by any canonical URL; enriched records are never overwritten."""
    candidates = {job["url"], job.get("hn_item", "")}
    for j in db["jobs"]:
        known = {j.get("url", ""), j.get("canonical_url", ""),
                 j.get("source_url", ""), j.get("hn_item", "")}
        if candidates & known:
            return False  # already registered; keep existing (enriched) record
    job["status"] = "discovered"
    db["jobs"].append(job)
    return True


def main() -> None:
    argv = sys.argv[1:]

    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    target = opt("--target") or input("Target profile> ")
    min_score = int(opt("--min-score", "70"))
    db = load_db()
    new = 0

    sources = [a for a in argv
               if re.fullmatch(r"(greenhouse|ashby|lever):[A-Za-z0-9_-]+", a)]
    if "--render" in argv:
        d = render(opt("--render"))
        print(d["title"], "\n", d["markdown"][:4000])
        return
    if "--hn" in argv or "--all" in argv:
        for job in harvest_hn(target, int(opt("--max-hn-threads", "3"))):
            if job["match_score"] >= min_score and upsert(db, job):
                new += 1
                print(f'  hn         {job["match_score"]:3d}  '
                      f'{job["company"][:22]:22s} {job["url"][:70]}')
    for spec in sources:
        ats, slug = spec.split(":", 1)
        fn = {"greenhouse": harvest_greenhouse, "ashby": harvest_ashby}.get(ats)
        for job in (fn or (lambda *a: []))(slug, target):
            if job["match_score"] >= min_score and upsert(db, job):
                new += 1
                print(f'  {ats:10s} {job["match_score"]:3d}  '
                      f'{job["company"][:22]:22s} {job["url"][:70]}')

    save_db(db)
    print(f"\n{new} new job(s) -> {DB_PATH} (total {len(db['jobs'])})")


if __name__ == "__main__":
    main()
