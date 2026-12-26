"""Answers the requests of the web page with what the backend knows. The answers are ready to become JSON."""

import json
from fractions import Fraction
from http import HTTPStatus

from .backend import Backend, CannotRecord, Reports, Snapshot
from .compare import Limits, compare, limit, warnings
from .measurement import Measurement
from .metrics import NEEDS, Group, Load, compare_looks
from .result_file import ResultFileError, from_json, to_json
from .threads import compare_samples

LONGEST_TRACE_MS = 600_000
TRACE_OPTION = "CONFIG_ZRI_TRACE=y"


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, reason: str):
        super().__init__(reason)
        self.status = status


def target(backend: Backend) -> dict:
    now = backend.snapshot
    reports = now.reports
    return {
        "address": backend.address,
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


def _state(snapshot):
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
