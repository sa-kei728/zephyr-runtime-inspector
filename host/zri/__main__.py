"""Inspects a Zephyr Target over TCP."""

import argparse
import contextlib
import itertools
import math
import os
import shutil
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

from .api import LONGEST_TRACE_MS
from .backend import Backend, Settings, read_names
from .boot import report
from .compare import Limits, compare, limit, render, warnings
from .connection import DEFAULT_PORT, open_target, request_trace
from .elf import ElfError, OtherBuild, check_build, function_names, variable_names
from .history import History, HistoryError, default_file
from .intervals import ThreadChoiceError, analyze, render as render_intervals
from .measurement import from_messages
from .metrics import compare_looks, render as render_metrics
from .protocol import Beat, Boot, Metrics, ProtocolError, Threads, Trace
from .result_file import ResultFileError, from_json, to_json
from .server import PAGES, Server, read_pages
from .threads import compare_samples, thread_table
from .zephyr_tree import SAVED_FOR_PERFETTO, ZephyrTree, ZephyrTreeError

if sys.platform == "win32":
    import ctypes
    import msvcrt
    from ctypes import wintypes

WORSE = 3  # exit code of compare
LIMIT_HELP = f"exit with {WORSE} when a time grew by more than both limits (default: %(default)s)"


@contextlib.contextmanager
def connect(args):
    """Show what the Target is. Give its hello, the messages that follow, and the connection."""
    with open_target(args.host, args.port, args.timeout) as (hello, messages, connection):
        print(f"firmware {hello.fw} on {hello.board}", flush=True)
        yield hello, messages, connection


def take(count, items):
    """Give this many of the items, or all when count is None."""
    numbers = itertools.count() if count is None else range(count)
    return (item for _, item in zip(numbers, items))


def watch(args):
    with connect(args) as (_, messages, _):
        beats = (message for message, _ in messages if isinstance(message, Beat))
        for beat in take(args.count, beats):
            print(f"beat {beat.seq} at {beat.uptime_ms} ms", flush=True)


class NamesFrom:
    """The names in the file of --elf. A file that cannot be used is found before there is a connection."""

    def __init__(self, file, find):
        self.data = file.read_bytes() if file else None
        self.names = find(self.data) if file else {}

    def of(self, hello):
        """Return the names, or none and a warning when the file is from another build than the firmware."""
        try:
            self.check(hello)
        except OtherBuild as error:
            print(f"warning: names are not shown: {error}", file=sys.stderr)
            return {}
        return self.names

    def check(self, hello):
        if self.data is not None:
            check_build(self.data, hello.build)


def boot(args):
    elf = NamesFrom(args.elf, function_names)
    with connect(args) as (hello, messages, _):
        if args.save:
            elf.check(hello)  # do not keep wrong names
        names = elf.of(hello)
        records, inits = next(messages)
        if not isinstance(records, Boot):
            sys.exit("error: the firmware has no boot records. Build it with CONFIG_ZRI_BOOT=y.")
    now = datetime.now(timezone.utc).replace(microsecond=0)
    measurement = from_messages(now, hello, records, inits, names)
    print(report(measurement, args.by_time))
    if args.save:
        with open(args.save, "x", encoding="utf-8", newline="\n") as file:
            file.write(to_json(measurement))


def looks(messages, kind):
    """Give the messages of this kind with their records, or nothing when the firmware does not send them."""
    # A Target sends all that it reports before its first beat.
    before_beat = itertools.takewhile(lambda message: not isinstance(message[0], Beat), messages)
    first = next((message for message in before_beat if isinstance(message[0], kind)), None)
    if first:
        yield first
        yield from (message for message in messages if isinstance(message[0], kind))


def show_looks(args, kind, error, table_for):
    """Show a table for each two looks in a row. table_for(hello) gives the function that makes it."""
    with connect(args) as (hello, messages, _):
        table = table_for(hello)
        found = looks(messages, kind)
        first = next(found, None)
        if first is None:
            sys.exit(f"error: {error}")
        pairs = itertools.pairwise(itertools.chain([first], found))
        show_each(take(args.count, (table(before, after) for before, after in pairs)))


def threads(args):
    def table(before, after):
        return thread_table(compare_samples(before, after), after[0].lost, args.stack_limit)

    error = "the firmware does not report its threads. Build it with CONFIG_ZRI_THREADS=y."
    show_looks(args, Threads, error, lambda _: table)


def metrics(args):
    elf = NamesFrom(args.elf, variable_names)

    def table_for(hello):
        names = elf.of(hello)
        return lambda before, after: render_metrics(compare_looks(before, after, names))

    error = "the firmware does not report metrics. Build it with CONFIG_ZRI_METRICS=y."
    show_looks(args, Metrics, error, table_for)


def understands_escapes(output):
    """Tell whether escape sequences work there. A Windows console shows them as text until they are turned on."""
    if not output.isatty():
        return False
    if sys.platform != "win32":
        return True
    console = wintypes.HANDLE(msvcrt.get_osfhandle(output.fileno()))
    mode = wintypes.DWORD()
    ctypes.windll.kernel32.GetConsoleMode(console, ctypes.byref(mode))
    enable_virtual_terminal_processing = 4
    return bool(ctypes.windll.kernel32.SetConsoleMode(console, mode.value | enable_virtual_terminal_processing))


def show_each(texts):
    """Print one text after another. On a terminal, each takes the place of the one before."""
    can_replace = understands_escapes(sys.stdout)
    separator = ""
    for text in texts:
        print(separator + text, flush=True)
        separator = "\n"
        if can_replace:
            columns = shutil.get_terminal_size().columns
            height = sum(max(1, math.ceil(len(line) / columns)) for line in text.split("\n"))
            separator = f"\x1b[{height}F\x1b[J"  # go up to the first line, and erase from there


def zephyr_tree(args):
    root = args.zephyr or os.environ.get("ZEPHYR_BASE")
    if not root:
        raise ZephyrTreeError("name the source tree of the firmware's Zephyr with --zephyr or ZEPHYR_BASE")
    return ZephyrTree(Path(root))


def trace(args):
    zephyr = zephyr_tree(args)
    if args.save.exists():
        raise FileExistsError(f"{args.save} already exists")
    with connect(args) as (hello, messages, connection):
        if hello.trace_buffer is None:
            sys.exit("error: the firmware cannot record a trace. Build it with CONFIG_ZRI_TRACE=y.")
        zephyr.check_version(hello.zephyr)
        print(f"recording for {args.ms} ms", flush=True)
        request_trace(connection, args.ms, args.timeout)
        recorded, data = next(message for message in messages if isinstance(message[0], Trace))
    zephyr.save(args.save, data, recorded.address)
    try:
        events = zephyr.decode(args.save)
        zephyr.convert(args.save)
    except (OSError, ZephyrTreeError) as error:
        raise ZephyrTreeError(f"{error}\nThe data of the trace is in {args.save}") from error

    print(f"saved {len(events)} events of {(events[-1].time - events[0].time) / 1e6:.3f} ms to {args.save}\n")
    if recorded.lost:
        print(
            f"Not recorded: {recorded.lost} more. "
            f"Raise CONFIG_ZRI_TRACE_BUFFER_SIZE (now {hello.trace_buffer}) to record them."
        )
    print(f"Open {args.save / SAVED_FOR_PERFETTO} at https://ui.perfetto.dev, or find out why a thread runs late:")
    print(f"  python3 -m zri intervals {args.save} THREAD")


def intervals(args):
    events = zephyr_tree(args).decode(args.folder)
    print(render_intervals(analyze(events, args.thread)))


def read_result(path):
    try:
        return from_json(path.read_bytes())
    except ResultFileError as error:
        raise ResultFileError(f"{path}: {error}") from error


def compare_results(args):
    old, new = read_result(args.old), read_result(args.new)
    for warning in warnings(old, new):
        print(f"warning: {warning}", file=sys.stderr)
    comparison = compare(old, new, Limits(args.limit_percent, args.limit_ms))
    print(render(comparison))
    return WORSE if comparison.is_worse else 0


def tcp_port(text):
    port = int(text)
    if port not in range(2**16):
        raise ValueError
    return port


def serve(args):
    if args.elf:
        read_names(args.elf)  # to find a wrong file at once
    has_zephyr = args.zephyr or os.environ.get("ZEPHYR_BASE")
    zephyr = zephyr_tree(args) if has_zephyr else None
    history = None if args.no_history else History(args.history, args.history_limit * 10**6)
    # Without the data of the Target after a bug, do not go on with what gets old.
    backend = Backend(Settings(args.timeout, args.elf, zephyr, history), lambda: server.shutdown())
    with Server(args.http_port, backend, read_pages(PAGES)) as server:
        print(f"serving http://{server.server_name}:{server.server_port}/ until Ctrl+C", flush=True)
        if history:
            print(f"keeping the history in {history.file}, up to {args.history_limit} MB", flush=True)
        if args.host:
            backend.choose(args.host, args.port)
        else:
            print("no target yet. Choose one on the page", flush=True)
        server.serve_forever()
        return 1


def recording_time(text):
    ms = int(text)
    if ms not in range(1, LONGEST_TRACE_MS + 1):
        raise ValueError
    return ms


def megabytes(text):
    value = int(text)
    if value not in range(1, 10**6 + 1):
        raise ValueError
    return value


def seconds(text):
    value = float(text)
    if not 0 < value <= 86_400:  # false for NaN too
        raise ValueError
    return value


def main():
    connection = argparse.ArgumentParser(add_help=False)
    connection.add_argument("--port", type=tcp_port, default=DEFAULT_PORT, help="default: %(default)s")
    connection.add_argument(
        "--timeout", type=seconds, default=10.0, metavar="S",
        help="give up when the Target is silent for S seconds (default: %(default)g)",
    )  # fmt: skip

    target = argparse.ArgumentParser(add_help=False, parents=[connection])
    target.add_argument("host", help="address of the Target")

    zephyr = argparse.ArgumentParser(add_help=False)
    zephyr.add_argument(
        "--zephyr", type=Path, metavar="FOLDER",
        help="source tree of the Zephyr version that the firmware was built with (default: ZEPHYR_BASE)",
    )  # fmt: skip

    parser = argparse.ArgumentParser(prog="python3 -m zri", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")

    watch_parser = commands.add_parser("watch", parents=[target], help="show the beats of the Target")
    watch_parser.add_argument("--count", type=int, metavar="N", help="exit after N beats")
    watch_parser.set_defaults(run=watch)

    boot_parser = commands.add_parser("boot", parents=[target], help="show how long each boot step took")
    boot_parser.add_argument("--elf", type=Path, metavar="FILE", help="show function names from this firmware file")
    boot_parser.add_argument("--by-time", action="store_true", help="show the slowest steps first")
    boot_parser.add_argument("--save", type=Path, metavar="FILE", help="save the result to this new file (needs --elf)")
    boot_parser.set_defaults(run=boot)

    threads_parser = commands.add_parser("threads", parents=[target], help="show the CPU and stack use of each thread")
    threads_parser.add_argument("--count", type=int, metavar="N", help="exit after N tables")
    threads_parser.add_argument(
        "--stack-limit", type=limit, default="80", metavar="P",
        help="warn when a thread has used more than P%% of its stack (default: %(default)s)",
    )  # fmt: skip
    threads_parser.set_defaults(run=threads)

    metrics_parser = commands.add_parser(
        "metrics", parents=[target], help="show the memory, CPU, network, and other statistics of Zephyr"
    )
    metrics_parser.add_argument("--count", type=int, metavar="N", help="exit after N looks")
    metrics_parser.add_argument(
        "--elf", type=Path, metavar="FILE", help="show the names of heaps and slabs from this firmware file"
    )
    metrics_parser.set_defaults(run=metrics)

    trace_parser = commands.add_parser(
        "trace", parents=[target, zephyr], help="record what the threads do, and save it"
    )
    trace_parser.add_argument("--save", type=Path, metavar="FOLDER", required=True, help="save to this new folder")
    trace_parser.add_argument(
        "--ms", type=recording_time, default=1000, metavar="N", help="record for N ms (default: %(default)s)"
    )
    trace_parser.set_defaults(run=trace)

    serve_parser = commands.add_parser(
        "serve", parents=[connection, zephyr], help="stay connected, and show the data in a browser on this computer"
    )
    serve_parser.add_argument("host", nargs="?", help="address of the Target. Without it, choose one on the page")
    serve_parser.add_argument("--elf", type=Path, metavar="FILE", help="show names from this firmware file")
    serve_parser.add_argument(
        "--http-port", type=tcp_port, default=8243, metavar="N", help="0 takes any free port (default: %(default)s)"
    )
    serve_parser.add_argument(
        "--history", type=Path, metavar="FILE", help="keep the metrics in this file (default: %(default)s)",
        default=default_file(),
    )
    serve_parser.add_argument(
        "--history-limit", type=megabytes, default=1000, metavar="MB",
        help="delete the oldest metrics when the file gets larger (default: %(default)s)",
    )  # fmt: skip
    serve_parser.add_argument("--no-history", action="store_true", help="do not keep the metrics")
    serve_parser.set_defaults(run=serve)

    intervals_parser = commands.add_parser(
        "intervals", parents=[zephyr], help="show how regularly a thread runs, and what delayed it"
    )
    intervals_parser.add_argument("folder", type=Path, metavar="FOLDER", help="result of trace --save")
    intervals_parser.add_argument("thread", metavar="THREAD", help="name of the thread, or its ID, such as 0x20000430")
    intervals_parser.set_defaults(run=intervals)

    compare_parser = commands.add_parser("compare", help="show what got slower between two saved results")
    compare_parser.add_argument("old", type=Path, metavar="OLD", help="result of boot --save before the change")
    compare_parser.add_argument("new", type=Path, metavar="NEW", help="result of boot --save after the change")
    compare_parser.add_argument("--limit-percent", type=limit, default="10", metavar="P", help=LIMIT_HELP)
    compare_parser.add_argument("--limit-ms", type=limit, default="1", metavar="M", help=LIMIT_HELP)
    compare_parser.set_defaults(run=compare_results)

    args = parser.parse_args()
    if args.run is boot and args.save and not args.elf:
        boot_parser.error("--save needs --elf, because addresses differ in each build")
    # Names come from the Target, and the encoding of a redirected output may not have all their characters.
    sys.stdout.reconfigure(errors="backslashreplace")
    if sys.platform == "win32":
        # Python would act on Ctrl+C only after the wait for the Target, which may take minutes.
        # Let Windows end the program at once instead.
        signal.signal(signal.SIGINT, signal.SIG_DFL)
    try:
        return args.run(args) or 0
    except (OSError, ProtocolError, ElfError, HistoryError, ResultFileError, ThreadChoiceError, ZephyrTreeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
