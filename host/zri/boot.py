"""Turns the boot records of a Target into the report for the user."""

from .protocol import Boot, Init

NOT_MEASURABLE = "not measurable"


def report(boot: Boot, inits: list[Init], names: dict[int, str], by_time: bool) -> str:
    """Return the report. The names of functions are looked up by their address."""

    def ms(cycles):
        return f"{cycles * 1000 / boot.hz:.3f} ms"

    def name(init):
        return names.get(init.fn, hex(init.fn))

    steps = list(enumerate(inits, 1))
    origin = next((step for step in steps if step[1].span), None)

    def reached(cycles, otherwise):
        if cycles is None:
            return otherwise
        return ms(_elapsed(origin[1].span.start, cycles)) if origin else NOT_MEASURABLE

    if by_time:
        steps.sort(key=lambda step: _duration(step[1]), reverse=True)

    lines = [f"{'#':>3}  {'LEVEL':12}  {'TIME':>14}  FUNCTION"]
    for number, init in steps:
        time = ms(_duration(init)) if init.span else NOT_MEASURABLE
        device = f" ({init.dev})" if init.dev else ""
        failed = f"  FAILED ({init.result})" if init.result else ""
        lines.append(f"{number:3}  {init.level:12}  {time:>14}  {name(init)}{device}{failed}")
    lines.append("")
    if boot.lost:
        lines.append(f"Not recorded: {boot.lost} more. Raise CONFIG_ZRI_BOOT_RECORDS to record them.")
    lines.append(f"main(): {reached(boot.main, 'not reached yet')}")
    lines.append(f"ready:  {reached(boot.ready, 'zri_app_ready() has not been called')}")
    if origin:
        number, init = origin
        lines.append(f"Both are counted from the start of step {number} ({name(init)}), not from power-on.")
    return "\n".join(lines)


def _elapsed(start, end):
    """Return the cycles between two values of the 32-bit counter, which wraps around."""
    return (end - start) % 2**32


def _duration(init):
    """Return the cycles that the step took, or -1 when they are not known."""
    return _elapsed(init.span.start, init.span.end) if init.span else -1
