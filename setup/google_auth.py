"""One-time Google sign-in to get a refresh token for the Docs + Gmail draft tools.

Run on your own computer (not on Vercel), from the project folder:
    python setup/google_auth.py
It reads GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET from .env (or pass --client-id / --client-secret), opens a
Google consent page, receives the answer on http://127.0.0.1:8765, and saves GOOGLE_REFRESH_TOKEN straight into
.env without printing it. If APPROVAL_PASSCODE is empty, it asks you to choose one (input is hidden).
Use --print to show the token instead, e.g. to paste into Vercel's environment variables. Scopes requested:
  - https://www.googleapis.com/auth/documents     (append to your log document)
  - https://www.googleapis.com/auth/gmail.compose (create drafts; this app never sends)
Only .env is changed; the token is never printed unless you ask for --print.
"""
import argparse
import getpass
from pathlib import Path
import json
import secrets
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

SCOPES = "https://www.googleapis.com/auth/documents https://www.googleapis.com/auth/gmail.compose"
PORT = 8765
REDIRECT = f"http://127.0.0.1:{PORT}/"


ENV = Path(__file__).resolve().parent.parent / ".env"


def read_env() -> dict:
    out = {}
    if ENV.exists():
        for line in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
    return out


def write_env(updates: dict):
    lines = ENV.read_text(encoding="utf-8").splitlines() if ENV.exists() else []
    done = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip() if "=" in line and not line.strip().startswith("#") else None
        if key in updates:
            lines[i] = f"{key}={updates[key]}"
            done.add(key)
    lines += [f"{k}={v}" for k, v in updates.items() if k not in done]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client-id")
    ap.add_argument("--client-secret")
    ap.add_argument("--print", action="store_true", help="print the token instead of saving it to .env")
    a = ap.parse_args()
    cfg = read_env()
    a.client_id = a.client_id or cfg.get("GOOGLE_CLIENT_ID")
    a.client_secret = a.client_secret or cfg.get("GOOGLE_CLIENT_SECRET")
    if not a.client_id or not a.client_secret:
        raise SystemExit("Put GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env first (or pass --client-id/--client-secret).")

    state = secrets.token_urlsafe(16)
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": a.client_id, "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent", "state": state})
    result = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            result.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and return to the terminal.")

        def log_message(self, *args):
            pass

    print("Opening the Google consent page. If it doesn't open, paste this URL into your browser:\n" + url)
    webbrowser.open(url)
    HTTPServer(("127.0.0.1", PORT), H).handle_request()

    if result.get("state") != state or "code" not in result:
        raise SystemExit(f"Sign-in failed: {result.get('error', 'no code returned')}")
    body = urllib.parse.urlencode({"code": result["code"], "client_id": a.client_id, "client_secret": a.client_secret,
                                   "redirect_uri": REDIRECT, "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen("https://oauth2.googleapis.com/token", data=body, timeout=20) as r:
        tokens = json.load(r)
    if "refresh_token" not in tokens:
        raise SystemExit("No refresh token returned. Remove the app's access at myaccount.google.com/permissions and retry.")
    if a.print:
        print("\nGOOGLE_REFRESH_TOKEN=" + tokens["refresh_token"])
        return
    updates = {"GOOGLE_REFRESH_TOKEN": tokens["refresh_token"]}
    if not cfg.get("APPROVAL_PASSCODE"):
        while True:
            p1 = getpass.getpass("Choose an approval passcode (hidden): ").strip()
            if p1 and p1 == getpass.getpass("Type it again: ").strip():
                updates["APPROVAL_PASSCODE"] = p1
                break
            print("Empty or not matching, try again.")
    write_env(updates)
    print(f"\nSaved {', '.join(updates)} to {ENV}. Restart: python dev_server.py")


if __name__ == "__main__":
    main()
