"""F05 on the Host side, without Zephyr: message parsing and the trace command."""

import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fake_zephyr import CONVERTER, VERSION, bind, isr, make_tree, ready, switched_in, switched_out
from host_cli import HOST_DIR, FakeTargetTest, finish, run_host, start_zri
from test_f02_host import BEAT, line
from test_f04_host import THREAD, THREADS

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import Hello, ProtocolError, Trace, parse  # noqa: E402

HELLO = {"type": "hello", "proto": 5, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1",
         "trace_buffer": 16384}  # fmt: skip
TRACE = {"type": "trace", "bytes": 16370, "lost": 538, "address": 20}
LARGEST_BUFFER = 64 * 1024 * 1024

EVENTS = [
    switched_out(1000, "zri_agent"),
    switched_in(1000, "idle"),
    bind(1500, "10.0.2.15"),
    isr(2000, 0x1B),
    ready(2000, "worker"),
    isr(2001, 0x1C),
    switched_out(2002, "idle"),
    switched_in(2345, "worker"),
]


def trace_message(data, **changes):
    return line({**TRACE, "lost": 0}, bytes=len(data), **changes) + data


class TraceCommandTest(FakeTargetTest):
    def setUp(self):
        super().setUp()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.zephyr = make_tree(Path(directory.name, "zephyr"))
        self.saved = Path(directory.name, "saved")
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("ZEPHYR_BASE", None)

    def options(self, *more):
        return "--save", self.saved, "--zephyr", self.zephyr, *more

    def trace(self, answer, *options, hello=HELLO):
        """Run the trace command. The Target answers once it has got the request. Return that and the result."""
        host, client = self.serve(line(hello), "trace", *(options or self.options()))
        with client.makefile("rb") as stream:
            request = stream.readline()
        client.sendall(answer)
        return request, finish(host)

    def assert_fails(self, result, *texts):
        self.assert_reports_error(result)
        for text in texts:
            self.assertIn(str(text), result[2])

    def assert_not_asked(self, client):
        """The Host has left without a request."""
        with self.assertRaises(ConnectionResetError):
            self.assertEqual(client.recv(100), b"")
            client.recv(100)

    def test_trace_is_saved_and_converted(self):
        data = b"".join(EVENTS)
        request, (code, out, err) = self.trace(trace_message(data))
        self.assertEqual((request, code, err), (b"trace 1000\n", 0, ""))
        self.assertEqual(
            out,
            f"""\
firmware 0.1.0 on qemu_x86
recording for 1000 ms
saved 8 events of 1.345 ms to {self.saved}

Open {self.saved / "trace.json"} at https://ui.perfetto.dev, or find out why a thread runs late:
  python3 -m zri intervals {self.saved} THREAD
""",
        )
        self.assertEqual(sorted(p.name for p in self.saved.iterdir()), ["channel0_0", "metadata", "trace.json"])
        self.assertEqual((self.saved / "channel0_0").read_bytes(), data)
        self.assertEqual((self.saved / "trace.json").read_text(), "8 events for Perfetto")

    def test_metadata_gets_the_length_of_the_addresses(self):
        for size in (20, 46):
            with self.subTest(size):
                self.saved = self.saved.with_name(f"saved{size}")
                data = bind(1, "10.0.2.15", size) + EVENTS[-1]
                _, (code, _, err) = self.trace(trace_message(data, address=size))
                self.assertEqual((code, err), (0, ""))
                metadata = (self.saved / "metadata").read_text()
                self.assertIn(f"ctf_bounded_string_t address[{size}];", metadata)
                self.assertIn("ctf_bounded_string_t name[20];", metadata)

    def test_messages_before_the_trace_are_skipped(self):
        others = line(THREADS, records=1) + line(THREAD) + BEAT + line(THREADS, records=0)
        _, (code, out, err) = self.trace(others + trace_message(EVENTS[0]))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("saved 1 events of 0.000 ms", out)

    def test_lost_events_are_shown(self):
        _, (code, out, err) = self.trace(trace_message(EVENTS[0], lost=538))
        self.assertEqual((code, err), (0, ""))
        self.assertIn(
            "Not recorded: 538 more. Raise CONFIG_ZRI_TRACE_BUFFER_SIZE (now 16384) to record them.\n", out
        )

    def test_nothing_lost(self):
        self.assertNotIn("Not recorded", self.trace(trace_message(EVENTS[0]))[1][1])

    def test_time_to_record(self):
        for ms in ("1", "600000"):
            with self.subTest(ms):
                self.saved = self.saved.with_name(f"saved{ms}")
                request, (code, _, _) = self.trace(trace_message(EVENTS[0]), *self.options("--ms", ms))
                self.assertEqual((request, code), (b"trace %s\n" % ms.encode(), 0))
        for ms in ("0", "600001", "-5", "1.5", "much"):
            with self.subTest(ms):
                host = start_zri("trace", "127.0.0.1", *map(str, self.options(f"--ms={ms}")))
                self.assertEqual(finish(host)[0], 2)

    def test_zephyr_from_the_environment(self):
        os.environ["ZEPHYR_BASE"] = str(self.zephyr)
        _, (code, _, err) = self.trace(trace_message(EVENTS[0]), "--save", self.saved)
        self.assertEqual((code, err), (0, ""))

    def test_no_zephyr(self):
        for value in (None, ""):
            with self.subTest(value):
                if value is not None:
                    os.environ["ZEPHYR_BASE"] = value
                result = run_host(self.port, "trace", "--save", self.saved)
                self.assert_fails(result, "--zephyr", "ZEPHYR_BASE")

    def test_folder_that_is_not_zephyr(self):
        # Nobody answers the Host, so it must notice before it connects.
        for folder in (self.zephyr.parent, self.zephyr / "missing", self.zephyr / "scripts"):
            with self.subTest(folder):
                result = run_host(self.port, "trace", "--save", self.saved, "--zephyr", folder)
                self.assert_fails(result, folder)
        (self.zephyr / "VERSION").write_text("4.5.1\n")
        self.assert_fails(run_host(self.port, "trace", *self.options()), self.zephyr)

    def test_existing_folder(self):
        self.saved.mkdir()
        self.assert_fails(run_host(self.port, "trace", *self.options()), self.saved)
        self.assertEqual(list(self.saved.iterdir()), [])

    def test_another_version_of_zephyr(self):
        for change, shown in ((("PATCHLEVEL = 1", "PATCHLEVEL = 0"), "4.5.0"),
                              (("EXTRAVERSION =", "EXTRAVERSION = rc1"), "4.5.1-rc1")):  # fmt: skip
            with self.subTest(shown):
                (self.zephyr / "VERSION").write_text(VERSION.replace(*change))
                host, client = self.serve(line(HELLO), "trace", *self.options())
                self.assert_fails(finish(host), "4.5.1,", shown)
                self.assert_not_asked(client)

    def test_version_with_a_suffix(self):
        (self.zephyr / "VERSION").write_text(VERSION.replace("EXTRAVERSION =", "EXTRAVERSION = rc1"))
        _, (code, _, err) = self.trace(trace_message(EVENTS[0]), hello={**HELLO, "zephyr": "4.5.1-rc1"})
        self.assertEqual((code, err), (0, ""))

    def test_firmware_without_trace(self):
        host, client = self.serve(line(HELLO, trace_buffer=None), "trace", *self.options())
        self.assert_fails(finish(host), "CONFIG_ZRI_TRACE=y")
        self.assert_not_asked(client)

    def test_connection_closed_in_the_middle(self):
        data = trace_message(b"".join(EVENTS))
        for length in (0, 10, len(data) - 1):
            with self.subTest(length):
                host, client = self.serve(line(HELLO) + data[:length], "trace", *self.options())
                client.shutdown(socket.SHUT_WR)
                self.assert_reports_error(finish(host))
                self.assertFalse(self.saved.exists())

    def test_trace_larger_than_the_buffer(self):
        for size, code in ((34, 0), (33, 1)):
            with self.subTest(size):
                _, result = self.trace(trace_message(EVENTS[0]), hello={**HELLO, "trace_buffer": size})
                self.assertEqual(result[0], code)
                self.assertNotIn("Traceback", result[2])
                self.saved = self.saved.with_name("other")

    def test_data_that_cannot_be_decoded_is_kept(self):
        good = b"".join(EVENTS)
        for name, data in {
            "cut": good[:-1],
            "short rest": good + b"\0",
            "unknown event": good + isr(3000, 0xFFFF) + good,
            "empty": b"",
        }.items():
            with self.subTest(name):
                self.saved = self.saved.with_name(name)
                _, result = self.trace(trace_message(data))
                self.assert_fails(result, self.saved)
                self.assertEqual((self.saved / "channel0_0").read_bytes(), data)

    def test_failed_conversion(self):
        converter = self.zephyr / "scripts/tracing/ctf2perfetto.py"
        for name, script, shown in (
            ("message", "import sys; sys.exit('error: no lanes')", "no lanes"),
            ("exception", CONVERTER + "raise ValueError('no lanes')", "no lanes"),
            ("missing", None, converter.name),
        ):
            with self.subTest(name):
                converter.write_text(script) if script else converter.unlink()
                self.saved = self.saved.with_name(name)
                _, result = self.trace(trace_message(EVENTS[0]))
                self.assert_fails(result, self.saved, shown)
                self.assertEqual((self.saved / "channel0_0").read_bytes(), EVENTS[0])

    def test_zephyr_without_a_usable_decoder(self):
        viewer = self.zephyr / "scripts/tracing/trace_viewer.py"
        for name, script in (("other", "HDR = None"), ("import", "import nothing_like_this"), ("missing", None)):
            with self.subTest(name):
                viewer.write_text(script) if script else viewer.unlink()
                self.saved = self.saved.with_name(name)
                _, result = self.trace(trace_message(EVENTS[0]))
                self.assert_fails(result, self.saved, viewer)


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(
            parse(
                b'{"type": "hello", "proto": 5, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1", '
                b'"trace_buffer": 16384}\n',
                "hello",
            ),
            Hello(fw="0.1.0", board="qemu_x86", zephyr="4.5.1", trace_buffer=16384),
        )
        self.assertEqual(
            parse(b'{"type": "trace", "bytes": 16370, "lost": 538, "address": 20}\n', "trace"),
            Trace(bytes=16370, lost=538, address=20),
        )

    def test_limits_of_the_buffer(self):
        for size in (1, LARGEST_BUFFER):
            self.assertEqual(parse(line(HELLO, trace_buffer=size), "hello").trace_buffer, size)
        for size in (0, -1, LARGEST_BUFFER + 1, "1", 1.0, True):
            with self.subTest(size), self.assertRaises(ProtocolError):
                parse(line(HELLO, trace_buffer=size), "hello")

    def test_limits_of_the_trace(self):
        top = 2**32 - 1
        for values in ((0, 0, 1), (top, top, 255)):
            message = dict(zip(("bytes", "lost", "address"), values))
            self.assertEqual(parse(line(TRACE, **message), "trace"), Trace(*values))
        for changes in (
            {"type": "beat"}, {"bytes": -1}, {"bytes": 2**32}, {"bytes": None}, {"bytes": 1.0},
            {"lost": -1}, {"lost": "0"}, {"address": 0}, {"address": 256}, {"address": None},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(TRACE, **changes), "trace")

    def test_missing_keys(self):
        for message, key in ((HELLO, "trace_buffer"), *((TRACE, key) for key in TRACE)):
            with self.subTest(key), self.assertRaises(ProtocolError):
                parse(line({k: v for k, v in message.items() if k != key}), message["type"])


if __name__ == "__main__":
    unittest.main()
