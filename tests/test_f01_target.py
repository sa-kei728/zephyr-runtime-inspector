"""F01-1, F01-2, F01-3, F01-5, and F01-6 with the real Target on native_sim."""

import json
import re
import signal
import socket
import struct
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import run_host
from zephyr_target import build, connect, needs_zephyr, reserved_port, start_target, symbols

APP = Path(__file__).resolve().parent.parent / "target" / "app"

BEAT_INTERVAL_MS = 100
HELLO = {"type": "hello", "proto": 6, "fw": "0.1.0", "board": "native_sim", "zephyr": "4.5.1",
         "trace_buffer": 16384}  # fmt: skip


def seqs(output):
    return [int(seq) for seq in re.findall(r"^beat (\d+)", output, re.MULTILINE)]


@needs_zephyr
class TargetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with reserved_port() as cls.port, ThreadPoolExecutor() as pool:
            agent_on = pool.submit(
                build,
                "native_sim",
                APP,
                Path(tmp.name, "on"),
                f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}",
                f"-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS={BEAT_INTERVAL_MS}",
            )
            agent_off = pool.submit(
                build,
                "native_sim",
                APP,
                Path(tmp.name, "off"),
                "-DCONFIG_ZRI_AGENT=n",
                "-DCONFIG_ZRI_BOOT=n",
                "-DCONFIG_ZRI_METRICS=n",
                # ZRI_TRACE is a member of a choice, so that "=n" cannot undo the "=y" of the app.
                "-DCONFIG_TRACING=n",
            )
            cls.agent_on = agent_on.result()
            cls.agent_off = agent_off.result()

    def setUp(self):
        self.target = self.start_target()

    def start_target(self):
        return start_target(self, self.agent_on, self.port)

    def connect(self):
        return connect(self, self.port)

    def receive(self, connection):
        with connection.makefile("rb") as stream:
            return json.loads(stream.readline())

    def test_f01_1_host_shows_version_and_board(self):
        code, out, err = run_host(self.port, "watch", "--count", "1")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("0.1.0", out)
        self.assertIn("native_sim", out)

    def test_f01_2_ten_beats_without_a_gap(self):
        code, out, err = run_host(self.port, "watch", "--count", "10")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(seqs(out), list(range(1, 11)))
        uptimes = [int(ms) for ms in re.findall(r"(\d+) ms$", out, re.MULTILINE)]
        for earlier, later in zip(uptimes, uptimes[1:]):
            self.assertGreaterEqual(later - earlier, BEAT_INTERVAL_MS)

    def test_f01_3_host_can_run_again(self):
        for _ in range(2):
            code, out, err = run_host(self.port, "watch", "--count", "2")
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

    def test_f01_6_target_that_stops_running(self):
        self.target.send_signal(signal.SIGSTOP)
        code, _, err = run_host(self.port, "watch", "--timeout", "0.5")
        self.assertEqual(code, 1)
        self.assertIn("sent nothing for 0.5 s", err)

    def test_f01_5_disabled_agent_leaves_no_symbols(self):
        self.assertIn("zri", symbols(self.agent_on).lower())
        self.assertNotIn("zri", symbols(self.agent_off).lower())


if __name__ == "__main__":
    unittest.main()
