"""F04 on the Host side, without Zephyr: the threads command, message parsing, and the other commands."""

import os
import re
import sys
import unittest
from unittest import mock

from host_cli import HOST_DIR, FakeTargetTest, ThreadRow, finish, shown_threads, start_zri
from test_f02_host import BEAT, HELLO, boot_messages, line

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import ProtocolError, Thread, Threads, parse  # noqa: E402

THREADS = {"type": "threads", "cycles": 200944347, "records": 9, "lost": 0}
THREAD = {"type": "thread", "id": 1218700, "name": "main", "prio": 0, "cycles": 623925,
          "stack": 1024, "used": 684}  # fmt: skip


def sample(cycles, *threads, lost=0):
    announced = line(THREADS, cycles=cycles, records=len(threads), lost=lost)
    return announced + b"".join(line(thread) for thread in threads)


def thread(name, cycles, **changes):
    return {**THREAD, "id": 0x20000430, "name": name, "cycles": cycles, "stack": 1000, "used": 250, **changes}


def last_screen(output, columns):
    """Return the lines that a terminal shows after the output."""
    lines, row = [], 0
    for part in re.split(r"(\x1b\[\d+F|\x1b\[J|\r\n)", output):
        if part == "\r\n":
            lines += [""] * (row + 1 - len(lines))
            row += 1
        elif part == "\x1b[J":
            del lines[row:]
        elif part.startswith("\x1b["):
            row -= int(part[2:-1])
        elif part:
            wrapped = [part[i : i + columns] for i in range(0, len(part), columns)]
            lines[row : row + len(wrapped)] = wrapped
            row += len(wrapped) - 1
    return lines


class ThreadsCommandTest(FakeTargetTest):
    def threads(self, *samples, options=("--count", "1"), start=HELLO):
        """Run the threads command. The Target sends nothing more, but stays connected."""
        host, _ = self.serve(start + BEAT.join(samples), "threads", *options)
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        return out

    def cpu(self, *samples):
        return [(row.name, row.cpu) for row in shown_threads(self.threads(*samples))[0]]

    def test_output(self):
        out = self.threads(
            sample(1000, thread("idle", 0, prio=15, stack=320, used=152), thread("net", 0, prio=-2)),
            sample(
                2000,
                thread("idle", 750, prio=15, stack=320, used=152),
                thread("net", 123, prio=-2, used=900),
                lost=3,
            ),
            sample(3000, thread(None, 0, used=None), thread("idle", 850, prio=15, stack=320, used=152)),
            options=("--count", "2"),
            start=boot_messages(),
        )
        self.assertEqual(
            out,
            """\
firmware 0.1.0 on qemu_cortex_m3
    CPU  PRIORITY        STACK USED  STACK SIZE  NAME
  75.0%        15       152 (47.5%)         320  idle
  12.3%        -2       900 (90.0%)        1000  net  STACK LOW

STACK LOW: more than 80% has been used by net
Not recorded: 3 more. Raise CONFIG_ZRI_THREADS_MAX to record them.

    CPU  PRIORITY        STACK USED  STACK SIZE  NAME
  10.0%        15       152 (47.5%)         320  idle
   0.0%         0    not measurable        1000  0x20000430
""",
        )

    def test_highest_cpu_use_first(self):
        # Since the start, "early" has used more than "late". In the interval, it is the other way.
        before = sample(10_000, thread("early", 9000, id=1), thread("late", 0, id=2))
        after = sample(11_000, thread("early", 9200, id=1), thread("late", 800, id=2))
        self.assertEqual(self.cpu(before, after), [("late", 80.0), ("early", 20.0)])

    def test_new_and_ended_threads(self):
        before = sample(1000, thread("ended", 500, id=1))
        after = sample(2000, thread("new", 100, id=2))
        self.assertEqual(self.cpu(before, after), [("new", 10.0)])

    def test_thread_created_again(self):
        before = sample(1000, thread("worker", 900))
        after = sample(2000, thread("worker", 50))
        self.assertEqual(self.cpu(before, after), [("worker", 5.0)])

    def test_another_thread_in_the_same_memory(self):
        before = sample(1000, thread("first", 100))
        after = sample(2000, thread("second", 300))
        self.assertEqual(self.cpu(before, after), [("second", 30.0)])

    def test_threads_with_the_same_name(self):
        before = sample(1000, thread("twin", 400, id=1), thread("twin", 100, id=2))
        after = sample(2000, thread("twin", 400, id=1), thread("twin", 700, id=2, prio=7))
        rows = shown_threads(self.threads(before, after))[0]
        self.assertEqual([(row.priority, row.cpu) for row in rows], [(7, 60.0), (0, 0.0)])

    def test_no_time_between_the_samples(self):
        same = sample(1000, thread("main", 500))
        self.assertEqual(self.cpu(same, same), [("main", None)])

    def test_largest_counts_are_exact(self):
        top = 2**64 - 1
        before = sample(top - 1000, thread("idle", top - 2000))
        after = sample(top, thread("idle", top - 1999))
        self.assertEqual(self.cpu(before, after), [("idle", 0.1)])

    def test_stack_limit_is_exact(self):
        for used, options, low in (
            (800, (), False),
            (801, (), True),
            (333, ("--stack-limit", "33.3"), False),
            (334, ("--stack-limit", "33.3"), True),
            (0, ("--stack-limit", "0"), False),
            (1, ("--stack-limit", "0"), True),
            (1000, ("--stack-limit", "99.9"), True),
            (1000, ("--stack-limit", "100"), False),
            (None, ("--stack-limit", "0"), False),
        ):
            with self.subTest(used=used, options=options):
                look = sample(1, thread("first", 0, used=used), thread("second", 0, used=used, id=1))
                out = self.threads(look, look, options=("--count", "1", *options))
                rows = [
                    ThreadRow(None, 0, used, None if used is None else used / 10, 1000, name, low)
                    for name in ("first", "second")
                ]
                self.assertEqual(shown_threads(out), [rows])
                warning = f"more than {options[1] if options else 80}% has been used by first, second"
                self.assertEqual(warning in out, low)
                self.assertEqual("STACK LOW" in out, low)

    def test_wrong_stack_limit(self):
        for text in ("-1", "nan", "inf", "much"):
            with self.subTest(text):
                host = start_zri("threads", "127.0.0.1", f"--stack-limit={text}")
                self.assertEqual(finish(host)[0], 2)

    def test_lost_threads_are_those_of_the_last_sample(self):
        some, none = sample(1, THREAD, lost=3), sample(2, THREAD)
        self.assertIn("Not recorded: 3 more", self.threads(none, some))
        self.assertNotIn("Not recorded", self.threads(some, none))

    def test_goes_on_without_count(self):
        samples = [sample(cycles, THREAD) for cycles in range(4)]
        host, client = self.serve(HELLO + BEAT.join(samples), "threads")
        client.close()
        result = finish(host)
        self.assert_reports_error(result)
        self.assertEqual(len(shown_threads(result[1])), 3)

    def test_firmware_without_threads_is_an_error(self):
        for start in (HELLO, boot_messages()):
            with self.subTest(start):
                host, _ = self.serve(start + BEAT, "threads")
                result = finish(host)
                self.assert_reports_error(result)
                self.assertIn("CONFIG_ZRI_THREADS=y", result[2])

    def test_malformed_message_is_an_error(self):
        for name, data in {
            "garbage": b"garbage\n",
            "more used than there is": sample(1, thread("main", 0, stack=1000, used=1001)),
            "too few records": line(THREADS, records=2) + line(THREAD) + BEAT,
        }.items():
            with self.subTest(name):
                host, _ = self.serve(HELLO + data, "threads")
                self.assert_reports_error(finish(host))

    def test_name_that_the_output_cannot_encode(self):
        samples = sample(1, thread("caf\u00e9", 0)) + BEAT + sample(2, thread("caf\u00e9", 1))
        with mock.patch.dict(os.environ, PYTHONIOENCODING="ascii"):
            host, _ = self.serve(HELLO + samples, "threads", "--count", "1")
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(r"caf\xe9", out)

    @unittest.skipIf(sys.platform == "win32", "Windows has no pseudoterminals like this")
    def test_terminal_shows_only_the_last_table(self):
        import pty
        import termios

        columns = 60  # the lines that name threads are longer
        long_name = "n" * 31  # the longest that Zephyr keeps by default
        full = [thread(long_name, 0, used=1000), thread("other", 0, id=1), thread("third", 0, id=2)]
        samples = [sample(1, *full), sample(2, *full, lost=1), sample(3, thread("last", 1))]

        terminal, stdout = pty.openpty()
        self.addCleanup(os.close, terminal)
        termios.tcsetwinsize(stdout, (24, columns))
        host = start_zri(
            "threads", "127.0.0.1", "--port", str(self.port), "--count", "2", stdout=stdout
        )
        os.close(stdout)
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(HELLO + BEAT.join(samples))
        output = b""
        while True:
            try:
                output += os.read(terminal, 4096)
            except OSError:  # the Host has closed its end
                break
        self.assertEqual(finish(host), (0, None, ""))
        self.assertIn(long_name, output.decode())
        self.assertEqual(
            last_screen(output.decode(), columns),
            [
                "firmware 0.1.0 on qemu_cortex_m3",
                "    CPU  PRIORITY        STACK USED  STACK SIZE  NAME",
                " 100.0%         0       250 (25.0%)        1000  last",
            ],
        )


class OtherCommandsTest(FakeTargetTest):
    """The other commands show the same, whether or not the Target sends threads."""

    def test_watch(self):
        for start in (HELLO, boot_messages()):
            with self.subTest(start):
                data = start + sample(1, THREAD, THREAD) + (BEAT + sample(2, THREAD)) * 2
                host, _ = self.serve(data, "watch", "--count", "2")
                shown = "firmware 0.1.0 on qemu_cortex_m3\n" + "beat 1 at 1000 ms\n" * 2
                self.assertEqual(finish(host), (0, shown, ""))

    def test_boot(self):
        without, _ = self.serve(boot_messages(), "boot")
        with_threads, _ = self.serve(boot_messages() + sample(1, THREAD) + BEAT, "boot")
        shown = finish(without)
        self.assertIn("ready:", shown[1])
        self.assertEqual(finish(with_threads), shown)

    def test_boot_without_boot_records(self):
        host, _ = self.serve(HELLO + sample(1, THREAD) + BEAT, "boot")
        result = finish(host)
        self.assert_reports_error(result)
        self.assertIn("CONFIG_ZRI_BOOT", result[2])

    def test_target_is_rid_of_the_connection_at_once(self):
        # A reset tells the Target. A normal close would only look like the end of the data.
        for command, *options in (["boot"], ["watch", "--count", "1"]):
            with self.subTest(command):
                host, client = self.serve(boot_messages() + BEAT * (command == "watch"), command, *options)
                self.assertEqual(finish(host)[0], 0)
                with self.assertRaises(ConnectionResetError):
                    client.recv(1)

    def test_messages_in_the_wrong_order(self):
        for name, data in {
            "record without its announcement": line(THREAD),
            "too many records": sample(1, THREAD) + line(THREAD),
            "too few records": line(THREADS, records=2) + line(THREAD),
            "no beat between two looks": sample(1, THREAD) * 2,
            "boot after the threads": sample(1, THREAD) + boot_messages()[len(HELLO) :],
        }.items():
            with self.subTest(name):
                host, _ = self.serve(HELLO + data + BEAT, "watch", "--count", "1")
                self.assert_reports_error(finish(host))


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(
            parse(
                b'{"type": "threads", "cycles": 200944347, "records": 9, "lost": 0}\n', "threads"
            ),
            Threads(cycles=200944347, records=9, lost=0),
        )
        self.assertEqual(
            parse(
                b'{"type": "thread", "id": 1218700, "name": "main", "prio": 0, "cycles": 623925, '
                b'"stack": 1024, "used": 684}\n',
                "thread",
            ),
            Thread(id=1218700, name="main", prio=0, cycles=623925, stack=1024, used=684),
        )

    def test_limits_of_the_values(self):
        top, wide = 2**32 - 1, 2**64 - 1
        self.assertEqual(
            parse(line(THREADS, cycles=wide, records=0, lost=top), "threads"),
            Threads(cycles=wide, records=0, lost=top),
        )
        for used in (None, 0, top):
            self.assertEqual(
                parse(
                    line(THREAD, id=wide, name=None, prio=-16, cycles=wide, stack=top, used=used),
                    "thread",
                ),
                Thread(id=wide, name=None, prio=-16, cycles=wide, stack=top, used=used),
            )

    def test_malformed_threads(self):
        for changes in (
            {"type": "thread"}, {"cycles": -1}, {"cycles": 2**64}, {"cycles": None}, {"cycles": 1.0},
            {"records": -1}, {"records": None}, {"records": True}, {"lost": -1}, {"lost": "0"},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(THREADS, **changes), "threads")

    def test_malformed_thread(self):
        for changes in (
            {"type": "threads"}, {"id": -1}, {"id": 2**64}, {"id": None}, {"name": 1},
            {"name": "\u001b[2J"}, {"prio": None}, {"prio": 0.5}, {"cycles": -1}, {"cycles": 2**64},
            {"stack": 0, "used": 0}, {"stack": None}, {"used": -1}, {"used": 1025}, {"used": "684"},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(THREAD, **changes), "thread")

    def test_missing_keys(self):
        for message in (THREADS, THREAD):
            for key in message:
                with self.subTest(key), self.assertRaises(ProtocolError):
                    parse(line({k: v for k, v in message.items() if k != key}), message["type"])


if __name__ == "__main__":
    unittest.main()
