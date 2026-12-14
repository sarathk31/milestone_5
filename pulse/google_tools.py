"""Google Docs append and Gmail draft creation over the REST APIs (standard library only).

Credentials come from environment variables: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN
(from setup/google_auth.py), GOOGLE_DOC_ID, and optionally DRAFT_TO. Scopes used: documents (to append to the
one log document) and gmail.compose (to create drafts). Nothing is ever sent: only drafts are created.
"""
import base64
import json
import re
import urllib.parse
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config.settings import env

TOKEN_URL = "https://oauth2.googleapis.com/token"
DOCS = "https://docs.googleapis.com/v1/documents/"
GMAIL_DRAFTS = "https://gmail.googleapis.com/gmail/v1/users/me/drafts"


class GoogleError(Exception):
    pass


def _call(url, data=None, token=None, method=None, form=False):
    headers = {"User-Agent": "review-pulse/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if data is not None:
        if form:
            body = urllib.parse.urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        else:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method or ("POST" if body else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="ignore")[:300]
        raise GoogleError(f"Google API returned {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise GoogleError(f"Could not reach Google: {e.reason}") from None


def access_token() -> str:
    data = _call(TOKEN_URL, {"client_id": env("GOOGLE_CLIENT_ID"), "client_secret": env("GOOGLE_CLIENT_SECRET"),
                             "refresh_token": env("GOOGLE_REFRESH_TOKEN"), "grant_type": "refresh_token"}, form=True)
    return data["access_token"]


def entry_text(entry: dict) -> tuple[str, str]:
    """Render the doc entry as a readable block. Returns (heading, body)."""
    heading = f"Weekly Product Pulse log: {entry['date']}"
    lines = [f"date: {entry['date']}", "top_themes:"]
    lines += [f"  {i}. {t['theme']} ({t['low_rated_reviews']} low-rated reviews, {t['share_pct']}%)"
              for i, t in enumerate(entry["top_themes"], 1)]
    pulse = re.sub(r"^#+\s*", "", entry["weekly_pulse"].replace("**", ""), flags=re.M)
    lines += ["weekly_pulse:"] + [f"  {ln}" if ln else "" for ln in pulse.splitlines()]
    f = entry["identified_fee_issue"]
    lines += [f"identified_fee_issue: {f['fee']} ({f['confused_reviews']} reviews show confusion)",
              "explanation_bullets:"] + [f"  • {b}" for b in entry["explanation_bullets"]]
    lines += ["source_links:"] + [f"  • {u}" for u in entry["source_links"]]
    lines += [f"last_checked: {entry['last_checked']}", "—" * 20]
    return heading, "\n".join(lines)


def append_to_doc(entry: dict) -> dict:
    doc_id = env("GOOGLE_DOC_ID")
    tok = access_token()
    doc = _call(DOCS + urllib.parse.quote(doc_id) + "?fields=title,body/content/endIndex", token=tok)
    end = doc["body"]["content"][-1]["endIndex"] - 1
    heading, body = entry_text(entry)
    text = "\n" + heading + "\n" + body + "\n"
    start = end + 1
    _call(DOCS + urllib.parse.quote(doc_id) + ":batchUpdate", {"requests": [
        {"insertText": {"location": {"index": end}, "text": text}},
        {"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": start + len(heading)},
                                  "paragraphStyle": {"namedStyleType": "HEADING_2"}, "fields": "namedStyleType"}},
    ]}, token=tok)
    return {"document_title": doc.get("title", ""), "url": f"https://docs.google.com/document/d/{doc_id}/edit",
            "characters_added": len(text)}


def create_draft(subject: str, body: str) -> dict:
    tok = access_token()
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    if env("DRAFT_TO"):
        msg["To"] = env("DRAFT_TO")
    msg.attach(MIMEText(body, "plain", "utf-8"))
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    d = _call(GMAIL_DRAFTS, {"message": {"raw": raw}}, token=tok)
    return {"draft_id": d.get("id"), "message_id": d.get("message", {}).get("id"),
            "url": "https://mail.google.com/mail/u/0/#drafts", "sent": False}
