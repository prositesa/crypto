"""Pure S13 gap evidence for FN25: the gap klines to read, their coverage and the restart actions.

Owner document: .cache/p17-design/PLAN.md task FN25, S13 (amends P10 :1592 and brain AMENDMENT 4):

* an arming survives only a gap <= 120 s, else DISARMED_AFTER_GAP and an immediate re-arm request;
* an unexpired plan reloads only if its invalidation was NOT crossed in the gap, checked against
  REST 1m and mark klines of the gap (one request per plan symbol, at most 1500 bars); crossed or
  unknown means INVALIDATED_IN_GAP;
* a gap above 900 s invalidates all pre-gap plans.

The gap read covers the outage window widened by its precision on both sides
(``[start_ms - precision_ms, end_ms + precision_ms]``): the crashed process may have run up to one
heartbeat interval after alive.ts. A gap longer than 1500 one-minute bars gets NO request (the
caller records UNKNOWN), never a truncated check.

This module evaluates no plan predicate (plan_eval is Phase 10's): the per-bar crossing result is
supplied by the caller, ``None`` for a bar whose crossing could not be decided.

Pure L0: no I/O, no clock, no settings.
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from typing import Final

from trader_domain.arming import ARM_ID_PREFIX
from trader_domain.candles import KLINE_MAX_LIMIT
from trader_domain.canonical_json import CONTENT_ID_CHARS, CROCKFORD_ALPHABET
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import KlineBar
from trader_domain.outage_model import OutageWindow
from trader_domain.plan_vocab import PLAN_ID_PREFIX
from trader_domain.resume_model import (
    PLAN_MAX_GAP_S,
    ArmingDecision,
    InvalidationState,
    PlanGapDecision,
    evaluate_arming,
    evaluate_plan_gap,
)

GAP_INTERVAL: Final = "1m"
"""S13: the gap is checked on 1m bars."""
MINUTE_MS: Final = 60_000
GAP_MAX_BARS: Final = KLINE_MAX_LIMIT
"""S13: at most 1500 bars per request (the klines endpoints' largest ``limit``)."""

_PLAN_ID: Final = re.compile(f"{PLAN_ID_PREFIX}[{CROCKFORD_ALPHABET}]{{{CONTENT_ID_CHARS}}}")
_ARM_ID: Final = re.compile(f"{ARM_ID_PREFIX}[{CROCKFORD_ALPHABET}]{{{CONTENT_ID_CHARS}}}")


class GapKlineKind(StrEnum):
    """The two series S13 reads for each plan symbol."""

    LAST_PRICE = "LAST_PRICE"
    MARK_PRICE = "MARK_PRICE"


def _symbol(value: object) -> str:
    if (
        type(value) is not str
        or not value
        or len(value) > SYMBOL_MAX_LENGTH
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        raise ValueError("symbol must be a valid exchange symbol")
    return value


def _window(value: object) -> OutageWindow:
    if type(value) is not OutageWindow:
        raise TypeError("window must be an OutageWindow")
    return value


@dataclass(frozen=True, slots=True)
class GapSpan:
    """The 1m bar opens a gap check must cover: ``first_open_ms`` .. ``last_open_ms`` inclusive."""

    first_open_ms: int
    last_open_ms: int
    end_ms: int

    @property
    def bars(self) -> int:
        return (self.last_open_ms - self.first_open_ms) // MINUTE_MS + 1


def gap_span(window: OutageWindow) -> GapSpan:
    """The widened window ``[start_ms - precision_ms, end_ms + precision_ms]`` in 1m bar opens."""
    checked = _window(window)
    low = max(0, checked.start_ms - checked.precision_ms)
    high = checked.end_ms + checked.precision_ms
    return GapSpan(
        first_open_ms=low - low % MINUTE_MS,
        last_open_ms=high - high % MINUTE_MS,
        end_ms=high,
    )


@dataclass(frozen=True, slots=True)
class GapKlineRequest:
    """One REST klines request of the gap: symbol, series, 1m, ``[start_ms, end_ms]``, limit."""

    symbol: str
    kind: GapKlineKind
    interval: str
    start_ms: int
    end_ms: int
    limit: int


def gap_kline_requests(
    window: OutageWindow, symbols: Collection[str]
) -> tuple[GapKlineRequest, ...] | None:
    """One last-price and one mark request per plan symbol, or None when over 1500 bars.

    ``None`` means the gap cannot be checked in one request: the caller's invalidation is UNKNOWN
    (INVALIDATED_IN_GAP), never a check of a truncated gap. Symbols repeated by several plans give
    one request each; the result is in symbol order, last price before mark.
    """
    span = gap_span(window)
    if isinstance(symbols, str) or not isinstance(symbols, Collection):
        raise TypeError("symbols must be a collection of exchange symbols")
    unique = sorted({_symbol(symbol) for symbol in symbols})
    if span.bars > GAP_MAX_BARS:
        return None
    return tuple(
        GapKlineRequest(
            symbol=symbol,
            kind=kind,
            interval=GAP_INTERVAL,
            start_ms=span.first_open_ms,
            end_ms=span.end_ms,
            limit=span.bars,
        )
        for symbol in unique
        for kind in GapKlineKind
    )


def _minute_bar(bar: KlineBar | MarkPriceBar) -> bool:
    return bar.open_time_ms % MINUTE_MS == 0 and bar.close_time_ms == bar.open_time_ms + (
        MINUTE_MS - 1
    )


def gap_coverage(window: OutageWindow, bars: tuple[KlineBar, ...] | MarkPriceKlinePage) -> bool:
    """True only when every 1m bar of the widened gap is present, contiguous and 1m shaped.

    ``bars`` is a tuple of REST ``KlineBar`` rows or one ``MarkPriceKlinePage``. A page of another
    interval, a bar that is not one minute, an unordered or repeated open and a missing minute are
    all "not covered" (the caller's invalidation is then UNKNOWN). Bars outside the gap are
    ignored.
    """
    span = gap_span(window)
    rows: tuple[KlineBar | MarkPriceBar, ...]
    if type(bars) is MarkPriceKlinePage:
        if bars.interval != GAP_INTERVAL:
            return False
        rows = bars.bars
    elif isinstance(bars, tuple) and all(type(bar) is KlineBar for bar in bars):
        rows = bars
    else:
        raise TypeError("bars must be a tuple of KlineBar or a MarkPriceKlinePage")
    if not all(_minute_bar(bar) for bar in rows):
        return False
    opens = [bar.open_time_ms for bar in rows]
    if any(right <= left for left, right in pairwise(opens)):
        return False
    inside = [moment for moment in opens if span.first_open_ms <= moment <= span.last_open_ms]
    return len(inside) == span.bars


def gap_invalidation(
    *, coverage_ok: bool, per_bar_crossed: Sequence[bool | None]
) -> InvalidationState:
    """CROSSED on any crossing; NOT_CROSSED only with full coverage and every bar False.

    A None (a bar whose crossing could not be decided), missing coverage or no bar at all is
    UNKNOWN; UNKNOWN is never read as NOT_CROSSED.
    """
    if type(coverage_ok) is not bool:
        raise TypeError("coverage_ok must be a native bool")
    if type(per_bar_crossed) is not tuple or any(
        value is not None and type(value) is not bool for value in per_bar_crossed
    ):
        raise TypeError("per_bar_crossed must be a tuple of bool or None")
    if any(value is True for value in per_bar_crossed):
        return InvalidationState.CROSSED
    if not coverage_ok or not per_bar_crossed or any(value is None for value in per_bar_crossed):
        return InvalidationState.UNKNOWN
    return InvalidationState.NOT_CROSSED


@dataclass(frozen=True, slots=True)
class RestartActions:
    """What S13 does after a restart, per plan and per arming, in id order.

    ``rearm_requests`` names every arming DISARMED_AFTER_GAP (an immediate re-arm request each);
    ``all_plans_invalidated`` is True when the gap is above 900 s.
    """

    plans: tuple[tuple[str, PlanGapDecision], ...]
    armings: tuple[tuple[str, ArmingDecision], ...]
    rearm_requests: tuple[str, ...]
    all_plans_invalidated: bool


def restart_actions(
    gap_s: int, plans: Mapping[str, InvalidationState], armings: Collection[str]
) -> RestartActions:
    """Apply ``evaluate_plan_gap`` to every pre-gap plan and ``evaluate_arming`` to every arming.

    ``plans`` maps each unexpired pre-gap plan id to its gap invalidation (``gap_invalidation``);
    ``armings`` are the arm ids valid before the gap.
    """
    if not isinstance(plans, Mapping):
        raise TypeError("plans must map plan ids to InvalidationState")
    if isinstance(armings, str) or not isinstance(armings, Collection):
        raise TypeError("armings must be a collection of arm ids")
    arm_ids = list(armings)
    for arm_id in arm_ids:
        if type(arm_id) is not str or _ARM_ID.fullmatch(arm_id) is None:
            raise ValueError("armings must hold arm ids")
    if len(set(arm_ids)) != len(arm_ids):
        raise ValueError("armings must not repeat an arm id")
    for plan_id in plans:
        if type(plan_id) is not str or _PLAN_ID.fullmatch(plan_id) is None:
            raise ValueError("plans must be keyed by plan ids")
    plan_rows = tuple(
        (plan_id, evaluate_plan_gap(gap_s, plans[plan_id])) for plan_id in sorted(plans)
    )
    arming = evaluate_arming(gap_s)
    arming_rows = tuple((arm_id, arming) for arm_id in sorted(arm_ids))
    rearm = tuple(arm_id for arm_id, row in arming_rows if row is ArmingDecision.DISARMED_AFTER_GAP)
    return RestartActions(
        plans=plan_rows,
        armings=arming_rows,
        rearm_requests=rearm,
        all_plans_invalidated=gap_s > PLAN_MAX_GAP_S,
    )
