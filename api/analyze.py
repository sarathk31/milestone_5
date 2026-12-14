"""Vercel function /api/analyze. GET runs the workflow on the bundled reviews CSV; POST {csv} runs it on an uploaded CSV."""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pulse import routes  # noqa: E402
from pulse.http_util import send_json  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, data = routes.analyze_get()
        send_json(self, status, data, cache="public, max-age=300")

    def do_POST(self):
        status, data = routes.analyze_post(self)
        send_json(self, status, data)

    def log_message(self, *args):  # no request logging
        pass
