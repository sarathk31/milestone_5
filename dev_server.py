"""Local server: serves index.html and the same /api routes as Vercel.

Run:  python dev_server.py   then open http://localhost:8000
"""
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent

try:  # optional .env for local runs (never committed)
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
except FileNotFoundError:
    pass

from pulse import routes  # noqa: E402
from pulse.http_util import send_json  # noqa: E402

POST = {"/api/analyze": routes.analyze_post, "/api/approve": routes.approve,
        "/api/publish": routes.publish, "/api/mcp": routes.mcp_post}
GET = {"/api/analyze": routes.analyze_get, "/api/mcp": routes.mcp_get}


class Dev(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in GET:
            send_json(self, *GET[path]())
        elif path.startswith("/api/"):
            send_json(self, 404, {"error": "Not found"})
        else:
            super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        if path not in POST:
            return send_json(self, 404, {"error": "Not found"})
        send_json(self, *POST[path](self))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"Serving on http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Dev).serve_forever()
