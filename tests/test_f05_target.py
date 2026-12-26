"""F05-1 to F05-8 with real firmware: schedule_app on native_sim, and in QEMU on the TCP stack of Zephyr."""

import json
import re
import socket
import struct
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from typing import NamedTuple

from host_cli import HOST_DIR, finish, run_host, shown_intervals, shown_threads, start_zri
from zephyr_target import (
    WORKSPACE,
    build,
    connect,
    needs_zephyr,
    reserved_port,
    start_in_qemu,
    start_target,
    symbols,
)

sys.path.insert(0, str(HOST_DIR))

from zri.zephyr_tree import ZephyrTree  # noqa: E402

ZEPHYR = WORKSPACE / "zephyr"
APP = Path(__file__).resolve().parent / "schedule_app"
BOOT_APP = APP.parent / "boot_app"
BEAT_INTERVAL_MS = 200
BUFFER_SIZE = 65536
IPV4_ADDRESS_SIZE = 20
FITS_MS, TOO_LONG_MS = 500, 2000  # recordings that fit into the buffer, and that do not
APP_SENDS_TO = "127.0.0.1"


class Target(NamedTuple):
    board: str
    port: int
    executable: Path


class Peer:
    """A connection to the agent, with the requests written by hand."""

    def __init__(self, test, target):
        self.test = test
        self.connection = connect(test, target.port)
        # Leave with a reset, as the Host does.
        self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        self.stream = self.connection.makefile("rb")
        test.addCleanup(self.stream.close)
        self.hello = self.receive()

    def send(self, data):
        self.connection.sendall(data)

    def receive(self):
        return json.loads(self.stream.readline())

    def next(self, kind):
        deadline = time.monotonic() + 10  # beats keep coming
        while (message := self.receive())["type"] != kind:
            self.test.assertLess(time.monotonic(), deadline, f"no {kind}")
        return message

    def next_trace(self):
        trace = self.next("trace")
        data = self.stream.read(trace["bytes"])
        self.test.assertEqual(len(data), trace["bytes"])
        return trace, data

    def leave(self):
        self.stream.close()
        self.connection.close()


@needs_zephyr
class TraceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)

        with ThreadPoolExecutor() as pool:
            with ExitStack() as reserved:

                def start_build(board, name, *options, app=APP):
                    port = reserved.enter_context(reserved_port())
                    if board == "native_sim":
                        listen = f"-DCONFIG_ZRI_AGENT_TCP_PORT={port}"
                    else:
                        forward = f'"hostfwd=tcp:127.0.0.1:{port}-:4243"'
                        listen = f"-DCONFIG_NET_QEMU_USER_EXTRA_ARGS={forward}"
                    interval = f"-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS={BEAT_INTERVAL_MS}"
                    directory = Path(tmp.name, f"{board}_{name}")
                    return board, port, pool.submit(build, board, app, directory, listen, interval, *options)

                ctf = "-DCONFIG_TRACING_CTF=y", "-DCONFIG_TRACING_SYNC=y"
                no_hog = "-DEXTRA_CFLAGS=-DNO_HOG"
                builds = [start_build(board, "hog") for board in ("native_sim", "qemu_x86")]
                builds += [start_build(board, "calm", no_hog) for board in ("native_sim", "qemu_x86")]
                builds += [start_build("native_sim", "no_trace", *ctf, app=BOOT_APP)]
                cls.native, cls.qemu, cls.calm_native, cls.calm_qemu, cls.no_trace = (
                    Target(board, port, b.result()) for board, port, b in builds
                )
            for target in (cls.qemu, cls.calm_qemu):
                start_in_qemu(cls, target.executable.parent.parent, target.port)
        cls.targets = cls.native, cls.qemu

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        for target in (self.native, self.calm_native):
            start_target(self, target.executable, target.port)

    def show(self, target, command, *options):
        code, out, err = run_host(target.port, command, *options)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"firmware 0.1.0 on {target.board}\n", out)
        return out

    def record(self, target, name="trace", ms=FITS_MS):
        folder = self.directory / f"{target.board}_{name}"
        return self.show(target, "trace", "--save", folder, "--ms", str(ms), "--zephyr", ZEPHYR), folder

    def decode(self, name, trace, data):
        zephyr, folder = ZephyrTree(ZEPHYR), self.directory / name
        zephyr.save(folder, data, trace["address"])
        return zephyr.decode(folder)

    def intervals(self, folder, thread="worker"):
        code, out, err = finish(start_zri("intervals", folder, thread, "--zephyr", ZEPHYR))
        self.assertEqual((code, err), (0, ""))
        return shown_intervals(out)

    def for_perfetto(self, folder):
        events = json.loads((folder / "trace.json").read_text())["traceEvents"]
        threads = {event["args"]["name"] for event in events if event["name"] == "thread_name"}
        return threads, [event for event in events if event["ph"] != "M"]

    def test_f05_1_trace_with_network_events_is_converted(self):
        for target in self.targets:
            with self.subTest(target.board):
                out, folder = self.record(target)
                self.assertNotIn("Not recorded", out)
                threads, events = self.for_perfetto(folder)
                self.assertLessEqual({"worker", "hog", "main", "zri_agent", "idle"}, threads)
                addresses = [e["args"]["address"] for e in events if e["name"] == "socket_sendto_enter"]
                self.assertIn(len(addresses), range(3, 7))
                self.assertEqual(set(addresses), {APP_SENDS_TO})

    def test_f05_2_interval_of_a_periodic_thread(self):
        shown = self.intervals(self.record(self.calm_native)[1])
        self.assertEqual((shown.shortest, shown.average, shown.longest, shown.waited), (10, 10, 10, 0))
        self.assertIn(shown.starts, (50, 51))

        shown = self.intervals(self.record(self.calm_qemu)[1])
        self.assertGreater(shown.average, 9.5)
        self.assertLess(shown.average, 12)

    def test_f05_3_what_delays_a_thread_is_named(self):
        shown = self.intervals(self.record(self.native)[1])
        self.assertEqual((shown.shortest, shown.average, shown.longest), (5, 10, 15))
        self.assertEqual((shown.waited, shown.ran), (5, {"hog": 5}))
        self.assertAlmostEqual(shown.ended - shown.ready, 5, places=3)

        shown = self.intervals(self.record(self.qemu)[1])
        self.assertGreater(shown.longest, 14)
        self.assertGreater(shown.waited, 4.9)
        self.assertGreater(shown.ran["hog"], 4)  # the interrupts of its time are listed separately

        calm = self.intervals(self.record(self.calm_qemu, "calm")[1])
        self.assertNotIn("hog", calm.ran)

    def test_f05_4_sending_is_not_in_the_trace(self):
        # The confirmation of earlier messages may come late, so one short trace shows little.
        for target in self.targets:
            for i in range(10):
                with self.subTest(target.board, i=i):
                    _, folder = self.record(target, f"quiet{i}", ms=150)
                    events = ZephyrTree(ZEPHYR).decode(folder)
                    # Another thread may interrupt the agent before it goes to sleep.
                    names = [(e.name, e.fields.get("name")) for e in events]
                    asleep = names[names.index(("thread_sched_pend", "zri_agent")) :]
                    switches = [(kind, name) for kind, name in asleep if kind.startswith("thread_switched_")]
                    # Nobody follows the agent after it wakes up.
                    self.assertEqual(switches[0], ("thread_switched_out", "zri_agent"))
                    self.assertEqual(switches[-1], ("thread_switched_in", "zri_agent"))
                    others = {name for _, name in switches[1:-1]}
                    self.assertIn("main", others)
                    # rx_q[0] delivers what main() sends.
                    self.assertLessEqual(others, {"worker", "hog", "main", "logging", "rx_q[0]", "idle"})

                    sent = [e.fields["address"] for e in events if e.name == "socket_sendto_enter"]
                    self.assertEqual(set(sent), {APP_SENDS_TO})
                    # Nothing arrives over the network. What main() sends to its own address takes a shortcut.
                    self.assertNotIn("net_recv_data_enter", {e.name for e in events})

    def test_f05_4_what_arrives_is_in_the_trace(self):
        peer = Peer(self, self.qemu)
        peer.send(b"trace %d\n" % FITS_MS)
        time.sleep(FITS_MS / 1000 / 5)
        peer.send(b"x")
        events = self.decode("received", *peer.next_trace())
        self.assertIn("net_recv_data_enter", {e.name for e in events})

    def test_f05_5_full_buffer(self):
        for target in self.targets:
            with self.subTest(target.board):
                out, folder = self.record(target, ms=TOO_LONG_MS)
                lost, option = re.search(r"^Not recorded: (\d+) more\. (.+)", out, re.MULTILINE).groups()
                self.assertGreater(int(lost), 100)
                self.assertIn(f"CONFIG_ZRI_TRACE_BUFFER_SIZE (now {BUFFER_SIZE})", option)
                threads, _ = self.for_perfetto(folder)
                self.assertIn("worker", threads)
                self.assertGreater(self.intervals(folder).starts, 50)

    def test_f05_6_other_commands_and_more_traces(self):
        for target in self.targets:
            with self.subTest(target.board):
                for i in range(3):
                    out, folder = self.record(target, f"again{i}", ms=100)
                    self.assertNotIn("Not recorded", out)
                    self.assertGreater(self.intervals(folder).starts, 5)
                    out = self.show(target, "watch", "--count", "2")
                    self.assertEqual(re.findall(r"^beat (\d+)", out, re.MULTILINE), ["1", "2"])
                    out = self.show(target, "boot", "--elf", target.executable)
                    self.assertRegex(out, r"ready: +[\d.]+ ms")
                    if target.board == "qemu_x86":  # native_sim cannot report its threads
                        [rows] = shown_threads(self.show(target, "threads", "--count", "1"))
                        self.assertLessEqual({"worker", "hog"}, {row.name for row in rows})
                        # Recording needs more of the stack of each thread. A full stack was too small.
                        self.assertEqual([row.name for row in rows if row.used == row.stack], [])

    def test_trace_and_beats_on_one_connection(self):
        for target in self.targets:
            with self.subTest(target.board):
                peer = Peer(self, target)
                self.assertEqual(peer.hello["trace_buffer"], BUFFER_SIZE)
                for _ in range(2):
                    peer.send(b"trace %d\n" % FITS_MS)
                    trace, data = peer.next_trace()
                    self.assertEqual((trace["lost"], trace["address"]), (0, IPV4_ADDRESS_SIZE))
                    self.assertIn(trace["bytes"], range(1, BUFFER_SIZE))
                    self.assertIn(b"worker\0", data)
                    first = peer.next("beat")
                    self.assertEqual(peer.next("beat")["seq"], first["seq"] + 1)

    def test_build_that_does_not_choose_the_recorder(self):
        # Zephyr's own choice for native_sim: the trace goes to the file channel0_0.
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        start_target(self, self.no_trace.executable, self.no_trace.port, cwd=directory.name)
        self.assertGreater(Path(directory.name, "channel0_0").stat().st_size, 0)

        peer = Peer(self, self.no_trace)
        self.assertIsNone(peer.hello["trace_buffer"])
        first = peer.next("beat")
        peer.send(b"trace 10\n")
        beats = [peer.receive() for _ in range(3)]
        self.assertEqual([beat.get("seq") for beat in beats], [first["seq"] + n for n in (1, 2, 3)])
        self.assertGreaterEqual(beats[0]["uptime_ms"] - first["uptime_ms"], BEAT_INTERVAL_MS)

    def test_events_over_the_buffer_are_counted(self):
        for target in self.targets:
            with self.subTest(target.board):
                peer = Peer(self, target)
                peer.send(b"trace %d\n" % TOO_LONG_MS)
                trace, _ = peer.next_trace()
                self.assertGreater(trace["lost"], 0)
                # Nearly full: the largest event is shorter than what may be left.
                self.assertIn(trace["bytes"], range(BUFFER_SIZE - 128, BUFFER_SIZE + 1))
                peer.next("beat")

    def test_request_in_pieces(self):
        for target in self.targets:
            with self.subTest(target.board):
                peer = Peer(self, target)
                for piece in (b"tr", b"ace 2", b"0"):
                    peer.send(piece)
                    peer.next("beat")
                peer.send(b"0\n")
                self.assertEqual(peer.next_trace()[0]["lost"], 0)

    def test_requests_in_one_piece(self):
        for target in self.targets:
            with self.subTest(target.board):
                peer = Peer(self, target)
                peer.send(b"trace 400\ntrace 50\ntrace 200\n")
                spans = []
                for i in range(3):
                    events = self.decode(f"{target.board}{i}", *peer.next_trace())
                    spans.append((events[-1].time - events[0].time) / 1e6)
                self.assertLess(spans[1], spans[2])
                self.assertLess(spans[2], spans[0])

    def test_malformed_requests_are_ignored(self):
        malformed = [
            b"", b"trace", b"trace ", b"trace\t20", b"trace  20", b" trace 20", b"trace 20 ", b"trace 20\r",
            b"trace 20 30", b"TRACE 20", b"tracer 20", b"trace 0", b"trace -20", b"trace +20", b"trace 20ms",
            b"trace 0x20", b"trace 2.5", b"trace 600001", b"trace 4294967316", b"trace 20\0", b"\xff\0" * 5,
            b"trace " + b"0" * 5000 + b"20",
            *(b"x" * length + b"trace 20" for length in range(1, 65)),
        ]  # fmt: skip
        for target in self.targets:
            with self.subTest(target.board):
                peer = Peer(self, target)
                peer.send(b"\n".join(malformed) + b"\ntrace %d\n" % FITS_MS)
                before = time.monotonic()
                _, data = peer.next_trace()
                self.assertGreater(time.monotonic() - before, FITS_MS / 1000 / 2)
                self.assertIn(b"worker\0", data)
                following = [peer.receive()["type"] for _ in range(15)]
                self.assertIn("beat", following)
                self.assertNotIn("trace", following)

    def test_ignored_input_does_not_change_the_beats(self):
        peer = Peer(self, self.native)
        uptimes = [peer.next("beat")["uptime_ms"]]
        for _ in range(4):
            for _ in range(5):
                peer.send(b"trace 0\nx")
                time.sleep(BEAT_INTERVAL_MS / 1000 / 10)
            uptimes.append(peer.next("beat")["uptime_ms"])
        for earlier, later in zip(uptimes, uptimes[1:]):
            self.assertIn(later - earlier, range(BEAT_INTERVAL_MS, BEAT_INTERVAL_MS * 5 // 4))

    def test_peer_leaves_during_the_recording(self):
        for target in self.targets:
            with self.subTest(target.board):
                peer = Peer(self, target)
                peer.send(b"trace 600000\n")
                time.sleep(0.5)
                peer.leave()
                before = time.monotonic()
                peer = Peer(self, target)
                self.assertLess(time.monotonic() - before, 2)
                peer.send(b"trace %d\n" % FITS_MS)
                self.assertEqual(peer.next_trace()[0]["lost"], 0)

    def test_f05_8_interrupts_are_in_the_same_order_of_time(self):
        for target in self.targets:
            with self.subTest(target.board):
                _, folder = self.record(target)
                events = ZephyrTree(ZEPHYR).decode(folder)
                names = [event.name for event in events]
                self.assertLessEqual({"isr_enter", "isr_exit", "thread_switched_in"}, set(names))
                times = [event.time for event in events]
                self.assertEqual(times, sorted(times))
                _, shown = self.for_perfetto(folder)
                shown = [(event["name"], event["ph"]) for event in shown]
                self.assertLessEqual({("isr_active", "B"), ("isr_active", "E")}, set(shown))
                self.assertIn("running", {name for name, _ in shown})

    def test_f05_7_nothing_is_built_in_when_disabled(self):
        self.assertIn("zri_trace", symbols(self.native.executable))
        self.assertNotIn("zri_trace", symbols(self.no_trace.executable))
        self.assertIn("zri_agent", symbols(self.no_trace.executable))


if __name__ == "__main__":
    unittest.main()
