"""Finds the names of functions and variables in an ELF file."""

import struct

# The layouts of the fields that are needed, by the class and byte order of the file:
# - header: file type, then offset, entry size, and count of the section headers
# - section header: type, offset, size, and index of the linked section
# - symbol: name, address, info, section; or name, info, section, address
LITTLE_32 = b"\1\1"
LITTLE_64 = b"\2\1"
LAYOUTS = {
    LITTLE_32: ("<16xH14xI10xHH", "<4xI8xIII", "<II4xBxH"),
    LITTLE_64: ("<16xH22xQ10xHH", "<4xI16xQQI", "<IBxHQ8x"),
}
RELOCATABLE = 1
SYMBOL_TABLE = 2
VARIABLE = 1
FUNCTION = 2
UNDEFINED = 0
ABSOLUTE = 0xFFF1  # a number, such as a setting of Zephyr, and not an address


class ElfError(Exception):
    """The file does not give the names."""


def function_names(data: bytes) -> dict[int, str]:
    """Return the names of the functions that start at each address.

    On Arm, the address of a Thumb function has bit 0 set here, as it has in a
    pointer to the function.
    """
    return _names(data, FUNCTION, "function")


def variable_names(data: bytes) -> dict[int, str]:
    """Return the names of the variables that start at each address."""
    return _names(data, VARIABLE, "variable")


def _names(data, kind, description):
    if data[:4] != b"\x7fELF":
        raise ElfError("not an ELF file")
    if data[4:6] not in LAYOUTS:
        raise ElfError("not a little endian ELF file of 32 or 64 bits")
    try:
        names = _read(data, data[4:6], kind)
    except (struct.error, IndexError, ValueError) as error:
        raise ElfError("the ELF file is damaged") from error
    if not names:
        raise ElfError(f"the ELF file has no {description} symbols")
    return names


def _read(data, file_class, kind):
    header_layout, section_layout, symbol_layout = LAYOUTS[file_class]
    file_type, offset, entry_size, count = struct.unpack_from(header_layout, data)
    if file_type == RELOCATABLE:
        raise ElfError("the ELF file is not linked yet (for native_sim, use zephyr.exe)")
    sections = [
        struct.unpack_from(section_layout, data, offset + i * entry_size) for i in range(count)
    ]
    names = {}
    for section_type, start, size, link in sections:
        if section_type != SYMBOL_TABLE:
            continue
        _, strings_start, strings_size, _ = sections[link]
        strings = data[strings_start : strings_start + strings_size]
        for symbol in struct.iter_unpack(symbol_layout, data[start : start + size]):
            if file_class == LITTLE_32:
                name, address, info, defined_in = symbol
            else:
                name, info, defined_in, address = symbol
            if info & 0xF == kind and defined_in not in (UNDEFINED, ABSOLUTE):
                names[address] = strings[name : strings.index(b"\0", name)].decode(errors="replace")
    return names
