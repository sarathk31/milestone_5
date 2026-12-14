"""Vercel function /api/mcp. MCP server over Streamable HTTP (JSON-RPC). Tools refuse to write without an approval token."""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pulse import routes  # noqa: E402
from pulse.http_util import send_json  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        status, data = routes.mcp_get()
        send_json(self, status, data)

    def do_POST(self):
        status, data = routes.mcp_post(self)
        send_json(self, status, data)

    def log_message(self, *args):  # no request logging
        pass
