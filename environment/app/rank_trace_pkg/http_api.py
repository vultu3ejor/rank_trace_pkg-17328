# SPDX-License-Identifier: MIT
"""TCP HTTP front end for the ranking trace service.

The server is a ThreadingHTTPServer. It owns sockets and JSON
framing only. Routing and domain behavior come from an application
object injected by main, or built lazily on first use through a
delayed import of the composition root. Either way the serving
path runs the current application modules, never a private copy,
so a patched pipeline is exactly what HTTP clients observe.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .serialization import encode_json_body, parse_json_body


class RankTraceHttpApi:
    """Adapter with the handle(method, path, body, headers) shape."""

    def __init__(self, app=None, handler=None):
        self._app = app
        self._handler = handler

    @property
    def app(self):
        if self._app is None:
            from service import build_application
            self._app = build_application()
        return self._app

    def handle(self, method, path, body=None, headers=None):
        if self._handler is not None:
            return self._handler(method, path, body or {},
                                 headers or {})
        return self.app.handle(method, path, body or {}, headers or {})


def make_handler(api):
    """Build a request handler class bound to one api adapter."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _reply(self, method):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = parse_json_body(raw)
            except (ValueError, UnicodeDecodeError):
                body = {}
            path = urlparse(self.path).path
            code, payload = api.handle(method, path, body,
                                       dict(self.headers))
            data = encode_json_body(payload)
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._reply("GET")

        def do_POST(self):
            self._reply("POST")

        def do_PUT(self):
            self._reply("PUT")

        def do_DELETE(self):
            self._reply("DELETE")

        def log_message(self, *args):
            pass

    return Handler


def build_server(port=8080, host="0.0.0.0", app=None, handler=None):
    """Create a ThreadingHTTPServer without starting its loop."""
    api = RankTraceHttpApi(app=app, handler=handler)
    return ThreadingHTTPServer((host, port), make_handler(api))


def serve(port=8080, host="0.0.0.0", app=None, handler=None):
    """Serve forever. Main injects the application it assembled."""
    server = build_server(port=port, host=host, app=app,
                          handler=handler)
    try:
        server.serve_forever()
    finally:
        server.server_close()
