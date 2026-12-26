"""Keeps one connection to a Target, and what the Target has reported, for any number of readers."""

import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from .connection import open_target, request_trace
from .elf import ElfError, check_build, function_names, variable_names
from .history import History, Origin, has_restarted, metric_values, thread_values
from .measurement import Measurement, from_messages
from .metrics import Look, compare_looks
from .protocol import Beat, Boot, Hello, Metrics, ProtocolError, Threads, Trace
from .threads import Sample, compare_samples
from .zephyr_tree import SAVED_FOR_PERFETTO, ZephyrTree, ZephyrTreeError

RETRY_S = 1
MOST_GAPS = 100


@dataclass(frozen=True)
class Names:
    """The names in the firmware file, by address."""

    functions: dict[int, str]
    variables: dict[int, str]


NO_NAMES = Names({}, {})


def read_names(elf: Path, build: str | None = None) -> Names:
    """Read the file. It must be from the build with this ID, unless the ID is None."""
    data = elf.read_bytes()
    names = Names(function_names(data), variable_names(data))
    if build is not None:
        check_build(data, build)
    return names


@dataclass(frozen=True)
class Reports:
    """What the Target has sent on one connection."""

    hello: Hello
    names: Names
    time: datetime  # of the last message
    boot: Measurement | None = None
    beat: Beat | None = None
    # The last two looks. Before the first, there is an empty one.
    threads: tuple[Sample, Sample] | None = None
    metrics: tuple[Look, Look] | None = None
    # When the later look came. Another message may have come after it.
    threads_time: datetime | None = None
    metrics_time: datetime | None = None


@dataclass(frozen=True)
class Gap:
    """A time without data."""

    start: datetime
    end: datetime | None = None  # None: not over yet
    restarted: bool | None = None  # whether the Target has started again meanwhile. None: not known yet


@dataclass(frozen=True)
class Recording:
    """A trace, from the request on."""

    state: str  # requested, recording, converting, ready, or failed
    ms: int
    lost: int = 0
    events: int = 0
    data: bytes = b""  # for Perfetto
    error: str | None = None

    @property
    def is_going_on(self) -> bool:
        return self.state in ("requested", "recording", "converting")


@dataclass(frozen=True)
class Snapshot:
    is_connected: bool = False
    error: str | None = None  # why there is no connection
    elf_error: str | None = None
    reports: Reports | None = None  # of the last connection, also after it has ended
    gaps: tuple[Gap, ...] = ()
    recording: Recording | None = None


class CannotRecord(Exception):
    """There is no recording at this time."""


class Backend:
    """Only run() talks to the Target. The other threads read snapshots, which never change."""

    def __init__(self, host: str, port: int, timeout: float, elf: Path | None, zephyr: ZephyrTree | None,
                 history: History | None = None):  # fmt: skip
        self.address = f"{host}:{port}"
        self._target = host, port, timeout
        self._timeout = timeout
        self._elf = elf
        self._zephyr = zephyr
        self.history = history
        self._lock = threading.Lock()
        self._snapshot = Snapshot()
        self._last_beat = None  # of any connection, with the time.monotonic() when it came

    @property
    def snapshot(self) -> Snapshot:
        return self._snapshot

    def _update(self, change: Callable[[Snapshot], Snapshot]):
        with self._lock:
            self._snapshot = change(self._snapshot)

    def run(self) -> None:
        """Stay connected to the Target. Never returns."""
        while True:
            try:
                with open_target(*self._target) as (hello, messages, connection):
                    self._connected(hello)
                    for message, records in messages:
                        self._received(message, records, connection)
                        self._send_request(connection)
            except (OSError, ProtocolError) as error:
                self._disconnected(str(error))
            time.sleep(RETRY_S)

    def _connected(self, hello):
        names, elf_error = NO_NAMES, None
        if self._elf:
            try:
                names = read_names(self._elf, hello.build)  # the firmware may be a new one
            except (OSError, ElfError) as error:
                elf_error = str(error)
        now = _now()

        def change(snapshot):
            gaps = snapshot.gaps
            if gaps and gaps[-1].end is None:
                gaps = (*gaps[:-1], replace(gaps[-1], end=now))
            return replace(
                snapshot, is_connected=True, error=None, elf_error=elf_error, gaps=gaps,
                reports=Reports(hello, names, now),
            )  # fmt: skip

        self._update(change)
        if self.history:
            self.history.connected(Origin(self.address, hello))
        print(f"connected to firmware {hello.fw} on {hello.board}", flush=True)

    def _disconnected(self, error):
        before = self._snapshot

        def change(snapshot):
            gaps, recording = snapshot.gaps, snapshot.recording
            if snapshot.is_connected:
                gaps = (*gaps, Gap(snapshot.reports.time))[-MOST_GAPS:]
            if recording and recording.state in ("requested", "recording"):
                recording = replace(recording, state="failed", error=error)
            return replace(snapshot, is_connected=False, error=error, gaps=gaps, recording=recording)

        self._update(change)
        if before.is_connected or before.error != error:
            print(f"not connected: {error}", flush=True)

    def _received(self, message, records, connection):
        now = _now()
        if isinstance(message, Boot):
            reports = self._snapshot.reports
            boot = from_messages(
                now.replace(microsecond=0), reports.hello, message, records, reports.names.functions
            )
            self._report(time=now, boot=boot)
        elif isinstance(message, Threads):
            looks = _last_two(self._snapshot.reports.threads, (message, records))
            self._report(time=now, threads=looks, threads_time=now)
            if self.history:
                self.history.add("threads", now, thread_values(compare_samples(*looks)))
        elif isinstance(message, Metrics):
            looks = _last_two(self._snapshot.reports.metrics, (message, records))
            self._report(time=now, metrics=looks, metrics_time=now)
            if self.history:
                report = compare_looks(*looks, self._snapshot.reports.names.variables)
                self.history.add("metrics", now, metric_values(report))
        elif isinstance(message, Beat):
            restarted = False
            if self._snapshot.reports.beat is None:
                restarted = self._judge_gap(message)
            self._last_beat = message.uptime_ms, time.monotonic()
            self._report(time=now, beat=message)
            if self.history:
                self.history.save(now, message.uptime_ms, restarted)
        elif isinstance(message, Trace):
            recording = self._snapshot.recording
            if recording is None or recording.state != "recording":
                raise ProtocolError("the Target sent a trace that nobody asked for")
            self._report(time=now)
            if self.history:
                self.history.interrupted("recording")
            connection.settimeout(self._timeout)
            self._convert(message, records)

    def _report(self, **changes):
        self._update(lambda snapshot: replace(snapshot, reports=replace(snapshot.reports, **changes)))

    def _judge_gap(self, beat):
        """Find out from the first beat of a connection whether the Target has started again.

        Return None when there was no beat before.
        """
        if not self._last_beat:
            return None
        uptime, came = self._last_beat
        restarted = has_restarted(uptime / 1000, time.monotonic() - came, beat.uptime_ms / 1000)
        self._update(
            lambda snapshot: replace(
                snapshot, gaps=(*snapshot.gaps[:-1], replace(snapshot.gaps[-1], restarted=restarted))
            )
        )
        return restarted

    def why_not_record(self, snapshot: Snapshot) -> str | None:
        """Return why a trace cannot be recorded now, or None when it can."""
        if self._zephyr is None:
            return "start zri serve with --zephyr, or with ZEPHYR_BASE set, to record a trace"
        if not snapshot.is_connected:
            return "there is no connection to the Target"
        try:
            self._zephyr.check_version(snapshot.reports.hello.zephyr)
        except ZephyrTreeError as error:
            return str(error)
        if snapshot.recording and snapshot.recording.is_going_on:
            return "another trace is not finished yet"
        return None

    def record(self, ms: int) -> None:
        """Ask for a trace. The request goes out after the next message of the Target."""

        def change(snapshot):
            if reason := self.why_not_record(snapshot):
                raise CannotRecord(reason)
            return replace(snapshot, recording=Recording("requested", ms))

        self._update(change)

    def _send_request(self, connection):
        recording = self._snapshot.recording
        if recording and recording.state == "requested":
            self._update_recording(state="recording")
            request_trace(connection, recording.ms, self._timeout)

    def _update_recording(self, **changes):
        self._update(lambda snapshot: replace(snapshot, recording=replace(snapshot.recording, **changes)))

    def _convert(self, trace, data):
        """Convert the trace in another thread, because the Target goes on sending."""
        self._update_recording(state="converting", lost=trace.lost)

        def convert():
            try:
                with tempfile.TemporaryDirectory() as parent:
                    folder = Path(parent, "trace")
                    self._zephyr.save(folder, data, trace.address)
                    events = self._zephyr.decode(folder)
                    self._zephyr.convert(folder)
                    converted = (folder / SAVED_FOR_PERFETTO).read_bytes()
            except (OSError, ZephyrTreeError) as error:
                self._update_recording(state="failed", error=str(error))
            else:
                self._update_recording(state="ready", events=len(events), data=converted)

        threading.Thread(target=convert, daemon=True).start()


def _last_two(looks, new):
    return (looks[1] if looks else (new[0], []), new)


def _now():
    return datetime.now(timezone.utc)
