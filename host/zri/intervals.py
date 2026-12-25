"""Finds how regularly a thread starts to run, and what delayed it most."""

from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from .zephyr_tree import Event

READY = "thread_sched_ready"
SWITCHED_IN = "thread_switched_in"
SWITCHED_OUT = "thread_switched_out"
ISR_ENTER = "isr_enter"
ISR_EXITS = ("isr_exit", "isr_exit_to_scheduler")

INTERRUPTS = "interrupts"


class ThreadChoiceError(Exception):
    """The name or the ID does not belong to exactly one thread of the trace."""


@dataclass(frozen=True)
class Start:
    """The thread got the CPU for the first time after a wait. In ns from the beginning of the trace."""

    ready: int  # when the wait ended
    time: int


@dataclass(frozen=True)
class Intervals:
    """The times are in ns."""

    thread: str
    span: int  # of the whole trace
    starts: list[Start]
    late: Start | None  # the end of the longest interval. None: fewer than two starts
    ran: list[tuple[str, int]]  # who had the CPU while the thread waited for the late start, longest first

    @property
    def lengths(self) -> list[int]:
        return [after.time - before.time for before, after in pairwise(self.starts)]


def analyze(events: list[Event], wanted: str) -> Intervals:
    """Look at the thread with this name, or with this ID when it starts with 0x."""
    names = {e.fields["thread_id"]: e.fields["name"] for e in events if {"thread_id", "name"} <= e.fields.keys()}
    thread = _find(names, wanted)
    beginning = events[0].time

    starts = []
    ready = None
    for event in events:
        if event.fields.get("thread_id") != thread:
            continue
        if event.name == READY:
            ready = event.time
        elif event.name == SWITCHED_IN and ready is not None:
            starts.append(Start(ready - beginning, event.time - beginning))
            ready = None

    pairs = pairwise(starts)
    _, late = max(pairs, key=lambda pair: pair[1].time - pair[0].time, default=(None, None))
    ran = _who_ran(events, late.ready + beginning, late.time + beginning) if late else Counter()
    same_names = Counter(names.values())

    def label(who):
        if who == INTERRUPTS:
            return who
        return names[who] if same_names[names[who]] == 1 else _name_and_id(names, who)

    return Intervals(
        thread=label(thread),
        span=events[-1].time - beginning,
        starts=starts,
        late=late,
        ran=[(label(who), time) for who, time in ran.most_common()],
    )


def _find(names, wanted):
    try:
        wanted_id = int(wanted, 16) if wanted.startswith("0x") else None
    except ValueError:
        wanted_id = None
    found = [thread for thread, name in names.items() if name == wanted or thread == wanted_id]
    if not found:
        known = ", ".join(sorted(_name_and_id(names, thread) for thread in names))
        raise ThreadChoiceError(f"the trace has no thread {wanted!r}. It has: {known}")
    if len(found) > 1:
        ids = ", ".join(map(hex, sorted(found)))
        raise ThreadChoiceError(f"{len(found)} threads have the name {wanted!r}. Give one of their IDs instead: {ids}")
    return found[0]


def _name_and_id(names, thread):
    return f"{names[thread]} ({thread:#x})"


def _who_ran(events, start, end):
    """Return how long each thread, and all interrupts together, had the CPU between two events."""
    ran = Counter()
    thread = None
    interrupts = 0  # how many are nested
    for event, following in pairwise(events):
        if event.name == SWITCHED_IN:
            thread = event.fields["thread_id"]
        elif event.name == SWITCHED_OUT:
            thread = None
        elif event.name == ISR_ENTER:
            interrupts += 1
        elif event.name in ISR_EXITS:
            interrupts -= 1
        who = INTERRUPTS if interrupts else thread
        if who is not None and start <= event.time < following.time <= end:
            ran[who] += following.time - event.time
    return ran


def render(intervals: Intervals) -> str:
    late, lengths = intervals.late, intervals.lengths
    count = len(intervals.starts)
    times = "1 time" if count == 1 else f"{count} times"
    title = f"{intervals.thread}: started {times} in {_ms(intervals.span)}"
    if late is None:
        return f"{title}. An interval needs two starts. Record for longer."

    average = sum(lengths) / len(lengths)
    return "\n".join(
        [
            title,
            f"Interval: shortest {_ms(min(lengths))}, average {_ms(average)}, longest {_ms(max(lengths))}",
            f"The longest ended at {_ms(late.time)}. The thread was ready at {_ms(late.ready)}, "
            f"and waited {_ms(late.time - late.ready)} for the CPU{' while these ran:' if intervals.ran else '.'}",
            *(f"{_ms(time):>13}  {who}" for who, time in intervals.ran),
        ]
    )


def _ms(ns):
    return f"{ns / 1e6:.3f} ms"
