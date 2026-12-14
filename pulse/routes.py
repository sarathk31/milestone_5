"""Route logic shared by the Vercel functions (api/*.py) and dev_server.py. Each returns (status, data)."""
from config.settings import google_configured
from pulse import approval, orchestrator, workflow
from pulse.http_util import read_json, read_body
from pulse import mcp_server


def analyze_get():
    try:
        data = workflow.run_default()
    except FileNotFoundError:
        return 500, {"error": "data/reviews_raw.csv is missing. Run ingestion/fetch_reviews.py first."}
    data["mode"] = "live" if google_configured() else "dry_run"
    return 200, data


def analyze_post(h):
    body, err = read_json(h)
    if err:
        return 400, {"error": err}
    text = body.get("csv") or ""
    if not text.strip():
        return 400, {"error": "Send {\"csv\": \"<file contents>\"}."}
    try:
        data = workflow.run_text(text)
    except ValueError as e:
        return 400, {"error": str(e)}
    data["mode"] = "live" if google_configured() else "dry_run"
    return 200, data


def _payload(body):
    entry, email = body.get("doc_entry"), body.get("email")
    if not isinstance(entry, dict) or not isinstance(email, dict) or "subject" not in email or "body" not in email:
        return None, None
    return entry, email


def approve(h):
    body, err = read_json(h)
    if err:
        return 400, {"error": err}
    entry, email = _payload(body)
    if entry is None:
        return 400, {"error": "doc_entry and email are required."}
    if body.get("payload_hash") != workflow.payload_hash(entry, email):
        return 409, {"error": "The payload changed since it was shown. Reload and review it again."}
    ok, msg = approval.passcode_ok(body.get("passcode", ""))
    if not ok:
        return 403, {"error": msg}
    approver = (body.get("approver") or "reviewer").strip() or "reviewer"
    try:
        tokens = orchestrator.approve(entry, email, approver)
    except RuntimeError as e:
        return 500, {"error": str(e)}
    return 200, {"approved": True, "approver": approver, "tokens": tokens, "expires_in_seconds": 600}


def publish(h):
    body, err = read_json(h)
    if err:
        return 400, {"error": err}
    entry, email = _payload(body)
    if entry is None:
        return 400, {"error": "doc_entry and email are required."}
    try:
        return 200, orchestrator.publish(entry, email, body.get("tokens") or {})
    except RuntimeError as e:
        return 500, {"error": str(e)}


def mcp_post(h):
    raw, err = read_body(h)
    if err:
        return 413, {"error": err}
    return mcp_server.handle_http(raw)


def mcp_get():
    return 405, {"error": "This MCP endpoint uses Streamable HTTP with JSON responses. POST JSON-RPC messages "
                          "(initialize, tools/list, tools/call)."}
