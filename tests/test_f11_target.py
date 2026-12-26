"""F11-4 with real firmware: two builds of the demo on native_sim that differ only in a constant."""

import shutil
import tempfile
import unittest
from pathlib import Path

from host_cli import Backend, run_host, shown_steps
from zephyr_target import build, needs_zephyr, reserved_port, start_target, symbols

TARGET = Path(__file__).resolve().parent.parent / "target"
FUNCTION = "statics_init"  # a step of Zephyr that every build has


@needs_zephyr
class OtherBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        module = cls.folder / "module"
        shutil.copytree(TARGET, module)
        with reserved_port() as cls.port:
            # In the same folder, one after the other. Otherwise, the paths would differ too.
            def build_app(name):
                port = f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}"
                executable = build("native_sim", module / "app", cls.folder / "build", port)
                return Path(shutil.copy(executable, cls.folder / name))

            cls.running = build_app("running.exe")
            source = module / "app" / "src" / "main.c"
            text = source.read_text()
            assert text.count("K_MSEC(100), K_MSEC(100)") == 1
            source.write_text(text.replace("K_MSEC(100), K_MSEC(100)", "K_MSEC(200), K_MSEC(200)"))
            cls.other = build_app("other.exe")

    def setUp(self):
        start_target(self, self.running, self.port, cwd=self.folder)

    def functions(self, output):
        return [step.function for step in shown_steps(output)]

    def test_f11_4_only_the_build_id_tells_the_builds_apart(self):
        self.assertEqual(symbols(self.running), symbols(self.other))

        code, out, err = run_host(self.port, "boot", "--elf", self.running)
        self.assertEqual((code, err), (0, ""))
        self.assertIn(FUNCTION, self.functions(out))

        code, out, err = run_host(self.port, "boot", "--elf", self.other)
        self.assertEqual(code, 0)
        self.assertIn("from another build", err)
        self.assertTrue(all(name.startswith("0x") for name in self.functions(out)), out)

    def test_f11_4_other_build_is_not_saved(self):
        saved = self.folder / "boot.json"
        code, _, err = run_host(self.port, "boot", "--elf", self.other, "--save", saved)
        self.assertEqual(code, 1)
        self.assertIn("from another build", err)
        self.assertFalse(saved.exists())

    def test_f11_4_page(self):
        for executable, is_other in ((self.running, False), (self.other, True)):
            with self.subTest(executable.name):
                backend = Backend(self, self.port, "--elf", executable)
                boot = backend.wait_for("boot", lambda boot: boot["steps"])
                error = backend.get("target")[1]["elf_error"]
                self.assertEqual((boot["result"] is None, error is not None), (is_other, is_other))
                backend.process.kill()  # the Target serves only one Host


if __name__ == "__main__":
    unittest.main()
