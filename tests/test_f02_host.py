"""F02 on the Host side, without Zephyr: message parsing, the ELF reader, and the report."""

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from host_cli import HOST_DIR, FakeTargetTest, Step, finish, run_host, shown_steps

sys.path.insert(0, str(HOST_DIR))

from zri.elf import ElfError, function_names  # noqa: E402
from zri.protocol import (  # noqa: E402
    Beat,
    Boot,
    Init,
    ProtocolError,
    Span,
    parse,
)

BUILD = "0123456789abcdef0123456789abcdef01234567"
OTHER_BUILD = BUILD[::-1]
HELLO = (
    b'{"type": "hello", "proto": 7, "fw": "0.1.0", "board": "qemu_cortex_m3", "zephyr": "4.5.1", '
    b'"trace_buffer": null, "build": "%s"}\n' % BUILD.encode()
)
BEAT = b'{"type": "beat", "seq": 1, "uptime_ms": 1000}\n'
BOOT = {"type": "boot", "hz": 12000000, "records": 5, "lost": 0, "main": 114000, "ready": 234000}
# The 32-bit clock wraps around during step 3, which is the first with a trusted time.
WRAPPING = 2**32 - 6000
INITS = [
    {"type": "init", "level": "PRE_KERNEL_1", "fn": 8373, "dev": "uart@4000c000",
     "start": None, "end": None, "result": 0},
    {"type": "init", "level": "PRE_KERNEL_2", "fn": 8449, "dev": None,
     "start": None, "end": None, "result": 0},
    {"type": "init", "level": "POST_KERNEL", "fn": 8705, "dev": None,
     "start": WRAPPING, "end": 6000, "result": 0},
    {"type": "init", "level": "POST_KERNEL", "fn": 8961, "dev": "spi@40008000",
     "start": 6000, "end": 66000, "result": -5},
    {"type": "init", "level": "APPLICATION", "fn": 9217, "dev": None,
     "start": 66000, "end": 102000, "result": 0},
]  # fmt: skip

FUNC, OBJECT, NO_TYPE = 2, 1, 0
EXECUTABLE, RELOCATABLE = 2, 1


def elf(*symbols, bits=32, order=1, kind=EXECUTABLE, build=BUILD):
    """Return an ELF file with symbols of the form (name, address, type, section index).

    The build ID follows a header of 16 bytes in the section 3, or build is None.
    """
    note_address, note = 0x9000, bytes(16) + bytes.fromhex(build or "")
    if build:
        symbols = (*symbols, ("zri_build_id", note_address + 16, NO_TYPE, 3))
    names, table = b"\0", b""
    for name, address, symbol_type, section in symbols:
        if bits == 32:
            table += struct.pack("<IIIBBH", len(names), address, 4, symbol_type, 0, section)
        else:
            table += struct.pack("<IBBHQQ", len(names), symbol_type, 0, section, address, 4)
        names += name.encode() + b"\0"
    header, section_format, header_size = {
        32: ("<16sHHIIIIIHHHHHH", "<IIIIIIIIII", 52),
        64: ("<16sHHIQQQIHHHHHH", "<IIQQQQIIQQ", 64),
    }[bits]
    symbol_size = struct.calcsize("<IIIBBH" if bits == 32 else "<IBBHQQ")
    note_start = header_size + len(names) + len(table)
    sections = [
        (0,) * 10,
        (0, 3, 0, 0, header_size, len(names), 0, 0, 1, 0),
        (0, 2, 0, 0, header_size + len(names), len(table), 1, 0, 1, symbol_size),
        (0, 1, 2, note_address, note_start, len(note), 0, 0, 4, 0),
    ]
    ident = b"\x7fELF" + bytes([bits // 32, order, 1])
    body = struct.pack(
        header, ident, kind, 0, 1, 0, 0, note_start + len(note), 0,
        header_size, 0, 0, struct.calcsize(section_format), len(sections), 0,
    )  # fmt: skip
    return body + names + table + note + b"".join(struct.pack(section_format, *s) for s in sections)


def line(message, **changes):
    return json.dumps({**message, **changes}).encode() + b"\n"


def boot_messages(inits=INITS, hello=HELLO, **changes):
    return hello + line(BOOT, records=len(inits), **changes) + b"".join(line(i) for i in inits)


class BootCommandTest(FakeTargetTest):
    def boot(self, data, *options):
        """Run the boot command. The Target sends nothing more, but stays connected."""
        host, _ = self.serve(data, "boot", *options)
        code, out, err = finish(host)
        self.assertEqual((code, err), (0, ""))
        return out

    def write_elf(self, data):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "zephyr.elf")
        path.write_bytes(data)
        return path

    def test_steps_in_the_order_they_ran(self):
        out = self.boot(boot_messages())
        self.assertIn("firmware 0.1.0 on qemu_cortex_m3", out)
        self.assertEqual(
            shown_steps(out),
            [
                Step(1, "PRE_KERNEL_1", None, "0x20b5", "uart@4000c000", None),
                Step(2, "PRE_KERNEL_2", None, "0x2101", None, None),
                Step(3, "POST_KERNEL", 1.0, "0x2201", None, None),
                Step(4, "POST_KERNEL", 5.0, "0x2301", "spi@40008000", -5),
                Step(5, "APPLICATION", 3.0, "0x2401", None, None),
            ],
        )

    def test_by_time_puts_the_slowest_first_and_unmeasured_last(self):
        steps = shown_steps(self.boot(boot_messages(), "--by-time"))
        self.assertEqual([step.number for step in steps], [4, 5, 3, 1, 2])

    def test_main_and_ready_are_counted_from_the_first_trusted_time(self):
        out = self.boot(boot_messages())
        self.assertRegex(out, r"main\(\): +10\.000 ms")
        self.assertRegex(out, r"ready: +20\.000 ms")
        self.assertIn("from the start of step 3 (0x2201)", out)
        self.assertIn("not from power-on", out)

    def test_ready_and_main_not_reached(self):
        out = self.boot(boot_messages(main=None, ready=None))
        self.assertRegex(out, r"main\(\): +not reached")
        self.assertRegex(out, r"ready: +zri_app_ready\(\) has not been called")

    def test_no_trusted_time_at_all(self):
        out = self.boot(boot_messages(INITS[:2]))
        self.assertRegex(out, r"main\(\): +not measurable")
        self.assertRegex(out, r"ready: +not measurable")
        self.assertNotIn(" ms", out)

    def test_lost_steps_are_counted(self):
        self.assertIn("3 more", self.boot(boot_messages(lost=3)))
        self.assertNotIn("more", self.boot(boot_messages()))

    def test_names_come_from_the_elf_file(self):
        path = self.write_elf(elf(("uart_init", 8373, FUNC, 1), ("slow_init", 8705, FUNC, 1)))
        out = self.boot(boot_messages(), "--elf", path)
        self.assertEqual(
            [step.function for step in shown_steps(out)],
            ["uart_init", "0x2101", "slow_init", "0x2301", "0x2401"],
        )
        self.assertIn("from the start of step 3 (slow_init)", out)

    def test_steps_that_no_function_starts_with_give_addresses(self):
        # Steps start inside these functions, or just before them.
        path = self.write_elf(elf(("other", 8372, FUNC, 1), ("another", 8706, FUNC, 1)))
        out = self.boot(boot_messages(), "--elf", path)
        self.assertEqual([step.function for step in shown_steps(out)][:3], ["0x20b5", "0x2101", "0x2201"])

    def test_unusable_elf_file_is_an_error(self):
        text = self.write_elf(b"not an ELF file")
        for path in (text, text.parent, text.parent / "missing"):
            with self.subTest(path=path):
                self.assert_reports_error(run_host(self.port, "boot", "--elf", path))

    def test_firmware_without_boot_records_is_an_error(self):
        host, _ = self.serve(HELLO + BEAT, "boot")
        result = finish(host)
        self.assert_reports_error(result)
        self.assertIn("CONFIG_ZRI_BOOT", result[2])

    def test_target_closing_before_the_last_record_is_an_error(self):
        host, client = self.serve(HELLO + line(BOOT) + line(INITS[0]), "boot")
        client.close()
        self.assert_reports_error(finish(host))

    def test_watch_skips_the_boot_records(self):
        host, _ = self.serve(boot_messages() + BEAT, "watch", "--count", "1")
        self.assertEqual(
            finish(host), (0, "firmware 0.1.0 on qemu_cortex_m3\nbeat 1 at 1000 ms\n", "")
        )


class ParseTest(unittest.TestCase):
    def test_messages_from_the_specification(self):
        self.assertEqual(
            parse(
                b'{"type": "boot", "hz": 12000000, "records": 13, "lost": 0, "main": 339419, "ready": null}\n',
                "boot",
            ),
            Boot(hz=12000000, records=13, lost=0, main=339419, ready=None),
        )
        self.assertEqual(
            parse(
                b'{"type": "init", "level": "PRE_KERNEL_1", "fn": 8373, "dev": "uart@4000c000", '
                b'"start": null, "end": null, "result": 0}\n',
                "init",
            ),
            Init(level="PRE_KERNEL_1", fn=8373, dev="uart@4000c000", span=None, result=0),
        )

    def test_beat_follows_the_hello_when_there_are_no_boot_records(self):
        self.assertEqual(parse(BEAT, "boot", "beat"), Beat(seq=1, uptime_ms=1000))

    def test_limits_of_the_values(self):
        top = 2**32 - 1
        parsed = parse(line(BOOT, hz=top, records=0, lost=top, main=0, ready=top), "boot")
        self.assertEqual(parsed, Boot(hz=top, records=0, lost=top, main=0, ready=top))
        init = {**INITS[4], "level": "SMP", "fn": 2**64 - 1, "start": 0, "end": top}
        for result in (-(2**31), 2**31 - 1):
            self.assertEqual(
                parse(line(init, result=result), "init"),
                Init(level="SMP", fn=2**64 - 1, dev=None, span=Span(0, top), result=result),
            )

    def test_malformed_boot(self):
        for changes in (
            {"type": "init"}, {"hz": 0}, {"hz": None}, {"hz": 2**32}, {"hz": 1.5},
            {"records": -1}, {"records": None}, {"records": True}, {"records": 2**32},
            {"lost": -1}, {"lost": "0"}, {"lost": 2**32},
            {"main": -1}, {"main": 2**32}, {"main": "1"}, {"ready": -1}, {"ready": False},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(BOOT, **changes), "boot")

    def test_malformed_init(self):
        for changes in (
            {"type": "boot"}, {"level": "LATE"}, {"level": None}, {"level": 1},
            {"fn": -1}, {"fn": 2**64}, {"fn": None}, {"dev": 1}, {"dev": "\u001b[2J"},
            {"start": None}, {"end": None}, {"start": -1}, {"end": 2**32}, {"end": 1.0},
            {"result": None}, {"result": 2**31}, {"result": -(2**31) - 1},
        ):  # fmt: skip
            with self.subTest(changes), self.assertRaises(ProtocolError):
                parse(line(INITS[4], **changes), "init")

    def test_missing_keys(self):
        for message in (BOOT, INITS[0]):
            for key in message:
                with self.subTest(key), self.assertRaises(ProtocolError):
                    parse(line({k: v for k, v in message.items() if k != key}), message["type"])


class ElfTest(unittest.TestCase):
    def test_functions_are_found_by_their_start_address(self):
        for bits, address in ((32, 0x08049935), (64, 0x5555_0804_9935)):
            with self.subTest(bits=bits):
                data = elf(("uart_init", address, FUNC, 1), ("buffer", 0x2000, OBJECT, 1), bits=bits)
                self.assertEqual(function_names(data), {address: "uart_init"})

    def test_thumb_function_matches_the_pointer_to_it(self):
        # A pointer to a Thumb function has bit 0 set, and so has its symbol.
        self.assertEqual(function_names(elf(("uart_init", 0x20B5, FUNC, 1))), {0x20B5: "uart_init"})

    def test_undefined_functions_do_not_name_address_0(self):
        # A device without an initialization function has the address 0.
        data = elf(("printf", 0, FUNC, 0), ("uart_init", 0x100, FUNC, 1))
        self.assertEqual(function_names(data), {0x100: "uart_init"})

    def test_files_that_cannot_be_used(self):
        good = elf(("uart_init", 0x100, FUNC, 1))
        bad = {
            "text": b"not an ELF file, but longer than the header of one, which has 52 bytes",
            "big endian": elf(("uart_init", 0x100, FUNC, 1), order=2),
            "unknown class": good[:4] + b"\x07" + good[5:],
            "not linked": elf(("uart_init", 0x100, FUNC, 1), kind=RELOCATABLE),
            "stripped": elf(),
            "empty": b"",
            "cut off": good[: len(good) // 2],
        }
        for name, data in bad.items():
            with self.subTest(name), self.assertRaises(ElfError):
                function_names(data)

    def test_damaged_file_never_gives_a_wrong_name(self):
        for bits in (32, 64):
            good = elf(("uart_init", 0x100, FUNC, 1), bits=bits)
            for length in range(len(good)):
                with self.subTest(bits=bits, length=length):
                    try:
                        names = function_names(good[:length])
                    except ElfError:
                        continue
                    self.assertEqual(names, {0x100: "uart_init"})


if __name__ == "__main__":
    unittest.main()
