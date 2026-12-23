#!/usr/bin/env python3
"""Harvest job offers into data/db.json.

Discovery lanes, fastest first:
  1. curl_cffi (Chrome TLS/JA3 impersonation) — HN Algolia API, Remotive and
     GetOnBoard JSON APIs, WWR / Django Job Board / NoDesk RSS feeds,
     remoteyeah.com sitemap + SSR job pages, any ATS job API. Fast and
     quiet; plain `requests` fingerprints get blocked, this doesn't.
  2. Lightpanda over CDP (`LP.dump`) — for JS-rendered pages curl_cffi
     can't read (remote.co's job list is behind an Akamai bot check; only
     the render lane reaches it, start `lightpanda serve` first).
  3. LinkedIn and FlexJobs are NOT harvested here: LinkedIn is AI-steered
     through the Playwright MCP with the owner's own session; FlexJobs is
     paywalled (see SKILL.md).

Usage:
  python3 harvest.py --target "senior python backend engineer, LLM, RAG, AI" \
                     [--min-score 70] [--hn] [--remote] [--max-hn-threads 3] \
                     [--getonbrd-pages 1] [--max-remoteyeah 20] \
                     [greenhouse:anthropic] [ashby:cerebras] ...

  --remote runs every remote-board lane below; individual lanes:
    --remotive  --wwr  --django  --nodesk  --getonbrd  --remoteyeah
    --remoteco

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
import xml.etree.ElementTree as ET
from urllib.parse import unquote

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


# --- remote boards: JSON APIs ------------------------------------------------

def harvest_remotive(profile_text: str) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get("https://remotive.com/api/remote-jobs", params={"limit": 100})
    out = []
    for j in r.json().get("jobs", []):
        job = {"title": j.get("title", ""), "company": j.get("company_name", ""),
               "url": j["url"], "source": "remotive",
               "location": j.get("candidate_required_location", ""),
               "text": f'{j.get("candidate_required_location", "")} '
                       f'{TAG.sub(" ", j.get("description", ""))}'[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


def harvest_getonbrd(profile_text: str, pages: int = 1,
                     max_queries: int = 4) -> list[dict]:
    """GetOnBoard's search API is strict-AND full-text, so issue one
    request per target keyword and merge the results."""
    prof = compile_profile(profile_text)
    words = list(dict.fromkeys(
        w for w in re.split(r"[^a-z0-9]+", profile_text.lower()) if len(w) >= 3))
    out, seen = [], set()
    for query in words[:max_queries]:
        for page in range(1, pages + 1):
            r = http_get("https://www.getonbrd.cl/api/v0/search/jobs",
                         params={"query": query, "per_page": 100,
                                 "page": page})
            data = r.json().get("data", [])
            for j in data:
                if j["id"] in seen:
                    continue
                seen.add(j["id"])
                a = j["attributes"]
                job = {"title": a.get("title", ""), "company": "",
                       "url": (j.get("links") or {}).get("public_url", ""),
                       "source": "getonbrd",
                       "text": f'{a.get("remote_modality", "")} '
                               f'{a.get("remote_zone", "")} '
                               f'{a.get("seniority", "")} '
                               f'{TAG.sub(" ", a.get("description", ""))}'[:3000]}
                if isinstance(pub := a.get("published_at"), (int, float)):
                    job["date"] = datetime.datetime.fromtimestamp(
                        pub, datetime.timezone.utc).isoformat()
                job["match_score"] = match_score(job, prof)
                if job["match_score"]:
                    out.append(job)
            if len(data) < 100:
                break
            time.sleep(1.5)  # polite
    return out


# --- remote boards: RSS feeds ------------------------------------------------

def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def rss_items(xml_text: str) -> list[dict]:
    """Flatten an RSS/Atom feed into a list of {element: text} dicts."""
    root = ET.fromstring(xml_text.encode())
    items = []
    for item in root.iter("item"):
        items.append({local_name(el.tag): (el.text or "").strip()
                      for el in item})
    return items


def harvest_wwr(profile_text: str) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get("https://weworkremotely.com/remote-jobs.rss")
    out = []
    for it in rss_items(r.text):
        title = (it.get("title") or "").strip()
        company, _, role = title.partition(": ")
        job = {"title": (role or title).strip(),
               "company": company.strip() or "wwr",
               "url": it.get("link", ""), "source": "wwr",
               "location": it.get("region", ""),
               "text": f'{it.get("region", "")} {it.get("category", "")} '
                       f'{TAG.sub(" ", it.get("description", ""))}'[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


def slug_company(url: str, title: str, default: str) -> str:
    """djangojobboard slugs look like /5983/<title-slug>-<company-slug>/."""
    slug = unquote(url.rstrip("/").rsplit("/", 1)[-1])
    tslug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if tslug and slug.startswith(tslug + "-"):
        return slug[len(tslug) + 1:].replace("-", " ")[:60]
    return slug.replace("-", " ")[:60] or default


def harvest_djangojobboard(profile_text: str) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get("https://djangojobboard.com/feed/rss/")
    out = []
    for it in rss_items(r.text):
        url = it.get("link", "")
        job = {"title": (it.get("title") or "").strip(),
               "company": slug_company(url, it.get("title") or "", "django"),
               "url": url, "source": "django",
               "text": TAG.sub(" ", it.get("description", ""))[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


def harvest_nodesk(profile_text: str) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get("https://nodesk.co/remote-jobs/index.xml")
    out = []
    for it in rss_items(r.text):
        title = (it.get("title") or "").strip()
        role, sep, company = title.rpartition(" at ")
        job = {"title": (role if sep else title).strip(),
               "company": (company.strip() if sep else "nodesk"),
               "url": it.get("link", ""), "source": "nodesk",
               "text": TAG.sub(" ", it.get("description", ""))[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


def harvest_remoteco(profile_text: str) -> list[dict]:
    """remote.co's job list is JS-rendered behind an Akamai bot check —
    only the sanctioned lightpanda render lane can read it."""
    prof = compile_profile(profile_text)
    try:
        md = render("https://remote.co/remote-jobs/")["markdown"]
    except Exception:
        print("  remoteco  —  skipped: start `lightpanda serve --host "
              "127.0.0.1 --port 9222` first")
        return []
    out = []
    matches = list(re.finditer(
        r"### \[([^\]]+)\]\((https://remote\.co/job-details/[^)]+)\)", md))
    if not matches:
        print("  remoteco  —  no job links rendered (bot challenge page or "
              "layout change); retry later")
        return []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
        seg = md[m.end():end]
        c = re.search(r"#### ([^\n]+)", seg)
        job = {"title": m.group(1).strip(),
               "company": c.group(1).strip() if c else "remote.co",
               "url": m.group(2), "source": "remoteco",
               "text": seg[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
    return out


# --- remoteyeah: sitemap prefilter -> SSR job pages --------------------------

def harvest_remoteyeah(profile_text: str, max_fetch: int = 20) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get("https://remoteyeah.com/sitemap-jobs-1.xml")
    urls = re.findall(r"<loc>(https://remoteyeah\.com/jobs/[^<]+)</loc>",
                      r.text)
def harvest_remoteyeah(profile_text: str, max_fetch: int = 20) -> list[dict]:
    prof = compile_profile(profile_text)
    r = http_get("https://remoteyeah.com/sitemap-jobs-1.xml")
    entries = re.findall(
        r"<loc>(https://remoteyeah\.com/jobs/[^<]+)</loc>"
        r"(?:.*?<lastmod>([^<]+)</lastmod>)?", r.text, re.S)
    # Pre-filter on the slug (title + company words) with the title/
    # seniority dimensions only — skills need the page body, so full
    # scoring happens after the fetch. Newest slugs first (the sitemap
    # keeps expired URLs too: those pages answer 410 and are skipped).
    weak = dict(prof, skills=[], require_ai=False)
    cands = []
    for u, lastmod in entries:
        s = match_score({"title": u.rsplit("/", 1)[-1].replace("-", " "),
                         "text": ""}, weak)
        if s:
            cands.append((lastmod, s, u))
    cands.sort(key=lambda e: (e[0], e[1]), reverse=True)  # newest, then score
    out = []
    for _, _, url in cands[:max_fetch]:
        try:
            page = http_get(url)
        except Exception:
            continue  # expired listing (HTTP 410) etc.
        m = re.search(r"<title>([^<]*)</title>", page.text)
        title = (m.group(1).strip() if m else "")
        role, sep, company = title.rpartition(" at ")
        start = page.text.find("<h2>Description:</h2>")
        end = page.text.find("Related jobs", start)
        body = page.text[start:end if end > 0 else start + 20000]
        job = {"title": (role if sep else title).strip(),
               "company": (company.strip() or "remoteyeah"),
               "url": url, "source": "remoteyeah",
               "text": TAG.sub(" ", body)[:3000]}
        job["match_score"] = match_score(job, prof)
        if job["match_score"]:
            out.append(job)
        time.sleep(1.0)  # polite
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
    candidates = {u for u in (job["url"], job.get("hn_item", "")) if u}
    for j in db["jobs"]:
        known = {u for u in (j.get("url", ""), j.get("canonical_url", ""),
                             j.get("source_url", ""), j.get("hn_item", ""))
                 if u}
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
    boards = {
        "remotive": harvest_remotive, "wwr": harvest_wwr,
        "django": harvest_djangojobboard, "nodesk": harvest_nodesk,
        "getonbrd": harvest_getonbrd, "remoteyeah": harvest_remoteyeah,
        "remoteco": harvest_remoteco,
    }
    lanes = ({k: {} for k in boards} if "--remote" in argv else
             {k: {} for k in boards if f"--{k}" in argv})
    if "getonbrd" in lanes:
        lanes["getonbrd"] = {"pages": int(opt("--getonbrd-pages", "1"))}
    if "remoteyeah" in lanes:
        lanes["remoteyeah"] = {"max_fetch": int(opt("--max-remoteyeah", "20"))}
    for name, kw in lanes.items():
        for job in boards[name](target, **kw):
            if job["match_score"] >= min_score and upsert(db, job):
                new += 1
                print(f'  {name:10s} {job["match_score"]:3d}  '
                      f'{job["company"][:22]:22s} {job["url"][:70]}')

    save_db(db)
    print(f"\n{new} new job(s) -> {DB_PATH} (total {len(db['jobs'])})")


if __name__ == "__main__":
    main()
