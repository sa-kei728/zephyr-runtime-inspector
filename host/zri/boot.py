"""Turns the boot of a Target into the report for the user."""

from .measurement import Measurement

NOT_MEASURABLE = "not measurable"


def report(boot: Measurement, by_time: bool) -> str:
    def reached(cycles, otherwise):
        return otherwise if cycles is None else show_ms(boot.reached_ms(cycles))

    steps = [(number, step, boot.step_ms(step)) for number, step in enumerate(boot.steps, 1)]
    if by_time:
        steps.sort(key=lambda row: -1 if row[2] is None else row[2], reverse=True)

    lines = [f"{'#':>3}  {'LEVEL':12}  {'TIME':>14}  FUNCTION"]
    for number, step, ms in steps:
        lines.append(f"{number:3}  {step.level:12}  {show_ms(ms):>14}  {show_step(step)}")
    lines.append("")
    if boot.lost:
        lines.append(f"Not recorded: {boot.lost} more. Raise CONFIG_ZRI_BOOT_RECORDS to record them.")
    lines.append(f"main(): {reached(boot.main, 'not reached yet')}")
    lines.append(f"ready:  {reached(boot.ready, 'zri_app_ready() has not been called')}")
    if boot.origin is not None:
        function = boot.steps[boot.origin].function
        lines.append(f"Counted from the start of step {boot.origin + 1} ({function}), not from power-on.")
    return "\n".join(lines)


def show_ms(ms):
    return NOT_MEASURABLE if ms is None else f"{float(ms):.3f} ms"


def show_step(step):
    failed = f"  FAILED ({step.result})" if step.result else ""
    return f"{step.name}{failed}"
