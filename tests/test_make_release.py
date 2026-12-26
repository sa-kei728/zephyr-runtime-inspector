"""Tests for scripts/make_release.py: F09-5 without a browser."""

import http.client
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from make_release import pack  # noqa: E402


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        # A copy, because the dashboard may or may not be built here.
        self.root = self.folder / "repository"
        shutil.copytree(ROOT / "host", self.root / "host", ignore=shutil.ignore_patterns("web"))
        shutil.copy(ROOT / "LICENSE", self.root)
        self.web = self.root / "host/zri/web"
        self.web.mkdir()
        (self.web / "index.html").write_text("<p>dashboard")
        (self.web / "licenses.md").write_text("MIT")

    def test_unpacked_archive_shows_the_dashboard(self):
        with zipfile.ZipFile(pack(self.root, "v1.2.3", self.folder)) as archive:
            names = archive.namelist()
            archive.extractall(self.folder)
        self.assertEqual({name.split("/")[0] for name in names}, {"zri-v1.2.3"})
        self.assertIn("zri-v1.2.3/LICENSE", names)
        self.assertIn("zri-v1.2.3/zri/web/licenses.md", names)
        self.assertFalse([name for name in names if "__pycache__" in name])

        command = [sys.executable, "-m", "zri", "serve", "127.0.0.1", "--port", "1", "--http-port", "0",
                   "--history", self.folder / "history.sqlite"]  # fmt: skip
        # Without PATH, it finds no Node.js.
        environment = {name: value for name, value in os.environ.items() if name.upper() != "PATH"}
        with subprocess.Popen(command, cwd=self.folder / "zri-v1.2.3", env=environment, stdout=subprocess.PIPE,
                              text=True) as host:  # fmt: skip
            self.addCleanup(host.kill)
            port = int(host.stdout.readline().split(":")[2].split("/")[0])
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request("GET", "/")
            self.assertEqual(connection.getresponse().read(), b"<p>dashboard")
            connection.close()
            host.kill()

    def test_dashboard_that_is_not_built(self):
        for name in ("index.html", "licenses.md"):
            with self.subTest(name):
                (self.web / name).rename(self.folder / name)
                with self.assertRaisesRegex(FileNotFoundError, "not built"):
                    pack(self.root, "v1.2.3", self.folder)
                (self.folder / name).rename(self.web / name)

    def test_version(self):
        self.assertEqual(pack(self.root, "v0.1.0-rc.1", self.folder).name, "zri-v0.1.0-rc.1.zip")
        for version in ("1.2.3", "v1.2", "v1.2.3/../x", ""):
            with self.subTest(version), self.assertRaises(ValueError):
                pack(self.root, version, self.folder)


if __name__ == "__main__":
    unittest.main()
