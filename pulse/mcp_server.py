"""MCP server (JSON-RPC 2.0, Model Context Protocol) exposing the two write actions as tools.

Tools:
  append_to_doc       append the weekly entry to the Google Doc log
  create_email_draft  create a Gmail draft (never sends)

Both tools require an `approval_token` issued by /api/approve for exactly these arguments. Without it, the
call returns an MCP tool error ("approval required") and nothing is written. When Google credentials are not
configured, the tools run in dry-run mode and return what they would have written.

Transport: Streamable HTTP at POST /api/mcp (JSON responses, no SSE stream), so any MCP client can list and
call the tools. The app's own orchestrator (pulse/orchestrator.py) talks to the same handler in-process.
"""
import json

from config.settings import google_configured
from pulse import approval, google_tools

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "groww-review-pulse-actions", "version": "1.0.0"}

_ENTRY_SCHEMA = {
    "type": "object",
    "required": ["date", "top_themes", "weekly_pulse", "identified_fee_issue", "explanation_bullets", "source_links"],
    "properties": {
        "date": {"type": "string"}, "top_themes": {"type": "array"}, "weekly_pulse": {"type": "string"},
        "identified_fee_issue": {"type": "object"}, "explanation_bullets": {"type": "array", "items": {"type": "string"}},
        "source_links": {"type": "array", "items": {"type": "string"}}, "last_checked": {"type": "string"},
    },
}
TOOLS = [
    {
        "name": "append_to_doc",
        "title": "Append weekly pulse entry to the Google Doc log",
        "description": "Appends one structured entry {date, top_themes, weekly_pulse, identified_fee_issue, "
                       "explanation_bullets, source_links} to the team's Google Doc. Requires an approval_token "
                       "issued after a human approved this exact entry.",
        "inputSchema": {"type": "object", "required": ["entry", "approval_token"],
                        "properties": {"entry": _ENTRY_SCHEMA, "approval_token": {"type": "string"}}},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    },
    {
        "name": "create_email_draft",
        "title": "Create a Gmail draft (no send)",
        "description": "Creates a Gmail draft with the weekly pulse and the fee support snippet. Never sends. "
                       "Requires an approval_token issued after a human approved this exact subject and body.",
        "inputSchema": {"type": "object", "required": ["subject", "body", "approval_token"],
                        "properties": {"subject": {"type": "string"}, "body": {"type": "string"},
                                       "approval_token": {"type": "string"}}},
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
    },
]
_TOOL_NAMES = {t["name"] for t in TOOLS}


def _ok(id_, result):
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _err(id_, code, message):
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def _tool_result(data: dict, is_error=False):
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
            "structuredContent": data, "isError": is_error}


def call_tool(name: str, args: dict) -> dict:
    ok, reason, claims = approval.verify(args.get("approval_token", ""), name, args)
    if not ok:
        return _tool_result({"status": "approval_required", "reason": reason, "written": False}, is_error=True)
    live = google_configured()
    try:
        if name == "append_to_doc":
            entry = args["entry"]
            if live:
                out = google_tools.append_to_doc(entry)
            else:
                heading, body = google_tools.entry_text(entry)
                out = {"preview": heading + "\n" + body}
        else:
            if live:
                out = google_tools.create_draft(args["subject"], args["body"])
            else:
                out = {"preview_subject": args["subject"], "sent": False}
    except (google_tools.GoogleError, KeyError) as e:
        return _tool_result({"status": "failed", "reason": str(e), "written": False}, is_error=True)
    return _tool_result({"status": "done" if live else "dry_run", "written": live, "approved_by": claims.get("by"), **out})


def handle(message: dict):
    """Handle one JSON-RPC message. Returns a response dict, or None for notifications."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _err(None, -32600, "Invalid Request")
    mid, method, params = message.get("id"), message.get("method"), message.get("params") or {}
    if mid is None:   # notification (e.g. notifications/initialized)
        return None
    if method == "initialize":
        return _ok(mid, {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {"listChanged": False}},
                         "serverInfo": SERVER_INFO,
                         "instructions": "Write tools for the Groww weekly review pulse. Every call needs a human "
                                         "approval_token from the app's approval step; calls without one are refused."})
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if name not in _TOOL_NAMES:
            return _err(mid, -32602, f"Unknown tool: {name}")
        return _ok(mid, call_tool(name, params.get("arguments") or {}))
    return _err(mid, -32601, f"Method not found: {method}")


def handle_http(body: bytes):
    """Streamable HTTP POST body -> (status, response JSON or None)."""
    try:
        msg = json.loads(body or b"null")
    except ValueError:
        return 400, _err(None, -32700, "Parse error")
    if isinstance(msg, list):
        out = [r for r in (handle(m) for m in msg) if r is not None]
        return (200, out) if out else (202, None)
    r = handle(msg)
    return (200, r) if r is not None else (202, None)
