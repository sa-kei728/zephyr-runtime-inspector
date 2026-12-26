"""F05 on the Host side, without Zephyr: message parsing, the trace command, and the intervals."""

import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fake_zephyr import CONVERTER, VERSION, bind, id_of, isr, make_tree, ready, switched_in, switched_out
from host_cli import HOST_DIR, FakeTargetTest, finish, run_host, shown_intervals, start_zri
from test_f02_host import BEAT, line
from test_f04_host import THREAD, THREADS

sys.path.insert(0, str(HOST_DIR))

from zri.intervals import ThreadChoiceError, analyze, render  # noqa: E402
from zri.protocol import Hello, ProtocolError, Trace, parse  # noqa: E402
from zri.zephyr_tree import Event  # noqa: E402

BUILD = "0123456789abcdef0123456789abcdef01234567"
HELLO = {"type": "hello", "proto": 7, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1",
         "trace_buffer": 16384, "build": BUILD}  # fmt: skip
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


class ZephyrTest(FakeTargetTest):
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

    def assert_fails(self, result, *texts):
        self.assert_reports_error(result)
        message = result[2].replace("\\\\", "\\")  # Python doubles them in the paths of its own errors
        for text in texts:
            self.assertIn(str(text), message)


class TraceCommandTest(ZephyrTest):
    def options(self, *more):
        return "--save", self.saved, "--zephyr", self.zephyr, *more

    def trace(self, answer, *options, hello=HELLO, delay=0):
        host, client = self.serve(line(hello), "trace", *(options or self.options()))
        with client.makefile("rb") as stream:
            request = stream.readline()
        time.sleep(delay)
        client.sendall(answer)
        return request, finish(host)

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

    def test_silence_while_recording_is_expected(self):
        options = self.options("--ms", "1000", "--timeout", "0.5")
        _, (code, _, err) = self.trace(trace_message(EVENTS[0]), *options, delay=1)
        self.assertEqual((code, err), (0, ""))

    def test_no_answer_after_the_recording(self):
        host, _ = self.serve(line(HELLO), "trace", *self.options("--ms", "200", "--timeout", "0.3"))
        self.assert_fails(finish(host), "sent nothing for 0.5 s")
        self.assertFalse(self.saved.exists())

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


def event(ms, name, thread=None):
    if thread is None:
        return Event(round(ms * 1_000_000), name, {})
    name_of_thread, thread_id = thread if isinstance(thread, tuple) else (thread, id_of(thread))
    return Event(round(ms * 1_000_000), name, {"thread_id": thread_id, "name": name_of_thread})


def wakes(ms, thread):
    return event(ms, "thread_sched_ready", thread)


def switch(ms, before, after):
    return [event(ms, "thread_switched_out", before), event(ms, "thread_switched_in", after)]


def runs_at(ms, thread, until):
    """The thread wakes up in an interrupt while nobody else runs, and has the CPU until then."""
    return [
        event(ms, "isr_enter"), wakes(ms, thread), event(ms, "isr_exit"),
        *switch(ms, "idle", thread), *switch(until, thread, "idle"),
    ]  # fmt: skip


class IntervalsTest(unittest.TestCase):
    def test_the_cause_of_the_longest_interval(self):
        events = [
            *runs_at(5, "worker", 6),
            *runs_at(15, "worker", 16),
            event(24.9, "isr_enter"), wakes(24.9, "hog"), wakes(25, "worker"), event(25.05, "isr_exit"),
            *switch(25.05, "idle", "hog"),
            event(27, "isr_enter"), event(27.006, "isr_exit"),
            *switch(30.059, "hog", "worker"),
            *switch(31.059, "worker", "idle"),
            *runs_at(35, "worker", 36),
        ]  # fmt: skip
        self.assertEqual(
            render(analyze(events, "worker")),
            """\
worker: started 4 times in 31.000 ms
Interval: shortest 4.941 ms, average 10.000 ms, longest 15.059 ms
The longest ended at 25.059 ms. The thread was ready at 20.000 ms, and waited 5.059 ms for the CPU while these ran:
     5.003 ms  hog
     0.056 ms  interrupts""",
        )

    def starts(self, *events):
        """Return when the worker was ready and when it started, in ms."""
        return [(s.ready / 1e6, s.time / 1e6) for s in analyze(list(events), "worker").starts]

    def ran(self, *events):
        """Return who had the CPU before the longest interval ended, in ms."""
        return [(name, ns / 1e6) for name, ns in analyze(list(events), "worker").ran]

    def test_going_on_after_an_interruption_is_not_a_start(self):
        interrupted = [
            event(0, "idle"),
            wakes(1, "worker"), *switch(1, "idle", "worker"),
            wakes(2, "hog"), *switch(2, "worker", "hog"), *switch(3, "hog", "worker"),
            *switch(4, "worker", "idle"),
        ]  # fmt: skip
        self.assertEqual(self.starts(*interrupted), [(1, 1)])
        waited = [wakes(5, "worker"), *switch(6, "idle", "worker")]
        self.assertEqual(self.starts(*interrupted, *waited), [(1, 1), (5, 6)])

    def test_every_wait_counts(self):
        # Such as a wait for a mutex in the middle of the work.
        self.assertEqual(
            self.starts(
                *runs_at(0, "worker", 1), event(1, "thread_sched_pend", "worker"), *runs_at(1.5, "worker", 2)
            ),
            [(0, 0), (1.5, 1.5)],
        )

    def test_events_at_the_same_time_keep_their_order(self):
        self.assertEqual(
            self.starts(
                wakes(1, "worker"), *switch(1, "idle", "worker"), *switch(1, "worker", "idle"),
                wakes(1, "worker"), *switch(1, "idle", "worker"),
                # The same, but without a wait in between.
                *switch(1, "worker", "idle"), *switch(1, "idle", "worker"),
            ),
            [(0, 0), (0, 0)],
        )  # fmt: skip

    def test_the_last_wait_counts_when_the_thread_was_stopped_before_it_ran(self):
        self.assertEqual(
            self.starts(
                wakes(0, "worker"), event(1, "thread_sched_suspend", "worker"),
                wakes(2, "worker"), *switch(3, "hog", "worker"),
            ),
            [(2, 3)],
        )  # fmt: skip

    def test_thread_that_already_runs_or_waits(self):
        then = [*switch(2, "worker", "idle"), *runs_at(5, "worker", 6)]
        self.assertEqual(self.starts(event(0, "idle"), *then), [(5, 5)])
        self.assertEqual(self.starts(*switch(0, "hog", "worker"), *then), [(5, 5)])

    def test_who_had_the_cpu(self):
        events = [
            *runs_at(0, "worker", 1),
            wakes(10, "worker"),  # while idle, which goes on for a moment
            *switch(11, "idle", "first"),
            *switch(13, "first", "second"),
            event(14.2, "thread_switched_out", "second"), event(14.5, "thread_switched_in", "first"),
            *switch(20, "first", "worker"),
        ]  # fmt: skip
        self.assertEqual(self.ran(*events), [("first", 7.5), ("second", 1.2), ("idle", 1)])

    def test_nested_interrupts(self):
        events = [
            *runs_at(0, "worker", 1),
            event(10, "isr_enter"), wakes(10, "worker"), event(11, "isr_enter"), event(13, "isr_exit"),
            event(16, "isr_exit"), *switch(16.5, "idle", "worker"),
        ]  # fmt: skip
        self.assertEqual(self.ran(*events), [("interrupts", 6), ("idle", 0.5)])

    def test_no_wait_for_the_cpu(self):
        events = [*runs_at(0, "worker", 1), *runs_at(10, "worker", 11)]
        self.assertEqual(
            render(analyze(events, "worker")).splitlines()[-1],
            "The longest ended at 10.000 ms. The thread was ready at 10.000 ms, and waited 0.000 ms for the CPU.",
        )

    def test_fewer_than_two_starts(self):
        others = [*runs_at(1, "hog", 2), event(3, "thread_sched_pend", "worker")]
        for events, shown in (
            (others, "worker: started 0 times in 2.000 ms"),
            (others + runs_at(4, "worker", 5), "worker: started 1 time in 4.000 ms"),
        ):
            with self.subTest(shown):
                self.assertEqual(
                    render(analyze(events, "worker")), f"{shown}. An interval needs two starts. Record for longer."
                )

    def test_threads_with_the_same_name(self):
        one, two = ("twin", 0x1A2B), ("twin", 0x3C4D)
        events = [
            *runs_at(0, one, 1), *runs_at(10, two, 11),
            wakes(20, one), *switch(20, "idle", two), *switch(23, two, one), *switch(24, one, "idle"),
            *runs_at(40, two, 41),
        ]  # fmt: skip
        with self.assertRaises(ThreadChoiceError) as raised:
            analyze(events, "twin")
        self.assertIn("0x1a2b", str(raised.exception))
        self.assertIn("0x3c4d", str(raised.exception))
        self.assertNotIn("idle", str(raised.exception))
        for text in ("0x1a2b", "0x1A2B", "0x00001a2b"):
            found = analyze(events, text)
            self.assertEqual([start.time for start in found.starts], [0, 23_000_000])
            self.assertEqual(found.ran, [("twin (0x3c4d)", 3_000_000)])
            self.assertIn("twin (0x1a2b): started 2 times", render(found))

    def test_unknown_thread(self):
        events = [*runs_at(0, "worker", 1), wakes(2, ("late", 0x1A2B))]
        for name in ("work", "0x1", "0xworker", "Worker", ""):
            with self.subTest(name), self.assertRaises(ThreadChoiceError) as raised:
                analyze(events, name)
            for known in ("worker", "idle", "late (0x1a2b)"):
                self.assertIn(known, str(raised.exception))

    def test_thread_that_gets_another_name(self):
        events = [
            *runs_at(0, ("unknown", 1), 1), event(2, "thread_name_set", ("worker", 1)),
            *runs_at(3, ("worker", 1), 4),
        ]  # fmt: skip
        self.assertEqual(self.starts(*events), [(0, 0), (3, 3)])


class IntervalsCommandTest(ZephyrTest):
    def intervals(self, *arguments):
        return finish(start_zri("intervals", *map(str, arguments)))

    def save(self, data, metadata=None):
        self.saved.mkdir()
        (self.saved / "channel0_0").write_bytes(data)
        text = metadata or (self.zephyr / "subsys/tracing/ctf/tsdl/metadata").read_text()
        (self.saved / "metadata").write_text(text)

    def test_reads_a_saved_trace(self):
        self.save(
            b"".join(
                [
                    ready(1000, "worker"), switched_in(1000, "worker"), switched_out(2000, "worker"),
                    bind(2000, "10.0.2.15", 46),
                    ready(9000, "worker"), switched_in(9000, "hog"), switched_out(13000, "hog"),
                    switched_in(13000, "worker"),
                ]
            )
        )  # fmt: skip
        code, out, err = self.intervals(self.saved, "worker", "--zephyr", self.zephyr)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(
            out,
            """\
worker: started 2 times in 12.000 ms
Interval: shortest 12.000 ms, average 12.000 ms, longest 12.000 ms
The longest ended at 12.000 ms. The thread was ready at 8.000 ms, and waited 4.000 ms for the CPU while these ran:
     4.000 ms  hog
""",
        )
        self.assertEqual(shown_intervals(out).ran, {"hog": 4.0})

        os.environ["ZEPHYR_BASE"] = str(self.zephyr)
        self.assertEqual(self.intervals(self.saved, "worker"), (code, out, err))
        self.assertEqual(self.intervals(self.saved, hex(id_of("worker"))), (code, out, err))

    def test_fewer_than_two_starts_is_not_an_error(self):
        self.save(switched_in(1000, "worker"))
        code, out, err = self.intervals(self.saved, "worker", "--zephyr", self.zephyr)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("started 0 times", out)

    def test_names_cannot_control_the_terminal(self):
        self.save(switched_in(1000, "\x1b[2Jworker"))
        result = self.intervals(self.saved, "worker", "--zephyr", self.zephyr)
        self.assert_fails(result, "?[2Jworker")

    def test_errors(self):
        good = switched_in(1000, "worker")
        self.assert_fails(self.intervals(self.saved, "worker", "--zephyr", self.zephyr), self.saved)
        self.save(good)
        self.assert_fails(self.intervals(self.saved, "worker"), "--zephyr")
        self.assert_fails(self.intervals(self.saved, "worker", "--zephyr", self.saved), self.saved)
        self.assert_fails(self.intervals(self.saved, "hog", "--zephyr", self.zephyr), "hog", "worker")
        (self.saved / "metadata").unlink()
        self.assert_fails(self.intervals(self.saved, "worker", "--zephyr", self.zephyr), "metadata")
        for name, data in (("cut", good[:-1]), ("empty", b"")):
            with self.subTest(name):
                self.saved = self.saved.with_name(name)
                self.save(data)
                self.assert_fails(self.intervals(self.saved, "worker", "--zephyr", self.zephyr))


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(
            parse(
                b'{"type": "hello", "proto": 7, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1", '
                b'"trace_buffer": 16384, "build": "0123456789abcdef0123456789abcdef01234567"}\n',
                "hello",
            ),
            Hello(fw="0.1.0", board="qemu_x86", zephyr="4.5.1", trace_buffer=16384, build=BUILD),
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
