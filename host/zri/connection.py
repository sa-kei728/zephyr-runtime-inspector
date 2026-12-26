"""Connects to a Target."""

import contextlib
import errno
import socket
import struct
from collections.abc import Callable

from .protocol import read_messages

DEFAULT_PORT = 4243  # of CONFIG_ZRI_AGENT_TCP_PORT
UNREACHABLE = (errno.EHOSTUNREACH, errno.ENETUNREACH)


@contextlib.contextmanager
def open_target(host: str, port: int, timeout: float, opened: Callable[[socket.socket], None] = lambda _: None):
    """Give the hello of the Target, the messages that follow, and the connection.

    opened() gets the connection before the Target has sent anything.
    """
    try:
        connection = socket.create_connection((host, port), timeout)
    except (OSError, UnicodeError) as error:
        raise ConnectionError(_why_not_connected(error, host, port)) from error
    with connection, connection.makefile("rb") as stream:
        # Leave with a reset (linger for 0 seconds). When the Target is still sending at a normal close,
        # the TCP of Zephyr v4.5.1 keeps the connection for about 20 seconds, and it has only a few.
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        opened(connection)
        messages = read_messages(stream)
        try:
            hello, _ = next(messages)
            yield hello, messages, connection
        except TimeoutError as error:
            raise TimeoutError(
                f"the Target has sent nothing for {connection.gettimeout():g} s. It may have stopped, lost its "
                "connection, or be busy with another Host, such as zri serve. If its beats are further apart, "
                "raise --timeout."
            ) from error


def _why_not_connected(error, host, port):
    """Say what is wrong and what to check, as far as the kind of the error tells."""
    if isinstance(error, ConnectionRefusedError):
        return (
            f"{host} refused the connection to port {port}. Check that the firmware is running, that it was built "
            f"with CONFIG_ZRI_AGENT=y, and that the port (--port) is its CONFIG_ZRI_AGENT_TCP_PORT. ({error})"
        )
    if isinstance(error, (socket.gaierror, UnicodeError)):  # UnicodeError: a part of the name is empty or too long
        return f"there is no address for the name {host!r}. Check it for typing errors. ({error})"
    if isinstance(error, TimeoutError) or error.errno in UNREACHABLE:
        return (
            f"no answer from {host}. Check its power and network cable, its IP address, that this computer is in the "
            f"same network, and the firewall. ({error})"
        )
    return str(error)


def request_trace(connection: socket.socket, ms: int, timeout: float) -> None:
    """Ask the Target to record for this time. It is silent until it sends the trace."""
    connection.sendall(f"trace {ms}\n".encode())
    connection.settimeout(ms / 1000 + timeout)
