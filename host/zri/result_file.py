"""Converts a measurement to and from the JSON text of a result file.

Everything read from a file is checked here.
"""

import json
from datetime import datetime, timedelta

from .measurement import Measurement, Step
from .protocol import HZ, INT32, UINT32, ProtocolError, field, init_level, number, or_none, span

FORMAT = 1


class ResultFileError(Exception):
    """The file is not a result that this Host can read."""


def to_json(measurement: Measurement) -> str:
    return json.dumps(
        {
            "format": FORMAT,
            "time": measurement.time.isoformat(),
            "fw": measurement.fw,
            "board": measurement.board,
            "zephyr": measurement.zephyr,
            "hz": measurement.hz,
            "lost": measurement.lost,
            "main": measurement.main,
            "ready": measurement.ready,
            "steps": [
                {
                    "level": step.level,
                    "function": step.function,
                    "device": step.device,
                    "start": step.span.start if step.span else None,
                    "end": step.span.end if step.span else None,
                    "result": step.result,
                }
                for step in measurement.steps
            ],
        },
        indent=2,
    ) + "\n"  # fmt: skip


def from_json(data: bytes) -> Measurement:
    try:
        saved = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ResultFileError("not JSON, or damaged") from error
    try:
        return _measurement(saved)
    except ProtocolError as error:
        raise ResultFileError(str(error)) from error


def _measurement(saved):
    _check_object(saved)
    version = field(saved, "format", int)
    if version != FORMAT:
        raise ResultFileError(f"the file has format {version}, but this Host supports only {FORMAT}")
    return Measurement(
        time=_utc_time(saved),
        fw=field(saved, "fw", str),
        board=field(saved, "board", str),
        zephyr=field(saved, "zephyr", str),
        hz=number(saved, "hz", HZ),
        lost=number(saved, "lost", UINT32),
        main=or_none(number, saved, "main", UINT32),
        ready=or_none(number, saved, "ready", UINT32),
        steps=tuple(_step(step) for step in field(saved, "steps", list)),
    )


def _step(saved):
    _check_object(saved)
    return Step(
        level=init_level(saved),
        function=field(saved, "function", str),
        device=or_none(field, saved, "device", str),
        span=span(saved),
        result=number(saved, "result", INT32),
    )


def _utc_time(saved):
    text = field(saved, "time", str)
    try:
        time = datetime.fromisoformat(text)
    except ValueError as error:
        raise ResultFileError(f"time is not in ISO 8601: {text!r}") from error
    if time.utcoffset() != timedelta(0):
        raise ResultFileError(f"time is not in UTC: {text!r}")
    return time


def _check_object(saved):
    if type(saved) is not dict:
        raise ResultFileError(f"expected an object, got {saved!r:.80}")
