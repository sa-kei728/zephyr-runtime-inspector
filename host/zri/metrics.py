"""Turns two looks at the metrics that Zephyr itself collects into tables for the user."""

from collections.abc import Mapping
from fractions import Fraction
from typing import NamedTuple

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


class Item(NamedTuple):
    """What a metric belongs to, such as one heap."""

    source: str
    id: int
    name: str | None


Values = dict[str, int | None]


def by_item(look: Look) -> dict[Item, Values]:
    """Join the messages of each item, as one with many values takes several."""
    items = {}
    for metric in look[1]:
        items.setdefault(Item(metric.source, metric.id, metric.name), {}).update(metric.values)
    return items


def metric_tables(before: Look, after: Look, names: Mapping[int, str]) -> str:
    """Return the tables for the later look. The names of heaps and slabs are looked up by their address."""
    announced = after[0]
    old, new = by_item(before), by_item(after)

    def items(source):
        return [(item, values) for item, values in new.items() if item.source == source]

    def memory(source, title):
        rows = [
            f"{_show_use(values):>20}  {_show(values.get('free')):>12}  {_show(values.get('max')):>14}  "
            f"{names.get(item.id, hex(item.id))}"
            for item, values in items(source)
        ]
        return _table(f"{title:>20}  {'FREE':>12}  {'MOST USED':>14}  NAME", rows)

    def cpu():
        rows = [f"{_show_load(old.get(item, {}), values):>20}  {item.id}" for item, values in items("cpu")]
        return _table(f"{'CPU LOAD':>20}  CPU", rows)

    def counters(source, title, hides_zero):
        rows = []
        for item, values in items(source):
            owner = item.name or f"{source} {item.id:#x}"
            shown = {key: value for key, value in values.items() if value or not hides_zero}
            for key, value in shown.items():
                change = _show_change(old.get(item, {}).get(key), value)
                rows.append(f"{_show(value):>20}  {change:>12}  {owner}: {key}")
            if len(shown) < len(values):
                rows.append(f"{'':>20}  {'':>12}  {owner}: {len(values) - len(shown)} more are 0")
        return _table(f"{title:>20}  {'CHANGE':>12}  NAME", rows)

    tables = {
        "cpu": cpu,
        "heap": lambda: memory("heap", "HEAP BYTES USED"),
        "slab": lambda: memory("slab", "SLAB BYTES USED"),
        "stats": lambda: counters("stats", "STATS", hides_zero=False),
        "net": lambda: counters("net", "NETWORK", hides_zero=True),
    }
    parts = [table() for source, table in tables.items() if source in announced.sources]

    notes = [f"Not collected: {source}. It needs {need}." for source, need in NEEDS.items()
             if source not in announced.sources]  # fmt: skip
    if announced.lost:
        notes.append(f"Not recorded: {announced.lost} more slabs. Raise CONFIG_ZRI_METRICS_SLABS_MAX to record them.")
    if announced.heaps_full:
        notes.append("There may be more heaps. Raise CONFIG_SYS_HEAP_ARRAY_SIZE until this note is gone.")
    if notes:
        parts.append("\n".join(notes))
    return "\n\n".join(parts)


def _table(header, rows):
    return "\n".join([header, *(rows or [f"{'none':>20}"])])


def _show(value):
    return NOT_MEASURABLE if value is None else str(value)


def _show_use(values):
    used, free = values.get("allocated"), values.get("free")
    if used is None or free is None or used + free == 0:
        return _show(used)
    return f"{used} ({_percent(used, used + free)})"


def _show_load(old, new):
    if "total" not in old or new["total"] <= old["total"]:
        return "-"
    return _percent(new["busy"] - old["busy"], new["total"] - old["total"])


def _show_change(old, new):
    return "-" if old is None or new is None else f"{new - old:+}"


def _percent(part, whole):
    return f"{float(Fraction(part * 100, whole)):.1f}%"
