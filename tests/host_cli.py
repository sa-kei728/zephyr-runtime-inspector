"""Runs the real Host command for the tests, and stands in for its Target."""

import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from typing import NamedTuple

HOST_DIR = Path(__file__).resolve().parent.parent / "host"


def start_zri(*arguments):
    return subprocess.Popen(
        [sys.executable, "-m", "zri", *arguments],
        cwd=HOST_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def start_host(port, command, *options):
    return start_zri(command, "127.0.0.1", "--port", str(port), *options)


def finish(host):
    """Wait for the Host to exit by itself. Return its exit code, stdout, and stderr."""
    with host:
        try:
            out, err = host.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            host.kill()
            raise
    return host.returncode, out, err


def run_host(port, command, *options):
    return finish(start_host(port, command, *options))


def run_compare(old, new, *options):
    """Compare two result files. Return the exit code, stdout, and stderr."""
    return finish(start_zri("compare", old, new, *options))


class Step(NamedTuple):
    """A step in the output of the boot command."""

    number: int
    level: str
    ms: float | None  # None: not measurable
    function: str
    device: str | None
    failed: int | None


STEP = re.compile(
    r"^ *(\d+)  (\w+) +(?:not measurable|([\d.]+) ms)  (\S+)(?: \((.+?)\))?(?:  FAILED \((-?\d+)\))?$",
    re.MULTILINE,
)


def shown_steps(output):
    return [
        Step(int(number), level, float(ms) if ms else None, function, device or None,
             int(failed) if failed else None)
        for number, level, ms, function, device, failed in STEP.findall(output)
    ]  # fmt: skip


class Change(NamedTuple):
    """A time before and after in the output of the compare command."""

    old: float
    new: float
    difference: float
    percent: str
    name: str
    slower: bool


CHANGE = re.compile(
    r"^ *([\d.]+) ms +([\d.]+) ms +([+-][\d.]+) ms +(\S+)  (.+?)(  SLOWER)?$", re.MULTILINE
)


def shown_changes(output):
    """Return the times of the steps, and then those of main() and ready."""
    return [
        Change(float(old), float(new), float(difference), percent, name, bool(slower))
        for old, new, difference, percent, name, slower in CHANGE.findall(output)
    ]


class FakeTargetTest(unittest.TestCase):
    """Gives the Host prepared data instead of a real Target."""

    def setUp(self):
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        self.server.settimeout(10)
        self.port = self.server.getsockname()[1]

    def serve(self, data, command, *options):
        """Start the Host and send it data. The connection stays open."""
        host = start_host(self.port, command, *options)
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(data)
        return host, client

    def assert_reports_error(self, result):
        code, _, err = result
        self.assertEqual(code, 1, err)
        self.assertNotEqual(err, "")
        self.assertNotIn("Traceback", err)
