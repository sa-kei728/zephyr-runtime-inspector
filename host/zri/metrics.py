"""Compares two looks at the metrics that Zephyr itself collects, and shows them to the user."""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from .boot import NOT_MEASURABLE
from .protocol import Metric, Metrics

Look = tuple[Metrics, list[Metric]]

# What the firmware must be built with. CONFIG_ZRI_METRICS turns on the rest.
NEEDS = {
    "cpu": "CONFIG_THREAD_RUNTIME_STATS=y (not possible on native_sim)",
    "heap": "CONFIG_SYS_HEAP_RUNTIME_STATS=y and CONFIG_SYS_HEAP_ARRAY_SIZE above 0",
    "slab": "CONFIG_OBJ_CORE=y",
    "stats": "CONFIG_STATS=y",
    "net": "CONFIG_NET_STATISTICS=y and CONFIG_NET_STATISTICS_USER_API=y",
}


@dataclass(frozen=True)
class Load:
    cpu: int
    percent: Fraction | None  # of the time between the looks. None: not known


@dataclass(frozen=True)
class Memory:
    """A heap or a memory slab, in bytes. None: not measured."""

    id: int
    name: str
    used: int | None
    free: int | None
    most_used: int | None


@dataclass(frozen=True)
class Counter:
    name: str
    value: int | None  # None: not measured
    change: int | None  # since the look before. None: not known


@dataclass(frozen=True)
class Group:
    """The values that belong together, such as those of one network interface."""

    id: int
    name: str
    counters: list[Counter]


Item = Load | Memory | Group


@dataclass(frozen=True)
class Report:
    items: dict[str, list[Item]]  # by source. A source that the firmware does not collect is not there
    lost_slabs: int
    heaps_full: bool


def compare_looks(before: Look, after: Look, names: Mapping[int, str]) -> Report:
    """Return what the later look shows. The names of heaps and slabs are looked up by their address."""
    announced = after[0]
    old = _join(before)
    items = {source: [] for source in NEEDS if source in announced.sources}
    for key, values in _join(after).items():
        source, id, name = key
        if source not in items:
            continue
        earlier = old.get(key, {})
        if source == "cpu":
            item = Load(id, _load(earlier, values))
        elif source in ("heap", "slab"):
            name = names.get(id, hex(id))
            item = Memory(id, name, values.get("allocated"), values.get("free"), values.get("max"))
        else:
            counters = [Counter(key, value, _change(earlier.get(key), value)) for key, value in values.items()]
            item = Group(id, name or f"{source} {id:#x}", counters)
        items[source].append(item)
    return Report(items, announced.lost, announced.heaps_full)


def _join(look):
    """Return the values by source, ID, and name. What has many values takes several messages."""
    joined = {}
    for metric in look[1]:
        joined.setdefault((metric.source, metric.id, metric.name), {}).update(metric.values)
    return joined


def _load(old, new):
    try:
        busy, total = new["busy"] - old["busy"], new["total"] - old["total"]
    except (KeyError, TypeError):  # new since the look before, or not measured
        return None
    return Fraction(busy * 100, total) if total > 0 else None


def _change(old, new):
    return None if old is None or new is None else new - old


def render(report: Report) -> str:
    tables = {
        "cpu": _cpu_table,
        "heap": lambda items: _memory_table("HEAP BYTES USED", items),
        "slab": lambda items: _memory_table("SLAB BYTES USED", items),
        "stats": lambda items: _counter_table("STATS", items, hides_zero=False),
        "net": lambda items: _counter_table("NETWORK", items, hides_zero=True),
    }
    parts = [tables[source](items) for source, items in report.items.items()]
    notes = [f"Not collected: {source}. It needs {need}." for source, need in NEEDS.items()
             if source not in report.items]  # fmt: skip
    if report.lost_slabs:
        notes.append(f"Not recorded: {report.lost_slabs} more slabs. Raise CONFIG_ZRI_METRICS_SLABS_MAX to record them.")
    if report.heaps_full:
        notes.append("There may be more heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE until this note is gone.")
    if notes:
        parts.append("\n".join(notes))
    return "\n\n".join(parts)


def _cpu_table(loads):
    rows = [f"{'-' if load.percent is None else _percent(load.percent):>20}  {load.cpu}" for load in loads]
    return _table(f"{'CPU LOAD':>20}  CPU", rows)


def _memory_table(title, memories):
    def show_use(memory):
        size = None if memory.used is None or memory.free is None else memory.used + memory.free
        return f"{memory.used} ({_percent(Fraction(memory.used * 100, size))})" if size else _show(memory.used)

    rows = [f"{show_use(m):>20}  {_show(m.free):>12}  {_show(m.most_used):>14}  {m.name}" for m in memories]
    return _table(f"{title:>20}  {'FREE':>12}  {'MOST USED':>14}  NAME", rows)


def _counter_table(title, groups, hides_zero):
    rows = []
    for group in groups:
        shown = [counter for counter in group.counters if counter.value or not hides_zero]
        for counter in shown:
            change = "-" if counter.change is None else f"{counter.change:+}"
            rows.append(f"{_show(counter.value):>20}  {change:>12}  {group.name}: {counter.name}")
        if len(shown) < len(group.counters):
            rows.append(f"{'':>20}  {'':>12}  {group.name}: {len(group.counters) - len(shown)} more are 0")
    return _table(f"{title:>20}  {'CHANGE':>12}  NAME", rows)


def _table(header, rows):
    return "\n".join([header, *(rows or [f"{'none':>20}"])])


def _show(value):
    return NOT_MEASURABLE if value is None else str(value)


def _percent(value):
    return f"{float(value):.1f}%"
