# The Stack — verified commands and quirks

Verified live from this machine, 2026-12-07. Everything here was executed
at least once before being written down.

## curl_cffi (lexiforest) — the discovery HTTP client

Python HTTP client on curl-impersonate: real Chrome TLS/JA3 + HTTP/2
fingerprints and header set. Use it for every plain-HTTP discovery call
(APIs, HN Algolia, ATS boards). Plain `requests` fingerprints get blocked
by half the internet; this doesn't.

```python
# /// script
# dependencies = ["curl_cffi"]
# ///
import curl_cffi
r = curl_cffi.get(url, impersonate="chrome", timeout=30)   # latest Chrome
r = curl_cffi.get(url, impersonate="chrome", proxies={"https": "http://127.0.0.1:3128"})
s = curl_cffi.requests.Session(impersonate="chrome")       # cookies persist
```

- `impersonate="chrome"` tracks the latest browser version; pin
  `"chrome110"`-style only for reproducibility.
- Default headers ride along with impersonation; don't set your own
  User-Agent (it breaks the fingerprint coherence).
- CLI exists too: `curl-cffi get <url>` (impersonates Chrome by default).

## Lightpanda (installed at ~/.local/bin/lightpanda, v1.0.7)

Headless browser built for agents — 9× less memory than Chrome, JS
execution, CDP server. Use for JS-rendered harvesting where curl_cffi
gets an empty shell.

```bash
~/.local/bin/lightpanda serve --host 127.0.0.1 --port 9222
```

```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("ws://127.0.0.1:9222")
    context = browser.new_context()          # state resets on disconnect
    page = context.new_page()
    page.goto(url, timeout=45000)
    client = context.new_cdp_session(page)
    md = client.send("LP.dump", {"format": "markdown"})["content"]
    tree = client.send("LP.getSemanticTree") # compact outline, node ids
    # LP.clickNode / LP.fillNode drive by node id; LP.getPageStatus
    # distinguishes blocked from empty pages
    page.close(); context.close(); browser.close()
```

Quirks verified:
- One browser context per CDP connection; up to 16 pages; state resets
  on disconnect (no persistent login through Lightpanda — auth-walled
  boards go through Playwright MCP or real Chromium instead).
- Install/update: `curl -fsSL https://pkg.lightpanda.io/install.sh | bash -s "1.0.7"`
- `--obey-robots` flag if you want it to respect robots.txt for you.
- It is NOT a stealth browser for hard targets (Cloudflare-protected
  pages may still challenge it) — those go to the Chromium lane.

## Playwright (Python + MCP)

- **Script lane** (`form_pilot.py`): connect_over_cdp to Lightpanda for
  JS-heavy forms, or `launch(headless=False)` real Chromium for
  auth/stealth-sensitive flows.
- **AI-steering lane** (Playwright MCP, already connected in Code Mode):
  `browser_navigate` → `browser_snapshot` (accessibility tree — the
  reliable DOM evidence) → `browser_fill_form` / `browser_click` /
  `browser_file_upload` / `browser_run_code_unsafe` for anything exotic.
  This is how the agent itself drives pages when a form defeats the
  script — and the only lane used for LinkedIn (owner's own session).

## Which lane for which job (decision order)

1. **JSON API or static HTML** → curl_cffi (harvest.py).
2. **JS-rendered but public** → Lightpanda CDP.
3. **Needs login, or form is adversarial** → Playwright MCP driven by the
   agent, or form_pilot.py on real Chromium with the owner present.

## Anti-challenge posture (avoid, never defeat)

- Real browser fingerprints end-to-end (curl_cffi TLS coherence,
  matching User-Agent, viewport, Accept-Language).
- Human pacing: 30–90 s jittered pauses between applications; shards
  staggered; never parallel-burst one board.
- Warm sessions: the owner's own logged-in profiles, reused cookies.
- If a CAPTCHA or human-only challenge appears: that application is
  marked `status: challenge` in db.json and the browser is handed to the
  owner. Solving challenges programmatically is out of scope — by policy,
  not by limitation.

## Verified dead ends (don't re-litigate)

- Unauthenticated apply APIs: none exist at Greenhouse / Ashby /
  SmartRecruiters / Lever (org keys or browser-minted tokens required).
- Google sign-in inside automated browsers: blocked by Google ("this
  browser or app may not be secure") — always use email+password.
- GetOnBoard: TLS unreachable from this network.
