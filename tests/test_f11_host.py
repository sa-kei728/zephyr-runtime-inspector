"""F11-3 and F11-4 on the Host side, without Zephyr: errors of the connection, and ELF files of another build."""

import errno
import socket
import sys
import unittest
from unittest import mock

from host_cli import HOST_DIR, Backend, FakeTargetTest, finish, shown_metrics, shown_steps, start_zri
from test_f02_host import BEAT, BUILD, FUNC, HELLO, OTHER_BUILD, boot_messages, elf
from test_f07_host import OBJECT, heap, look
from test_f08_host import ServeTest

sys.path.insert(0, str(HOST_DIR))

from zri.connection import open_target  # noqa: E402
from zri.elf import ElfError, build_id  # noqa: E402

SYMBOLS = ("spi_init", 8961, FUNC, 1), ("demo_heap", 0x1000, OBJECT, 1)
REFUSED = r"refused the connection to port \d+\. Check that the firmware is running.*CONFIG_ZRI_AGENT=y.*--port"
NO_NAME = r"no address for the name '192\.168\.\.1'\. Check it for typing errors"
NO_ANSWER = r"no answer from 127\.0\.0\.1\. Check its power and network cable, its IP address.*network.*firewall"
SILENT = r"sent nothing for 0\.5 s\. It may have stopped.*busy with another Host"


class ConnectionErrorTest(FakeTargetTest):
    def assert_says_what_to_check(self, expected, port, *options, target="127.0.0.1"):
        """Look for the same text in the output of a command and in what the page shows."""
        result = finish(start_zri("watch", target, "--port", str(port), *options))
        self.assert_reports_error(result)
        self.assertRegex(result[2], expected)
        backend = Backend(self, port, *options, target=target)
        error = backend.wait_for("target", lambda now: now["error"])["error"]
        self.assertRegex(error, expected)
        self.assertIn(error, result[2])

    def test_f11_3_refused(self):
        self.server.close()
        self.assert_says_what_to_check(REFUSED, self.port)

    def test_f11_3_name_not_found(self):
        self.assert_says_what_to_check(NO_NAME, self.port, target="192.168..1")

    @unittest.skipUnless(sys.platform == "linux", "only Linux leaves the connection unanswered here")
    def test_f11_3_no_answer(self):
        # Nobody accepts, and the one place in the queue is taken.
        with socket.create_server(("127.0.0.1", 0), backlog=0) as server:
            port = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)):
                self.assert_says_what_to_check(NO_ANSWER, port, "--timeout", "0.5")

    def test_f11_3_connected_but_silent(self):
        # The system accepts the connection, and nobody answers.
        self.assert_says_what_to_check(SILENT, self.port, "--timeout", "0.5")

    def test_f11_3_errors_that_a_test_cannot_cause(self):
        for error, expected in (
            (socket.gaierror(socket.EAI_NONAME, "Name or service not known"), "Check it for typing errors"),
            (OSError(errno.EHOSTUNREACH, "No route to host"), NO_ANSWER),
            (OSError(errno.ENETUNREACH, "Network is unreachable"), NO_ANSWER),
            (OSError(errno.EACCES, "Permission denied"), r"^\[Errno \d+\] Permission denied$"),
        ):
            with (
                self.subTest(error),
                mock.patch("socket.create_connection", side_effect=error),
                self.assertRaisesRegex(OSError, expected) as raised,
                open_target("127.0.0.1", 4243, 1),
            ):
                pass
            self.assertIn(error.strerror, str(raised.exception))


class OtherBuildTest(ServeTest):
    def write(self, **options):
        path = self.folder / "zephyr.elf"
        path.write_bytes(elf(*SYMBOLS, **options))
        return path

    def run_with_elf(self, data, command, *options, **elf_options):
        host, _ = self.serve(data, command, "--elf", self.write(**elf_options), *options)
        return finish(host)

    def test_f11_4_cli_shows_addresses_and_a_warning(self):
        for command, data, options, shown in (
            ("boot", boot_messages(), (), lambda out: shown_steps(out)[3].function),
            ("metrics", HELLO + look(heap()) + BEAT + look(heap()), ("--count", "1"),
             lambda out: list(shown_metrics(out)[0].heap)[0]),
        ):  # fmt: skip
            names = {"boot": ("spi_init", "0x2301"), "metrics": ("demo_heap", "0x1000")}[command]
            for build, name, warned in ((BUILD, names[0], False), (OTHER_BUILD, names[1], True), (None, names[1], True)):
                with self.subTest(command=command, build=build):
                    code, out, err = self.run_with_elf(data, command, *options, build=build)
                    self.assertEqual((code, shown(out)), (0, name))
                    self.assertEqual("from another build than the running firmware" in err, warned, err)

    def test_f11_4_result_is_not_saved(self):
        saved = self.folder / "boot.json"
        result = self.run_with_elf(boot_messages(), "boot", "--save", saved, build=OTHER_BUILD)
        self.assert_reports_error(result)
        self.assertIn("from another build", result[2])
        self.assertFalse(saved.exists())

    def test_f11_4_page_gets_addresses_and_the_reason(self):
        data = boot_messages() + look(heap()) + BEAT
        backend, client = self.start(data, "--elf", self.write(build=OTHER_BUILD))
        self.assertIn("from another build", backend.get("target")[1]["elf_error"])
        boot = backend.get("boot")[1]
        self.assertEqual((boot["steps"][3]["function"], boot["result"]), ("0x2301", None))
        self.assertEqual(backend.get("metrics")[1]["sources"]["heap"]["items"][0]["name"], "0x1000")

        self.write()  # the right file. It is read when the Target comes back
        client.close()
        self.accept(data)
        backend.wait_for("boot", lambda boot: boot["steps"][3]["function"] == "spi_init")
        self.assertIsNone(backend.get("target")[1]["elf_error"])


class BuildIdTest(unittest.TestCase):
    def test_build_id(self):
        for bits in (32, 64):
            with self.subTest(bits=bits):
                self.assertEqual(build_id(elf(*SYMBOLS, bits=bits)), BUILD)
                self.assertIsNone(build_id(elf(*SYMBOLS, bits=bits, build=None)))

    def test_damaged_file_never_gives_a_wrong_build(self):
        good = elf(*SYMBOLS)
        for length in range(len(good)):
            with self.subTest(length=length):
                try:
                    self.assertIn(build_id(good[:length]), (BUILD, None))
                except ElfError:
                    continue


if __name__ == "__main__":
    unittest.main()
