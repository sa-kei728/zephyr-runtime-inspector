"""Inspects a Zephyr Target over TCP."""

import argparse
import itertools
import socket
import sys

from .protocol import MAX_LINE, ProtocolError, parse_beat, parse_hello


def read_line(stream):
    line = stream.readline(MAX_LINE)
    if not line:
        raise ConnectionError("the Target closed the connection")
    return line


def watch(args):
    with socket.create_connection((args.host, args.port)) as connection, connection.makefile("rb") as stream:
        hello = parse_hello(read_line(stream))
        print(f"firmware {hello.fw} on {hello.board}", flush=True)
        for _ in itertools.count() if args.count is None else range(args.count):
            beat = parse_beat(read_line(stream))
            print(f"beat {beat.seq} at {beat.uptime_ms} ms", flush=True)


def main():
    target = argparse.ArgumentParser(add_help=False)
    target.add_argument("host", help="address of the Target")
    target.add_argument("--port", type=int, default=4243, help="default: %(default)s")

    parser = argparse.ArgumentParser(prog="python3 -m zri", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    watch_parser = commands.add_parser("watch", parents=[target], help="show the beats of the Target")
    watch_parser.add_argument("--count", type=int, metavar="N", help="exit after N beats")
    watch_parser.set_defaults(run=watch)

    args = parser.parse_args()
    try:
        args.run(args)
    except (OSError, ProtocolError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
