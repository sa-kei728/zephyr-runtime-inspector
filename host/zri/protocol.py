"""Messages from the Target, one JSON object per line.

Everything received from the network is checked here.
"""

import json
from dataclasses import dataclass

PROTO = 1
MAX_LINE = 4096


class ProtocolError(Exception):
    """The Target sent something that is not the expected message."""


class UnsupportedProtocol(ProtocolError):
    """The Target speaks a protocol version that this Host does not know."""


@dataclass(frozen=True)
class Hello:
    fw: str
    board: str


@dataclass(frozen=True)
class Beat:
    seq: int
    uptime_ms: int


def parse_hello(line: bytes) -> Hello:
    message = _message(line, "hello")
    proto = _field(message, "proto", int)
    if proto != PROTO:
        raise UnsupportedProtocol(f"the Target uses protocol {proto}, but this Host supports only {PROTO}")
    return Hello(fw=_field(message, "fw", str), board=_field(message, "board", str))


def parse_beat(line: bytes) -> Beat:
    message = _message(line, "beat")
    return Beat(seq=_field(message, "seq", int), uptime_ms=_field(message, "uptime_ms", int))


def _message(line, kind):
    if not line.endswith(b"\n"):
        raise ProtocolError(f"message is cut off or longer than {MAX_LINE} bytes")
    try:
        message = json.loads(line)
    except (ValueError, RecursionError) as error:
        raise ProtocolError(f"message is not JSON: {line[:80]!r}") from error
    if not isinstance(message, dict) or message.get("type") != kind:
        raise ProtocolError(f"expected a {kind} message, got {line[:80]!r}")
    return message


def _field(message, key, kind):
    value = message.get(key)
    # type() and not isinstance(), because True is an int in Python.
    if type(value) is not kind:
        raise ProtocolError(f"{key} must be {kind.__name__}, got {value!r}")
    if kind is str and not value.isprintable():
        raise ProtocolError(f"{key} has control characters: {value!r}")
    return value
