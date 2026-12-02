"""OP18 campaign mark paths (L0): the worst intrabar order of one closed 1m bar and the PM-1
check of a mark path.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP18,
    Behaviour: "1m klines and markPriceKlines become 4 events per bar, in the worst intrabar order
    for the held side"; "X-M4 replays a real cascade from the router tape once one is recorded;
    SYNTHETIC until then"; the assertion "no LIQUIDATION_PATH on the mark path". The invariant
    checked is OP15's PM-1 (``manage_eval``: the stop lies beyond the liquidation price), read on
    the mark path as ``LP < S < mark`` for a long and ``mark < S < LP`` for a short.
Filled in: Phase 11 (AR-P-11), a host-level prerequisite of OP18 only. Not here, by the slice's
    scope: SimExchange and its faults, the crash-day and real-kill campaigns, archive or tape data
    and OP18 acceptance.

The worst order (derived from the plan, pinned by the goldens of
``tests/unit/position/test_campaign_paths.py``): a closed bar says only that the open came first
and the close last; the order of its high and its low is unknown. The worst order for the held
side assumes the ADVERSE extreme first: for a long ``open, low, high, close`` (the low reaches the
stop and the liquidation price before any favourable move can tighten the stop or lift the MFE),
for a short ``open, high, low, close``. The opposite order (``open, high, low, close`` for a long)
is the BEST order and is never used. This is the same convention as ``brain_targets._worst`` (the
low of a long, the high of a short is the worst price of a bar).

Event times are the exchange's (milliseconds of the bar, never the host's): the open at
``open_time_ms``, the two extremes at one third and two thirds of the bar, the close at
``close_time_ms``; all four lie inside the bar and strictly increase.

Pure: no I/O, no clock read, no float; prices are compared exactly as ``Decimal``.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.candles import Candle, CandleKind, Timeframe
from trader_domain.exchange_models import PositionDirection

LIQUIDATION_PATH: Final = "LIQUIDATION_PATH"
"""The OP18 label of one mark-path event at which PM-1 does not hold."""


class PathLeg(StrEnum):
    """Which price of the bar an event carries."""

    OPEN = "OPEN"
    HIGH = "HIGH"
    LOW = "LOW"
    CLOSE = "CLOSE"


_WORST_ORDER: Final = MappingProxyType(
    {
        PositionDirection.LONG: (PathLeg.OPEN, PathLeg.LOW, PathLeg.HIGH, PathLeg.CLOSE),
        PositionDirection.SHORT: (PathLeg.OPEN, PathLeg.HIGH, PathLeg.LOW, PathLeg.CLOSE),
    }
)
"""The adverse extreme first: the low for a long, the high for a short."""


class PathBreach(StrEnum):
    """Which half of ``LP < S < mark`` (long; mirrored for a short) failed."""

    STOP_NOT_BEYOND_LIQUIDATION = "STOP_NOT_BEYOND_LIQUIDATION"
    """The stop is at or on the wrong side of the liquidation price."""
    MARK_THROUGH_STOP = "MARK_THROUGH_STOP"
    """The mark is at or past the stop while the position is still held."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPathEvent:
    """One intrabar event: its exchange time, its leg, the trade price and the mark price."""

    at_ms: int
    leg: PathLeg
    price: Decimal
    mark: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class PathObservation:
    """What held at one mark event: its exchange time, the mark, the stop in force on the
    exchange and the position's liquidation price."""

    at_ms: int
    mark: Decimal
    stop: Decimal
    liquidation_price: Decimal

    def __post_init__(self) -> None:
        """An integer time and positive finite Decimal prices."""
        if type(self.at_ms) is not int or self.at_ms < 0:
            raise ValueError("the observation time is a non-negative integer of milliseconds")
        for name in ("mark", "stop", "liquidation_price"):
            _price(getattr(self, name), name)


@dataclass(frozen=True, slots=True, kw_only=True)
class LiquidationPathEvent:
    """One LIQUIDATION_PATH report: the observation's index and values, and the breach."""

    index: int
    at_ms: int
    mark: Decimal
    stop: Decimal
    liquidation_price: Decimal
    breach: PathBreach
    label: str = LIQUIDATION_PATH


def _price(value: object, name: str) -> Decimal:
    if type(value) is not Decimal or not value.is_finite() or value <= 0:
        raise ValueError(f"{name} is a positive finite Decimal")
    return value


def _side_sign(side: PositionDirection) -> int:
    if side is PositionDirection.LONG:
        return 1
    if side is PositionDirection.SHORT:
        return -1
    raise ValueError("a side is LONG or SHORT")


def _bar_check(bar: Candle, kind: CandleKind, name: str) -> None:
    if type(bar) is not Candle:
        raise TypeError(f"the {name} is a Candle")
    if bar.kind is not kind:
        raise ValueError(f"the {name} is a {kind.value} bar")
    if bar.timeframe is not Timeframe.M1:
        raise ValueError(f"the {name} is a 1m bar")
    if not bar.closed:
        raise ValueError(f"the {name} is a closed bar")


def worst_intrabar_path(
    side: PositionDirection, kline: Candle, mark_kline: Candle
) -> tuple[MarkPathEvent, ...]:
    """The 4 events of one closed 1m bar in the worst intrabar order for ``side``.

    ``kline`` is the trade bar (klines) and ``mark_kline`` the mark-price bar (markPriceKlines) of
    the same symbol and minute; each event carries both prices of its leg.

    Raises:
        ValueError: a side other than LONG or SHORT, a bar that is not a closed 1m bar of its
            kind, or two bars of different symbols or minutes.
    """
    _side_sign(side)
    _bar_check(kline, CandleKind.TRADE, "kline")
    _bar_check(mark_kline, CandleKind.MARK, "mark kline")
    if kline.symbol != mark_kline.symbol or kline.open_time_ms != mark_kline.open_time_ms:
        raise ValueError("the kline and the mark kline describe the same symbol and minute")
    start = kline.open_time_ms
    length = kline.timeframe.milliseconds
    times = (start, start + length // 3, start + 2 * length // 3, kline.close_time_ms)
    return tuple(
        MarkPathEvent(
            at_ms=at_ms,
            leg=leg,
            price=_leg_price(kline, leg),
            mark=_leg_price(mark_kline, leg),
        )
        for at_ms, leg in zip(times, _WORST_ORDER[side], strict=True)
    )


def _leg_price(bar: Candle, leg: PathLeg) -> Decimal:
    if leg is PathLeg.OPEN:
        return bar.open
    if leg is PathLeg.HIGH:
        return bar.high
    if leg is PathLeg.LOW:
        return bar.low
    return bar.close


def liquidation_path_events(
    side: PositionDirection, observations: Iterable[PathObservation]
) -> tuple[LiquidationPathEvent, ...]:
    """Every observation at which PM-1 fails on the mark path: ``LP < S < mark`` for a long,
    ``mark < S < LP`` for a short, both strict. The stop half is reported first when both fail.

    Raises:
        ValueError: a side other than LONG or SHORT.
        TypeError: an observation that is not a ``PathObservation``.
    """
    sign = _side_sign(side)
    events: list[LiquidationPathEvent] = []
    for index, seen in enumerate(observations):
        if type(seen) is not PathObservation:
            raise TypeError("an observation is a PathObservation")
        breach: PathBreach | None = None
        if sign * (seen.stop - seen.liquidation_price) <= 0:
            breach = PathBreach.STOP_NOT_BEYOND_LIQUIDATION
        elif sign * (seen.mark - seen.stop) <= 0:
            breach = PathBreach.MARK_THROUGH_STOP
        if breach is not None:
            events.append(
                LiquidationPathEvent(
                    index=index,
                    at_ms=seen.at_ms,
                    mark=seen.mark,
                    stop=seen.stop,
                    liquidation_price=seen.liquidation_price,
                    breach=breach,
                )
            )
    return tuple(events)
