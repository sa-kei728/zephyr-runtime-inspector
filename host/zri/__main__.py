"""Shows the firmware version, the board, and the beats of a Target."""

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


def show(host, port, count):
    with socket.create_connection((host, port)) as connection, connection.makefile("rb") as stream:
        hello = parse_hello(read_line(stream))
        print(f"firmware {hello.fw} on {hello.board}", flush=True)
        for _ in itertools.count() if count is None else range(count):
            beat = parse_beat(read_line(stream))
            print(f"beat {beat.seq} at {beat.uptime_ms} ms", flush=True)


def main():
    parser = argparse.ArgumentParser(prog="python3 -m zri", description=__doc__)
    parser.add_argument("host", help="address of the Target")
    parser.add_argument("--port", type=int, default=4243, help="default: %(default)s")
    parser.add_argument("--count", type=int, metavar="N", help="exit after N beats")
    args = parser.parse_args()
    try:
        show(args.host, args.port, args.count)
    except (OSError, ProtocolError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
