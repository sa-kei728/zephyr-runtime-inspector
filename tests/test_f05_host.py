"""F05 on the Host side, without Zephyr: message parsing."""

import sys
import unittest

from host_cli import HOST_DIR
from test_f02_host import line

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import Hello, ProtocolError, parse  # noqa: E402

HELLO = {"type": "hello", "proto": 5, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1",
         "trace_buffer": 16384}  # fmt: skip
LARGEST_BUFFER = 64 * 1024 * 1024


class ParseTest(unittest.TestCase):
    def test_hello_from_the_specification(self):
        self.assertEqual(
            parse(
                b'{"type": "hello", "proto": 5, "fw": "0.1.0", "board": "qemu_x86", "zephyr": "4.5.1", '
                b'"trace_buffer": 16384}\n',
                "hello",
            ),
            Hello(fw="0.1.0", board="qemu_x86", zephyr="4.5.1", trace_buffer=16384),
        )

    def test_limits_of_the_buffer(self):
        for size in (1, LARGEST_BUFFER):
            self.assertEqual(parse(line(HELLO, trace_buffer=size), "hello").trace_buffer, size)
        for size in (0, -1, LARGEST_BUFFER + 1, "1", 1.0, True):
            with self.subTest(size), self.assertRaises(ProtocolError):
                parse(line(HELLO, trace_buffer=size), "hello")

    def test_hello_without_the_buffer(self):
        with self.assertRaises(ProtocolError):
            parse(line({k: v for k, v in HELLO.items() if k != "trace_buffer"}), "hello")


if __name__ == "__main__":
    unittest.main()
