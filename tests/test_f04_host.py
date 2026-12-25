"""F04 on the Host side, without Zephyr: message parsing, and commands that pass over the threads."""

import sys
import unittest

from host_cli import HOST_DIR, FakeTargetTest, finish
from test_f02_host import BEAT, HELLO, boot_messages, line

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import ProtocolError, Thread, Threads, parse  # noqa: E402

THREADS = {"type": "threads", "cycles": 200944347, "records": 9, "lost": 0}
THREAD = {"type": "thread", "id": 1218700, "name": "main", "prio": 0, "cycles": 623925,
          "stack": 1024, "used": 684}  # fmt: skip


def sample(cycles, *threads, lost=0):
    """Return the messages for one look at the threads."""
    announced = line(THREADS, cycles=cycles, records=len(threads), lost=lost)
    return announced + b"".join(line(thread) for thread in threads)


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
            {"stack": 0}, {"stack": None}, {"used": -1}, {"used": 1025}, {"used": "684"},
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
