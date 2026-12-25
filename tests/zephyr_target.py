"""Builds and runs the Target for the tests.

Needs Linux and a Zephyr workspace: ZEPHYR_WORKSPACE, or ~/zephyrproject.
"""

import contextlib
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

WORKSPACE = Path(os.environ.get("ZEPHYR_WORKSPACE", "~/zephyrproject")).expanduser()


def needs_zephyr(test_class):
    has_workspace = unittest.skipUnless(
        (WORKSPACE / "zephyr").is_dir(), f"no Zephyr workspace at {WORKSPACE}"
    )
    on_linux = unittest.skipUnless(sys.platform == "linux", "native_sim runs only on Linux")
    return on_linux(has_workspace(test_class))


def start_west(*arguments, **options):
    return subprocess.Popen(
        ["west", *arguments],
        cwd=WORKSPACE,
        env={**os.environ, "PATH": f"{WORKSPACE}/.venv/bin:{os.environ['PATH']}"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        **options,
    )


def west(*arguments):
    """Run west in the workspace and return its output."""
    with start_west(*arguments) as process:
        output, _ = process.communicate()
    if process.returncode != 0:
        raise AssertionError(f"west {arguments} failed\n{output}")
    return output


def build(board, app, directory, *options):
    """Build an app and return the file to run."""
    west("build", "-b", board, "-d", directory, app, "--", *options)
    return directory / "zephyr" / ("zephyr.exe" if board == "native_sim" else "zephyr.elf")


def symbols(executable):
    return subprocess.run(["nm", executable], check=True, capture_output=True, text=True).stdout


def run_in_qemu(directory, last_line):
    """Run a build until it prints last_line, and return the lines before that."""
    lines = []
    with start_west("build", "-d", directory, "-t", "run", start_new_session=True) as qemu:

        def stop():
            # QEMU does not exit by itself, and it is a descendant of west.
            os.killpg(qemu.pid, signal.SIGKILL)

        watchdog = threading.Timer(30, stop)
        watchdog.start()
        try:
            for line in qemu.stdout:
                if line.strip() == last_line:
                    return lines
                lines.append(line)
        finally:
            watchdog.cancel()
            stop()
    raise AssertionError(f"QEMU did not print {last_line!r}\n{''.join(lines)}")


@contextlib.contextmanager
def reserved_port():
    """Give a port that nobody else can take before the block ends."""
    with socket.socket() as reserved:
        reserved.bind(("", 0))
        yield reserved.getsockname()[1]


def connect(test, port):
    connection = socket.create_connection(("127.0.0.1", port), timeout=5)
    test.addCleanup(connection.close)
    return connection


def start_target(test, executable, port, **options):
    """Run a Target until the test ends. Return its process once it accepts the Host."""
    target = subprocess.Popen(
        [executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options
    )
    test.addCleanup(target.wait)
    test.addCleanup(target.kill)
    deadline = time.monotonic() + 10
    while True:
        try:
            connect(test, port).close()
            return target
        except ConnectionRefusedError:
            if target.poll() is not None or time.monotonic() > deadline:
                raise
            time.sleep(0.02)
