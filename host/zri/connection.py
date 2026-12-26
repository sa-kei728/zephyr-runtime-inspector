"""Connects to a Target."""

import contextlib
import socket
import struct

from .protocol import read_messages


@contextlib.contextmanager
def open_target(host: str, port: int, timeout: float):
    """Give the hello of the Target, the messages that follow, and the connection."""
    try:
        connection = socket.create_connection((host, port), timeout)
    except TimeoutError as error:
        raise TimeoutError(f"no connection to the Target within {timeout:g} s") from error
    with connection, connection.makefile("rb") as stream:
        # Leave with a reset (linger for 0 seconds). When the Target is still sending at a normal close,
        # the TCP of Zephyr v4.5.1 keeps the connection for about 20 seconds, and it has only a few.
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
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


def request_trace(connection: socket.socket, ms: int, timeout: float) -> None:
    """Ask the Target to record for this time. It is silent until it sends the trace."""
    connection.sendall(f"trace {ms}\n".encode())
    connection.settimeout(ms / 1000 + timeout)
