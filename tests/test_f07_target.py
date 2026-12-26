"""F07-1 to F07-8 with real firmware: metrics_app on native_sim, and in QEMU on the TCP/IP stack of Zephyr."""

import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from typing import NamedTuple

from host_cli import Memory, run_host, shown_metrics
from zephyr_target import build, needs_zephyr, reserved_port, start_in_qemu, start_target, symbols

APP = Path(__file__).resolve().parent / "metrics_app"

# What metrics_app does. It stays in each state for 1 s, on the clock of the Target.
REST, USED, BUSY = 0, 1, 2
HEAP_BYTES = 200
DATAGRAMS, DATAGRAM_BYTES = 10, 100
BEAT_INTERVAL_MS = 200
LOOKS = 24  # more than one round of all states
MANY = 40

SLABS_WHEN_SMALL = 2


class Target(NamedTuple):
    board: str
    port: int
    executable: Path


@needs_zephyr
class MetricsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)

        with ThreadPoolExecutor() as pool:
            with ExitStack() as reserved:

                def start_build(board, name, *options):
                    port = reserved.enter_context(reserved_port())
                    forward = f'"hostfwd=tcp:127.0.0.1:{port}-:4243"'
                    set_port = (
                        f"-DCONFIG_ZRI_AGENT_TCP_PORT={port}" if board == "native_sim"
                        else f"-DCONFIG_NET_QEMU_USER_EXTRA_ARGS={forward}"
                    )  # fmt: skip
                    executable = pool.submit(
                        build, board, APP, Path(tmp.name, f"{board}_{name}"), set_port,
                        f"-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS={BEAT_INTERVAL_MS}", *options,
                    )  # fmt: skip
                    return board, port, executable

                builds = [
                    start_build("native_sim", "full"),
                    start_build("qemu_x86", "full"),
                    start_build(
                        "qemu_x86", "small",
                        f"-DCONFIG_ZRI_METRICS_SLABS_MAX={SLABS_WHEN_SMALL}",
                        "-DCONFIG_SYS_HEAP_ARRAY_SIZE=1",
                        "-DCONFIG_MEM_SLAB_TRACE_MAX_UTILIZATION=n",
                        "-DCONFIG_ZRI_METRICS_STATS=n",
                        "-DCONFIG_NET_STATISTICS=n",
                    ),
                    start_build("native_sim", "off", "-DCONFIG_ZRI_METRICS=n"),
                ]  # fmt: skip
                targets = [Target(board, port, build.result()) for board, port, build in builds]
            cls.native, cls.qemu, cls.small, cls.off = targets
            for _ in pool.map(
                lambda t: start_in_qemu(cls, t.executable.parent.parent, t.port), (cls.qemu, cls.small)
            ):
                pass

    def setUp(self):
        start_target(self, self.native.executable, self.native.port)

    def show(self, target, count, *options):
        code, out, err = run_host(target.port, "metrics", "--count", str(count), *options)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"firmware 0.1.0 on {target.board}\n", out)
        looks = shown_metrics(out)
        self.assertEqual(len(looks), count)
        return looks

    def looks_by_state(self, target):
        """Return the looks at each state, without those that the change of the state may have been in."""
        found = {}
        looks = self.show(target, LOOKS, "--elf", target.executable)
        for looks_in_a_row in zip(looks, looks[1:], looks[2:]):
            states = {look.stats["demo: state"].value for look in looks_in_a_row}
            if len(states) == 1:
                found.setdefault(states.pop(), []).append(looks_in_a_row[1])
        self.assertEqual(set(found), {REST, USED} if target is self.native else {REST, USED, BUSY})
        return found

    def test_f07_1_memory(self):
        for target in (self.native, self.qemu):
            with self.subTest(target.board):
                looks = self.looks_by_state(target)
                for used in looks[USED]:
                    self.assertEqual(used.slab["demo_slab"], Memory(96, 37.5, 160, 96))
                    self.assertEqual(used.slab["late_slab"], Memory(128, 50.0, 128, 128))
                    heap = used.heap["demo_heap"]
                    self.assertIn(heap.used, range(HEAP_BYTES, HEAP_BYTES + 17))  # with what the heap adds
                    self.assertEqual(heap.most_used, heap.used)
                # In the first round, nothing has been used yet.
                for rest in looks[REST][-1:] + looks.get(BUSY, []):
                    self.assertEqual(rest.heap["demo_heap"], (0, 0.0, rest.heap["demo_heap"].free, heap.used))
                    self.assertEqual(rest.slab["demo_slab"], Memory(0, 0.0, 256, 96))
                    self.assertEqual(rest.slab["late_slab"], Memory(0, 0.0, 256, 128))

    def test_f07_2_cpu_load(self):
        looks = self.looks_by_state(self.qemu)
        for busy in looks[BUSY]:
            self.assertGreater(busy.cpu["0"], 90)
        for look in looks[REST] + looks[USED]:
            self.assertLess(look.cpu["0"], 50)

    def test_f07_3_stats_of_the_application(self):
        for target in (self.native, self.qemu):
            with self.subTest(target.board):
                [look] = self.show(target, 1)
                self.assertEqual(look.stats["demo: reads"], (42, 0))
                self.assertEqual(look.stats["wide: large"], (2**40, 0))
                many = {name: value for name, value in look.stats.items() if name.startswith("many")}
                self.assertEqual(many, {f"many ?16?: s{i}": (i, 0) for i in range(MANY)})

    def test_f07_4_network(self):
        looks = self.looks_by_state(self.qemu)
        for look in looks[USED]:
            [interface] = {name.partition(":")[0] for name in look.net}
            datagrams = look.stats["demo: datagrams"].value
            self.assertGreaterEqual(datagrams, DATAGRAMS)
            self.assertEqual(look.net[f"{interface}: udp_sent"].value, datagrams)
            self.assertGreater(look.net[f"{interface}: bytes_sent"].value, datagrams * DATAGRAM_BYTES)
            # The connection of the agent itself.
            self.assertGreater(look.net[f"{interface}: tcp_bytes_sent"].change, 0)

    def test_f07_5_what_is_not_collected(self):
        [look] = self.show(self.small, 1)
        self.assertEqual((look.stats, look.net), (None, None))
        self.assertRegex(look.notes, r"Not collected: stats\. It needs .*CONFIG_STATS=y")
        self.assertRegex(look.notes, r"Not collected: net\. It needs .*CONFIG_NET_STATISTICS=y")
        self.assertEqual({slab.most_used for slab in look.slab.values()}, {None})

        [look] = self.show(self.native, 1)
        self.assertIsNone(look.cpu)
        self.assertEqual(re.findall(r"Not collected: (\w+)", look.notes), ["cpu"])
        self.assertEqual(look.net, {})  # collected, but the demo uses the sockets of Linux

    def test_f07_6_names_come_from_the_elf_file(self):
        for target in (self.native, self.qemu):
            with self.subTest(target.board):
                [named] = self.show(target, 1, "--elf", target.executable)
                self.assertLessEqual({"_system_heap", "demo_heap"}, set(named.heap))
                self.assertLessEqual({"demo_slab", "late_slab"}, set(named.slab))
                [unnamed] = self.show(target, 1)
                self.assertEqual(len(unnamed.slab), len(named.slab))
                for name in (*unnamed.heap, *unnamed.slab):
                    self.assertRegex(name, r"^0x[0-9a-f]+$")

    def test_f07_7_nothing_is_built_in_when_disabled(self):
        self.assertIn("zri_metrics", symbols(self.native.executable))
        self.assertNotIn("zri_metrics", symbols(self.off.executable))

    def test_f07_8_what_may_be_missing(self):
        for target in (self.native, self.qemu):
            [full] = self.show(target, 1)
            self.assertNotRegex(full.notes, "more slabs|more heaps")
        [small] = self.show(self.small, 1)
        self.assertEqual((len(small.slab), len(small.heap)), (SLABS_WHEN_SMALL, 1))
        lost = len(full.slab) - SLABS_WHEN_SMALL
        self.assertIn(f"Not recorded: {lost} more slabs", small.notes)
        self.assertIn("There may be more heaps", small.notes)


if __name__ == "__main__":
    unittest.main()
