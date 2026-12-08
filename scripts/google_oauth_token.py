#!/usr/bin/env python3
"""One-time helper: consent as the account owner and mint a Google OAuth
refresh token for the release workflow's Google Docs publishing.

Google service accounts on consumer (gmail.com) accounts cannot create
Drive content ("Service Accounts do not have storage quota"), so the
release workflow acts as the account owner through a 3-legged OAuth
refresh token instead.

Prerequisites (Google Cloud project my-resume-517100):
  1. OAuth consent screen configured (External). Publish it to
     "In production" — refresh tokens issued to apps in "Testing"
     expire after 7 days. With only the documents scope you may see an
     "unverified app" warning; that is expected and safe here (it is
     your own app and your own account).
  2. Credentials -> Create credentials -> OAuth client ID -> Desktop app.
     Copy the client ID and client secret.

Usage:
    python3 scripts/google_oauth_token.py

    # also store everything as GitHub repo secrets (requires gh):
    python3 scripts/google_oauth_token.py --set-secrets

The script starts a local HTTP listener on http://localhost:8080,
opens the consent page in your browser, and prints the resulting
refresh token (never sent anywhere except, with --set-secrets, to the
GitHub repository's secret store).
"""

import argparse
import http.server
import json
import os
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser

CLIENT_ID = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
CLIENT_SECRET = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
REDIRECT_URI = "http://localhost:8080"
# Only the Docs scope: creating the documents is all the workflow needs.
# (drive.* scopes are "restricted" and would force Google verification.)
SCOPES = ["https://www.googleapis.com/auth/documents"]
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SECRETS = {
    "GOOGLE_OAUTH_CLIENT_ID": CLIENT_ID,
    "GOOGLE_OAUTH_CLIENT_SECRET": CLIENT_SECRET,
}


def exchange(code, code_verifier=None):
    data = {
        "code": code,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    if code_verifier:
        data["code_verifier"] = code_verifier
    req = urllib.request.Request(TOKEN_URL, data=urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


class Callback(http.server.BaseHTTPRequestHandler):
    result = {}

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        Callback.result = {k: v[0] for k, v in query.items()}
        self.send_response(200)
        self.end_headers()
        ok = "code" in Callback.result
        self.wfile.write(b"<h1>Google OAuth %s</h1><p>You can close this tab.</p>"
                         % (b"authorized - return to the terminal" if ok
                            else b"failed - see the terminal"))

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set-secrets", action="store_true",
                    help="store the credentials as GitHub repo secrets via gh")
    args = ap.parse_args()

    if not CLIENT_ID or not CLIENT_SECRET:
        sys.exit("google_oauth_token: set GOOGLE_OAUTH_CLIENT_ID and "
                 "GOOGLE_OAUTH_CLIENT_SECRET (create a Desktop-app OAuth "
                 "client in the Google Cloud console first).")

    # PKCE: public-style hardening even for a confidential client.
    import base64
    import hashlib
    import secrets as pysecrets
    verifier = pysecrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()

    state = pysecrets.token_urlsafe(16)
    params = urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "access_type": "offline",
        "prompt": "consent",  # force a refresh token, not a silent re-auth
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    server = http.server.HTTPServer(("localhost", 8080), Callback)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    print("Opening the Google consent page in your browser...")
    print(f"  {AUTH_URL}?{params}"[:120] + " ...")
    webbrowser.open(f"{AUTH_URL}?{params}")

    while "code" not in Callback.result and "error" not in Callback.result:
        import time
        time.sleep(0.2)
    server.shutdown()

    if "error" in Callback.result:
        sys.exit(f"google_oauth_token: consent failed: {Callback.result['error']}")

    if Callback.result.get("state") != state:
        sys.exit("google_oauth_token: state mismatch — aborting.")

    tokens = exchange(Callback.result["code"], verifier)
    refresh = tokens.get("refresh_token")
    if not refresh:
        sys.exit("google_oauth_token: no refresh token returned — consent "
                 "again with prompt=consent (the script already forces this) "
                 "or remove the app's grant at "
                 "https://myaccount.google.com/permissions and retry.")
    print("\nRefresh token obtained.")
    print(f"  scopes: {tokens.get('scope')}")
    print(f"  refresh token: {refresh[:12]}... (full value printed below)\n")
    print(refresh)

    if args.set_secrets:
        for name, value in {**SECRETS, "GOOGLE_OAUTH_REFRESH_TOKEN": refresh}.items():
            subprocess.run(["gh", "secret", "set", name, "--body", value], check=True)
            print(f"  gh secret set {name} - OK")


if __name__ == "__main__":
    main()
