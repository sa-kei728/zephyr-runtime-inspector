"""Runs zri serve with a Target that the browser tests can stop and start, and with another one to change to.

With "no-target" as argument, zri serve is told of neither. With "large", the first one has many values and threads.
Prints the ports of zri serve and of the Targets, and then reads one command per line:
"stop" or "start" for the first Target, "fast" or "normal" for how often it reports, or "rebuild", which replaces the
ELF file with that of another build.
Ends when its input ends, so that nothing stays behind when a test is aborted.
"""

import contextlib
import json
import math
import select
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from fake_zephyr import make_tree  # noqa: E402
from host_cli import start_zri  # noqa: E402
from test_f02_host import FUNC, OTHER_BUILD, boot_messages, elf, line  # noqa: E402
from test_f04_host import sample, thread  # noqa: E402
from test_f07_host import OBJECT, heap, look, metric  # noqa: E402
from test_f08_host import HELLO_WITH_TRACE, TRACE, TRACE_MESSAGE  # noqa: E402

from zri.history import History, Name, Origin  # noqa: E402
from zri.protocol import Hello  # noqa: E402

INTERVAL_S = 0.5
LARGE_INTERVAL_S = 1  # the default of the firmware
FAST_INTERVAL_S = 0.05
CYCLES_PER_LOOK = 1_000_000


def looks(worker):
    """Give what the Target sends, look by look. The CPU load goes up and down."""
    started = time.monotonic()
    busy = 0
    number = 0
    while True:
        load = 0.4 + 0.3 * math.sin(number / 3)
        cycles = number * CYCLES_PER_LOOK
        used = 100 + 20 * (number % 5)
        yield (
            sample(
                cycles,
                thread("idle", cycles - busy, id=0x10, prio=15, stack=320, used=152),
                thread(worker, busy, id=0x20, prio=5, stack=1000, used=900),
                thread("<b>odd</b>", 0, id=0x30, prio=-2, stack=2048, used=None),
            )
            + look(
                heap(id=0x1000, allocated=used, free=400 - used, max=200),
                metric("slab", 0x2000, free=64, allocated=64, max=None),
                metric("cpu", 0, total=cycles, busy=busy),
                metric("stats", 0x3000, "sensor", reads=40 + 2 * number, errors=0),
                sources=["heap", "slab", "cpu", "stats"],
            )
            + line({"type": "beat", "seq": number, "uptime_ms": int((time.monotonic() - started) * 1000)})
        )
        busy += int(load * CYCLES_PER_LOOK)
        number += 1


def large_looks():
    """Give the looks of a firmware with 500 values and 64 threads. Every value changes in each look."""
    number = 0
    while True:
        number += 1
        cycles = number * CYCLES_PER_LOOK
        threads = [
            thread(f"thread {i}", cycles * i // 4000 + number * 7919 * i % 1000, id=0x100 + i, stack=1024, used=300 + i)
            for i in range(64)
        ]
        metrics = [metric("cpu", 0, total=cycles, busy=cycles // 3 + number * 7919 % 1000)]
        metrics += [heap(id=0x1000 + i, allocated=100 + number * (i + 3) % 200) for i in range(4)]
        metrics += [metric("slab", 0x2000 + i, free=64, allocated=(number + i) % 5, max=None) for i in range(20)]
        metrics += [
            metric("stats", 0x3000 + i, f"group {i}", **{f"counter_{j}": number * (j + 1) for j in range(19)})
            for i in range(25)
        ]
        beat = {"type": "beat", "seq": number, "uptime_ms": number * 1000}
        yield sample(cycles, *threads) + look(*metrics, sources=["heap", "slab", "cpu", "stats"]) + line(beat)


def write_old_run(file):
    """Save a day of other firmware, with a load that is high only once, and an hour without data."""
    history = History(file, 10**9)
    history.connected(Origin("192.0.2.1:4243", Hello("0.0.9", "frdm_mcxn947", "4.5.1", None, OTHER_BUILD)))
    start = datetime.now(timezone.utc) - timedelta(days=2)
    load, reads = Name("cpu", "0", "0", "percent"), Name("stats", "0x9999", "sensor", "reads")
    for minute in range(24 * 60):
        if minute // 60 == 12:
            history.interrupted("disconnected")
            continue
        time = start + timedelta(minutes=minute)
        history.add("metrics", time, {load: 97 if minute == 300 else 10 + minute % 5, reads: minute * 3})
        history.save(time, minute * 60_000, None if minute == 0 else False)
    history._db.close()


class Target:
    def __init__(self, fw, looks, interval=INTERVAL_S):
        hello = HELLO_WITH_TRACE.replace(b"qemu_cortex_m3", b"qemu_x86").replace(b"0.1.0", fw)
        self.boot = boot_messages(hello=hello)
        self.looks = looks
        self.interval = interval
        with socket.create_server(("127.0.0.1", 0)) as server:
            self.port = server.getsockname()[1]
        self.server = None

    def start(self):
        self.server = socket.create_server(("127.0.0.1", self.port))
        self.running = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(self.server, self.running), daemon=True)
        self.thread.start()

    def stop(self):
        self.running.set()
        self.server.shutdown(socket.SHUT_RDWR)  # wakes up accept()
        self.server.close()
        self.thread.join()

    def _run(self, server, stopped):
        messages = self.looks()
        while not stopped.is_set():
            with contextlib.suppress(OSError), server.accept()[0] as client:
                client.sendall(self.boot)
                while not stopped.wait(self.interval):
                    client.sendall(next(messages))
                    if select.select([client], [], [], 0)[0]:
                        _, ms = client.recv(100).split()
                        stopped.wait(int(ms) / 1000)
                        client.sendall(line(TRACE_MESSAGE) + TRACE)


def main():
    if "large" in sys.argv:
        target = Target(b"0.1.0", large_looks, LARGE_INTERVAL_S)
    else:
        target = Target(b"0.1.0", lambda: looks("worker"))
    other = Target(b"0.2.0", lambda: looks("other_worker"))
    target.start()
    other.start()
    chosen = () if "no-target" in sys.argv else ("127.0.0.1", "--port", str(target.port))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "zephyr.elf")
        symbols = ("spi_init", 8961, FUNC, 1), ("demo_heap", 0x1000, OBJECT, 1)
        path.write_bytes(elf(*symbols))
        file = Path(folder, "history.sqlite")
        write_old_run(file)
        backend = start_zri(
            "serve", *chosen, "--http-port", "0",
            "--elf", path, "--zephyr", make_tree(Path(folder, "zephyr")),
            "--history", file,
        )  # fmt: skip
        try:
            greeting = backend.stdout.readline()
            port = int(greeting.split(":")[2].split("/")[0])
            print(json.dumps({"port": port, "target": target.port, "other": other.port}), flush=True)
            commands = {
                "stop": target.stop,
                "start": target.start,
                "fast": lambda: setattr(target, "interval", FAST_INTERVAL_S),
                "normal": lambda: setattr(target, "interval", LARGE_INTERVAL_S),
                "rebuild": lambda: path.write_bytes(elf(*symbols, build=OTHER_BUILD)),
            }
            for command in sys.stdin:
                commands[command.strip()]()
                print("done", flush=True)
        finally:
            backend.kill()
            backend.communicate()


if __name__ == "__main__":
    main()
