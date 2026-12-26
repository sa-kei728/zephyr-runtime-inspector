"""Serves the dashboard and its API over HTTP, to this computer only."""

import json
import socketserver
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl

from . import api
from .api import ApiError
from .backend import Backend

FORMAT = 1
ADDRESS = "127.0.0.1"
MOST_BYTES = 16 * 2**20  # of a request

GET = {
    "/api/target": api.target,
    "/api/boot": api.boot,
    "/api/threads": api.threads,
    "/api/metrics": api.metrics,
    "/api/trace": api.trace,
}
# These have parameters.
HISTORY = {
    "/api/history": api.history,
    "/api/history/run": api.history_run,
    "/api/history/points": api.history_points,
}
POST = {
    "/api/compare": api.compare_results,
    "/api/target": api.choose_target,
    "/api/trace": api.start_trace,
}
TRACE_FILE = "/api/trace/file"

PAGES = Path(__file__).parent / "web"  # npm run build writes them there
# The type that a browser needs, by the end of the file name. Other files are not served.
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}
# The pages use only their own files, and no other web site can show them in a frame.
PAGE_POLICY = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


def read_pages(folder: Path) -> dict[str, tuple[str, bytes]]:
    """Return the type and the content of each file of the dashboard, by its path in the URL.

    Only these can be asked for, so that no request reaches another file of this computer.
    """
    pages = {
        "/" + path.relative_to(folder).as_posix(): (TYPES[path.suffix], path.read_bytes())
        for path in folder.rglob("*")
        if path.suffix in TYPES
    }
    if "/index.html" in pages:
        pages["/"] = pages["/index.html"]
    return pages


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, this option would let two servers share one port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port: int, backend: Backend, pages: dict[str, tuple[str, bytes]]):
        super().__init__((ADDRESS, port), Handler)
        self.backend = backend
        self.pages = pages
        # A web site can point its own name at this computer. Then its pages would send that name.
        self.hosts = {f"{name}:{self.server_port}" for name in (ADDRESS, "localhost")}

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # such as a page that was closed
            super().handle_error(request, client_address)

    def server_bind(self):
        # HTTPServer would look up the name of this computer, which may take long.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60  # for a client that stops in the middle of a request
    disable_nagle_algorithm = True  # it would hold back the body for 40 ms, until the client confirms the headers

    def do_GET(self):
        self._answer(self._get)

    def do_POST(self):
        self._answer(self._post)

    def _answer(self, answer):
        try:
            self._check_sender()
            status, kind, body = answer()
        except ApiError as error:
            self.close_connection = True  # a part of the request may not have been read
            status, kind, body = error.status, "application/json", _json({"error": str(error)})
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", PAGE_POLICY)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _check_sender(self):
        """Refuse the pages of other web sites that are open in a browser on this computer."""
        origin = self.headers.get("Origin")
        if self.headers.get("Host") not in self.server.hosts:
            raise ApiError(HTTPStatus.FORBIDDEN, "the request is for another host")
        if origin is not None and origin.removeprefix("http://") not in self.server.hosts:
            raise ApiError(HTTPStatus.FORBIDDEN, "the request comes from another web site")

    def _get(self):
        path, _, query = self.path.partition("?")
        if path in self.server.pages:
            return HTTPStatus.OK, *self.server.pages[path]
        if path == "/":
            raise ApiError(
                HTTPStatus.NOT_FOUND,
                "this copy of the Host has no dashboard. Build it as web/README.md says. The API works without it.",
            )
        if path == TRACE_FILE:
            return HTTPStatus.OK, "application/json", api.trace_file(self.server.backend)
        if path in HISTORY:
            parameters = dict(parse_qsl(query, keep_blank_values=True))
            return HTTPStatus.OK, "application/json", _json(HISTORY[path](self.server.backend, parameters))
        return HTTPStatus.OK, "application/json", _json(self._find(GET, path)(self.server.backend))

    def _post(self):
        answer = self._find(POST, self.path)
        if self.headers.get_content_type() != "application/json":
            raise ApiError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "the request must be application/json")
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError as error:
            raise ApiError(HTTPStatus.LENGTH_REQUIRED, "the request must tell its length") from error
        if size not in range(MOST_BYTES + 1):
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"the request is larger than {MOST_BYTES} bytes")
        try:
            request = json.loads(self.rfile.read(size))
        except (ValueError, RecursionError) as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "the request is not JSON") from error
        return HTTPStatus.OK, "application/json", _json(answer(self.server.backend, request))

    def _find(self, answers, path):
        if path not in answers:
            raise ApiError(HTTPStatus.NOT_FOUND, f"there is no {self.command} {path}")
        return answers[path]

    def log_message(self, format, *args):
        pass  # a page asks every second


def _json(answer):
    return json.dumps({"format": FORMAT, **answer}).encode()
