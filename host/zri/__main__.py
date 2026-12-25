"""Inspects a Zephyr Target over TCP."""

import argparse
import contextlib
import itertools
import socket
import sys
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from .boot import report
from .compare import Limits, compare, render, warnings
from .elf import ElfError, function_names
from .measurement import from_messages
from .protocol import MAX_LINE, Boot, ProtocolError, parse_beat, parse_boot_or_beat, parse_hello, parse_init
from .result_file import ResultFileError, from_json, to_json

SLOWER = 3  # exit code of compare
LIMIT_HELP = f"exit with {SLOWER} when a time grew by more than both limits (default: %(default)s)"


def read_line(stream):
    line = stream.readline(MAX_LINE)
    if not line:
        raise ConnectionError("the Target closed the connection")
    return line


@contextlib.contextmanager
def connect(args):
    """Show what the Target is. Give its hello and the stream of the messages that follow."""
    with socket.create_connection((args.host, args.port)) as connection, connection.makefile("rb") as stream:
        hello = parse_hello(read_line(stream))
        print(f"firmware {hello.fw} on {hello.board}", flush=True)
        yield hello, stream


def read_inits(stream, boot):
    return [parse_init(read_line(stream)) for _ in range(boot.records)]


def read_beats(stream):
    first = parse_boot_or_beat(read_line(stream))
    if isinstance(first, Boot):
        read_inits(stream, first)
    else:
        yield first
    while True:
        yield parse_beat(read_line(stream))


def watch(args):
    numbers = itertools.count() if args.count is None else range(args.count)
    with connect(args) as (_, stream):
        for _, beat in zip(numbers, read_beats(stream)):
            print(f"beat {beat.seq} at {beat.uptime_ms} ms", flush=True)


def boot(args):
    names = function_names(args.elf.read_bytes()) if args.elf else {}
    with connect(args) as (hello, stream):
        records = parse_boot_or_beat(read_line(stream))
        if not isinstance(records, Boot):
            sys.exit("error: the firmware has no boot records. Build it with CONFIG_ZRI_BOOT=y.")
        inits = read_inits(stream, records)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    measurement = from_messages(now, hello, records, inits, names)
    print(report(measurement, args.by_time))
    if args.save:
        with open(args.save, "x", encoding="utf-8", newline="\n") as file:
            file.write(to_json(measurement))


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
    return SLOWER if comparison.slower else 0


def limit(text):
    # For up to 15 digits, repr() gives the number that the user typed. The float itself only comes close.
    value = Fraction(repr(float(text)))
    if value < 0:
        raise ValueError
    return value


def main():
    target = argparse.ArgumentParser(add_help=False)
    target.add_argument("host", help="address of the Target")
    target.add_argument("--port", type=int, default=4243, help="default: %(default)s")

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

    compare_parser = commands.add_parser("compare", help="show what got slower between two saved results")
    compare_parser.add_argument("old", type=Path, metavar="OLD", help="result of boot --save before the change")
    compare_parser.add_argument("new", type=Path, metavar="NEW", help="result of boot --save after the change")
    compare_parser.add_argument("--limit-percent", type=limit, default="10", metavar="P", help=LIMIT_HELP)
    compare_parser.add_argument("--limit-ms", type=limit, default="1", metavar="M", help=LIMIT_HELP)
    compare_parser.set_defaults(run=compare_results)

    args = parser.parse_args()
    if args.run is boot and args.save and not args.elf:
        boot_parser.error("--save needs --elf, because addresses differ in each build")
    try:
        return args.run(args) or 0
    except (OSError, ProtocolError, ElfError, ResultFileError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
