"""F03 on the Host side, without Zephyr: result files, the comparison, and its verdict."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from host_cli import HOST_DIR, FakeTargetTest, finish, run_host, shown_steps
from test_f02_host import BEAT, BOOT, FUNC, HELLO, INITS, boot_messages, elf, line

sys.path.insert(0, str(HOST_DIR))

from zri.measurement import Measurement, Step  # noqa: E402
from zri.protocol import Span  # noqa: E402
from zri.result_file import ResultFileError, from_json, to_json  # noqa: E402

NAMES = {8373: "uart_init", 8449: "clock_init", 8705: "slow_init", 8961: "spi_init", 9217: "app_init"}
# What boot --save writes for boot_messages().
SAVED = {
    "format": 1,
    "time": "2026-12-25T10:00:00+00:00",
    "fw": "0.1.0",
    "board": "qemu_cortex_m3",
    "zephyr": "4.5.1",
    "hz": 12000000,
    "lost": 0,
    "main": 114000,
    "ready": 234000,
    "steps": [
        {
            "level": init["level"],
            "function": NAMES[init["fn"]],
            "device": init["dev"],
            "start": init["start"],
            "end": init["end"],
            "result": init["result"],
        }
        for init in INITS
    ],
}


class ResultFileTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)


class SaveTest(FakeTargetTest, ResultFileTest):
    def setUp(self):
        FakeTargetTest.setUp(self)
        ResultFileTest.setUp(self)
        self.elf = self.directory / "zephyr.elf"
        self.elf.write_bytes(elf(*((name, address, FUNC, 1) for address, name in NAMES.items())))
        self.result = self.directory / "result.json"

    def save(self, data, leave=False):
        host, client = self.serve(data, "boot", "--elf", self.elf, "--save", self.result)
        if leave:
            client.close()
        return finish(host)

    def test_f03_1_file_has_what_the_target_sent(self):
        start = datetime.now(timezone.utc).replace(microsecond=0)
        code, out, err = self.save(boot_messages(lost=3, ready=None))
        end = datetime.now(timezone.utc)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([step.function for step in shown_steps(out)], list(NAMES.values()))

        saved = json.loads(self.result.read_text(encoding="utf-8"))
        time = datetime.fromisoformat(saved["time"])
        self.assertTrue(start <= time <= end, saved["time"])
        self.assertEqual(saved, {**SAVED, "time": saved["time"], "lost": 3, "ready": None})

    def test_existing_file_stays_as_it_is(self):
        self.result.write_bytes(b"precious\r\n")
        result = self.save(boot_messages())
        self.assert_reports_error(result)
        self.assertIn("result.json", result[2])
        self.assertEqual(self.result.read_bytes(), b"precious\r\n")

    def test_failure_leaves_no_file(self):
        for name, data in {
            "no boot records": HELLO + BEAT,
            "bad message": HELLO + line(BOOT) + b"garbage\n",
            "connection closed": HELLO + line(BOOT) + line(INITS[0]),
        }.items():
            with self.subTest(name):
                self.assert_reports_error(self.save(data, leave=True))
                self.assertFalse(self.result.exists())

    def test_refused_connection_leaves_no_file(self):
        self.server.close()
        self.assert_reports_error(
            run_host(self.port, "boot", "--elf", self.elf, "--save", self.result)
        )
        self.assertFalse(self.result.exists())

    def test_missing_directory_is_an_error(self):
        self.result = self.directory / "missing" / "result.json"
        self.assert_reports_error(self.save(boot_messages()))

    def test_save_needs_the_elf_file(self):
        # Nobody listens, so trying to connect would give the exit code 1.
        self.server.close()
        code, _, err = run_host(self.port, "boot", "--save", self.result)
        self.assertEqual(code, 2)
        self.assertIn("--elf", err)
        self.assertFalse(self.result.exists())


class FormatTest(unittest.TestCase):
    def test_f03_1_reading_gives_the_same_measurement(self):
        top = 2**32 - 1
        time = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)
        measurement = Measurement(
            time, "0.1.0", "native_sim", "4.5.1", hz=top, lost=top, main=0, ready=None,
            steps=(
                Step("EARLY", "uart_init", "uart@4000c000", None, -(2**31)),
                Step("SMP", "0x2101", None, Span(top, 0), 2**31 - 1),
            ),
        )  # fmt: skip
        self.assertEqual(from_json(to_json(measurement).encode()), measurement)

    def test_reading_the_specified_format(self):
        measurement = from_json(json.dumps(SAVED).encode())
        self.assertEqual(measurement.time, datetime(2026, 12, 25, 10, tzinfo=timezone.utc))
        self.assertEqual((measurement.fw, measurement.board, measurement.zephyr), ("0.1.0", "qemu_cortex_m3", "4.5.1"))
        self.assertEqual((measurement.hz, measurement.lost), (12000000, 0))
        self.assertEqual((measurement.main, measurement.ready), (114000, 234000))
        self.assertEqual(measurement.steps[0], Step("PRE_KERNEL_1", "uart_init", "uart@4000c000", None, 0))
        self.assertEqual(
            measurement.steps[3], Step("POST_KERNEL", "spi_init", "spi@40008000", Span(6000, 66000), -5)
        )

    def assert_rejected(self, data):
        with self.assertRaises(ResultFileError):
            from_json(data)

    def test_damaged_file(self):
        good = json.dumps(SAVED).encode()
        for data in (b"", b"garbage", b"\xff\xfe\xfd", b"[]", b"1", b"[" * 100_000, good[:-1]):
            with self.subTest(data[:20]):
                self.assert_rejected(data)

    def test_wrong_values(self):
        for changes in (
            {"format": 2}, {"format": "1"}, {"format": True},
            {"time": 0}, {"time": "today"}, {"time": "2026-12-25T10:00:00"}, {"time": "2026-12-25T10:00:00+09:00"},
            {"fw": 1}, {"board": None}, {"zephyr": "\u001b[2J"},
            {"hz": 0}, {"hz": 1e6}, {"hz": 2**32}, {"lost": -1}, {"lost": None},
            {"main": 2**32}, {"ready": "1"},
            {"steps": None}, {"steps": {}}, {"steps": [1]}, {"steps": [None]},
        ):  # fmt: skip
            with self.subTest(changes):
                self.assert_rejected(json.dumps({**SAVED, **changes}).encode())

    def test_wrong_values_in_a_step(self):
        for changes in (
            {"level": "LATE"}, {"function": None}, {"function": 8373}, {"device": 1},
            {"start": None}, {"end": None}, {"start": -1}, {"end": 2**32}, {"result": None}, {"result": 2**31},
        ):  # fmt: skip
            with self.subTest(changes):
                step = {**SAVED["steps"][4], **changes}
                self.assert_rejected(json.dumps({**SAVED, "steps": [step]}).encode())

    def test_missing_keys(self):
        for key in SAVED:
            with self.subTest(key):
                self.assert_rejected(json.dumps({k: v for k, v in SAVED.items() if k != key}).encode())
        step = SAVED["steps"][0]
        for key in step:
            with self.subTest(step=key):
                steps = [{k: v for k, v in step.items() if k != key}]
                self.assert_rejected(json.dumps({**SAVED, "steps": steps}).encode())


if __name__ == "__main__":
    unittest.main()
