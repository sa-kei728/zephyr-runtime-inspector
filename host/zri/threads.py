"""Turns two looks at the threads of a Target into a table for the user."""

from dataclasses import dataclass
from fractions import Fraction

from .boot import NOT_MEASURABLE
from .compare import show_number
from .protocol import Thread, Threads

Sample = tuple[Threads, list[Thread]]


@dataclass(frozen=True)
class Row:
    thread: Thread
    cpu: Fraction | None  # percent of the time between the samples. None: no time has passed

    @property
    def name(self) -> str:
        return self.thread.name or hex(self.thread.id)

    @property
    def stack(self) -> Fraction | None:
        """How much of the stack has been used, in percent, or None when that is not measurable."""
        return None if self.thread.used is None else Fraction(self.thread.used * 100, self.thread.stack)


def compare_samples(before: Sample, after: Sample) -> list[Row]:
    """Return the threads of the later sample. The one that used the CPU most comes first."""
    (start, old), (end, new) = before, after
    elapsed = end.cycles - start.cycles
    cycles = {(thread.id, thread.name): thread.cycles for thread in old}

    def cpu(thread):
        if elapsed <= 0:
            return None
        earlier = cycles.get((thread.id, thread.name), 0)
        if earlier > thread.cycles:  # created again, so it has counted from 0
            earlier = 0
        return Fraction((thread.cycles - earlier) * 100, elapsed)

    return sorted((Row(thread, cpu(thread)) for thread in new), key=lambda row: row.cpu or 0, reverse=True)


def thread_table(rows: list[Row], lost: int, stack_limit: Fraction) -> str:
    """Return the table. A stack is low when more than stack_limit percent of it has been used."""
    low = [row for row in rows if row.stack is not None and row.stack > stack_limit]

    lines = [f"{'CPU':>7}  {'PRIORITY':>8}  {'STACK USED':>16}  {'STACK SIZE':>10}  NAME"]
    for row in rows:
        cpu = "-" if row.cpu is None else _percent(row.cpu)
        used = NOT_MEASURABLE if row.stack is None else f"{row.thread.used} ({_percent(row.stack)})"
        mark = "  STACK LOW" if row in low else ""
        lines.append(f"{cpu:>7}  {row.thread.prio:8}  {used:>16}  {row.thread.stack:10}  {row.name}{mark}")

    notes = []
    if low:
        names = ", ".join(row.name for row in low)
        notes.append(f"STACK LOW: more than {show_number(stack_limit)}% has been used by {names}")
    if lost:
        notes.append(f"Not recorded: {lost} more. Raise CONFIG_ZRI_THREADS_MAX to record them.")
    return "\n".join(lines + ["", *notes] if notes else lines)


def _percent(value):
    return f"{float(value):.1f}%"
