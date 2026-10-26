"""B8 Core forecast cycle policy and orchestration (source packet in progress).

Only the native composition owner supplies clock/pack/request contexts. Data
objects here grant no peer, charter, release, account or trading authority.
"""

import re
from dataclasses import dataclass

from trader_domain.brain_ids import MAX_INT64

_MAX_SYMBOLS = 8
_MIN_SYMBOL_CHARS = 2
_MAX_SYMBOL_CHARS = 32
_MIN_OFFSET_S = 5
_MAX_OFFSET_S = 120
_MIN_DEADLINE_S = 120
_MAX_DEADLINE_S = 600
_HORIZONS = frozenset({900, 3600, 14400})
_V1_HORIZONS = frozenset({3600, 14400})
_SYMBOL = re.compile(r"^[A-Z0-9]{2,32}$")


class CycleRefusedError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _integer(value: object, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise CycleRefusedError("CYCLE_POLICY_REFUSED")
    return value


@dataclass(frozen=True, slots=True)
class CyclePolicy:
    enabled: bool
    symbols: tuple[str, ...]
    cycle_offset_s: int
    forecast_deadline_s: int
    horizons_s: tuple[int, ...]

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool or type(self.symbols) is not tuple or not 1 <= len(self.symbols) <= _MAX_SYMBOLS:
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")
        if any(type(symbol) is not str or not _MIN_SYMBOL_CHARS <= len(symbol) <= _MAX_SYMBOL_CHARS or _SYMBOL.fullmatch(symbol) is None for symbol in self.symbols):
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")
        if len(set(self.symbols)) != len(self.symbols):
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")
        _integer(self.cycle_offset_s, _MIN_OFFSET_S, _MAX_OFFSET_S)
        _integer(self.forecast_deadline_s, _MIN_DEADLINE_S, _MAX_DEADLINE_S)
        if type(self.horizons_s) is not tuple or not self.horizons_s or any(type(h) is not int or h not in _HORIZONS for h in self.horizons_s) or self.horizons_s != tuple(sorted(set(self.horizons_s))):
            raise CycleRefusedError("CYCLE_POLICY_REFUSED")

    def require_forecast_v1(self) -> None:
        if not set(self.horizons_s) <= _V1_HORIZONS:
            raise CycleRefusedError("FORECAST_HORIZON_CAPABILITY_UNAVAILABLE")


def _exchange_ms(value: object) -> int:
    return _integer(value, 0, MAX_INT64)
