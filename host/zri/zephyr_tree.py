"""Decodes and converts a trace with the source tree of Zephyr, because the format changes with its version."""

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

METADATA = "subsys/tracing/ctf/tsdl/metadata"
DECODER = "scripts/tracing/trace_viewer.py"
CONVERTER = "scripts/tracing/ctf2perfetto.py"

# The files of a saved trace. The converter looks for the metadata next to the data.
SAVED_DATA = "channel0_0"
SAVED_METADATA = "metadata"
SAVED_FOR_PERFETTO = "trace.json"


class ZephyrTreeError(Exception):
    """The folder is not the right Zephyr, or the trace does not fit it."""


class Event(NamedTuple):
    time: int  # in ns
    name: str
    fields: dict[str, int | str]


class ZephyrTree:
    def __init__(self, root: Path):
        self.root = root
        self.version = _read_version(root)

    def check_version(self, expected: str) -> None:
        if self.version != expected:
            raise ZephyrTreeError(
                f"the firmware was built with Zephyr {expected}, but {self.root} is Zephyr {self.version}"
            )

    def save(self, folder: Path, data: bytes, address_size: int) -> None:
        """Write the trace into a new folder, with a description of its format."""
        metadata = (self.root / METADATA).read_text(encoding="utf-8")
        # Zephyr v4.5.1 always describes addresses of 46 bytes, but writes 20 in a build without IPv6.
        metadata = re.sub(r"(ctf_bounded_string_t\s+address)\[\d+\]", rf"\1[{address_size}]", metadata)
        folder.mkdir(parents=True)
        (folder / SAVED_DATA).write_bytes(data)
        (folder / SAVED_METADATA).write_text(metadata, encoding="utf-8", newline="\n")

    def decode(self, folder: Path) -> list[Event]:
        data = (folder / SAVED_DATA).read_bytes()
        path = self.root / DECODER
        try:
            decoder = _load(path)
            layouts = decoder.parse_metadata(folder / SAVED_METADATA)
            reader = decoder.TraceReader(layouts)
            reader.feed(data)
            events = reader.tr.events
            decoded = sum(decoder.HDR.size + layouts[event.eid].size for event in events)
        except (AttributeError, ImportError) as error:
            raise ZephyrTreeError(f"cannot decode a trace with {path}: {error}") from error
        if not events or decoded != len(data):
            raise ZephyrTreeError(f"only {decoded} of the {len(data)} bytes of the trace can be decoded")
        return [Event(event.ts, event.name, _printable(event.fields)) for event in events]

    def convert(self, folder: Path) -> None:
        """Write the file for Perfetto next to the data."""
        folder = folder.resolve()  # does not look like an option
        command = [sys.executable, self.root / CONVERTER, folder / SAVED_DATA, "-o", folder / SAVED_FOR_PERFETTO]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            *_, reason = result.stderr.strip().split("\n")
            raise ZephyrTreeError(f"cannot convert the trace for Perfetto: {reason}")


def _read_version(root):
    """Return the version in the form that the firmware reports."""
    try:
        values = dict(re.findall(r"^(\w+) *= *(\S*)", (root / "VERSION").read_text(encoding="utf-8"), re.MULTILINE))
        version = ".".join(values[key] for key in ("VERSION_MAJOR", "VERSION_MINOR", "PATCHLEVEL"))
    except (OSError, ValueError, KeyError) as error:
        raise ZephyrTreeError(f"{root} is not the source tree of Zephyr: it has no usable VERSION file") from error
    suffix = values.get("EXTRAVERSION")
    return f"{version}-{suffix}" if suffix else version


def _load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _printable(fields):
    """Names come from the Target, and the user sees them on a terminal."""
    return {
        key: "".join(c if c.isprintable() else "?" for c in value) if isinstance(value, str) else value
        for key, value in fields.items()
    }
