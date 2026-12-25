"""Runs the real Host command for the F01 tests."""

import subprocess
import sys
from pathlib import Path

HOST_DIR = Path(__file__).resolve().parent.parent / "host"


def start_host(port, *options):
    return subprocess.Popen(
        [sys.executable, "-m", "zri", "127.0.0.1", "--port", str(port), *options],
        cwd=HOST_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def finish(host):
    """Wait for the Host to exit by itself. Return its exit code, stdout, and stderr."""
    with host:
        try:
            out, err = host.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            host.kill()
            raise
    return host.returncode, out, err


def run_host(port, *options):
    return finish(start_host(port, *options))
