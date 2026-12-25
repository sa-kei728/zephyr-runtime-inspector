"""F03 on the Host side, without Zephyr: result files, the comparison, and its verdict."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from host_cli import (
    HOST_DIR,
    Change,
    FakeTargetTest,
    finish,
    run_compare,
    run_host,
    shown_changes,
    shown_steps,
)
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


def step(function, cycles, device=None, result=0):
    """Return a step that took this many cycles, or None for not measurable."""
    start = None if cycles is None else 0
    return {"level": "POST_KERNEL", "function": function, "device": device,
            "start": start, "end": cycles, "result": result}  # fmt: skip


class CompareTest(ResultFileTest):
    """The clock has 1 MHz, so 1000 cycles are 1 ms. Every step starts at 0, and so does the boot."""

    def write(self, name, steps, **changes):
        boot = {**SAVED, "hz": 1000000, "main": 0, "ready": 0, "steps": steps, **changes}
        path = self.directory / name
        path.write_text(json.dumps(boot), encoding="utf-8")
        return path

    def run_compare(self, old, new, *options, old_boot={}, new_boot={}):
        """Compare two lists of steps. The other values of each boot can be changed."""
        return run_compare(
            self.write("old.json", old, **old_boot), self.write("new.json", new, **new_boot), *options
        )

    def compare(self, old, new, *options, **boots):
        """Return the exit code and the output when there are no warnings."""
        code, out, err = self.run_compare(old, new, *options, **boots)
        self.assertEqual(err, "")
        return code, out

    def section(self, out, title):
        """Return the lines below a title, or None without that title."""
        parts = [part.splitlines() for part in out.split("\n\n")]
        return next((part[1:] for part in parts if part[0] == title), None)

    def test_both_results_are_described(self):
        _, out = self.compare(
            [step("a", 1000)], [step("a", 1000)],
            new_boot={"fw": "0.2.0", "zephyr": "4.6.0", "time": "2026-12-26T11:30:05+00:00"},
        )  # fmt: skip
        old, new = out.splitlines()[:2]
        for value in ("OLD", "0.1.0", "qemu_cortex_m3", "4.5.1", "2026-12-25 10:00:00 UTC"):
            self.assertIn(value, old)
        for value in ("NEW", "0.2.0", "qemu_cortex_m3", "4.6.0", "2026-12-26 11:30:05 UTC"):
            self.assertIn(value, new)

    def test_f03_2_largest_slowdown_first(self):
        old = [step("faster", 5000), step("same", 700), step("slower", 4000), step("slowest", 2000, "spi0"),
               step("a_bit", 3000)]  # fmt: skip
        new = [step("faster", 2500), step("same", 700), step("slower", 6000), step("slowest", 5000, "spi0"),
               step("a_bit", 3001)]  # fmt: skip
        code, out = self.compare(old, new)
        self.assertEqual(code, 3)
        self.assertEqual(
            shown_changes(out)[:-2],
            [
                Change(2.0, 5.0, 3.0, "+150.0%", "slowest (spi0)", True),
                Change(4.0, 6.0, 2.0, "+50.0%", "slower", True),
                Change(3.0, 3.001, 0.001, "+0.0%", "a_bit", False),
                Change(5.0, 2.5, -2.5, "-50.0%", "faster", False),
            ],
        )
        self.assertNotRegex(out, r"\bsame\b")
        self.assertRegex(out, r"(?m)^Same time: 1 step$")

    def test_nothing_changed(self):
        steps = [step("a", 1000), step("b", None), step("c", 0, result=-5), step("a", 2000)]
        code, out = self.compare(steps, steps)
        self.assertEqual(code, 0)
        self.assertEqual([change.name for change in shown_changes(out)], ["main()", "ready"])
        self.assertRegex(out, r"(?m)^Same time: 3 steps$")
        for title in ("Added:", "Removed:", "Result changed:"):
            self.assertIsNone(self.section(out, title))
        self.assertNotIn("SLOWER", out)

    def test_same_functions_are_matched_in_the_order_they_ran(self):
        old = [step("init", 1000), step("init", 2000), step("init", 500, "uart0")]
        new = [step("init", 500, "uart0"), step("init", 1000), step("init", 2300), step("init", 9000)]
        _, out = self.compare(old, new)
        self.assertEqual(shown_changes(out)[:-2], [Change(2.0, 2.3, 0.3, "+15.0%", "init", False)])
        self.assertEqual(len(self.section(out, "Added:")), 1)
        self.assertRegex(self.section(out, "Added:")[0], r"9\.000 ms +init$")

        _, out = self.compare(new, old)
        self.assertRegex(self.section(out, "Removed:")[0], r"9\.000 ms +init$")

    def assert_judged(self, code, old, new, *options, old_hz=1000000, new_hz=1000000):
        """The same rule holds for a step, main(), and ready."""
        for name, boot in (
            ("a", lambda cycles: ([step("a", cycles)], {})),
            ("main()", lambda cycles: ([step("a", 0)], {"main": cycles})),
            ("ready", lambda cycles: ([step("a", 0)], {"ready": cycles})),
        ):
            with self.subTest(name, old=old, new=new, options=options):
                (old_steps, old_boot), (new_steps, new_boot) = boot(old), boot(new)
                found, out = self.compare(
                    old_steps, new_steps, *options,
                    old_boot={"hz": old_hz, **old_boot}, new_boot={"hz": new_hz, **new_boot},
                )  # fmt: skip
                self.assertEqual(found, code)
                slower = [change.name for change in shown_changes(out) if change.slower]
                self.assertEqual(slower, [name] if code == 3 else [])
                verdict = out.splitlines()[-1]
                self.assertEqual("SLOWER" in verdict, code == 3)
                if code == 3:
                    self.assertIn(name, verdict)

    def test_f03_3_both_limits_must_be_exceeded(self):
        self.assert_judged(3, 10000, 12000)  # 20% and 2 ms
        self.assert_judged(0, 1000, 1900)  # 90%, but only 0.9 ms
        self.assert_judged(0, 100000, 105000)  # 5 ms, but only 5%
        self.assert_judged(0, 12000, 10000)

    def test_f03_3_limits_can_be_chosen(self):
        self.assert_judged(3, 1000, 1900, "--limit-ms", "0.5")
        self.assert_judged(3, 100000, 105000, "--limit-percent", "2.5")
        self.assert_judged(0, 10000, 12000, "--limit-percent", "30")
        self.assert_judged(0, 10000, 12000, "--limit-ms", "3")
        self.assert_judged(3, 1000, 1001, "--limit-percent", "0", "--limit-ms", "0")
        self.assert_judged(0, 1000, 1000, "--limit-percent", "0", "--limit-ms", "0")

    def test_f03_3_exactly_at_a_limit_is_allowed(self):
        self.assert_judged(0, 10000, 11000)
        self.assert_judged(3, 10000, 11001)
        self.assert_judged(0, 2000, 3000)  # 1 ms, but 50%
        self.assert_judged(3, 2000, 3001)
        self.assert_judged(0, 20000, 22000)  # 10%, but 2 ms
        self.assert_judged(3, 20000, 22001)

    def test_f03_3_exact_where_floats_are_not(self):
        # 1.1 - 1.0 is more than 0.1 with floats, and (1.1 - 1.0) / 1.0 is more than 10%.
        for options in (("--limit-ms", "0.1", "--limit-percent", "0"), ("--limit-ms", "0")):
            self.assert_judged(0, 1000, 1100, *options)
            self.assert_judged(3, 1000, 1101, *options)
            # The new firmware counts three times as fast, so that one cycle is 1/3 us.
            self.assert_judged(0, 1000, 3300, *options, new_hz=3000000)
            self.assert_judged(3, 1000, 3301, *options, new_hz=3000000)
            self.assert_judged(0, 3000, 1100, *options, old_hz=3000000)
            self.assert_judged(3, 3000, 1101, *options, old_hz=3000000)

    def test_same_time_with_another_clock(self):
        code, out = self.compare([step("a", 1)], [step("a", 3)], new_boot={"hz": 3000000})
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?m)^Same time: 1 step$")

    def test_time_before_is_zero(self):
        # Any increase from 0 is more than every percentage.
        self.assert_judged(3, 0, 1001, "--limit-percent", "1000000")
        self.assert_judged(0, 0, 1000, "--limit-percent", "0")

    def test_counter_wraps_around(self):
        slow = {**step("a", 0), "start": 2**32 - 1000, "end": 4000}
        fast = {**slow, "end": 1000}
        code, out = self.compare([fast], [slow], old_boot={"main": 1000, "ready": 1000}, new_boot={"main": 4000, "ready": 4000})
        self.assertEqual(code, 3)
        self.assertEqual({(c.old, c.new) for c in shown_changes(out)}, {(2.0, 5.0)})

    def test_verdict_names_the_limits(self):
        for new in (1000, 9000):
            _, out = self.compare([step("a", 1000)], [step("a", new)], "--limit-percent", "12.5", "--limit-ms", "0.1")
            self.assertIn("12.5%", out.splitlines()[-1])
            self.assertIn("0.1 ms", out.splitlines()[-1])
        _, out = self.compare([], [])
        self.assertRegex(out.splitlines()[-1], r"\b10%.*\b1 ms")

    def test_f03_7_no_longer_ready(self):
        steps = [step("a", 1000)]
        ready, not_ready = {"ready": 1000}, {"ready": None}
        for old, new, expected in (
            (ready, not_ready, 3),
            (ready, ready, 0),
            (not_ready, ready, 0),
            (not_ready, not_ready, 0),
        ):
            with self.subTest(old=old, new=new):
                code, out = self.compare(steps, steps, old_boot=old, new_boot=new)
                self.assertEqual(code, expected)
                self.assertEqual("NOT READY" in out.splitlines()[-1], expected == 3)

    def test_f03_7_ready_at_a_time_that_is_not_measurable(self):
        # Without a trusted time, ready is not measurable, but it was still reached.
        steps = [step("a", None)]
        ready, not_ready = {"ready": 1000}, {"ready": None}
        self.assertEqual(self.compare(steps, steps, old_boot=ready, new_boot=ready)[0], 0)
        self.assertEqual(self.compare(steps, steps, old_boot=ready, new_boot=not_ready)[0], 3)

    def test_f03_7_slower_and_no_longer_ready(self):
        code, out = self.compare([step("a", 1000)], [step("a", 9000)], new_boot={"ready": None})
        self.assertEqual(code, 3)
        slower, not_ready = out.splitlines()[-2:]
        self.assertRegex(slower, r"^SLOWER .*: a$")
        self.assertIn("NOT READY", not_ready)

    def test_main_or_ready_not_known(self):
        steps = [step("a", 1000)]
        zero = ("--limit-percent", "0", "--limit-ms", "0")
        known, unknown = {"main": 1000, "ready": 1000}, {"main": 1000, "ready": None}
        slower = {"main": 1000, "ready": 9000}
        code, out = self.compare(steps, steps, *zero, old_boot=known, new_boot=slower)
        self.assertEqual(code, 3)
        self.assertNotIn("unknown", out)
        for old, new, shown, expected in (
            (known, unknown, r"1\.000 ms +unknown", 3),  # F03-7
            (unknown, slower, r"unknown +9\.000 ms", 0),
            (unknown, unknown, r"unknown +unknown", 0),
        ):
            with self.subTest(old=old, new=new):
                code, out = self.compare(steps, steps, *zero, old_boot=old, new_boot=new)
                self.assertEqual(code, expected)
                self.assertRegex(out, rf"(?m)^ *{shown} +ready  cannot be compared$")
                self.assertEqual([change.name for change in shown_changes(out)], ["main()"])

    def test_f03_4_warns_about_another_board(self):
        code, out, err = self.run_compare([], [], new_boot={"board": "native_sim"})
        self.assertEqual(code, 0)
        self.assertRegex(err, "^warning: .*qemu_cortex_m3.*native_sim")
        self.assertNotIn("warning", out)
        self.assertEqual(self.run_compare([], [])[2], "")

    def test_warns_about_steps_that_were_not_recorded(self):
        _, _, err = self.run_compare([], [], old_boot={"lost": 3})
        self.assertRegex(err, r"^warning: .*\bOLD\b.*\b3\b.*\n$")
        _, _, err = self.run_compare([], [], old_boot={"lost": 3}, new_boot={"lost": 4})
        self.assertRegex(err, r"^warning: .*\bOLD\b.*\b3\b.*\nwarning: .*\bNEW\b.*\b4\b.*\n$")

    def test_f03_5_added_and_removed_steps_are_not_judged(self):
        old = [step("kept", 1000), step("gone", 2000, "uart0")]
        new = [step("extra", 50000), step("kept", 1000), step("broken", 0, result=-5)]
        code, out = self.compare(old, new)
        self.assertEqual(code, 0)
        added, broken = self.section(out, "Added:")
        self.assertRegex(added, r"50\.000 ms +extra$")
        self.assertRegex(broken, r"0\.000 ms +broken  FAILED \(-5\)$")
        [removed] = self.section(out, "Removed:")
        self.assertRegex(removed, r"2\.000 ms +gone \(uart0\)$")

    def test_f03_5_changed_results(self):
        old = [step("same", 0, result=-1), step("breaks", 0), step("other", 0, result=-5), step("fixed", 0, result=-19)]
        new = [step("same", 0, result=-1), step("breaks", 0, result=-22), step("other", 0, result=-6), step("fixed", 0)]
        code, out = self.compare(old, new)
        self.assertEqual(code, 0)
        breaks, other, fixed = self.section(out, "Result changed:")
        self.assertRegex(breaks, r"\bbreaks: 0 -> -22  NEWLY FAILED$")
        self.assertRegex(other, r"\bother: -5 -> -6$")
        self.assertRegex(fixed, r"\bfixed: -19 -> 0$")

    def test_f03_6_not_measurable_steps_are_not_judged(self):
        zero = ("--limit-percent", "0", "--limit-ms", "0")
        self.assertEqual(self.compare([step("a", 1000)], [step("a", 9000)], *zero)[0], 3)
        for old, new, shown in (
            (None, 9000, r"not measurable +9\.000 ms"),
            (1000, None, r"1\.000 ms +not measurable"),
            (None, None, r"not measurable +not measurable"),
        ):
            with self.subTest(old=old, new=new):
                # The measurable step comes first, so that main() and ready are known.
                code, out = self.compare([step("b", 0), step("a", old)], [step("b", 0), step("a", new)], *zero)
                self.assertEqual(code, 0)
                [row] = self.section(out, "Cannot be compared:")
                self.assertRegex(row, rf"^ *{shown} +a$")
                self.assertRegex(out, r"(?m)^Same time: 1 step$")

    def test_unusable_file_is_an_error_that_names_it(self):
        good = self.write("good.json", [])
        text = self.directory / "text.json"
        text.write_text("garbage")
        for bad in (
            text,
            self.write("newer.json", [], format=2),
            self.write("wrong.json", [], hz=0),
            self.directory / "missing.json",
            self.directory,
        ):
            for files in ((good, bad), (bad, good)):
                with self.subTest(files):
                    code, out, err = run_compare(*files)
                    self.assertEqual((code, out), (1, ""))
                    self.assertRegex(err, r"^error: .*\n$")
                    self.assertIn(bad.name, err)

    def test_unusable_limit_is_wrong_usage(self):
        for limit in ("-1", "-0.1", "nan", "inf", "-inf", "1e999", "much", "1/0", ""):
            for option in ("--limit-percent", "--limit-ms"):
                with self.subTest(option, limit=limit):
                    code, out, err = self.run_compare([], [], f"{option}={limit}")
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn(option, err)
                    self.assertNotIn("Traceback", err)


if __name__ == "__main__":
    unittest.main()
