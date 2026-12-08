#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pypdf>=4.0"]
# ///
"""Publish the résumé PDFs as Google Docs documents.

Designed to run in GitHub Actions (see .github/workflows/release.yml)
behind google-github-actions/auth@v2 with Workload Identity Federation:
the auth action exchanges the workflow's OIDC token for a service-account
access token, exported as GOOGLE_OAUTH_ACCESS_TOKEN. No stored Google
secrets are involved.

For each PDF this script:
  1. extracts the text with pypdf (the repo's text-extraction convention),
  2. creates a Google Docs document titled "<document> (release <ref>)"
     via POST /v1/documents,
  3. inserts the extracted text via documents.batchUpdate insertText,
  4. shares the document with GOOGLE_OWNER_EMAIL as writer (so the owner
     can actually see it — the service account owns what it creates),
  5. optionally moves it into the Drive folder GOOGLE_DRIVE_FOLDER_ID
     (a folder the owner has shared with the service account).

The Docs API creates text documents; it cannot convert PDFs (Drive
conversion does not accept PDF→Docs), so the published documents carry
the extracted text, not the typeset layout. The typeset PDFs remain on
the GitHub Release.

Usage:
    uv run scripts/publish_google_docs.py *.pdf
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DOCS_API = "https://docs.googleapis.com/v1/documents"
DRIVE_API = "https://www.googleapis.com/drive/v3/files"
SCOPE_WARNING = (
    "publish-google-docs: GOOGLE_OAUTH_ACCESS_TOKEN is not set — the "
    "google-github-actions/auth step is missing or failed."
)


def api(method, url, body=None):
    """Call a Google API with the workload-identity access token."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "Bearer " + os.environ["GOOGLE_OAUTH_ACCESS_TOKEN"],
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")[:2000]
        message = (f"publish-google-docs: {method} {url} -> {err.code}\n{detail}")
        if err.code in (403, 404) and url.startswith(DRIVE_API):
            raise RuntimeError(message)  # sharing/moving is best-effort
        sys.exit(message)


def pdf_text(path):
    from pypdf import PdfReader
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def share(document_id, owner_email):
    try:
        api("POST",
            f"{DRIVE_API}/{document_id}/permissions?sendNotificationEmail=false"
            f"&fields=id",
            {"role": "writer", "type": "user", "emailAddress": owner_email})
    except RuntimeError as err:
        print(f"publish-google-docs: WARNING — could not share {document_id} "
              f"with {owner_email}: {err}", file=sys.stderr)


def move_to_folder(document_id, folder_id):
    try:
        api("PATCH",
            f"{DRIVE_API}/{document_id}"
            f"?addParents={urllib.parse.quote(folder_id)}&fields=id,parents",
            {})
    except RuntimeError as err:
        print(f"publish-google-docs: WARNING — could not move {document_id} "
              f"into folder {folder_id}: {err}", file=sys.stderr)


def main():
    token = os.environ.get("GOOGLE_OAUTH_ACCESS_TOKEN")
    if not token:
        sys.exit(SCOPE_WARNING)

    owner = os.environ.get("GOOGLE_OWNER_EMAIL", "")
    folder = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "")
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

        if owner:
            share(document_id, owner)
        if folder:
            move_to_folder(document_id, folder)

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
