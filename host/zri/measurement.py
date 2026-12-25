"""One boot of a Target, as it is shown, saved, and compared."""

from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from .protocol import Boot, Hello, Init, Span


@dataclass(frozen=True)
class Step:
    level: str
    function: str
    device: str | None
    span: Span | None  # None: the times cannot be trusted
    result: int

    @property
    def name(self) -> str:
        return f"{self.function} ({self.device})" if self.device else self.function


@dataclass(frozen=True)
class Measurement:
    time: datetime  # in UTC
    fw: str
    board: str
    zephyr: str
    hz: int
    lost: int
    main: int | None  # None: not reached yet
    ready: int | None  # None: zri_app_ready() has not been called
    steps: tuple[Step, ...]

    @property
    def origin(self) -> int | None:
        """The index of the step that main and ready are counted from: the first with a trusted time."""
        return next((i for i, step in enumerate(self.steps) if step.span), None)

    def step_ms(self, step: Step) -> Fraction | None:
        """Return how long the step took, or None when that is not measurable."""
        return self._ms(step.span.start, step.span.end) if step.span else None

    def reached_ms(self, cycles: int | None) -> Fraction | None:
        """Return when main or ready was reached, or None when that is not known."""
        if cycles is None or self.origin is None:
            return None
        return self._ms(self.steps[self.origin].span.start, cycles)

    def _ms(self, start, end):
        # The counter has 32 bits and wraps around.
        return Fraction((end - start) % 2**32 * 1000, self.hz)


def from_messages(
    time: datetime, hello: Hello, boot: Boot, inits: list[Init], names: dict[int, str]
) -> Measurement:
    """Join the messages of a Target. The names of functions are looked up by their address."""
    return Measurement(
        time=time,
        fw=hello.fw,
        board=hello.board,
        zephyr=hello.zephyr,
        hz=boot.hz,
        lost=boot.lost,
        main=boot.main,
        ready=boot.ready,
        steps=tuple(
            Step(init.level, names.get(init.fn, hex(init.fn)), init.dev, init.span, init.result)
            for init in inits
        ),
    )
