"""Answers the requests of the web page with what the backend knows. The answers are ready to become JSON."""

import contextlib
import json
import re
from collections.abc import Mapping
from datetime import datetime, timezone
from fractions import Fraction
from http import HTTPStatus

from .backend import Backend, CannotRecord, Reports, Snapshot
from .compare import Limits, compare, limit, warnings
from .connection import DEFAULT_PORT
from .history import HistoryError, Name, reading
from .measurement import Measurement
from .metrics import NEEDS, Group, Load, compare_looks
from .result_file import ResultFileError, from_json, to_json
from .threads import compare_samples

LONGEST_TRACE_MS = 600_000
MOST_POINTS = 5000
HOST = re.compile(r"[^\s:/\x00-\x1f\x7f]{1,253}")
SQLITE_INT = range(2**63)
TRACE_OPTION = "CONFIG_ZRI_TRACE=y"


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, reason: str):
        super().__init__(reason)
        self.status = status


def target(backend: Backend) -> dict:
    now = backend.snapshot
    reports = now.reports
    return {
        "address": now.address,
        "state": _state(now),
        "error": now.error,
        "elf_error": now.elf_error,
        "firmware": reports and {
            "fw": reports.hello.fw,
            "board": reports.hello.board,
            "zephyr": reports.hello.zephyr,
            "can_trace": reports.hello.trace_buffer is not None,
        },
        "updated": reports and reports.time.isoformat(),
        "uptime_ms": reports.beat.uptime_ms if reports and reports.beat else None,
        "gaps": [
            {"start": gap.start.isoformat(), "end": gap.end and gap.end.isoformat(), "restarted": gap.restarted}
            for gap in now.gaps
        ],
    }  # fmt: skip


def choose_target(backend: Backend, request: object) -> dict:
    request = _object(request)
    host, port = request.get("host"), request.get("port", DEFAULT_PORT)
    if not isinstance(host, str) or not HOST.fullmatch(host):
        raise ApiError(HTTPStatus.BAD_REQUEST, "host must be a name or an IPv4 address, without the port")
    if type(port) is not int or port not in range(1, 2**16):
        raise ApiError(HTTPStatus.BAD_REQUEST, "port must be a whole number from 1 to 65535")
    backend.choose(host, port)
    return target(backend)


def boot(backend: Backend) -> dict:
    reports, measurement = _reported(backend.snapshot, "boot", "CONFIG_ZRI_BOOT=y")
    return {
        **_origin(measurement),
        "lost": measurement.lost,
        "main_ms": _number(measurement.reached_ms(measurement.main)),
        "ready_ms": _number(measurement.reached_ms(measurement.ready)),
        "counted_from_step": None if measurement.origin is None else measurement.origin + 1,
        "steps": [_step(measurement, step) for step in measurement.steps],
        # Without the names, results of two builds cannot be compared.
        "result": json.loads(to_json(measurement)) if reports.names.functions else None,
    }


def threads(backend: Backend) -> dict:
    reports, looks = _reported(backend.snapshot, "threads", "CONFIG_ZRI_THREADS=y")
    return {
        "updated": reports.threads_time.isoformat(),
        "lost": looks[1][0].lost,
        "threads": [
            {
                "id": hex(row.thread.id),
                "name": row.name,
                "priority": row.thread.prio,
                "cpu_percent": _number(row.cpu),
                "stack_size": row.thread.stack,
                "stack_used": row.thread.used,
            }
            for row in compare_samples(*looks)
        ],
    }


def metrics(backend: Backend) -> dict:
    reports, looks = _reported(backend.snapshot, "metrics", "CONFIG_ZRI_METRICS=y")
    report = compare_looks(*looks, reports.names.variables)
    return {
        "updated": reports.metrics_time.isoformat(),
        "lost_slabs": report.lost_slabs,
        "heaps_full": report.heaps_full,
        "sources": {
            source: {
                "collected": source in report.items,
                "needs": None if source in report.items else need,
                "items": [_metric(item) for item in report.items.get(source, [])],
            }
            for source, need in NEEDS.items()
        },
    }


def trace(backend: Backend) -> dict:
    now = backend.snapshot
    recording = now.recording
    reason = _lacks(TRACE_OPTION) if _cannot_trace(now) else backend.why_not_record(now)
    if recording is None:
        return {"state": "none", "cannot_start": reason}
    return {
        "state": recording.state,
        "cannot_start": reason,
        "ms": recording.ms,
        "events": recording.events,
        "lost": recording.lost,
        "error": recording.error,
    }


def trace_file(backend: Backend) -> bytes:
    recording = backend.snapshot.recording
    if recording is None or recording.state != "ready":
        raise ApiError(HTTPStatus.NOT_FOUND, "there is no finished trace")
    return recording.data


def start_trace(backend: Backend, request: object) -> dict:
    ms = _object(request).get("ms")
    if type(ms) is not int or ms not in range(1, LONGEST_TRACE_MS + 1):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"ms must be a whole number from 1 to {LONGEST_TRACE_MS}")
    if _cannot_trace(backend.snapshot):
        raise ApiError(HTTPStatus.NOT_FOUND, _lacks(TRACE_OPTION))
    try:
        backend.record(ms)
    except CannotRecord as error:
        raise ApiError(HTTPStatus.CONFLICT, str(error)) from error
    return trace(backend)


def compare_results(backend: Backend, request: object) -> dict:
    request = _object(request)
    results = {}
    for key in ("old", "new"):
        try:
            results[key] = from_json(json.dumps(request.get(key)).encode())
        except ResultFileError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, f"{key}: {error}") from error
    old, new = results["old"], results["new"]
    comparison = compare(old, new, Limits(_limit(request, "limit_percent", 10), _limit(request, "limit_ms", 1)))

    def change(of):
        return {
            "name": of.name,
            "old_ms": _number(of.old),
            "new_ms": _number(of.new),
            "increase_ms": _number(of.increase),
            "slower": of.is_slower(comparison.limits),
        }

    return {
        "old": _origin(old),
        "new": _origin(new),
        "warnings": warnings(old, new),
        "worse": comparison.is_worse,
        "no_longer_ready": comparison.no_longer_ready,
        "reached": [change(of) for of in comparison.reached],
        "changed": [change(of) for of in comparison.changed],
        "not_comparable": [change(of) for of in comparison.not_comparable],
        "same_time": comparison.same_time,
        "added": [_step(new, step) for step in comparison.added],
        "removed": [_step(old, step) for step in comparison.removed],
        "results": [
            {"name": after.name, "old": before.result, "new": after.result} for before, after in comparison.results
        ],
    }


def history(backend: Backend, query: Mapping[str, str]) -> dict:
    kept = _history(backend)
    with _read_history(kept) as reader:
        runs = reader.runs()
    return {
        "file": str(kept.file),
        "size_bytes": kept.size,
        "limit_bytes": kept.limit,
        "error": kept.error,
        "runs": [_run(kept, run) for run in runs],
    }


def history_run(backend: Backend, query: Mapping[str, str]) -> dict:
    kept = _history(backend)
    with _read_history(kept) as reader:
        details = reader.details(_whole_number(query, "run"))
    if details is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "there is no such run. It may have been deleted for newer ones")
    return {
        **_run(kept, details.run),
        "interval_ms": details.interval_ms,
        "gaps": [
            {"start": _iso(gap.start_ms), "end": _iso(gap.end_ms), "reason": gap.reason} for gap in details.gaps
        ],
        "values": [name._asdict() for name in details.names],
    }


def history_points(backend: Backend, query: Mapping[str, str]) -> dict:
    kept = _history(backend)
    try:
        name = Name(*(query[field] for field in Name._fields))
    except KeyError as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{error.args[0]} is missing") from error
    show = query.get("show", "value")
    if show not in ("value", "change"):
        raise ApiError(HTTPStatus.BAD_REQUEST, "show must be value or change")
    start, end = _whole_number(query, "from_ms"), _whole_number(query, "to_ms")
    most = _whole_number(query, "points", 500)
    if start > end or most not in range(1, MOST_POINTS + 1):
        raise ApiError(HTTPStatus.BAD_REQUEST, f"from_ms must be before to_ms, and points from 1 to {MOST_POINTS}")
    with _read_history(kept) as reader:
        points = reader.points(_whole_number(query, "run"), name, show == "change", start, end, most)
    return {
        "points": [
            {
                "time_ms": p.time_ms,
                "average": p.average,
                "low": p.low,
                "high": p.high,
                "starts_segment": p.starts_segment,
            }
            for p in points
        ]
    }


def _history(backend):
    if backend.history is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "zri serve runs with --no-history")
    return backend.history


@contextlib.contextmanager
def _read_history(kept):
    try:
        with reading(kept.file) as reader:
            yield reader
    except HistoryError as error:
        raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, str(error)) from error


def _run(kept, run):
    return {
        "run": run.id,
        "address": run.address,
        "fw": run.fw,
        "board": run.board,
        "zephyr": run.zephyr,
        "start": _iso(run.start_ms),
        "end": _iso(run.end_ms),
        "goes_on": run.id == kept.run,
    }


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def _whole_number(query, key, default=None):
    text = query.get(key, default)
    try:
        if (value := int(text)) in SQLITE_INT:
            return value
    except (TypeError, ValueError):
        pass
    raise ApiError(HTTPStatus.BAD_REQUEST, f"{key} must be a whole number")


def _state(snapshot):
    if snapshot.address is None:
        return "no_target"
    if not snapshot.is_connected:
        return "disconnected"
    recording = snapshot.recording
    return "recording" if recording and recording.state in ("requested", "recording") else "connected"


def _reported(snapshot: Snapshot, kind: str, option: str) -> tuple[Reports, object]:
    """Return the last report of this kind, which may be from before the connection ended."""
    reports = snapshot.reports
    found = reports and getattr(reports, kind)
    if found:
        return reports, found
    # A Target sends all that it reports before its first beat.
    if reports and reports.beat:
        raise ApiError(HTTPStatus.NOT_FOUND, _lacks(option))
    if snapshot.address is None:
        raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, "no target has been chosen")
    raise ApiError(HTTPStatus.SERVICE_UNAVAILABLE, snapshot.error or "the Target has not sent this yet")


def _cannot_trace(snapshot):
    return snapshot.reports is not None and snapshot.reports.hello.trace_buffer is None


def _lacks(option):
    return f"the firmware does not report this. Build it with {option}."


def _origin(measurement: Measurement):
    return {
        "time": measurement.time.isoformat(),
        "fw": measurement.fw,
        "board": measurement.board,
        "zephyr": measurement.zephyr,
    }


def _step(measurement, step):
    return {
        "level": step.level,
        "function": step.function,
        "device": step.device,
        "ms": _number(measurement.step_ms(step)),
        "result": step.result,
    }


def _metric(item):
    if isinstance(item, Load):
        return {"cpu": item.cpu, "percent": _number(item.percent)}
    if isinstance(item, Group):
        counters = [{"name": c.name, "value": c.value, "change": c.change} for c in item.counters]
        return {"id": hex(item.id), "name": item.name, "values": counters}
    return {
        "id": hex(item.id),
        "name": item.name,
        "used": item.used,
        "free": item.free,
        "most_used": item.most_used,
    }


def _number(value: Fraction | None):
    return None if value is None else float(value)


def _object(request):
    if type(request) is not dict:
        raise ApiError(HTTPStatus.BAD_REQUEST, "expected a JSON object")
    return request


def _limit(request, key, default):
    value = request.get(key, default)
    try:
        if type(value) not in (int, float):
            raise ValueError
        return limit(value)
    except (ValueError, OverflowError) as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{key} must be a number of at least 0") from error
