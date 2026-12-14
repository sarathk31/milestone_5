"""The workflow's MCP client: after approval, it calls the MCP server's tools and records the exchange.

It uses the same JSON-RPC messages a remote MCP client would send (initialize, tools/list, tools/call), over an
in-process transport so the serverless function doesn't need to call itself over the network.
Approval tokens are redacted from the returned log.
"""
import copy

from config.settings import google_configured
from pulse import approval, mcp_server


def approve(doc_entry: dict, email: dict, approver: str) -> dict:
    """Issue one token per tool, bound to the exact arguments the reviewer saw."""
    doc_args = {"entry": doc_entry}
    mail_args = {"subject": email["subject"], "body": email["body"]}
    return {"append_to_doc": approval.issue("append_to_doc", doc_args, approver),
            "create_email_draft": approval.issue("create_email_draft", mail_args, approver),
            "mode": "live" if google_configured() else "dry_run"}


def _redact(msg):
    m = copy.deepcopy(msg)
    args = m.get("params", {}).get("arguments")
    if isinstance(args, dict) and "approval_token" in args:
        args["approval_token"] = "‹redacted›"
    if isinstance(args, dict) and "entry" in args:
        args["entry"] = "‹weekly entry›"
    if isinstance(args, dict) and "body" in args:
        args["body"] = "‹email body›"
    return m


def publish(doc_entry: dict, email: dict, tokens: dict) -> dict:
    log, n = [], 0

    def send(method, params=None):
        nonlocal n
        n += 1
        msg = {"jsonrpc": "2.0", "id": n, "method": method, **({"params": params} if params is not None else {})}
        resp = mcp_server.handle(msg)
        log.append({"request": _redact(msg), "response": resp if method != "tools/list"
                    else {"tools": [t["name"] for t in resp["result"]["tools"]]}})
        return resp

    send("initialize", {"protocolVersion": mcp_server.PROTOCOL_VERSION, "capabilities": {},
                        "clientInfo": {"name": "review-pulse-orchestrator", "version": "1.0.0"}})
    mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
    send("tools/list")
    doc = send("tools/call", {"name": "append_to_doc",
                              "arguments": {"entry": doc_entry, "approval_token": tokens.get("append_to_doc", "")}})
    mail = send("tools/call", {"name": "create_email_draft",
                               "arguments": {"subject": email["subject"], "body": email["body"],
                                             "approval_token": tokens.get("create_email_draft", "")}})
    return {"doc": doc["result"]["structuredContent"], "email": mail["result"]["structuredContent"],
            "mode": "live" if google_configured() else "dry_run", "mcp_log": log}
