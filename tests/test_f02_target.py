"""F02-1 to F02-8 with real firmware: boot_app on native_sim and in QEMU."""

import json
import re
import struct
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import HOST_DIR, FakeTargetTest, finish, run_host, shown_steps
from zephyr_target import (
    build,
    needs_zephyr,
    reserved_port,
    run_in_qemu,
    start_target,
    symbols,
    west,
)

sys.path.insert(0, str(HOST_DIR))

from zri.elf import build_id  # noqa: E402

APP = Path(__file__).resolve().parent / "boot_app"
DEMO = Path(__file__).resolve().parent.parent / "target" / "app"
USER = ["-DCONFIG_TRACING_USER=y"]
# The trace goes to the file channel0_0 in the current directory.
CTF = ["-DCONFIG_TRACING_CTF=y", "-DCONFIG_TRACING_SYNC=y", "-DCONFIG_TRACING_BACKEND_POSIX=y"]

RECORDS_WHEN_SMALL = 3
# On qemu_cortex_m3, the period of SysTick is one tick of 10 ms until the kernel runs.
TWO_SYSTICK_PERIODS_MS = 20


def initlevels(executable):
    """Return the level and name of each step, in the order that Zephyr's own tool gives."""
    steps = []
    for line in west("build", "-d", executable.parent.parent, "-t", "initlevels").splitlines():
        if re.fullmatch(r"[A-Z0-9_]+", line):
            level = line
        elif call := re.fullmatch(r"  __init_\w+: (\w+)\((\w+)\)", line):
            function, device = call.groups()
            # The tool does not know the functions of devices that are not in the devicetree.
            steps.append((level, device.removeprefix("__device_") if function == "NULL" else function))
    return steps


@needs_zephyr
class BootTest(FakeTargetTest):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)

        def start_build(board, name, *options, app=APP):
            return pool.submit(build, board, app, Path(tmp.name, name), *options)

        with reserved_port() as cls.target_port, ThreadPoolExecutor() as pool:
            port = f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.target_port}"
            small = f"-DCONFIG_ZRI_BOOT_RECORDS={RECORDS_WHEN_SMALL}"
            never_ready = "-DEXTRA_CFLAGS=-DNEVER_READY"
            builds = [
                start_build("native_sim", "user", port, *USER),
                start_build("native_sim", "ctf", port, *CTF),
                start_build("native_sim", "small", port, small, never_ready, *USER),
                start_build("qemu_cortex_m3", "cortex_m3", *USER),
                start_build("qemu_x86", "x86", *USER),
                start_build("native_sim", "off", "-DCONFIG_ZRI_BOOT=n", app=DEMO),
            ]
            cls.user, cls.ctf, cls.small, cls.cortex_m3, cls.x86, cls.off = (b.result() for b in builds)

    def boot(self, executable, *options):
        """Show the boot of a firmware for native_sim. It uses the port until the test ends."""
        start_target(self, executable, self.target_port, cwd=self.new_directory())
        result = run_host(self.target_port, "boot", "--elf", executable, *options)
        return self.succeeded(result)

    def boot_in_qemu(self, executable):
        """Show the boot of a firmware that prints its report on the console."""
        console = run_in_qemu(executable.parent.parent, "end of report")
        hello = {"type": "hello", "proto": 7, "fw": "0.1.0", "board": "qemu", "zephyr": "4.5.1",
                 "trace_buffer": None, "build": build_id(executable.read_bytes())}  # fmt: skip
        report = "".join(line for line in console if line.startswith("{"))
        host, _ = self.serve(f"{json.dumps(hello)}\n{report}".encode(), "boot", "--elf", executable)
        return self.succeeded(finish(host))

    def succeeded(self, result):
        code, out, err = result
        self.assertEqual((code, err), (0, ""))
        return out

    def assert_ran(self, steps, expected):
        self.assertEqual(len(steps), len(expected))
        for step, (level, name) in zip(steps, expected):
            self.assertEqual(step.level, level)
            self.assertIn(name, (step.function, step.device))

    def new_directory(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        return Path(directory.name)

    def test_f02_1_time_of_each_step(self):
        times = {step.function: step.ms for step in shown_steps(self.boot(self.user))}
        delays = {
            "step_early": 1,
            "step_pre_kernel_1": 2,
            "step_pre_kernel_2": 3,
            "step_post_kernel": 4,
            "step_application": 5,
        }
        self.assertEqual({name: times.pop(name) for name in delays}, delays)
        self.assertEqual(set(times.values()), {0.0})

    def test_f02_1_slowest_step_first(self):
        steps = shown_steps(self.boot(self.user, "--by-time"))
        self.assertEqual([step.ms for step in steps[:6]], [5, 4, 3, 2, 1, 0])

    def test_f02_2_order_is_the_same_as_initlevels(self):
        for executable, boot in ((self.user, self.boot), (self.cortex_m3, self.boot_in_qemu)):
            with self.subTest(executable):
                steps = shown_steps(boot(executable))
                self.assert_ran(steps, initlevels(executable))
                self.assertEqual([step.number for step in steps], list(range(1, len(steps) + 1)))

    def test_f02_3_failed_steps(self):
        failed = [step for step in shown_steps(self.boot(self.user)) if step.failed]
        self.assertEqual(
            [(step.function, step.device, step.failed) for step in failed],
            [
                ("init_device", "device_with_the_longest_name_in_a_zephyr_boot", -19),
                ("step_post_kernel", None, -5),
            ],
        )

    def test_f02_4_main_and_ready(self):
        out = self.boot(self.user)
        self.assertRegex(out, r"main\(\): +15\.000 ms")
        self.assertRegex(out, r"ready: +22\.000 ms")
        self.assertIn("step 1 (step_early)", out)

    def test_f02_4_ready_has_not_been_called(self):
        out = self.boot(self.small)
        self.assertRegex(out, r"main\(\): +15\.000 ms")
        self.assertRegex(out, r"ready: +zri_app_ready\(\) has not been called")

    def test_f02_5_lost_steps_are_counted(self):
        ran = initlevels(self.small)
        out = self.boot(self.small)
        self.assert_ran(shown_steps(out), ran[:RECORDS_WHEN_SMALL])
        self.assertIn(f"{len(ran) - RECORDS_WHEN_SMALL} more", out)

    def test_f02_5_nothing_lost(self):
        self.assertNotIn("more", self.boot(self.user))

    def test_f02_6_systick_loses_time_before_the_kernel_runs(self):
        out = self.boot_in_qemu(self.cortex_m3)
        steps = shown_steps(out)
        ms = {step.function: step.ms for step in steps}
        # Both run the same loop, but the one in PRE_KERNEL_2 is 3/4 as long.
        self.assertGreater(ms["step_post_kernel"] * 3 / 4, TWO_SYSTICK_PERIODS_MS)
        self.assertIsNone(ms["step_pre_kernel_2"])
        for step in steps:
            before_the_kernel = step.level in ("EARLY", "PRE_KERNEL_1", "PRE_KERNEL_2")
            self.assertEqual(step.ms is None, before_the_kernel, step)
        self.assertRegex(out, r"main\(\): +[\d.]+ ms")
        self.assertRegex(out, r"ready: +[\d.]+ ms")
        first = next(step for step in steps if step.ms is not None)
        self.assertIn(f"from the start of step {first.number} ({first.function})", out)

    def test_f02_6_no_time_before_the_timer_runs(self):
        # This board has another timer, which counts correctly as soon as it runs.
        steps = shown_steps(self.boot_in_qemu(self.x86))
        timer = next(step.number for step in steps if step.function == "sys_clock_driver_init")
        for step in steps:
            self.assertEqual(step.ms is None, step.number <= timer, step)

    def test_f02_7_with_ctf_tracing(self):
        directory = self.new_directory()
        start_target(self, self.ctf, self.target_port, cwd=directory)
        out = self.succeeded(run_host(self.target_port, "boot", "--elf", self.ctf))
        steps = shown_steps(out)
        self.assert_ran(steps, initlevels(self.ctf))
        self.assertEqual({step.function: step.ms for step in steps}["step_application"], 5)

        # CTF still gets the events of the steps that run after it starts.
        address = re.search(r"^(\w+) t step_application$", symbols(self.ctf), re.MULTILINE)[1]
        step = struct.pack("<20sIB", b"", int(address, 16), 4)
        trace = (directory / "channel0_0").read_bytes()
        self.assertEqual(trace.count(struct.pack("<H", 0x104) + step), 1)  # sys_init_enter
        self.assertEqual(trace.count(struct.pack("<H", 0x105) + step + bytes(4)), 1)  # sys_init_exit

    def test_f02_8_nothing_is_built_in_when_disabled(self):
        for name in ("zri_boot", "__wrap_sys_trace_sys_init_enter"):
            self.assertIn(name, symbols(self.user))
            self.assertNotIn(name, symbols(self.off))
        self.assertIn("zri_agent", symbols(self.off))


if __name__ == "__main__":
    unittest.main()
