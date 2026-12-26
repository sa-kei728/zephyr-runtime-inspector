"""The limit on how many builds of the Target tests go on at a time."""

import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from zephyr_target import place_for_a_build

HOLD = "import sys, zephyr_target as z\nwith z.place_for_a_build(1, sys.argv[1]): print(flush=True); sys.stdin.read()"


@unittest.skipIf(sys.platform == "win32", "nothing is built on Windows")
class BuildLimitTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = directory.name

    def test_a_build_waits_for_those_of_other_processes(self):
        with subprocess.Popen(
            [sys.executable, "-c", HOLD, self.folder], cwd=Path(__file__).parent,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        ) as other:  # fmt: skip
            other.stdout.readline()
            started = threading.Event()

            def build():
                with place_for_a_build(1, self.folder):
                    started.set()

            waiting = threading.Thread(target=build)
            waiting.start()
            self.assertFalse(started.wait(0.5))
            with place_for_a_build(2, self.folder):  # there is a second place
                pass
            other.kill()  # a process that is killed does not keep its place
            waiting.join(10)
            self.assertTrue(started.is_set())


if __name__ == "__main__":
    unittest.main()
