"""F11 on the Host side, without Zephyr: the choice of the Target, errors of the connection, and ELF files."""

import contextlib
import errno
import socket
import sys
import time
import unittest
from unittest import mock

import test_f10_host
from fake_zephyr import make_tree
from host_cli import HOST_DIR, Backend, FakeTargetTest, finish, shown_metrics, shown_steps, start_zri
from test_f02_host import BEAT, BUILD, FUNC, HELLO, OTHER_BUILD, boot_messages, elf
from test_f04_host import sample, thread
from test_f07_host import OBJECT, heap, look
from test_f08_host import HELLO_WITH_TRACE, TRACE, TRACE_MESSAGE, ServeTest, beat, line, result
from test_f10_host import READS, report

sys.path.insert(0, str(HOST_DIR))

from zri.connection import open_target  # noqa: E402
from zri.elf import ElfError, build_id  # noqa: E402

SYMBOLS = ("spi_init", 8961, FUNC, 1), ("demo_heap", 0x1000, OBJECT, 1)
REFUSED = r"refused the connection to port \d+\. Check that the firmware is running.*CONFIG_ZRI_AGENT=y.*--port"
NO_NAME = r"no address for the name '192\.168\.\.1'\. Check it for typing errors"
NO_ANSWER = r"no answer from 127\.0\.0\.1\. Check its power and network cable, its IP address.*network.*firewall"
SILENT = r"sent nothing for 0\.5 s\. It may have stopped.*busy with another Host"


class ChoiceTest(ServeTest):
    """The Target of ServeTest is the first one. Another one is there to change to."""

    runs, points = test_f10_host.HistoryTest.runs, test_f10_host.HistoryTest.points

    def setUp(self):
        super().setUp()
        self.other = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.other.close)
        self.other.settimeout(10)
        self.other_port = self.other.getsockname()[1]

    def choose(self, backend, port, host="127.0.0.1"):
        status, target = backend.post("target", {"host": host, "port": port})
        self.assertEqual((status, target["address"]), (200, f"{host}:{port}"))
        return target

    def accept_other(self, data):
        client, _ = self.other.accept()
        client.settimeout(10)
        self.addCleanup(client.close)
        client.sendall(data)
        return client

    def assert_connection_ended(self, client):
        try:
            self.assertEqual(client.recv(1), b"")
        except ConnectionError:  # the Host leaves with a reset
            pass

    def test_f11_1_without_a_target(self):
        options = "--history", self.folder / "history.sqlite"
        before, _ = self.start(HELLO + report(1000, reads=5), *options)
        [run] = self.runs(before)
        before.process.kill()

        backend = Backend(self, self.port, *options, target=None)
        self.assertIn("no target yet", "".join(backend.process.stdout.readline() for _ in range(2)))
        target = backend.get("target")[1]
        self.assertEqual((target["state"], target["address"], target["error"]), ("no_target", None, None))
        self.assertEqual(self.runs(backend), [{**run, "goes_on": False}])
        self.assertEqual([point["low"] for point in self.points(backend, run["run"], READS)], [5])
        saved = {"old": result(("a", 2)), "new": result(("a", 7))}
        status, comparison = backend.post("compare", saved)
        self.assertEqual((status, comparison["worse"]), (200, True))
        for name in ("boot", "threads", "metrics"):
            status, answer = backend.get(name)
            self.assertEqual((status, answer["error"]), (503, "no target has been chosen"))
        self.assertEqual(backend.post("trace", {"ms": 100})[0], 409)
        self.server.settimeout(1.5)  # longer than it waits before it connects again
        with self.assertRaises(TimeoutError):
            self.server.accept()

    def test_f11_2_nothing_of_the_target_before_remains(self):
        backend = Backend(self, self.port, "--history", self.folder / "history.sqlite", target=None)
        self.choose(backend, self.port)
        client = self.accept(boot_messages() + sample(1000, thread("net", 0)) + report(1000, reads=5))
        backend.wait_for("target", lambda target: target["uptime_ms"] == 1000)
        client.close()
        client = self.accept(boot_messages() + report(500, reads=5))  # so that there is a gap
        backend.wait_for("target", lambda target: target["uptime_ms"] == 500)
        self.assertEqual(len(backend.get("target")[1]["gaps"]), 1)

        target = self.choose(backend, self.other_port)
        self.assertEqual(
            {**target, "format": None},
            {"format": None, "address": f"127.0.0.1:{self.other_port}", "state": "disconnected", "error": None,
             "elf_error": None, "firmware": None, "updated": None, "uptime_ms": None, "gaps": []},
        )  # fmt: skip
        for name in ("boot", "threads", "metrics"):
            self.assertEqual(backend.get(name)[0], 503)
        self.assert_connection_ended(client)
        self.assertFalse(any(run["goes_on"] for run in self.runs(backend, count=2)))

        self.accept_other(HELLO.replace(b"0.1.0", b"0.2.0") + report(9000, reads=70))
        target = backend.wait_for("target", lambda target: target["uptime_ms"] == 9000)
        self.assertEqual((target["firmware"]["fw"], target["gaps"]), ("0.2.0", []))
        self.assertEqual(backend.get("boot")[0], 404)
        newest = self.runs(backend, count=3)[0]
        self.assertEqual((newest["address"], newest["fw"], newest["goes_on"]), (target["address"], "0.2.0", True))
        self.assertEqual([point["low"] for point in self.points(backend, newest["run"], READS)], [70])

    def test_f11_2_run_goes_on_when_the_target_is_chosen_again(self):
        backend, _ = self.start(HELLO + report(500_000), "--history", self.folder / "history.sqlite")
        [run] = self.runs(backend)
        self.choose(backend, self.other_port)
        self.accept_other(HELLO + report(1000))
        self.runs(backend, count=2)
        self.choose(backend, self.port)
        self.accept(HELLO + report(502_000))
        backend.wait_for("target", lambda target: target["uptime_ms"] == 502_000)
        self.assertEqual([r["run"] for r in self.runs(backend, count=2) if r["goes_on"]], [run["run"]])

    def test_f11_2_away_from_a_target_that_does_not_answer(self):
        backend = Backend(self, self.port)  # with a timeout of 10 s
        self.accept()
        started = time.monotonic()
        self.choose(backend, self.other_port)
        self.accept_other(HELLO + BEAT)
        backend.wait_for("target", lambda target: target["uptime_ms"])
        self.assertLess(time.monotonic() - started, 5)

    def test_f11_2_the_same_target_again_changes_nothing(self):
        backend, client = self.start(HELLO + BEAT)
        self.assertEqual(self.choose(backend, self.port)["state"], "connected")
        client.sendall(beat(2000))
        target = backend.wait_for("target", lambda target: target["uptime_ms"] == 2000)
        self.assertEqual(target["gaps"], [])

    def test_f11_2_changes_in_a_row(self):
        """Only the last choice counts, and the ones before leave no connection behind."""
        backend = Backend(self, self.port, target=None)
        for _ in range(10):
            self.choose(backend, self.port)
            self.choose(backend, self.other_port)
        self.other.settimeout(1.5)
        clients = []
        with contextlib.suppress(TimeoutError):
            while True:
                clients.append(self.other.accept()[0])
                self.addCleanup(clients[-1].close)
                with contextlib.suppress(ConnectionError):  # one that was left
                    clients[-1].sendall(HELLO + BEAT)
        target = backend.wait_for("target", lambda target: target["uptime_ms"])
        self.assertEqual((target["address"], target["state"]), (f"127.0.0.1:{self.other_port}", "connected"))
        self.assertEqual(sum(map(self.is_alive, clients)), 1)

    def is_alive(self, client):
        client.settimeout(0.2)
        try:
            return client.recv(1) != b""
        except TimeoutError:
            return True
        except ConnectionError:
            return False

    def test_f11_5_other_web_sites_cannot_choose(self):
        backend, _ = self.start(HELLO + BEAT)
        body = f'{{"host": "127.0.0.1", "port": {self.other_port}}}'
        kind = {"Content-Type": "application/json"}
        for headers, expected in (
            ({**kind, "Origin": "https://evil.example"}, 403),
            ({**kind, "Origin": "null"}, 403),
            ({**kind, "Host": f"evil.example:{backend.port}"}, 403),
            ({"Content-Type": "text/plain"}, 415),
            ({"Content-Type": "application/x-www-form-urlencoded"}, 415),
        ):
            with self.subTest(headers):
                self.assertEqual(backend.request("POST", "/api/target", body, **headers)[0], expected)
        target = backend.get("target")[1]
        self.assertEqual((target["address"], target["state"]), (f"127.0.0.1:{self.port}", "connected"))

    def test_wrong_choices(self):
        backend, _ = self.start(HELLO + BEAT)
        hosts = "", " ", "a b", "127.0.0.1:4243", "http://a", "a/b", "a\n", "a\0", "a" * 254, None, 1, ["a"]
        requests = [{"host": host, "port": self.other_port} for host in hosts]
        requests += [{"host": "127.0.0.1", "port": port} for port in (0, -1, 65536, 1.5, "4243", True, None)]
        for request in ({}, [], None, {"port": 4243}, *requests):
            with self.subTest(request):
                status, answer = backend.post("target", request)
                self.assertEqual(status, 400)
                self.assertTrue(answer["error"])
        self.assertEqual(backend.get("target")[1]["address"], f"127.0.0.1:{self.port}")

    def test_names_that_no_computer_can_have(self):
        backend = Backend(self, self.port, target=None)
        for host in ("a" * 64, "..", "\ud800", "[]", "%00"):
            with self.subTest(host):
                self.assertEqual(backend.post("target", {"host": host})[1]["address"], f"{host}:4243")
                backend.wait_for("target", lambda target: target["error"])

    def test_f11_6_change_while_a_trace_is_recorded(self):
        for sent, state in ((b"", "requested"), (BEAT, "recording")):
            with self.subTest(state):
                tree = make_tree(self.folder / state)
                backend, client = self.start(HELLO_WITH_TRACE + BEAT, "--zephyr", tree)
                backend.post("trace", {"ms": 60_000})
                client.sendall(sent)
                backend.wait_for("trace", lambda trace, state=state: trace["state"] == state)

                self.choose(backend, self.other_port)
                trace = backend.get("trace")[1]
                self.assertEqual((trace["state"], trace["ms"]), ("failed", 60_000))
                self.assertIn("another target was chosen", trace["error"])
                self.accept_other(HELLO_WITH_TRACE + sample(1000, thread("new", 0)) + beat(9000)).settimeout(0.2)
                backend.wait_for("target", lambda t: (t["state"], t["uptime_ms"]) == ("connected", 9000))
                self.assertEqual(backend.get("threads")[1]["threads"][0]["name"], "new")
                self.assertEqual(backend.get("trace")[1]["state"], "failed")  # still there to be read
                self.assertEqual(backend.post("trace", {"ms": 100})[0], 200)

    def test_finished_trace_belongs_to_the_target_before(self):
        backend, client = self.start(HELLO_WITH_TRACE + BEAT, "--zephyr", make_tree(self.folder / "zephyr"))
        backend.post("trace", {"ms": 100})
        client.sendall(BEAT)
        client.recv(100)
        client.sendall(line(TRACE_MESSAGE) + TRACE + BEAT)
        backend.wait_for("trace", lambda trace: trace["state"] == "ready")
        self.choose(backend, self.other_port)
        self.assertEqual(backend.get("trace")[1]["state"], "none")
        self.assertEqual(backend.request("GET", "/api/trace/file")[0], 404)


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
