"""F01 on the Host side, without Zephyr: the command (F01-4) and message parsing."""

import signal
import socket
import sys
import unittest

from host_cli import HOST_DIR, finish, run_host, start_host

sys.path.insert(0, str(HOST_DIR))

from zri.protocol import (  # noqa: E402
    Beat,
    Hello,
    ProtocolError,
    UnsupportedProtocol,
    parse_beat,
    parse_hello,
)

HELLO = b'{"type": "hello", "proto": 1, "fw": "0.1.0", "board": "native_sim"}\n'
BEAT_1 = b'{"type": "beat", "seq": 1, "uptime_ms": 1000}\n'
BEAT_2 = b'{"type": "beat", "seq": 2, "uptime_ms": 2000}\n'
BEAT_3 = b'{"type": "beat", "seq": 3, "uptime_ms": 3000}\n'


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.server = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(self.server.close)
        self.server.settimeout(10)
        self.port = self.server.getsockname()[1]

    def serve(self, data, *options):
        """Start the Host and send it data. The connection stays open."""
        host = start_host(self.port, *options)
        self.addCleanup(host.kill)
        client, _ = self.server.accept()
        self.addCleanup(client.close)
        client.sendall(data)
        return host, client

    def assert_reports_error(self, result):
        code, _, err = result
        self.assertEqual(code, 1, err)
        self.assertNotEqual(err, "")
        self.assertNotIn("Traceback", err)

    def test_supported_proto_shows_target_and_beats(self):
        host, _ = self.serve(HELLO + BEAT_1 + BEAT_2 + BEAT_3, "--count", "2")
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("0.1.0", out)
        self.assertIn("native_sim", out)
        self.assertRegex(out, r"beat 1\b.*1000\b")
        self.assertRegex(out, r"beat 2\b.*2000\b")
        self.assertNotIn("beat 3", out)

    def test_f01_4_unsupported_proto_is_an_error(self):
        host, _ = self.serve(HELLO.replace(b'"proto": 1', b'"proto": 2') + BEAT_1, "--count", "1")
        result = finish(host)
        self.assert_reports_error(result)
        self.assertIn("protocol 2", result[2])
        self.assertNotIn("beat", result[1])

    def test_malformed_message_is_an_error(self):
        host, _ = self.serve(HELLO + b"garbage\n")
        self.assert_reports_error(finish(host))

    def test_target_closing_the_connection_is_an_error(self):
        host, client = self.serve(HELLO + BEAT_1)
        client.close()
        self.assert_reports_error(finish(host))

    def test_refused_connection_is_an_error(self):
        self.server.close()
        self.assert_reports_error(run_host(self.port))

    @unittest.skipIf(sys.platform == "win32", "Windows cannot send SIGINT to one process")
    def test_ctrl_c_exits_cleanly(self):
        # A shell starts background jobs with SIGINT ignored, and the Host would inherit that.
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        host, _ = self.serve(HELLO + BEAT_1)
        while "beat 1" not in host.stdout.readline():
            self.assertIsNone(host.poll())
        host.send_signal(signal.SIGINT)
        code, _, err = finish(host)
        self.assertEqual((code, err), (0, ""))


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(parse_hello(HELLO), Hello(fw="0.1.0", board="native_sim"))
        self.assertEqual(parse_beat(BEAT_1), Beat(seq=1, uptime_ms=1000))

    def test_unknown_keys_are_ignored(self):
        self.assertEqual(parse_beat(BEAT_1.replace(b"{", b'{"new": [], ')), Beat(1, 1000))

    def test_unsupported_proto_wins_over_other_differences(self):
        with self.assertRaises(UnsupportedProtocol):
            parse_hello(b'{"type": "hello", "proto": 2}\n')

    def test_malformed_hello(self):
        for line in (
            BEAT_1,
            HELLO.replace(b'"proto": 1, ', b""),
            HELLO.replace(b'"proto": 1', b'"proto": "1"'),
            HELLO.replace(b'"proto": 1', b'"proto": true'),
            HELLO.replace(b'"fw": "0.1.0", ', b""),
            HELLO.replace(b'"0.1.0"', b"1"),
            HELLO.replace(b"native_sim", b"\\u001b[2J"),
        ):
            with self.subTest(line=line):
                with self.assertRaises(ProtocolError) as raised:
                    parse_hello(line)
                self.assertNotIsInstance(raised.exception, UnsupportedProtocol)

    def test_malformed_beat(self):
        for line in (
            HELLO,
            b"\n",
            b"garbage\n",
            b"\xff\n",
            b"[]\n",
            b"[" * 100_000 + b"\n",
            BEAT_1.rstrip(b"\n"),
            BEAT_1.replace(b'"seq": 1, ', b""),
            BEAT_1.replace(b'"seq": 1', b'"seq": "1"'),
            BEAT_1.replace(b'"seq": 1', b'"seq": 1.0'),
            BEAT_1.replace(b'"seq": 1', b'"seq": true'),
            BEAT_1.replace(b"1000", b"null"),
        ):
            with self.subTest(line=line[:80]), self.assertRaises(ProtocolError):
                parse_beat(line)


if __name__ == "__main__":
    unittest.main()
