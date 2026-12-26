"""Serves the API over HTTP, to this computer only."""

import json
import socketserver
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
POST = {
    "/api/compare": api.compare_results,
    "/api/trace": api.start_trace,
}
TRACE_FILE = "/api/trace/file"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, this option would let two servers share one port.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, port: int, backend: Backend):
        super().__init__((ADDRESS, port), Handler)
        self.backend = backend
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
        path = self.path.partition("?")[0]
        if path == TRACE_FILE:
            return HTTPStatus.OK, "application/json", api.trace_file(self.server.backend)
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
