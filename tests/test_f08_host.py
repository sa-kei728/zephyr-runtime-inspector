"""F08 on the Host side, without Zephyr: the serve command and its API.

F08-6: GitHub Actions runs this file and the tests of the CLI on Linux and on Windows.
"""

import http.client
import json
import os
import re
import socket
import statistics
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from fake_zephyr import make_tree, switched_in, switched_out
from host_cli import HOST_DIR, Backend, FakeTargetTest, finish, run_host, start_zri
from test_f02_host import BEAT, FUNC, HELLO, boot_messages, elf, line
from test_f04_host import sample, thread
from test_f07_host import OBJECT, heap, look, metric

sys.path.insert(0, str(HOST_DIR))

from zri.backend import has_restarted  # noqa: E402
from zri.protocol import ProtocolError, parse  # noqa: E402

HELLO_WITH_TRACE = HELLO.replace(b'"trace_buffer": null', b'"trace_buffer": 16384')
TRACE = switched_in(0, "main") + switched_out(1000, "main")
TRACE_MESSAGE = {"type": "trace", "bytes": len(TRACE), "lost": 7, "address": 20}


def beat(uptime_ms):
    return line({"type": "beat", "seq": 1, "uptime_ms": uptime_ms})


class ServeTest(FakeTargetTest):
    def setUp(self):
        super().setUp()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("ZEPHYR_BASE", None)

    def write_elf(self, *symbols):
        path = self.folder / "zephyr.elf"
        path.write_bytes(elf(("main", 0x10, FUNC, 1), ("counter", 0x20, OBJECT, 1), *symbols))
        return path

    def accept(self, data=b""):
        """Take the next connection of the backend, as the Target, and send it data."""
        client, _ = self.server.accept()
        client.settimeout(10)
        self.addCleanup(client.close)
        client.sendall(data)
        return client

    def start(self, data, *options):
        """Return the backend once it has all the data, which must end with a beat, and the Target's end."""
        backend = Backend(self, self.port, *options)
        client = self.accept(data)
        backend.wait_for("target", lambda target: target["uptime_ms"] is not None)
        return backend, client


class DataTest(ServeTest):
    def test_target(self):
        backend, _ = self.start(HELLO + BEAT)
        status, target = backend.get("target")
        self.assertEqual(status, 200)
        self.assertIsNotNone(datetime.fromisoformat(target.pop("updated")).tzinfo)
        self.assertEqual(
            target,
            {
                "format": 1,
                "address": f"127.0.0.1:{self.port}",
                "state": "connected",
                "error": None,
                "elf_error": None,
                "firmware": {"fw": "0.1.0", "board": "qemu_cortex_m3", "zephyr": "4.5.1", "can_trace": False},
                "uptime_ms": 1000,
                "gaps": [],
            },
        )

    def test_boot(self):
        path = self.write_elf(("spi_init", 8961, FUNC, 1))
        backend, _ = self.start(boot_messages() + BEAT, "--elf", path)
        _, boot = backend.get("boot")
        self.assertEqual((boot["main_ms"], boot["ready_ms"], boot["counted_from_step"]), (10, 20, 3))
        self.assertEqual([step["ms"] for step in boot["steps"]], [None, None, 1, 5, 3])
        self.assertEqual(
            boot["steps"][3],
            {"level": "POST_KERNEL", "function": "spi_init", "device": "spi@40008000", "ms": 5, "result": -5},
        )

    def test_boot_result_is_the_one_that_the_cli_saves(self):
        path = self.write_elf(("spi_init", 8961, FUNC, 1))
        saved = self.folder / "boot.json"
        host, _ = self.serve(boot_messages(), "boot", "--elf", path, "--save", saved)
        self.assertEqual(finish(host)[0], 0)

        backend, _ = self.start(boot_messages() + BEAT, "--elf", path)
        result = backend.get("boot")[1]["result"]
        self.assertEqual({**result, "time": None}, {**json.loads(saved.read_text()), "time": None})

    def test_boot_without_names_cannot_be_saved(self):
        backend, _ = self.start(boot_messages() + BEAT)
        _, boot = backend.get("boot")
        self.assertEqual(boot["steps"][3]["function"], hex(8961))
        self.assertIsNone(boot["result"])

    def test_threads(self):
        backend, client = self.start(HELLO + sample(1000, thread("net", 100, prio=-2)) + BEAT)
        _, threads = backend.get("threads")
        self.assertEqual([t["cpu_percent"] for t in threads["threads"]], [None])

        client.sendall(sample(2000, thread("net", 350, prio=-2), thread(None, 0, used=None, id=2**63), lost=3) + BEAT)
        threads = backend.wait_for("threads", lambda threads: threads["lost"] == 3)
        self.assertEqual(
            threads["threads"],
            [
                {"id": "0x20000430", "name": "net", "priority": -2, "cpu_percent": 25,
                 "stack_size": 1000, "stack_used": 250},
                {"id": hex(2**63), "name": hex(2**63), "priority": 0, "cpu_percent": 0,
                 "stack_size": 1000, "stack_used": None},
            ],
        )  # fmt: skip

    def test_metrics(self):
        path = self.write_elf(("demo_heap", 0x1000, OBJECT, 1))
        first = look(metric("cpu", 0, total=1000, busy=100), metric("stats", 0x3000, "sensor", reads=40))
        backend, client = self.start(HELLO + first + BEAT, "--elf", path)
        sources = backend.get("metrics")[1]["sources"]
        self.assertEqual(sources["cpu"]["items"], [{"cpu": 0, "percent": None}])
        self.assertEqual(sources["stats"]["items"][0]["values"], [{"name": "reads", "value": 40, "change": None}])

        client.sendall(
            look(
                heap(),
                metric("cpu", 0, total=2000, busy=225),
                metric("stats", 0x3000, "sensor", reads=42),
                metric("stats", 0x3000, "sensor", level=0),
                sources=["heap", "cpu", "stats"], lost=2, heaps_full=True,
            )
            + BEAT
        )  # fmt: skip
        metrics = backend.wait_for("metrics", lambda metrics: metrics["lost_slabs"] == 2)
        self.assertTrue(metrics["heaps_full"])
        sources = metrics["sources"]
        self.assertEqual(
            sources["heap"]["items"],
            [{"id": "0x1000", "name": "demo_heap", "used": 100, "free": 300, "most_used": 200}],
        )
        self.assertEqual(sources["cpu"]["items"], [{"cpu": 0, "percent": 12.5}])
        self.assertEqual(
            sources["stats"]["items"],
            [
                {
                    "id": "0x3000",
                    "name": "sensor",
                    "values": [
                        {"name": "reads", "value": 42, "change": 2},
                        {"name": "level", "value": 0, "change": None},
                    ],
                }
            ],
        )
        self.assertEqual({name: s["collected"] for name, s in sources.items()},
                         {"cpu": True, "heap": True, "slab": False, "stats": True, "net": False})  # fmt: skip
        self.assertIn("CONFIG_NET_STATISTICS=y", sources["net"]["needs"])
        self.assertIsNone(sources["heap"]["needs"])

    def test_data_keeps_the_time_when_it_came(self):
        """A client would otherwise take old values for new ones, because other messages follow."""
        backend, client = self.start(HELLO + sample(1000, thread("net", 0)) + look(heap()) + BEAT)
        before = {name: backend.get(name)[1]["updated"] for name in ("threads", "metrics", "target")}
        client.sendall(sample(2000, thread("net", 0)))
        backend.wait_for("threads", lambda threads: threads["updated"] > before["threads"])
        self.assertEqual(backend.get("metrics")[1]["updated"], before["metrics"])
        self.assertGreater(backend.get("target")[1]["updated"], before["target"])

    def test_what_the_firmware_does_not_report(self):
        backend, _ = self.start(HELLO + BEAT)
        for name, option in ("boot", "ZRI_BOOT"), ("threads", "ZRI_THREADS"), ("metrics", "ZRI_METRICS"):
            with self.subTest(name):
                status, answer = backend.get(name)
                self.assertEqual(status, 404)
                self.assertIn(f"CONFIG_{option}=y", answer["error"])
        status, answer = backend.post("trace", {"ms": 100})
        self.assertEqual(status, 404)
        self.assertIn("CONFIG_ZRI_TRACE=y", answer["error"])
        self.assertEqual(backend.get("trace")[1]["cannot_start"], answer["error"])

    def test_what_has_not_arrived_yet(self):
        backend = Backend(self, self.port)
        self.accept(HELLO)
        backend.wait_for("target", lambda target: target["firmware"])
        self.assertEqual(backend.get("threads")[0], 503)


class ConnectionTest(ServeTest):
    def test_many_clients_share_one_connection(self):
        backend, _ = self.start(boot_messages() + sample(1000, thread("net", 0)) + look(heap()) + BEAT)
        for _ in range(5):
            for name in ("target", "boot", "threads", "metrics"):
                self.assertEqual(backend.get(name)[0], 200)
        self.server.settimeout(1.5)  # longer than it waits before it connects again
        with self.assertRaises(TimeoutError):
            self.server.accept()

    def test_target_that_started_again(self):
        backend, client = self.start(HELLO + BEAT + beat(500_000))
        backend.wait_for("target", lambda target: target["uptime_ms"] == 500_000)
        client.close()
        lost = backend.wait_for("target", lambda target: target["state"] == "disconnected")
        self.assertIn("closed the connection", lost["error"])
        self.assertEqual(lost["uptime_ms"], 500_000)  # the last that is known, with its time
        self.assertEqual(lost["gaps"], [{"start": lost["updated"], "end": None, "restarted": None}])

        self.accept(HELLO.replace(b"0.1.0", b"0.2.0") + beat(900))
        target = backend.wait_for("target", lambda target: target["uptime_ms"] == 900)
        self.assertEqual((target["state"], target["error"]), ("connected", None))
        self.assertEqual(target["firmware"]["fw"], "0.2.0")
        [gap] = target["gaps"]
        self.assertEqual((gap["start"], gap["restarted"]), (lost["updated"], True))
        self.assertLess(datetime.fromisoformat(gap["start"]), datetime.fromisoformat(gap["end"]))

    def test_target_that_ran_on(self):
        backend, client = self.start(HELLO + beat(500_000))
        client.close()
        self.accept(HELLO + beat(501_500) + beat(502_500))
        target = backend.wait_for("target", lambda target: target["uptime_ms"] == 502_500)
        self.assertEqual([gap["restarted"] for gap in target["gaps"]], [False])

    def test_nothing_of_the_old_connection_is_mixed_with_the_new_one(self):
        backend, client = self.start(boot_messages() + sample(1000, thread("net", 0)) + BEAT)
        client.close()
        backend.wait_for("target", lambda target: target["state"] == "disconnected")
        self.assertEqual(backend.get("boot")[0], 200)  # still there, until there is something new
        self.accept(HELLO + sample(5000, thread("net", 100)) + BEAT)
        backend.wait_for("target", lambda target: target["state"] == "connected" and target["uptime_ms"])
        self.assertEqual(backend.get("boot")[0], 404)
        self.assertIsNone(backend.get("threads")[1]["threads"][0]["cpu_percent"])

    def test_names_come_from_the_new_firmware(self):
        path = self.write_elf(("old_name", 8961, FUNC, 1))
        backend, client = self.start(boot_messages() + BEAT, "--elf", path)
        self.write_elf(("new_name", 8961, FUNC, 1))
        client.close()
        client = self.accept(boot_messages() + BEAT)
        backend.wait_for("boot", lambda boot: boot["steps"][3]["function"] == "new_name")

        path.write_bytes(b"being written")
        client.close()
        self.accept(boot_messages() + BEAT)
        target = backend.wait_for("target", lambda target: target["elf_error"])
        self.assertEqual(target["state"], "connected")
        backend.wait_for("boot", lambda boot: boot["steps"][3]["function"] == hex(8961))

    def test_silent_target(self):
        backend, client = self.start(HELLO + BEAT, "--timeout", "0.5")
        target = backend.wait_for("target", lambda target: target["state"] == "disconnected")
        self.assertIn("nothing for 0.5 s", target["error"])

    def test_bad_data_ends_only_the_connection(self):
        bad = {
            "not JSON": b"rubbish\n",
            "time too large": beat(10**400),
            "trace that nobody asked for": line(TRACE_MESSAGE) + TRACE,
        }
        backend, client = self.start(HELLO_WITH_TRACE + BEAT)
        for uptime, (name, data) in enumerate(bad.items(), start=2000):
            with self.subTest(name):
                client.sendall(data)
                client = self.accept(HELLO_WITH_TRACE + beat(uptime))
                backend.wait_for("target", lambda target, uptime=uptime: target["uptime_ms"] == uptime)
        self.assertEqual(len(backend.get("target")[1]["gaps"]), len(bad))

    def test_f08_4_no_target(self):
        self.server.close()
        backend = Backend(self, self.port)
        target = backend.wait_for("target", lambda target: target["error"])
        self.assertEqual((target["state"], target["firmware"], target["gaps"]), ("disconnected", None, []))
        for name in ("boot", "threads", "metrics"):
            status, answer = backend.get(name)
            self.assertEqual((status, answer["error"]), (503, target["error"]))
        self.assertEqual(backend.get("trace")[1]["state"], "none")
        self.assertEqual(backend.post("trace", {"ms": 100})[0], 409)


class RestartTest(unittest.TestCase):
    def test_has_restarted(self):
        for before, elapsed, uptime, expected in (
            (1, 3, 4, False),
            (1, 3, 2.9, True),
            (100, 60, 159, False),  # the clocks do not run exactly alike
            (100, 60, 59, True),
            (100, 5000, 4900, True),  # has run for longer than before
        ):
            with self.subTest(before=before, elapsed=elapsed, uptime=uptime):
                self.assertIs(has_restarted(before, elapsed, uptime), expected)

    def test_uptime_out_of_range(self):
        for uptime in (-1, 2**64):
            with self.assertRaises(ProtocolError):
                parse(beat(uptime), "beat")


class TraceTest(ServeTest):
    def start_with_zephyr(self):
        tree = make_tree(self.folder / "zephyr")
        return self.start(HELLO_WITH_TRACE + BEAT, "--zephyr", tree)

    def test_recording(self):
        backend, client = self.start_with_zephyr()
        self.assertEqual(backend.request("GET", "/api/trace/file")[0], 404)
        self.assertEqual(backend.get("trace")[1], {"format": 1, "state": "none", "cannot_start": None})
        status, trace = backend.post("trace", {"ms": 300})
        self.assertEqual((status, trace["state"], trace["ms"]), (200, "requested", 300))
        self.assertEqual(backend.get("target")[1]["state"], "recording")
        status, answer = backend.post("trace", {"ms": 300})
        self.assertEqual((status, answer["error"]), (409, trace["cannot_start"]))

        client.sendall(BEAT)
        self.assertEqual(client.recv(100), b"trace 300\n")
        backend.wait_for("trace", lambda trace: trace["state"] == "recording")
        self.assertEqual(backend.get("target")[1]["state"], "recording")

        client.sendall(line(TRACE_MESSAGE) + TRACE + BEAT)
        trace = backend.wait_for("trace", lambda trace: trace["state"] == "ready")
        self.assertEqual((trace["events"], trace["lost"], trace["error"]), (2, 7, None))
        status, _, data = backend.request("GET", "/api/trace/file")
        self.assertEqual((status, data), (200, b"2 events for Perfetto"))
        target = backend.get("target")[1]
        self.assertEqual((target["state"], target["gaps"]), ("connected", []))

        self.assertEqual(backend.post("trace", {"ms": 1})[0], 200)

    def test_recording_longer_than_the_timeout(self):
        tree = make_tree(self.folder / "zephyr")
        backend, client = self.start(HELLO_WITH_TRACE + BEAT, "--zephyr", tree, "--timeout", "1")
        backend.post("trace", {"ms": 60_000})
        client.sendall(BEAT)
        client.recv(100)
        self.server.settimeout(2.5)
        with self.assertRaises(TimeoutError):  # it does not give up and connect again
            self.server.accept()
        self.assertEqual(backend.get("target")[1]["state"], "recording")

    def test_connection_lost_while_recording(self):
        backend, client = self.start_with_zephyr()
        backend.post("trace", {"ms": 300})
        client.sendall(BEAT)
        client.recv(100)
        client.close()
        trace = backend.wait_for("trace", lambda trace: trace["state"] == "failed")
        self.assertIn("closed the connection", trace["error"])
        client = self.accept(HELLO_WITH_TRACE + beat(5000))
        backend.wait_for("target", lambda target: target["state"] == "connected")
        self.assertEqual(backend.post("trace", {"ms": 300})[0], 200)

    def test_trace_that_cannot_be_converted(self):
        backend, client = self.start_with_zephyr()
        backend.post("trace", {"ms": 300})
        client.sendall(BEAT)
        client.recv(100)
        client.sendall(line(TRACE_MESSAGE, bytes=5) + TRACE[:5] + BEAT)
        trace = backend.wait_for("trace", lambda trace: trace["state"] == "failed")
        self.assertIn("5 bytes", trace["error"])
        self.assertEqual(backend.get("target")[1]["state"], "connected")

    def test_wrong_requests(self):
        backend, _ = self.start_with_zephyr()
        for request in ({}, {"ms": 0}, {"ms": 600_001}, {"ms": 1.5}, {"ms": "1"}, {"ms": True}, [], None):
            with self.subTest(request):
                self.assertEqual(backend.post("trace", request)[0], 400)

    def test_without_the_right_zephyr(self):
        backend, client = self.start(HELLO_WITH_TRACE + BEAT)
        status, answer = backend.post("trace", {"ms": 100})
        self.assertEqual(status, 409)
        self.assertIn("--zephyr", answer["error"])
        self.assertEqual(backend.get("trace")[1]["cannot_start"], answer["error"])
        client.close()
        backend.process.kill()

        tree = make_tree(self.folder / "zephyr")
        backend, _ = self.start(HELLO_WITH_TRACE.replace(b"4.5.1", b"4.4.0") + BEAT, "--zephyr", tree)
        status, answer = backend.post("trace", {"ms": 100})
        self.assertEqual(status, 409)
        self.assertIn("4.4.0", answer["error"])


def result(*steps, ready=240_000, fw="1.0.0"):
    """Return a saved result, with steps of the form (function, ms)."""
    saved, start = [], 0
    for function, ms in steps:
        end = start + ms * 12000
        saved.append({"level": "POST_KERNEL", "function": function, "device": None,
                      "start": start, "end": end, "result": 0})  # fmt: skip
        start = end
    return {"format": 1, "time": "2026-12-26T00:00:00+00:00", "fw": fw, "board": "demo", "zephyr": "4.5.1",
            "hz": 12_000_000, "lost": 0, "main": 120_000, "ready": ready, "steps": saved}  # fmt: skip


class CompareTest(ServeTest):
    def setUp(self):
        super().setUp()
        self.server.close()  # needs no Target
        self.backend = Backend(self, self.port)

    def compare(self, old, new, **limits):
        status, answer = self.backend.post("compare", {"old": old, "new": new, **limits})
        self.assertEqual(status, 200, answer)
        return answer

    def test_changes(self):
        old = result(("a", 2), ("b", 4), ("gone", 1))
        new = result(("a", 2), ("b", 7), ("added", 1), ready=None, fw="1.1.0")
        answer = self.compare(old, new)
        self.assertEqual((answer["old"]["fw"], answer["new"]["fw"]), ("1.0.0", "1.1.0"))
        [change] = [change for change in answer["changed"] if change["name"] == "b"]
        self.assertEqual(change, {"name": "b", "old_ms": 4, "new_ms": 7, "increase_ms": 3, "slower": True})
        self.assertEqual([step["function"] for step in answer["added"]], ["added"])
        self.assertEqual([step["function"] for step in answer["removed"]], ["gone"])
        self.assertTrue(answer["worse"])
        self.assertTrue(answer["no_longer_ready"])

    def test_limits(self):
        old, new = result(("a", 10)), result(("a", 12))
        self.assertTrue(self.compare(old, new)["worse"])
        self.assertFalse(self.compare(old, new, limit_percent=30)["worse"])
        self.assertFalse(self.compare(old, new, limit_ms=2)["worse"])
        self.assertTrue(self.compare(old, new, limit_ms=1.9)["worse"])

    def test_wrong_requests(self):
        good = result(("a", 1))
        for name, request in {
            "no object": [],
            "nothing": {},
            "one result": {"old": good},
            "wrong result": {"old": good, "new": {**good, "hz": 0}},
            "wrong format": {"old": good, "new": {**good, "format": 2}},
            "negative limit": {"old": good, "new": good, "limit_ms": -1},
            "text as limit": {"old": good, "new": good, "limit_percent": "10"},
            "limit too large": {"old": good, "new": good, "limit_percent": 10**400},
            "no number": {"old": good, "new": good, "limit_ms": float("nan")},
        }.items():
            with self.subTest(name):
                status, answer = self.backend.post("compare", request)
                self.assertEqual(status, 400, answer)
                self.assertTrue(answer["error"])


class AccessTest(ServeTest):
    def setUp(self):
        super().setUp()
        self.backend, self.client = self.start(boot_messages() + BEAT)

    def status(self, method="GET", path="/api/target", body=None, **headers):
        names = {name.replace("_", "-"): value for name, value in headers.items()}
        return self.backend.request(method, path, body, **names)[0]

    def test_f08_5_only_this_computer(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            try:
                probe.connect(("192.0.2.1", 9))  # sends nothing. It only chooses the address to send from
            except OSError:
                self.skipTest("this computer has no other address")
            address = probe.getsockname()[0]
        self.assertNotEqual(address, "127.0.0.1")
        with self.assertRaises(OSError):
            socket.create_connection((address, self.backend.port), timeout=3).close()

    def test_f08_5_host_header(self):
        port = self.backend.port
        for host in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.assertEqual(self.status(Host=host), 200)
        for host in ("evil.example", f"evil.example:{port}", "127.0.0.1", f"127.0.0.1:{port + 1}", ""):
            with self.subTest(host):
                self.assertEqual(self.status(Host=host), 403)

    def test_f08_5_origin_header(self):
        port = self.backend.port
        for origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            self.assertEqual(self.status(Origin=origin), 200)
        for origin in ("null", "https://evil.example", f"https://127.0.0.1:{port}", f"http://127.0.0.1:{port + 1}"):
            with self.subTest(origin):
                self.assertEqual(self.status(Origin=origin), 403)
                self.assertEqual(self.status("POST", "/api/trace", "{}", Origin=origin), 403)

    def test_form_of_another_web_site(self):
        for kind in ("text/plain", "application/x-www-form-urlencoded"):
            self.assertEqual(self.status("POST", "/api/trace", '{"ms": 1}', Content_Type=kind), 415)

    def test_answers_do_not_allow_other_web_sites(self):
        _, headers, _ = self.backend.request("GET", "/api/target")
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_wrong_requests(self):
        json_type = {"Content_Type": "application/json"}
        self.assertEqual(self.status(path="/api/nothing"), 404)
        self.assertEqual(self.status(path="/api/target?x=1"), 200)
        self.assertEqual(self.status("POST", "/api/boot", "{}", **json_type), 404)
        self.assertEqual(self.status("POST", "/api/trace", "{", **json_type), 400)
        self.assertEqual(self.status("POST", "/api/trace", "[" * 100_000, **json_type), 400)
        for size, expected in ("x", 411), ("-1", 413), (str(2**40), 413):
            self.assertEqual(self.status("POST", "/api/trace", b"", Content_Length=size, **json_type), expected)
        self.assertEqual(self.status(), 200)

    def test_answers_come_at_once(self):
        """A page asks several times, one after the other, on the same connection."""
        connection = http.client.HTTPConnection("127.0.0.1", self.backend.port, timeout=10)
        self.addCleanup(connection.close)
        times = []
        for _ in range(21):
            started = time.perf_counter()
            connection.request("GET", "/api/boot")
            connection.getresponse().read()
            times.append(time.perf_counter() - started)
        self.assertLess(statistics.median(times), 0.02)

    def test_client_that_leaves_early(self):
        for _ in range(3):
            with socket.create_connection(("127.0.0.1", self.backend.port)) as client:
                client.sendall(f"GET /api/boot HTTP/1.1\r\nHost: 127.0.0.1:{self.backend.port}\r\n\r\n".encode())
        self.assertEqual(self.status(), 200)
        self.backend.process.kill()
        self.assertEqual(self.backend.process.stderr.read(), "")


class StartTest(ServeTest):
    def test_wrong_files(self):
        for option in ("--elf", "--zephyr"):
            for path in (self.folder, self.folder / "missing"):
                with self.subTest(option, path=path):
                    self.assert_reports_error(run_host(self.port, "serve", "--http-port", "0", option, path))

    def test_http_port_in_use(self):
        self.assert_reports_error(run_host(self.port, "serve", "--http-port", str(self.port)))

    def test_ports_out_of_range(self):
        for option in ("--port", "--http-port"):
            for port in ("65536", "-1", "x"):
                with self.subTest(option, port=port):
                    code, _, err = finish(start_zri("serve", "127.0.0.1", f"{option}={port}"))
                    self.assertEqual(code, 2)
                    self.assertNotIn("Traceback", err)

    def test_cli_names_the_possible_reason(self):
        """The Target answers one Host at a time. The others get no hello."""
        host, _ = self.serve(b"", "watch", "--timeout", "0.3")
        code, _, err = finish(host)
        self.assertEqual(code, 1)
        self.assertRegex(err, re.escape("another Host, such as zri serve"))


if __name__ == "__main__":
    unittest.main()
