"""P5 AMENDMENT 5 section 6: configured gate deadlines, not trading authority.

Settings and Clock are borrowed. Each call reads its actual configured duration
and the same clock anew. A deadline is a local native integer, not a serialized
wire field; Python integer addition is exact, with no clamp or invented ceiling.
Clock/Settings exceptions propagate; malformed values never select a fallback.
"""

from dataclasses import dataclass, field

from trader.config.keys import EXEC_GATE_READ_TIMEOUT_MS, EXEC_GATE_WRITE_TIMEOUT_MS, MAX_SAFE_INT
from trader.config.registry import Key
from trader.config.settings import Settings
from trader_domain.clock import NS_PER_MS, Clock


class GateTimeoutRefusedError(ValueError):
    """The actual configured budget or monotonic reading cannot form a deadline."""


def _timeout(settings: Settings, key: Key[int]) -> int:
    value = settings.get(key)
    if type(value) is not int or not 1 <= value <= MAX_SAFE_INT:
        raise GateTimeoutRefusedError("GATE_TIMEOUT_REFUSED")
    return value


@dataclass(frozen=True, slots=True)
class GateTimeouts:
    """One borrowed Settings snapshot and its composition-owned Clock."""

    _settings: Settings
    _clock: Clock
    _last_mono: int = field(default=-1, init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self._settings) is not Settings or not callable(
            getattr(self._clock, "monotonic_ns", None)
        ):
            raise GateTimeoutRefusedError("GATE_TIMEOUT_INPUT_REFUSED")
        _timeout(self._settings, EXEC_GATE_READ_TIMEOUT_MS)
        _timeout(self._settings, EXEC_GATE_WRITE_TIMEOUT_MS)

    @classmethod
    def from_settings(cls, settings: Settings, clock: Clock) -> "GateTimeouts":
        return cls(settings, clock)

    @property
    def clock(self) -> Clock:
        return self._clock

    def _deadline(self, key: Key[int]) -> int:
        timeout_ms = _timeout(self._settings, key)
        now = self._clock.monotonic_ns()
        if type(now) is not int or now < 0 or now < self._last_mono:
            raise GateTimeoutRefusedError("GATE_CLOCK_REFUSED")
        object.__setattr__(self, "_last_mono", now)
        return now + timeout_ms * NS_PER_MS

    def read_deadline_ns(self) -> int:
        return self._deadline(EXEC_GATE_READ_TIMEOUT_MS)

    def write_deadline_ns(self) -> int:
        return self._deadline(EXEC_GATE_WRITE_TIMEOUT_MS)
