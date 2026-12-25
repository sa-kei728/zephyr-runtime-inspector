"""Stands in for the source tree of Zephyr, and writes CTF data in the format that it describes."""

import struct
import zlib

VERSION = """\
VERSION_MAJOR = 4
VERSION_MINOR = 5
PATCHLEVEL = 1
VERSION_TWEAK = 0
EXTRAVERSION =
"""

METADATA = """\
/* CTF 1.8 */
event {
	name = thread_switched_out;
	id = 0x10;
	fields := struct {
		uint32_t thread_id;
		ctf_bounded_string_t name[20];
	};
};

event {
	name = thread_switched_in;
	id = 0x11;
	fields := struct {
		uint32_t thread_id;
		ctf_bounded_string_t name[20];
	};
};

event {
	name = isr_enter;
	id = 0x1B;
};

event {
	name = isr_exit;
	id = 0x1C;
};

event {
	name = socket_bind_enter;
	id = 0x3B;
	fields := struct {
		uint32_t id;
		ctf_bounded_string_t address[46];
		uint32_t address_length;
		uint16_t port;
	};
};

event {
	name = thread_sched_ready;
	id = 0xEA;
	fields := struct {
		uint32_t thread_id;
		ctf_bounded_string_t name[20];
	};
};
"""

# What the Host uses of the real file, for the events above.
TRACE_VIEWER = '''\
import re
import struct

HDR = struct.Struct("<QH")
FORMATS = {"uint32_t": "I", "uint16_t": "H"}


class EventDef:
    def __init__(self, name, fields):
        self.name = name
        self.keys = [key for _, key, _ in fields]
        self.layout = struct.Struct("<" + "".join(FORMATS.get(kind, f"{n}s") for kind, _, n in fields))
        self.size = self.layout.size


class Event:
    def __init__(self, ts, eid, name, fields):
        self.ts, self.eid, self.name, self.fields = ts, eid, name, fields


class Trace:
    def __init__(self):
        self.events = []


class TraceReader:
    def __init__(self, defs):
        self.defs, self.tr = defs, Trace()

    def feed(self, data):
        while len(data) >= HDR.size:
            ts, eid = HDR.unpack_from(data)
            event = self.defs.get(eid)
            if event is None or len(data) < HDR.size + event.size:
                break
            values = event.layout.unpack_from(data, HDR.size)
            texts = [v.split(b"\\0")[0].decode("ascii", "replace") if type(v) is bytes else v for v in values]
            self.tr.events.append(Event(ts, eid, event.name, dict(zip(event.keys, texts))))
            data = data[HDR.size + event.size :]


def parse_metadata(path):
    with open(path) as file:
        events = re.findall(r"^event \\{(.*?)^\\};", file.read(), re.MULTILINE | re.DOTALL)
    return {
        int(re.search(r"id = (\\w+);", event)[1], 0): EventDef(
            re.search(r"name = (\\w+);", event)[1], re.findall(r"(\\w+_t) (\\w+)(?:\\[(\\d+)\\])?;", event)
        )
        for event in events
    }
'''

CONVERTER = '''\
import sys

import trace_viewer

[data, option, output] = sys.argv[1:]
assert option == "-o"
reader = trace_viewer.TraceReader(trace_viewer.parse_metadata(data.replace("channel0_0", "metadata")))
reader.feed(open(data, "rb").read())
if not reader.tr.events:
    sys.exit("error: no events decoded")
open(output, "w").write(f"{len(reader.tr.events)} events for Perfetto")
'''


def make_tree(root):
    for name, text in {
        "VERSION": VERSION,
        "subsys/tracing/ctf/tsdl/metadata": METADATA,
        "scripts/tracing/trace_viewer.py": TRACE_VIEWER,
        "scripts/tracing/ctf2perfetto.py": CONVERTER,
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def isr(us, event_id):
    return struct.pack("<QH", us * 1000, event_id)


def id_of(name):
    return zlib.crc32(name.encode())


def on_thread(us, event_id, name, thread_id=None):
    """Return an event about a thread. Without an ID, each name has its own."""
    if thread_id is None:
        thread_id = id_of(name)
    return struct.pack("<QHI20s", us * 1000, event_id, thread_id, name.encode())


def bind(us, address, address_size=20):
    return struct.pack(f"<QHI{address_size}sIH", us * 1000, 0x3B, 3, address.encode(), 8, 4243)


def switched_out(us, name, thread_id=None):
    return on_thread(us, 0x10, name, thread_id)


def switched_in(us, name, thread_id=None):
    return on_thread(us, 0x11, name, thread_id)


def ready(us, name, thread_id=None):
    return on_thread(us, 0xEA, name, thread_id)
