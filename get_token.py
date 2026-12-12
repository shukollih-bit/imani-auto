#!/usr/bin/env python3
"""Run ONCE on your own computer to connect the program to your YouTube channel.

  1. Put the client_secret.json you downloaded from Google Cloud next to this file.
  2. python get_token.py
  3. A browser opens: log in with the Google account that owns the Imani channel,
     pick the Imani channel, and allow access. (If you see "Google hasn't verified this app",
     click Advanced → Go to ... (unsafe). It's your own app, so that's expected.)
  4. Copy the three values it prints into GitHub → Settings → Secrets → Actions.
"""
import http.server
import json
import secrets
import socket
import sys
import urllib.parse
import webbrowser
from pathlib import Path

import requests

SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube"


def main():
    p = Path(sys.argv[1] if len(sys.argv) > 1 else "client_secret.json")
    if not p.exists():
        sys.exit(f"Can't find {p}. Download it from Google Cloud → Credentials → your OAuth client → Download JSON.")
    cfg = json.loads(p.read_text())
    c = cfg.get("installed") or cfg.get("web")
    client_id, client_secret = c["client_id"], c["client_secret"]

    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    redirect = f"http://127.0.0.1:{port}"
    state = secrets.token_urlsafe(16)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent", "state": state,
    })

    result = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in q.items()})
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write("<h2>U lidh! Mund ta mbyllësh këtë dritare.</h2>".encode())

        def log_message(self, *a):
            pass

    print("Opening the browser… if it doesn't open, paste this link:\n", url)
    webbrowser.open(url)
    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    while "code" not in result and "error" not in result:
        srv.handle_request()

    if result.get("state") != state or "code" not in result:
        sys.exit(f"Login failed: {result}")

    r = requests.post("https://oauth2.googleapis.com/token", data={
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    }, timeout=30)
    r.raise_for_status()
    tok = r.json()
    if "refresh_token" not in tok:
        sys.exit("No refresh token returned. Remove the app's access at myaccount.google.com/permissions and run again.")

    print("\n✅ Done. Add these three GitHub secrets:\n")
    print(f"YT_CLIENT_ID      = {client_id}")
    print(f"YT_CLIENT_SECRET  = {client_secret}")
    print(f"YT_REFRESH_TOKEN  = {tok['refresh_token']}")
    print("\nKeep them private: anyone with them can upload to your channel.")


if __name__ == "__main__":
    main()
