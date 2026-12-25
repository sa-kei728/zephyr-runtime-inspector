"""Inspects a Zephyr Target over TCP."""

import argparse
import contextlib
import itertools
import socket
import sys
from pathlib import Path

from .boot import report
from .elf import ElfError, function_names
from .protocol import MAX_LINE, Boot, ProtocolError, parse_beat, parse_boot_or_beat, parse_hello, parse_init


def read_line(stream):
    line = stream.readline(MAX_LINE)
    if not line:
        raise ConnectionError("the Target closed the connection")
    return line


@contextlib.contextmanager
def connect(args):
    """Show what the Target is, and give the stream of the messages that follow."""
    with socket.create_connection((args.host, args.port)) as connection, connection.makefile("rb") as stream:
        hello = parse_hello(read_line(stream))
        print(f"firmware {hello.fw} on {hello.board}", flush=True)
        yield stream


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
    with connect(args) as stream:
        for _, beat in zip(numbers, read_beats(stream)):
            print(f"beat {beat.seq} at {beat.uptime_ms} ms", flush=True)


def boot(args):
    names = function_names(args.elf.read_bytes()) if args.elf else {}
    with connect(args) as stream:
        records = parse_boot_or_beat(read_line(stream))
        if not isinstance(records, Boot):
            sys.exit("error: the firmware has no boot records. Build it with CONFIG_ZRI_BOOT=y.")
        inits = read_inits(stream, records)
    print(report(records, inits, names, args.by_time))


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
    boot_parser.set_defaults(run=boot)

    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ProtocolError, ElfError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
