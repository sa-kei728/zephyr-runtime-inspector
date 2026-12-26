"""F04-1 to F04-7 with real firmware: thread_app in QEMU, on the TCP stack of Zephyr."""

import re
import tempfile
import unittest
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from typing import NamedTuple

from host_cli import run_host, shown_steps, shown_threads
from zephyr_target import build, needs_zephyr, reserved_port, start_in_qemu, symbols

APP = Path(__file__).resolve().parent / "thread_app"
BOARDS = ("qemu_x86", "qemu_cortex_m3")
RECORDS_WHEN_SMALL = 3

# What thread_app starts: names and priorities. It has one more thread, which has no name.
NAMED = [("busy", 14), ("deep", 2), ("say ?hi?", 5), ("twin", 3), ("twin", 4), ("urgent", -2)]
UNNAMED_PRIORITY = 6
DEEP_STACK, DEEP_BLOCK = 2048, 1792

AGENT = ("zri_agent", 1)
STARTED_BY_ZEPHYR = {"idle", "logging", "net_mgmt", "rx_q[0]", "sysworkq", "tcp_work"}


class Target(NamedTuple):
    board: str
    port: int
    executable: Path


@needs_zephyr
class ThreadsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)

        with ThreadPoolExecutor() as pool:
            with ExitStack() as reserved:

                def start_build(board, name, *options):
                    port = reserved.enter_context(reserved_port())
                    forward = f'"hostfwd=tcp:127.0.0.1:{port}-:4243"'
                    executable = pool.submit(
                        build, board, APP, Path(tmp.name, f"{board}_{name}"), *options,
                        f"-DCONFIG_NET_QEMU_USER_EXTRA_ARGS={forward}",
                        "-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS=300",
                    )  # fmt: skip
                    return board, port, executable

                small = f"-DCONFIG_ZRI_THREADS_MAX={RECORDS_WHEN_SMALL}"
                builds = [start_build(board, "full") for board in BOARDS]
                builds += [start_build(board, "small", small) for board in BOARDS]
                *_, off = start_build("qemu_x86", "off", "-DCONFIG_ZRI_THREADS=n")
                cls.off = off.result()
                targets = [Target(board, port, build.result()) for board, port, build in builds]
            for _ in pool.map(lambda t: start_in_qemu(cls, t.executable.parent.parent, t.port), targets):
                pass
        cls.targets, cls.small = targets[:2], targets[2:]

    def show(self, target, command, *options):
        code, out, err = run_host(target.port, command, *options)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"firmware 0.1.0 on {target.board}\n", out)
        return out

    def show_threads(self, target, *options):
        """Return the output with one table, and its rows without main(), which may have ended."""
        out = self.show(target, "threads", "--count", "1", *options)
        [rows] = shown_threads(out)
        return out, [row for row in rows if row.name != "main"]

    def test_f04_1_all_threads_with_name_and_priority(self):
        for target in self.targets:
            with self.subTest(target.board):
                address = re.search(r"^(\w+) b unnamed$", symbols(target.executable), re.MULTILINE)[1]
                unnamed = hex(int(address, 16)), UNNAMED_PRIORITY
                _, rows = self.show_threads(target)
                by_zephyr = [row.name for row in rows if row.name in STARTED_BY_ZEPHYR]
                others = [(row.name, row.priority) for row in rows if row.name not in STARTED_BY_ZEPHYR]
                self.assertEqual(sorted(others), sorted([*NAMED, AGENT, unnamed]))
                self.assertEqual(sorted(by_zephyr), sorted(STARTED_BY_ZEPHYR))

    def test_f04_2_warning_about_a_low_stack(self):
        for target in self.targets:
            with self.subTest(target.board):
                out, rows = self.show_threads(target)
                [deep] = [row for row in rows if row.name == "deep"]
                self.assertEqual(deep.stack, DEEP_STACK)
                self.assertIn(deep.used, range(DEEP_BLOCK, DEEP_STACK))
                self.assertTrue(deep.stack_low)
                self.assertRegex(out, r"\nSTACK LOW: more than 80% .*\bdeep\b")

                # On qemu_x86, the logging thread of Zephyr is just over 80% too.
                _, rows = self.show_threads(target, "--stack-limit", "85")
                self.assertEqual([row.name for row in rows if row.stack_low], ["deep"])

                out, _ = self.show_threads(target, "--stack-limit", "99")
                self.assertNotIn("STACK LOW", out)

    def cpu_use(self, target):
        found = defaultdict(list)
        for rows in shown_threads(self.show(target, "threads", "--count", "5")):
            for row in rows:
                found[row.name, row.priority].append(row.cpu)
        return found

    def test_f04_3_thread_that_never_pauses_uses_the_cpu_most(self):
        for target in self.targets:
            with self.subTest(target.board):
                total = {thread: sum(cpu) for thread, cpu in self.cpu_use(target).items()}
                busy = total.pop(("busy", 14))
                self.assertGreater(busy, max(total.values()))

    def test_f04_4_only_one_of_the_twins_still_works(self):
        for target in self.targets:
            with self.subTest(target.board):
                cpu = self.cpu_use(target)
                self.assertEqual(cpu["twin", 4], [0.0] * 5)
                self.assertGreater(max(cpu["twin", 3]), 0)

    def test_f04_5_threads_over_the_maximum_are_counted(self):
        for target, small in zip(self.targets, self.small):
            with self.subTest(target.board):
                out, rows = self.show_threads(target)
                self.assertNotIn("Not recorded", out)
                out, some = self.show_threads(small)
                self.assertEqual(len(some), RECORDS_WHEN_SMALL)
                self.assertIn(f"Not recorded: {len(rows) - RECORDS_WHEN_SMALL} more", out)

    def test_f04_6_reconnecting(self):
        for target in self.targets:
            with self.subTest(target.board):
                boot = self.show(target, "boot", "--elf", target.executable)
                self.assertIn("net_init", [step.function for step in shown_steps(boot)])
                self.assertRegex(boot, r"main\(\): +[\d.]+ ms")
                self.assertRegex(boot, r"ready: +[\d.]+ ms")
                # More often than the TCP stack has connections.
                for _ in range(12):
                    self.assertEqual(self.show(target, "boot", "--elf", target.executable), boot)
                for _ in range(3):
                    out = self.show(target, "watch", "--count", "2")
                    self.assertEqual(re.findall(r"^beat (\d+)", out, re.MULTILINE), ["1", "2"])

    def test_f04_7_nothing_is_built_in_when_disabled(self):
        self.assertIn("zri_threads", symbols(self.targets[0].executable))
        self.assertNotIn("zri_threads", symbols(self.off))
        self.assertIn("zri_agent", symbols(self.off))


if __name__ == "__main__":
    unittest.main()
