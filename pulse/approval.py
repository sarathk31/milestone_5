"""Approval tokens: the human-in-the-loop gate in front of every MCP write action.

A token is issued only by /api/approve, after a person has reviewed the exact payload in the UI and clicked
Approve (and, on a live deployment, entered the approval passcode). Each token is bound to one tool name and
the SHA-256 of that tool's exact arguments, and expires after 10 minutes. The MCP server refuses any write
whose arguments don't match an unexpired token, so an edited or replayed payload cannot be written.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time

from config.settings import APPROVAL_TTL_SECONDS, env, google_configured

_DEMO_SECRET = "demo-mode-only: no real tools are connected"


def _secret() -> bytes:
    s = env("APPROVAL_SECRET")
    if not s and google_configured():
        raise RuntimeError("APPROVAL_SECRET must be set when Google tools are connected.")
    return (s or _DEMO_SECRET).encode()


def args_hash(tool: str, arguments: dict) -> str:
    clean = {k: v for k, v in arguments.items() if k != "approval_token"}
    blob = json.dumps({"tool": tool, "arguments": clean}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def issue(tool: str, arguments: dict, approver: str = "reviewer") -> str:
    claims = {"tool": tool, "h": args_hash(tool, arguments), "exp": int(time.time()) + APPROVAL_TTL_SECONDS,
              "by": approver[:60], "n": secrets.token_hex(6)}
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(token: str, tool: str, arguments: dict):
    """Return (ok, reason, claims)."""
    try:
        body, sig = (token or "").split(".", 1)
        good = _b64(hmac.new(_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            return False, "approval token signature is invalid", None
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception:
        return False, "approval token is missing or malformed", None
    if claims.get("tool") != tool:
        return False, "approval token was issued for a different tool", None
    if claims.get("exp", 0) < time.time():
        return False, "approval token has expired; approve again", None
    if claims.get("h") != args_hash(tool, arguments):
        return False, "payload changed after approval; approve again", None
    return True, "approved", claims


def passcode_ok(given: str) -> tuple[bool, str]:
    expected = env("APPROVAL_PASSCODE")
    if google_configured() and not expected:
        return False, "Set APPROVAL_PASSCODE before approving real Google actions."
    if expected and not hmac.compare_digest((given or "").strip(), expected):
        return False, "Approval passcode is incorrect."
    return True, ""
