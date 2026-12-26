"""Finds the names of functions and variables in an ELF file, and tells which build it is from."""

import struct

# The layouts of the fields that are needed, by the class and byte order of the file:
# - header: file type, then offset, entry size, and count of the section headers
# - section header: type, address, offset, size, and index of the linked section
# - symbol: name, address, info, section; or name, info, section, address
LITTLE_32 = b"\1\1"
LITTLE_64 = b"\2\1"
LAYOUTS = {
    LITTLE_32: ("<16xH14xI10xHH", "<4xI4xIIII", "<II4xBxH"),
    LITTLE_64: ("<16xH22xQ10xHH", "<4xI8xQQQI", "<IBxHQ8x"),
}
RELOCATABLE = 1
SYMBOL_TABLE = 2
VARIABLE = 1
FUNCTION = 2
UNDEFINED = 0
ABSOLUTE = 0xFFF1  # a number, such as a setting of Zephyr, and not an address
BUILD_ID = "zri_build_id"  # as in target/src/build_id.ld
BUILD_ID_SIZE = 20


class ElfError(Exception):
    """The file does not give the names."""


class OtherBuild(ElfError):
    """The names in the file are not those of the running firmware."""

    def __init__(self):
        super().__init__(
            "the ELF file is from another build than the running firmware. "
            "Give --elf the file from the build that is running."
        )


def function_names(data: bytes) -> dict[int, str]:
    """Return the names of the functions that start at each address.

    On Arm, the address of a Thumb function has bit 0 set here, as it has in a
    pointer to the function.
    """
    return _names(data, FUNCTION, "function")


def variable_names(data: bytes) -> dict[int, str]:
    """Return the names of the variables that start at each address."""
    return _names(data, VARIABLE, "variable")


def check_build(data: bytes, build: str) -> None:
    """Raise OtherBuild when the file is not from the build with this ID."""
    if build_id(data) != build:
        raise OtherBuild


def build_id(data: bytes) -> str | None:
    """Return the build ID of the firmware in hex, or None when it was built without the agent."""
    return _read(data, _build_id)


def _names(data, kind, description):
    names = _read(
        data,
        lambda _, symbols: {
            address: name
            for name, address, info, section in symbols
            if info & 0xF == kind and section not in (UNDEFINED, ABSOLUTE)
        },
    )
    if not names:
        raise ElfError(f"the ELF file has no {description} symbols")
    return names


def _build_id(data, symbols):
    sections = _sections(data)
    for name, address, _, section in symbols:
        if name == BUILD_ID:
            _, section_address, offset, _, _ = sections[section]
            start = offset + address - section_address
            return data[start : start + BUILD_ID_SIZE].hex()
    return None


def _read(data, find):
    """Return what find() finds in the file and its symbols."""
    if data[:4] != b"\x7fELF":
        raise ElfError("not an ELF file")
    if data[4:6] not in LAYOUTS:
        raise ElfError("not a little endian ELF file of 32 or 64 bits")
    try:
        return find(data, _symbols(data))
    except (struct.error, IndexError, ValueError) as error:
        raise ElfError("the ELF file is damaged") from error


def _sections(data):
    header_layout, section_layout, _ = LAYOUTS[data[4:6]]
    file_type, offset, entry_size, count = struct.unpack_from(header_layout, data)
    if file_type == RELOCATABLE:
        raise ElfError("the ELF file is not linked yet (for native_sim, use zephyr.exe)")
    return [struct.unpack_from(section_layout, data, offset + i * entry_size) for i in range(count)]


def _symbols(data):
    """Give the name, address, info, and section index of each symbol."""
    file_class = data[4:6]
    symbol_layout = LAYOUTS[file_class][2]
    sections = _sections(data)
    for section_type, _, start, size, link in sections:
        if section_type != SYMBOL_TABLE:
            continue
        _, _, strings_start, strings_size, _ = sections[link]
        strings = data[strings_start : strings_start + strings_size]
        for symbol in struct.iter_unpack(symbol_layout, data[start : start + size]):
            if file_class == LITTLE_32:
                name, address, info, defined_in = symbol
            else:
                name, info, defined_in, address = symbol
            yield strings[name : strings.index(b"\0", name)].decode(errors="replace"), address, info, defined_in
