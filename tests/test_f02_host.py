"""F02 on the Host side, without Zephyr: message parsing, the ELF reader, and the report."""

import struct
import sys
import unittest

from host_cli import HOST_DIR

sys.path.insert(0, str(HOST_DIR))

from zri.elf import ElfError, function_names  # noqa: E402

FUNC, OBJECT = 2, 1
EXECUTABLE, RELOCATABLE = 2, 1


def elf(*symbols, bits=32, order=1, kind=EXECUTABLE):
    """Return an ELF file with symbols of the form (name, address, type, section index)."""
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
    sections = [
        (0,) * 10,
        (0, 3, 0, 0, header_size, len(names), 0, 0, 1, 0),
        (0, 2, 0, 0, header_size + len(names), len(table), 1, 0, 1, symbol_size),
    ]
    ident = b"\x7fELF" + bytes([bits // 32, order, 1])
    body = struct.pack(
        header, ident, kind, 0, 1, 0, 0, header_size + len(names) + len(table), 0,
        header_size, 0, 0, struct.calcsize(section_format), len(sections), 0,
    )  # fmt: skip
    return body + names + table + b"".join(struct.pack(section_format, *s) for s in sections)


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
