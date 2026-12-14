"""Small helpers shared by the Vercel functions and the local dev server."""
import json

MAX_BODY = 4_500_000


def send_json(h, status: int, data, cache="no-store"):
    out = json.dumps(data, ensure_ascii=False).encode() if data is not None else b""
    h.send_response(status)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Cache-Control", cache)
    h.send_header("Content-Length", str(len(out)))
    h.end_headers()
    if out:
        h.wfile.write(out)


def read_body(h):
    n = int(h.headers.get("Content-Length") or 0)
    if n > MAX_BODY:
        return None, "Request is too large (max 4.5 MB)."
    raw = h.rfile.read(n)
    return raw, None


def read_json(h):
    raw, err = read_body(h)
    if err:
        return None, err
    try:
        return json.loads(raw or b"{}"), None
    except ValueError:
        return None, "Body must be JSON."
