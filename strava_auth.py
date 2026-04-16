"""One-time Strava OAuth helper.

Run:  python strava_auth.py
Requires STRAVA_CLIENT_ID and STRAVA_CLIENT_SECRET in .env (or env vars).
Opens a browser, catches the redirect, prints the refresh token, and appends
it to .env so strava_sync.py can use it.
"""
import os
import secrets
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["STRAVA_CLIENT_ID"]
CLIENT_SECRET = os.environ["STRAVA_CLIENT_SECRET"]
PORT = 8765
REDIRECT_URI = f"http://localhost:{PORT}/callback"
SCOPE = "read,activity:read_all"
STATE = secrets.token_urlsafe(16)

auth_url = "https://www.strava.com/oauth/authorize?" + urlencode(
    {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "approval_prompt": "auto",
        "scope": SCOPE,
        "state": STATE,
    }
)

received = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        received.update({k: v[0] for k, v in query.items()})
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<h1>Done. You can close this tab.</h1>")

    def log_message(self, *_):
        pass


def main():
    print("IMPORTANT: In your Strava app settings, set Authorization Callback Domain to: localhost")
    print(f"\nOpening browser to authorize...\nIf it doesn't open, visit:\n{auth_url}\n")
    webbrowser.open(auth_url)

    server = HTTPServer(("localhost", PORT), Handler)
    while "code" not in received and "error" not in received:
        server.handle_request()

    if received.get("state") != STATE:
        raise SystemExit("State mismatch — aborting.")
    if "error" in received:
        raise SystemExit(f"Authorization failed: {received['error']}")

    resp = requests.post(
        "https://www.strava.com/api/v3/oauth/token",
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code": received["code"],
            "grant_type": "authorization_code",
        },
        timeout=30,
    )
    resp.raise_for_status()
    refresh_token = resp.json()["refresh_token"]

    env_path = ".env"
    lines = []
    if os.path.exists(env_path):
        with open(env_path) as f:
            lines = [l for l in f.readlines() if not l.startswith("STRAVA_REFRESH_TOKEN=")]
    lines.append(f"STRAVA_REFRESH_TOKEN={refresh_token}\n")
    with open(env_path, "w") as f:
        f.writelines(lines)

    print(f"\nRefresh token saved to {env_path}")
    print("You can now run: python strava_sync.py")


if __name__ == "__main__":
    main()
