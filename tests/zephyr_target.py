"""Builds and runs the Target for the tests.

Needs Linux and a Zephyr workspace: ZEPHYR_WORKSPACE, or ~/zephyrproject.
"""

import os
import socket
import subprocess
import sys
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


def west(*arguments):
    """Run west in the workspace and return its output."""
    result = subprocess.run(
        ["west", *arguments],
        cwd=WORKSPACE,
        env={**os.environ, "PATH": f"{WORKSPACE}/.venv/bin:{os.environ['PATH']}"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode != 0:
        raise AssertionError(f"west {arguments} failed\n{result.stdout}")
    return result.stdout


def build_native(app, directory, *options):
    """Build an app for native_sim and return its executable."""
    west("build", "-b", "native_sim", "-d", directory, app, "--", *options)
    return directory / "zephyr" / "zephyr.exe"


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
