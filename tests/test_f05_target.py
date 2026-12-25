"""F05 with real firmware: schedule_app on native_sim, and in QEMU on the TCP stack of Zephyr."""

import json
import socket
import struct
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from typing import NamedTuple

from zephyr_target import build, connect, needs_zephyr, reserved_port, start_in_qemu, start_target

APP = Path(__file__).resolve().parent / "schedule_app"
BOOT_APP = APP.parent / "boot_app"
BEAT_INTERVAL_MS = 200
BUFFER_SIZE = 65536
IPV4_ADDRESS_SIZE = 20
FITS_MS, TOO_LONG_MS = 500, 3000  # recordings that fit into the buffer, and that do not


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
        """Skip to the next message of this type."""
        while (message := self.receive())["type"] != kind:
            pass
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
                builds = [start_build(board, "hog") for board in ("native_sim", "qemu_x86")]
                builds += [start_build("native_sim", "no_trace", *ctf, app=BOOT_APP)]
                cls.native, cls.qemu, cls.no_trace = (
                    Target(board, port, b.result()) for board, port, b in builds
                )
            start_in_qemu(cls, cls.qemu.executable.parent.parent, cls.qemu.port)
        cls.targets = cls.native, cls.qemu

    def setUp(self):
        start_target(self, self.native.executable, self.native.port)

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
                sizes = [peer.next_trace()[0]["bytes"] for _ in range(3)]
                self.assertLess(sizes[1], sizes[2])
                self.assertLess(sizes[2], sizes[0])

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


if __name__ == "__main__":
    unittest.main()
