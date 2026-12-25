"""Messages from the Target, one JSON object per line.

Everything received from the network is checked here.
"""

import json
from dataclasses import dataclass

PROTO = 3
MAX_LINE = 4096

INIT_LEVELS = ("EARLY", "PRE_KERNEL_1", "PRE_KERNEL_2", "POST_KERNEL", "APPLICATION", "SMP")
UINT32 = range(2**32)
HZ = range(1, 2**32)
INT32 = range(-(2**31), 2**31)
ADDRESS = range(2**64)


class ProtocolError(Exception):
    """The Target sent something that is not the expected message."""


class UnsupportedProtocol(ProtocolError):
    """The Target speaks a protocol version that this Host does not know."""


@dataclass(frozen=True)
class Hello:
    fw: str
    board: str
    zephyr: str


@dataclass(frozen=True)
class Beat:
    seq: int
    uptime_ms: int


@dataclass(frozen=True)
class Boot:
    """What the Target recorded while booting. As many Init messages follow as there are records."""

    hz: int
    records: int
    lost: int
    main: int | None  # None: not reached yet
    ready: int | None  # None: zri_app_ready() has not been called


@dataclass(frozen=True)
class Span:
    """Values of the Target's 32-bit cycle counter."""

    start: int
    end: int


@dataclass(frozen=True)
class Init:
    level: str
    fn: int
    dev: str | None
    span: Span | None  # None: the times cannot be trusted
    result: int


def parse_hello(line: bytes) -> Hello:
    message = _message(line, "hello")
    proto = field(message, "proto", int)
    if proto != PROTO:
        raise UnsupportedProtocol(f"the Target uses protocol {proto}, but this Host supports only {PROTO}")
    return Hello(
        fw=field(message, "fw", str),
        board=field(message, "board", str),
        zephyr=field(message, "zephyr", str),
    )


def parse_beat(line: bytes) -> Beat:
    return _beat(_message(line, "beat"))


def parse_boot_or_beat(line: bytes) -> Boot | Beat:
    """Parse what follows the hello. A Target without boot records goes on with its beats."""
    message = _message(line, "boot", "beat")
    if message["type"] == "beat":
        return _beat(message)
    return Boot(
        hz=number(message, "hz", HZ),
        records=number(message, "records", UINT32),
        lost=number(message, "lost", UINT32),
        main=or_none(number, message, "main", UINT32),
        ready=or_none(number, message, "ready", UINT32),
    )


def parse_init(line: bytes) -> Init:
    message = _message(line, "init")
    return Init(
        level=init_level(message),
        fn=number(message, "fn", ADDRESS),
        dev=or_none(field, message, "dev", str),
        span=span(message),
        result=number(message, "result", INT32),
    )


def init_level(message):
    level = field(message, "level", str)
    if level not in INIT_LEVELS:
        raise ProtocolError(f"unknown initialization level: {level!r}")
    return level


def span(message):
    start = or_none(number, message, "start", UINT32)
    end = or_none(number, message, "end", UINT32)
    if (start is None) != (end is None):
        raise ProtocolError(f"only one of start and end is null: {start}, {end}")
    return None if start is None else Span(start, end)


def _beat(message):
    return Beat(seq=field(message, "seq", int), uptime_ms=field(message, "uptime_ms", int))


def _message(line, *kinds):
    if not line.endswith(b"\n"):
        raise ProtocolError(f"message is cut off or longer than {MAX_LINE} bytes")
    try:
        message = json.loads(line)
    except (ValueError, RecursionError) as error:
        raise ProtocolError(f"message is not JSON: {line[:80]!r}") from error
    if not isinstance(message, dict) or message.get("type") not in kinds:
        raise ProtocolError(f"expected a message of type {' or '.join(kinds)}, got {line[:80]!r}")
    return message


def field(message, key, kind):
    value = message.get(key)
    # type() and not isinstance(), because True is an int in Python.
    if type(value) is not kind:
        raise ProtocolError(f"{key} must be {kind.__name__}, got {value!r}")
    if kind is str and not value.isprintable():
        raise ProtocolError(f"{key} has control characters: {value!r}")
    return value


def number(message, key, allowed):
    value = field(message, key, int)
    if value not in allowed:
        raise ProtocolError(f"{key} is out of range: {value}")
    return value


def or_none(parse, message, key, expected):
    if key in message and message[key] is None:
        return None
    return parse(message, key, expected)
