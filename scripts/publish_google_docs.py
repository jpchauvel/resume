#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf>=4.0"]
# ///
"""Publish the résumé PDFs as Google Docs documents.

Designed to run in GitHub Actions (see .github/workflows/release.yml).
It acts as the account owner through a 3-legged OAuth refresh token
(GOOGLE_OAUTH_REFRESH_TOKEN, minted once with
scripts/google_oauth_token.py): Google service accounts on consumer
(gmail.com) accounts cannot create Drive content ("Service Accounts do
not have storage quota"), so OAuth delegation is the supported path.
The documents are created in the owner's own Drive.

For each PDF this script:
  1. exchanges the refresh token for a short-lived access token
     (documents scope),
  2. extracts the text with pypdf (the repo's text-extraction
     convention),
  3. creates a Google Docs document titled "<document> (release <ref>)"
     via POST /v1/documents,
  4. inserts the extracted text via documents.batchUpdate insertText.

The Docs API creates text documents; it cannot convert PDFs (Drive
conversion does not accept PDF→Docs), so the published documents carry
the extracted text, not the typeset layout. The typeset PDFs remain on
the GitHub Release.

Usage:
    GOOGLE_OAUTH_CLIENT_ID=... GOOGLE_OAUTH_CLIENT_SECRET=... \
    GOOGLE_OAUTH_REFRESH_TOKEN=... uv run scripts/publish_google_docs.py *.pdf
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DOCS_API = "https://docs.googleapis.com/v1/documents"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def access_token():
    """Exchange the stored refresh token for a short-lived access token."""
    client_id = os.environ.get("GOOGLE_OAUTH_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET")
    refresh = os.environ.get("GOOGLE_OAUTH_REFRESH_TOKEN")
    if not (client_id and client_secret and refresh):
        sys.exit(
            "publish-google-docs: GOOGLE_OAUTH_CLIENT_ID, "
            "GOOGLE_OAUTH_CLIENT_SECRET and GOOGLE_OAUTH_REFRESH_TOKEN must "
            "be set (mint the refresh token once with "
            "scripts/google_oauth_token.py).")
    data = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())["access_token"]
    except urllib.error.HTTPError as err:
        sys.exit(f"publish-google-docs: token refresh failed ({err.code}) — "
                 f"the refresh token may be revoked or expired. Re-run "
                 f"scripts/google_oauth_token.py.\n"
                 f"{err.read().decode(errors='replace')[:1000]}")


def api(method, url, body=None):
    """Call a Google API with the delegated access token."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + TOKEN,
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        sys.exit(f"publish-google-docs: {method} {url} -> {err.code}\n"
                 f"{err.read().decode(errors='replace')[:2000]}")


def pdf_text(path):
    from pypdf import PdfReader
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def main():
    global TOKEN
    if not os.environ.get("GOOGLE_OAUTH_REFRESH_TOKEN"):
        sys.exit("publish-google-docs: GOOGLE_OAUTH_REFRESH_TOKEN is not set — "
                 "mint one with scripts/google_oauth_token.py.")
    TOKEN = access_token()

    ref = os.environ.get("GITHUB_REF_NAME", "local")
    pdfs = [a for a in sys.argv[1:] if a.endswith(".pdf")]
    if not pdfs:
        sys.exit("publish-google-docs: no PDFs given.")

    created = []
    for pdf in pdfs:
        stem = pdf.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        title = f"{stem} (release {ref})"

        doc = api("POST", DOCS_API, {"title": title})
        document_id = doc["documentId"]

        text = pdf_text(pdf)
        api("POST", f"{DOCS_API}/{document_id}:batchUpdate", {
            "requests": [{
                "insertText": {
                    "location": {"index": 1},
                    "text": text,
                },
            }],
        })

        url = f"https://docs.google.com/document/d/{document_id}/edit"
        created.append((title, url))
        print(f"publish-google-docs: created {title}")
        print(f"  {url}")

    # Step summary for the Actions run page
    summary = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if summary:
        with open(summary, "a") as f:
            f.write("### Published to Google Docs\n\n")
            f.write("| Document | Link |\n|---|---|\n")
            for title, url in created:
                f.write(f"| {title} | [open]({url}) |\n")


if __name__ == "__main__":
    main()
