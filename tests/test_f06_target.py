"""F06 without the board: the boot signal and the addresses of target/app, on native_sim and in QEMU."""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from host_cli import run_host
from zephyr_target import build, needs_zephyr, reserved_port, start_in_qemu, start_target

TESTS = Path(__file__).resolve().parent
APP = TESTS.parent / "target" / "app"
CHECK = TESTS / "boot_signal"


@needs_zephyr
class BootSignalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.directory = Path(tmp.name)
        with reserved_port() as cls.port:
            cls.executable = build(
                "native_sim",
                APP,
                cls.directory / "build",
                f"-DEXTRA_ZEPHYR_MODULES={CHECK}",
                f"-DEXTRA_DTC_OVERLAY_FILE={CHECK / 'native_sim.overlay'}",
                "-DCONFIG_GPIO=y",
                f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}",
            )

    def test_signal_is_high_until_main_starts(self):
        run = subprocess.run(
            [self.executable, "--stop_at=0.05"], capture_output=True, text=True, timeout=30
        )
        signals = [line for line in run.stdout.splitlines() if line.startswith("signal")]
        self.assertEqual(signals, ["signal before main: 1", "signal after main: 0"])

    def test_boot_record_has_the_length_of_the_signal(self):
        start_target(self, self.executable, self.port)
        saved = self.directory / "boot.json"
        code, _, err = run_host(self.port, "boot", "--elf", self.executable, "--save", saved)
        self.assertEqual((code, err), (0, ""))
        boot = json.loads(saved.read_text(encoding="utf-8"))
        [step] = [step for step in boot["steps"] if step["function"] == "raise_boot_signal"]
        self.assertEqual((step["level"], step["result"]), ("POST_KERNEL", 0))
        self.assertEqual((boot["main"] - step["end"]) * 1000 / boot["hz"], 5)


@needs_zephyr
class AddressTest(unittest.TestCase):
    """The settings of the board, in QEMU, on a virtual network with a DHCP server."""

    def test_address_from_dhcp_replaces_the_fixed_one(self):
        tmp = tempfile.TemporaryDirectory()
        self.addClassCleanup(tmp.cleanup)
        directory = Path(tmp.name, "build")
        with reserved_port() as port:
            # By default, QEMU itself would take the fixed address of the board.
            network = (
                "net=192.168.10.0/24,host=192.168.10.1,dns=192.168.10.3,dhcpstart=192.168.10.100,"
                f"hostfwd=tcp:127.0.0.1:{port}-192.168.10.100:4243"
            )
            build(
                "qemu_x86",
                APP,
                directory,
                f"-DEXTRA_CONF_FILE={APP / 'boards' / 'frdm_mcxn947_mcxn947_cpu0.conf'}",
                f'-DCONFIG_NET_QEMU_USER_EXTRA_ARGS="{network}"',
            )
        start_in_qemu(type(self), directory, port)
        code, out, err = run_host(port, "watch", "--count", "1")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("firmware 0.1.0 on qemu_x86", out)
        console = (directory / "console.txt").read_text(errors="replace")
        self.assertEqual(
            re.findall(r"IPv4 address: ([\d.]+)", console), ["192.168.10.2", "192.168.10.100"]
        )


if __name__ == "__main__":
    unittest.main()
