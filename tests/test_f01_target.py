"""F01-1, F01-2, F01-3, F01-5, F01-6, and F01-7 with the real Target on native_sim."""

import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import run_host
from zephyr_target import build, connect, needs_zephyr, reserved_port, start_target, symbols

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "target" / "app"
UART = ROOT / "tests" / "uart_transport"
sys.path.insert(0, str(ROOT / "host"))

from zri.elf import build_id  # noqa: E402
from zri.protocol import Beat, Boot, Hello, Metrics, Trace, read_messages  # noqa: E402

BEAT_INTERVAL_MS = 100
HELLO = {"type": "hello", "proto": 7, "fw": "0.1.0", "board": "native_sim", "zephyr": "4.5.1",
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
            module = Path(tmp.name, "module")
            shutil.copytree(ROOT / "target", module)
            shutil.copy(UART / "transport_tcp.c", module / "src")
            uart = pool.submit(
                build,
                "native_sim",
                module / "app",
                Path(tmp.name, "uart"),
                f"-DEXTRA_DTC_OVERLAY_FILE={UART / 'native_sim.overlay'}",
                "-DCONFIG_SERIAL=y",
                f"-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS={BEAT_INTERVAL_MS}",
            )
            cls.uart = uart.result()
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

    def assert_is_hello(self, message):
        self.assertEqual(message, {**HELLO, "build": build_id(self.agent_on.read_bytes())})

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
            self.assert_is_hello(self.receive(connection))
            if i % 2:  # leave with a reset instead of a normal close
                connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            connection.close()
        self.assertLess(time.monotonic() - start, times * BEAT_INTERVAL_MS / 1000 / 2)

    def test_f01_3_second_client_waits_for_the_first(self):
        first = self.connect()
        self.assert_is_hello(self.receive(first))
        second = self.connect()
        second.settimeout(3 * BEAT_INTERVAL_MS / 1000)
        with self.assertRaises(TimeoutError):
            second.recv(1)
        second.settimeout(5)
        first.close()
        self.assert_is_hello(self.receive(second))

    def test_f01_3_restarted_target_listens_again(self):
        connection = self.connect()
        self.assert_is_hello(self.receive(connection))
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

    def test_f01_7_another_transport(self):
        """Only the file of the transport differs. The Host reads the same messages from a UART."""
        target = subprocess.Popen([self.uart], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(target.stdout.close)
        self.addCleanup(target.wait)
        self.addCleanup(target.kill)
        watchdog = threading.Timer(20, target.kill)  # ends every wait below
        watchdog.start()
        self.addCleanup(watchdog.cancel)
        for line in target.stdout:
            if found := re.search(r"uart_?1 connected to pseudotty: (\S+)", line):
                break
        else:
            self.fail("the Target has no second UART")
        terminal = os.open(found.group(1), os.O_RDWR | os.O_NOCTTY)
        import tty  # only Unix has it

        tty.setraw(terminal)  # to wait for data. Zephyr has set it not to wait
        with open(terminal, "r+b", buffering=0) as uart, open(os.dup(terminal), "rb") as stream:
            uart.write(b"\n")  # connects
            messages = read_messages(stream)
            started = [next(messages) for _ in range(4)]
            self.assertEqual([type(message) for message, _ in started], [Hello, Boot, Metrics, Beat])
            self.assertEqual(started[0][0].board, "native_sim")
            self.assertGreater(len(started[1][1]), 0)

            uart.write(b"trace 200\n")
            trace, data = next(found for found in messages if isinstance(found[0], Trace))
            self.assertEqual(trace.lost, 0)
            self.assertGreater(len(data), 0)
            self.assertIsInstance(next(messages)[0], Beat)


if __name__ == "__main__":
    unittest.main()
