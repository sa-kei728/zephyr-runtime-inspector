"""F03-2, F03-3, and F03-7 with real firmware: boot_app on native_sim, slower or never ready."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from host_cli import Change, run_compare, run_host, shown_changes
from zephyr_target import build, needs_zephyr, reserved_port, start_target

APP = Path(__file__).resolve().parent / "boot_app"


@needs_zephyr
class CompareTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with reserved_port() as cls.port, ThreadPoolExecutor() as pool:
            options = [f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}", "-DCONFIG_TRACING_USER=y"]
            before = pool.submit(build, "native_sim", APP, Path(tmp.name, "before"), *options)
            slower = pool.submit(
                build, "native_sim", APP, Path(tmp.name, "slower"), *options,
                "-DEXTRA_CFLAGS=-DSTEP_PRE_KERNEL_1_MS=5",
            )  # fmt: skip
            never_ready = pool.submit(
                build, "native_sim", APP, Path(tmp.name, "never_ready"), *options,
                "-DEXTRA_CFLAGS=-DNEVER_READY",
            )  # fmt: skip
            cls.before, cls.slower = before.result(), slower.result()
            cls.never_ready = never_ready.result()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def save(self, executable, name):
        path = self.directory / name
        target = start_target(self, executable, self.port)
        code, _, err = run_host(self.port, "boot", "--elf", executable, "--save", path)
        self.assertEqual((code, err), (0, ""))
        target.kill()
        target.wait()
        return path

    def test_f03_2_and_3_slower_step_is_on_top(self):
        before, slower = self.save(self.before, "before.json"), self.save(self.slower, "slower.json")

        code, out, err = run_compare(before, slower)
        self.assertEqual((code, err), (3, ""))
        self.assertEqual(
            shown_changes(out),
            [
                Change(2.0, 5.0, 3.0, "+150.0%", "step_pre_kernel_1", True),
                Change(15.0, 18.0, 3.0, "+20.0%", "main()", True),
                Change(22.0, 25.0, 3.0, "+13.6%", "ready", True),
            ],
        )

        # The increase is exactly 3 ms.
        self.assertEqual(run_compare(before, slower, "--limit-ms", "3")[0], 0)
        self.assertEqual(run_compare(before, slower, "--limit-ms", "2.999")[0], 3)

    def test_f03_3_same_firmware_is_not_slower(self):
        first, second = self.save(self.before, "first.json"), self.save(self.before, "second.json")
        code, out, err = run_compare(first, second, "--limit-percent", "0", "--limit-ms", "0")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([change.name for change in shown_changes(out)], ["main()", "ready"])

    def test_f03_7_no_longer_ready(self):
        before = self.save(self.before, "before.json")
        never_ready = self.save(self.never_ready, "never_ready.json")
        code, out, err = run_compare(before, never_ready)
        self.assertEqual((code, err), (3, ""))
        self.assertIn("NOT READY", out.splitlines()[-1])
        self.assertEqual(run_compare(never_ready, before)[0], 0)

    def test_file_has_the_zephyr_version(self):
        saved = json.loads(self.save(self.before, "result.json").read_text(encoding="utf-8"))
        self.assertEqual(
            (saved["fw"], saved["board"], saved["zephyr"]), ("0.1.0", "native_sim", "4.5.1")
        )


if __name__ == "__main__":
    unittest.main()
