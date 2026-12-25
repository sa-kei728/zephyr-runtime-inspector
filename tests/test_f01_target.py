"""F01-1, F01-2, F01-3, and F01-5 with the real Target on native_sim.

Needs Linux and a Zephyr workspace: ZEPHYR_WORKSPACE, or ~/zephyrproject.
"""

import json
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import run_host

APP = Path(__file__).resolve().parent.parent / "target" / "app"
WORKSPACE = Path(os.environ.get("ZEPHYR_WORKSPACE", "~/zephyrproject")).expanduser()

BEAT_INTERVAL_MS = 100
HELLO = {"type": "hello", "proto": 1, "fw": "0.1.0", "board": "native_sim"}


def build(directory, *options):
    """Build the demo app and return its executable."""
    result = subprocess.run(
        ["west", "build", "-b", "native_sim", "-d", directory, APP, "--", *options],
        cwd=WORKSPACE,
        env={**os.environ, "PATH": f"{WORKSPACE}/.venv/bin:{os.environ['PATH']}"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode != 0:
        raise AssertionError(f"build failed: {options}\n{result.stdout}")
    return directory / "zephyr" / "zephyr.exe"


def symbols(executable):
    return subprocess.run(["nm", executable], check=True, capture_output=True, text=True).stdout


def seqs(output):
    return [int(seq) for seq in re.findall(r"^beat (\d+)", output, re.MULTILINE)]


@unittest.skipUnless(sys.platform == "linux", "native_sim runs only on Linux")
@unittest.skipUnless((WORKSPACE / "zephyr").is_dir(), f"no Zephyr workspace at {WORKSPACE}")
class TargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        # Keep the port to ourselves until the Target starts.
        with socket.socket() as reserved, ThreadPoolExecutor() as pool:
            reserved.bind(("", 0))
            cls.port = reserved.getsockname()[1]
            agent_on = pool.submit(
                build,
                Path(tmp.name, "on"),
                f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}",
                f"-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS={BEAT_INTERVAL_MS}",
            )
            agent_off = pool.submit(build, Path(tmp.name, "off"), "-DCONFIG_ZRI_AGENT=n")
            cls.agent_on = agent_on.result()
            cls.agent_off = agent_off.result()

    def setUp(self):
        self.target = self.start_target()

    def start_target(self):
        target = subprocess.Popen(
            [self.agent_on], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        self.addCleanup(target.wait)
        self.addCleanup(target.kill)
        deadline = time.monotonic() + 10
        while True:
            try:
                self.connect().close()
                return target
            except ConnectionRefusedError:
                if target.poll() is not None or time.monotonic() > deadline:
                    raise
                time.sleep(0.02)

    def connect(self):
        connection = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        self.addCleanup(connection.close)
        return connection

    def receive(self, connection):
        with connection.makefile("rb") as stream:
            return json.loads(stream.readline())

    def test_f01_1_host_shows_version_and_board(self):
        code, out, err = run_host(self.port, "--count", "1")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("0.1.0", out)
        self.assertIn("native_sim", out)

    def test_f01_2_ten_beats_without_a_gap(self):
        code, out, err = run_host(self.port, "--count", "10")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(seqs(out), list(range(1, 11)))
        uptimes = [int(ms) for ms in re.findall(r"(\d+) ms$", out, re.MULTILINE)]
        for earlier, later in zip(uptimes, uptimes[1:]):
            self.assertGreaterEqual(later - earlier, BEAT_INTERVAL_MS)

    def test_f01_3_host_can_run_again(self):
        for _ in range(2):
            code, out, err = run_host(self.port, "--count", "2")
            self.assertEqual((code, err), (0, ""))
            self.assertIn("0.1.0", out)
            self.assertEqual(seqs(out), [1, 2])

    def test_f01_3_reconnecting_with_no_gap(self):
        # Nobody is refused, and a disconnect is noticed before the next beat is due.
        times = 50
        start = time.monotonic()
        for i in range(times):
            connection = self.connect()
            self.assertEqual(self.receive(connection), HELLO)
            if i % 2:  # leave with a reset instead of a normal close
                connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            connection.close()
        self.assertLess(time.monotonic() - start, times * BEAT_INTERVAL_MS / 1000 / 2)

    def test_f01_3_second_client_waits_for_the_first(self):
        first = self.connect()
        self.assertEqual(self.receive(first), HELLO)
        second = self.connect()
        second.settimeout(3 * BEAT_INTERVAL_MS / 1000)
        with self.assertRaises(TimeoutError):
            second.recv(1)
        second.settimeout(5)
        first.close()
        self.assertEqual(self.receive(second), HELLO)

    def test_f01_3_restarted_target_listens_again(self):
        connection = self.connect()
        self.assertEqual(self.receive(connection), HELLO)
        self.target.kill()
        self.target.wait()
        connection.close()
        self.start_target()

    def test_f01_5_disabled_agent_leaves_no_symbols(self):
        self.assertIn("zri", symbols(self.agent_on).lower())
        self.assertNotIn("zri", symbols(self.agent_off).lower())


if __name__ == "__main__":
    unittest.main()
