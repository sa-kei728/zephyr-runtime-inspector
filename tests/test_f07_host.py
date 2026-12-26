"""F07 on the Host side, without Zephyr: the metrics command, message parsing, and the other commands."""

import re
import sys
import tempfile
import unittest
from pathlib import Path

from host_cli import HOST_DIR, FakeTargetTest, finish, run_host, shown_metrics, shown_threads
from test_f02_host import BEAT, HELLO, boot_messages, elf, line
from test_f04_host import THREAD, sample

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import Metric, Metrics, ProtocolError, parse  # noqa: E402

METRICS = {"type": "metrics", "sources": ["heap", "slab", "cpu", "stats", "net"], "records": 0, "lost": 0,
           "heaps_full": False}  # fmt: skip
METRIC = {"type": "metric", "source": "heap", "id": 1218700, "name": None,
          "values": {"free": 3816, "allocated": 200, "max": 512}}  # fmt: skip

OBJECT, FUNC = 1, 2
ABSOLUTE = 0xFFF1


def look(*metrics, **changes):
    return line(METRICS, records=len(metrics), **changes) + b"".join(line(metric) for metric in metrics)


def metric(source, id, name=None, **values):
    return {**METRIC, "source": source, "id": id, "name": name, "values": values}


def heap(id=0x1000, free=300, allocated=100, max=200):
    return metric("heap", id, free=free, allocated=allocated, max=max)


class MetricsCommandTest(FakeTargetTest):
    def metrics(self, *looks, options=("--count", "1"), start=HELLO):
        """Run the metrics command. The Target sends nothing more, but stays connected."""
        host, _ = self.serve(start + BEAT.join(looks), "metrics", *options)
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        return out

    def write_elf(self, data):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "zephyr.elf")
        path.write_bytes(data)
        return path

    def test_output(self):
        path = self.write_elf(elf(("demo_heap", 0x1000, OBJECT, 1)))
        out = self.metrics(
            look(
                metric("cpu", 0, total=1000, busy=100),
                metric("stats", 0x3000, "sensor", reads=40, level=7),
                metric("net", 1, "eth0", bytes_sent=1000, ipv4_dropped=0),
                metric("net", 1, "eth0", udp_sent=0),
            ),
            look(
                heap(),
                metric("slab", 0x2000, free=64, allocated=0, max=None),
                metric("cpu", 0, total=2000, busy=225),
                metric("stats", 0x3000, "sensor", reads=42, level=5),
                metric("net", 1, "eth0", bytes_sent=1500, ipv4_dropped=0),
                metric("net", 1, "eth0", udp_sent=0),
            ),
            options=("--count", "1", "--elf", path),
            start=boot_messages(),
        )
        self.assertEqual(
            out,
            """\
firmware 0.1.0 on qemu_cortex_m3
            CPU LOAD  CPU
               12.5%  0

     HEAP BYTES USED          FREE       MOST USED  NAME
         100 (25.0%)           300             200  demo_heap

     SLAB BYTES USED          FREE       MOST USED  NAME
            0 (0.0%)            64  not measurable  0x2000

               STATS        CHANGE  NAME
                  42            +2  sensor: reads
                   5            -2  sensor: level

             NETWORK        CHANGE  NAME
                1500          +500  eth0: bytes_sent
                                    eth0: 2 more are 0
""",
        )

    def test_not_collected_differs_from_nothing_there(self):
        """F07-5: a source that the firmware does not collect, and one of which it has nothing."""
        out = self.metrics(*[look(sources=["heap", "stats"])] * 2)
        [shown] = shown_metrics(out)
        self.assertEqual((shown.heap, shown.stats), ({}, {}))
        self.assertEqual((shown.cpu, shown.slab, shown.net), (None, None, None))
        self.assertEqual(len(re.findall(r"^ +none$", out, re.MULTILINE)), 2)
        for source, option in {
            "cpu": "CONFIG_THREAD_RUNTIME_STATS=y",
            "slab": "CONFIG_OBJ_CORE=y",
            "net": "CONFIG_NET_STATISTICS_USER_API=y",
        }.items():
            self.assertRegex(out, rf"Not collected: {source}\. It needs .*{option}")
        self.assertNotRegex(out, "Not collected: (heap|stats)")

    def test_nothing_is_collected(self):
        out = self.metrics(*[look(sources=[])] * 2)
        self.assertEqual(out.count("Not collected"), 5)
        self.assertIn("CONFIG_SYS_HEAP_ARRAY_SIZE", out)

    def test_values_in_several_messages_belong_together(self):
        parts = [metric("stats", 1, "many", **{f"s{i}": i for i in part}) for part in (range(16), range(16, 20))]
        [shown] = shown_metrics(self.metrics(look(*parts), look(*parts)))
        self.assertEqual(shown.stats, {f"many: s{i}": (i, 0) for i in range(20)})

    def test_new_and_ended_items(self):
        before = look(metric("stats", 1, "ended", a=1), metric("cpu", 0, total=5, busy=5))
        after = look(metric("stats", 2, "new", a=3), metric("cpu", 1, total=9, busy=9))
        [shown] = shown_metrics(self.metrics(before, after))
        self.assertEqual(shown.stats, {"new: a": (3, None)})
        self.assertEqual(shown.cpu, {"1": None})

    def test_item_without_a_name(self):
        same = look(metric("stats", 0x20, None, a=1), metric("net", 2, None, a=1))
        [shown] = shown_metrics(self.metrics(same, same))
        self.assertEqual((list(shown.stats), list(shown.net)), (["stats 0x20: a"], ["net 0x2: a"]))

    def test_no_time_between_the_looks(self):
        same = look(metric("cpu", 0, total=5, busy=5))
        self.assertEqual(shown_metrics(self.metrics(same, same))[0].cpu, {"0": None})

    def test_largest_counts_are_exact(self):
        top = 2**64 - 1
        before = look(metric("cpu", 0, total=top - 1000, busy=top - 1000), metric("stats", 1, "x", a=top - 1))
        after = look(metric("cpu", 0, total=top, busy=top - 999), metric("stats", 1, "x", a=top))
        [shown] = shown_metrics(self.metrics(before, after))
        self.assertEqual((shown.cpu, shown.stats), ({"0": 0.1}, {"x: a": (top, 1)}))

    def test_notes_are_those_of_the_last_look(self):
        some, none = look(heap(), lost=3, heaps_full=True), look(heap())
        out = self.metrics(none, some)
        self.assertIn("Not recorded: 3 more slabs", out)
        self.assertIn("CONFIG_ZRI_METRICS_SLABS_MAX", out)
        self.assertRegex(out, "may be more heaps.*CONFIG_SYS_HEAP_ARRAY_SIZE")
        self.assertNotRegex(self.metrics(some, none), "more slabs|more heaps")

    def test_only_variables_give_names(self):
        """On Zephyr, settings such as CONFIG_X are symbols too. Their value may equal an address."""
        path = self.write_elf(
            elf(("CONFIG_X", 0x1000, OBJECT, ABSOLUTE), ("code", 0x1000, FUNC, 1), ("elsewhere", 0x1004, OBJECT, 1))
        )
        out = self.metrics(look(heap()), look(heap()), options=("--count", "1", "--elf", path))
        self.assertEqual(list(shown_metrics(out)[0].heap), ["0x1000"])

    def test_unusable_elf_file_is_an_error(self):
        for data in (b"not an ELF file", elf(("code", 0x1000, FUNC, 1))):
            with self.subTest(data):
                self.assert_reports_error(run_host(self.port, "metrics", "--elf", self.write_elf(data)))

    def test_goes_on_without_count(self):
        host, client = self.serve(HELLO + BEAT.join([look(heap())] * 4), "metrics")
        client.close()
        result = finish(host)
        self.assert_reports_error(result)
        self.assertEqual(len(shown_metrics(result[1])), 3)

    def test_firmware_without_metrics_is_an_error(self):
        for start in (HELLO, boot_messages(), HELLO + sample(1, THREAD)):
            with self.subTest(start):
                host, _ = self.serve(start + BEAT, "metrics")
                result = finish(host)
                self.assert_reports_error(result)
                self.assertIn("CONFIG_ZRI_METRICS=y", result[2])

    def test_malformed_message_is_an_error(self):
        for name, data in {
            "garbage": b"garbage\n",
            "too few records": line(METRICS, records=2) + line(METRIC) + BEAT,
        }.items():
            with self.subTest(name):
                host, _ = self.serve(HELLO + data, "metrics")
                self.assert_reports_error(finish(host))


class OtherCommandsTest(FakeTargetTest):
    """The other commands show the same, whether or not the Target sends metrics."""

    def test_threads(self):
        both = sample(1, THREAD) + look(heap())
        host, _ = self.serve(boot_messages() + BEAT.join([both] * 3), "threads", "--count", "2")
        code, out, err = finish(host)
        self.assertEqual((code, err, len(shown_threads(out))), (0, "", 2))

    def test_metrics_after_threads(self):
        both = sample(1, THREAD) + look(heap())
        host, _ = self.serve(boot_messages() + BEAT.join([both] * 3), "metrics", "--count", "2")
        code, out, err = finish(host)
        self.assertEqual((code, err, len(shown_metrics(out))), (0, "", 2))

    def test_threads_of_firmware_that_sends_only_metrics(self):
        host, _ = self.serve(HELLO + look(heap()) + BEAT, "threads")
        result = finish(host)
        self.assert_reports_error(result)
        self.assertIn("CONFIG_ZRI_THREADS=y", result[2])

    def test_boot_and_watch(self):
        host, _ = self.serve(boot_messages() + look(heap()) + BEAT, "boot")
        self.assertIn("ready:", finish(host)[1])
        host, _ = self.serve(HELLO + look(heap()) + BEAT + look(heap()), "watch", "--count", "1")
        self.assertEqual(finish(host), (0, "firmware 0.1.0 on qemu_cortex_m3\nbeat 1 at 1000 ms\n", ""))

    def test_messages_in_the_wrong_order(self):
        for name, data in {
            "record without its announcement": line(METRIC),
            "too many records": look(METRIC) + line(METRIC),
            "threads after the metrics": look(METRIC) + sample(1, THREAD),
            "no beat between two looks": look(METRIC) * 2,
        }.items():
            with self.subTest(name):
                host, _ = self.serve(HELLO + data + BEAT, "watch", "--count", "1")
                self.assert_reports_error(finish(host))


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(
            parse(
                b'{"type": "metrics", "sources": ["heap", "cpu", "stats"], "records": 3, "lost": 0, '
                b'"heaps_full": false}\n',
                "metrics",
            ),
            Metrics(sources=("heap", "cpu", "stats"), records=3, lost=0, heaps_full=False),
        )
        self.assertEqual(
            parse(
                b'{"type": "metric", "source": "heap", "id": 1218700, "name": null, '
                b'"values": {"free": 3816, "allocated": 200, "max": null}}\n',
                "metric",
            ),
            Metric(source="heap", id=1218700, name=None, values={"free": 3816, "allocated": 200, "max": None}),
        )

    def test_limits_of_the_values(self):
        for value in (None, 0, 2**64 - 1):
            self.assertEqual(parse(line(METRIC, values={"a": value}), "metric").values, {"a": value})

    def test_malformed_metrics(self):
        for changes in (
            {"sources": None}, {"sources": "heap"}, {"sources": ["other"]}, {"sources": [1]}, {"sources": [["heap"]]},
            {"records": -1}, {"records": None}, {"lost": -1}, {"lost": "0"}, {"heaps_full": 0}, {"heaps_full": None},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(METRICS, **changes), "metrics")

    def test_malformed_metric(self):
        for changes in (
            {"source": None}, {"source": "other"}, {"source": []}, {"id": -1}, {"id": 2**64}, {"id": None},
            {"name": 1}, {"name": "\u001b[2J"}, {"values": None}, {"values": []}, {"values": {"a": -1}},
            {"values": {"a": 2**64}}, {"values": {"a": 1.0}}, {"values": {"a": "1"}}, {"values": {"\u001b[2J": 1}},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(METRIC, **changes), "metric")

    def test_missing_keys(self):
        for message in (METRICS, METRIC):
            for key in message:
                with self.subTest(type=message["type"], key=key), self.assertRaises(ProtocolError):
                    parse(line({k: v for k, v in message.items() if k != key}), message["type"])


if __name__ == "__main__":
    unittest.main()
