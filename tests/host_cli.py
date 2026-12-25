"""Runs the real Host command for the tests, and stands in for its Target."""

import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path
from typing import NamedTuple

HOST_DIR = Path(__file__).resolve().parent.parent / "host"


def start_zri(*arguments, stdout=subprocess.PIPE):
    return subprocess.Popen(
        [sys.executable, "-m", "zri", *arguments],
        cwd=HOST_DIR,
        stdout=stdout,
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


class ThreadRow(NamedTuple):
    """A thread in the output of the threads command."""

    cpu: float | None  # percent. None: unknown
    priority: int
    used: int | None  # None: not measurable
    percent: float | None
    stack: int
    name: str
    stack_low: bool


THREAD_ROW = re.compile(
    r"^ *(?:-|([\d.]+)%) +(-?\d+) +(?:not measurable|(\d+) \(([\d.]+)%\)) +(\d+)  (.+?)(  STACK LOW)?$",
    re.MULTILINE,
)


def shown_threads(output):
    tables = re.split(r"^ *CPU +PRIORITY .*$", output, flags=re.MULTILINE)[1:]
    return [
        [
            ThreadRow(float(cpu) if cpu else None, int(priority), int(used) if used else None,
                      float(percent) if percent else None, int(stack), name, bool(low))
            for cpu, priority, used, percent, stack, name, low in THREAD_ROW.findall(table)
        ]
        for table in tables
    ]  # fmt: skip


class Intervals(NamedTuple):
    """The output of the intervals command, in ms."""

    starts: int
    span: float
    shortest: float
    average: float
    longest: float
    ended: float
    ready: float
    waited: float
    ran: dict[str, float]


INTERVALS = re.compile(
    r".+: started (\d+) times in ([\d.]+) ms\n"
    r"Interval: shortest ([\d.]+) ms, average ([\d.]+) ms, longest ([\d.]+) ms\n"
    r"The longest ended at ([\d.]+) ms\. The thread was ready at ([\d.]+) ms, and waited ([\d.]+) ms for the CPU"
    r"(?:\.| while these ran:)\n"
    r"((?: *[\d.]+ ms  .+\n)*)"
)


def shown_intervals(output):
    starts, *times, ran = INTERVALS.fullmatch(output).groups()
    rows = re.findall(r"^ *([\d.]+) ms  (.+)$", ran, re.MULTILINE)
    return Intervals(int(starts), *map(float, times), {name: float(ms) for ms, name in rows})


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
