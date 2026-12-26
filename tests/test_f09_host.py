"""F09 on the Host side: how zri serve gives the files of the dashboard to the browser."""

import http.client
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from host_cli import HOST_DIR

sys.path.insert(0, str(HOST_DIR))

from zri.backend import Backend, Settings  # noqa: E402
from zri.server import Server, read_pages  # noqa: E402


class PagesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name, "web")
        for name, text in {
            "web/index.html": "<p>dashboard",
            "web/assets/index-1a2b.js": "start()",
            "web/assets/index-1a2b.css": "p {}",
            "web/notes.txt": "not for the browser",
            "secret.html": "outside",
        }.items():
            path = Path(directory.name, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def serve(self, folder):
        backend = Backend(Settings(1, None, None, None), lambda: None)  # no Target has been chosen
        server = Server(0, backend, read_pages(folder))
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.port = server.server_port

    def get(self, path, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(connection.close)
        connection.request("GET", path, headers=headers)
        answer = connection.getresponse()
        return answer.status, answer.headers, answer.read()

    def test_files_have_the_type_that_the_browser_needs(self):
        self.serve(self.folder)
        for path, kind, content in (
            ("/", "text/html", b"<p>dashboard"),
            ("/index.html", "text/html", b"<p>dashboard"),
            ("/assets/index-1a2b.js", "text/javascript", b"start()"),
            ("/assets/index-1a2b.css", "text/css", b"p {}"),
        ):
            with self.subTest(path):
                status, headers, body = self.get(path)
                self.assertEqual((status, headers.get_content_type(), body), (200, kind, content))

    def test_no_other_file_can_be_read(self):
        self.serve(self.folder)
        for path in ("/notes.txt", "/../secret.html", "/%2e%2e/secret.html", "/assets/../../secret.html",
                     "/assets", "//secret.html", "/..\\secret.html"):  # fmt: skip
            with self.subTest(path):
                self.assertEqual(self.get(path)[0], 404)

    def test_pages_are_only_for_this_computer_and_not_for_frames(self):
        self.serve(self.folder)
        self.assertEqual(self.get("/", Host="evil.example")[0], 403)
        policy = self.get("/")[1]["Content-Security-Policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertIn("frame-ancestors 'none'", policy)

    def test_without_the_dashboard(self):
        self.serve(self.folder / "missing")
        status, _, body = self.get("/")
        self.assertEqual(status, 404)
        self.assertIn(b"no dashboard", body)
        self.assertEqual(self.get("/api/target")[0], 200)


if __name__ == "__main__":
    unittest.main()
