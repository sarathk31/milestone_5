"""Vercel function /api/approve. POST: the human approval step. Issues approval tokens for the exact doc entry and email shown."""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pulse import routes  # noqa: E402
from pulse.http_util import send_json  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        status, data = routes.approve(self)
        send_json(self, status, data)

    def log_message(self, *args):  # no request logging
        pass
