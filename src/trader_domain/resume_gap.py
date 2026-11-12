"""Pure S13 gap evidence for FN25: the gap klines to read, their coverage and the restart actions.

Owner document: .cache/p17-design/PLAN.md task FN25, S13 (amends P10 :1592 and brain AMENDMENT 4),
and the request-weight table (:1737):

* an arming survives only a gap <= 120 s, else DISARMED_AFTER_GAP and an immediate re-arm request;
* an unexpired plan reloads only if its invalidation was NOT crossed in the gap, checked against
  REST 1m and mark klines of the gap (one request per plan symbol, at most 1500 bars); crossed or
  unknown means INVALIDATED_IN_GAP;
* a gap above 900 s invalidates all pre-gap plans;
* the S13 gap klines cost at most 10 weight per plan symbol (both series, each charged by
  ``candles.kline_weight``) and cover at most 40 plan symbols.

The gap in whole seconds comes from the window and is rounded UP (``gap_seconds``): 900.9 s is
901 s, never 900. The window [alive.ts, this process start] is itself an upper bound of the real
outage: the crashed process may have run after alive.ts, never before it.

The gap read covers the outage window widened by its precision on both sides
(``[start_ms - precision_ms, end_ms + precision_ms]``): the crashed process may have run up to one
heartbeat interval after alive.ts. A wider read only adds bars to check, so it can turn a reload
into INVALIDATED_IN_GAP and never the reverse; it also covers the local-versus-exchange clock skew
(S2: at most 500 ms, below the smallest precision of one second).

``gap_kline_requests`` builds requests only when they can change a plan and fit the bounds
(``GapRead.status``): NOT_NEEDED (no plan symbol, or a gap above 900 s that already invalidates
every plan), TOO_LONG (more than 1500 one-minute bars: no single request covers them) and
OVER_BUDGET (above 10 weight per symbol or above 40 symbols) build none. TOO_LONG and OVER_BUDGET
leave the invalidation of every plan UNKNOWN, never a check of a truncated read.

The last gap bar is usually still forming when S13 runs, and klines pages carry closed bars only.
``GapSpan.all_closed_exch_ms`` is the earliest exchange time at which every gap bar is closed. A
page read before it is NOT_READY (``gap_coverage``): never missing coverage and never NOT_CROSSED.
The decision to wait and read again belongs to the runtime.

Each page is bound to its request (symbol, interval, series, end_ms and limit); a page that differs
is refused. This module evaluates no plan predicate (plan_eval is Phase 10's): the per-bar crossing
results of both series are supplied by the caller, ``None`` for a bar whose crossing could not be
decided.

Pure L0: no I/O, no clock, no settings.
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from trader_domain.arming import ARM_ID_PREFIX
from trader_domain.candles import KLINE_MAX_LIMIT, is_bar_closed, kline_weight
from trader_domain.canonical_json import CONTENT_ID_CHARS, CROCKFORD_ALPHABET
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.mark_price_klines import MarkPriceBar, MarkPriceKlinePage
from trader_domain.market_models import KlineBar, KlinePage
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
GAP_MAX_WEIGHT_PER_SYMBOL: Final = 10
"""PLAN.md :1737: the S13 gap klines of one plan symbol (both series) cost at most 10 weight."""
GAP_MAX_SYMBOLS: Final = 40
"""PLAN.md :1737: the S13 gap klines cover at most 40 plan symbols."""

_MS_PER_S: Final = 1_000
_PAIR: Final = 2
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


def gap_seconds(window: OutageWindow) -> int:
    """The outage in whole seconds, rounded UP: an upper bound, so 900.9 s is 901 and never 900."""
    checked = _window(window)
    return -(-checked.duration_ms // _MS_PER_S)


@dataclass(frozen=True, slots=True)
class GapSpan:
    """The 1m bar opens a gap check must cover: ``first_open_ms`` .. ``last_open_ms`` inclusive."""

    first_open_ms: int
    last_open_ms: int
    end_ms: int

    @property
    def bars(self) -> int:
        return (self.last_open_ms - self.first_open_ms) // MINUTE_MS + 1

    @property
    def opens(self) -> tuple[int, ...]:
        """Every 1m bar open of the span, oldest first."""
        return tuple(range(self.first_open_ms, self.last_open_ms + MINUTE_MS, MINUTE_MS))

    @property
    def all_closed_exch_ms(self) -> int:
        """The earliest exchange time at which every gap bar is closed: the last bar's close time.

        With an exchange clock estimate ``exchange_now_ms`` of half-width ``uncertainty_ms`` the
        gap is closed once ``candles.is_bar_closed(all_closed_exch_ms, exchange_now_ms,
        uncertainty_ms)`` holds; a page read earlier can only be NOT_READY.
        """
        return self.last_open_ms + MINUTE_MS - 1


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
    """One REST klines request of the gap: symbol, series, 1m, ``[start_ms, end_ms]``, limit.

    ``limit`` is the bar count from the bar open ``start_ms`` to the bar holding ``end_ms`` (the
    request's endTime), at most 1500; a request that disagrees with itself is refused.
    """

    symbol: str
    kind: GapKlineKind
    interval: str
    start_ms: int
    end_ms: int
    limit: int

    def __post_init__(self) -> None:
        _symbol(self.symbol)
        if type(self.kind) is not GapKlineKind:
            raise TypeError("kind must be a GapKlineKind")
        if type(self.interval) is not str or self.interval != GAP_INTERVAL:
            raise ValueError("interval must be the 1m gap interval")
        for name, value in (
            ("start_ms", self.start_ms),
            ("end_ms", self.end_ms),
            ("limit", self.limit),
        ):
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative native integer")
        if self.start_ms % MINUTE_MS or self.end_ms < self.start_ms:
            raise ValueError("start_ms must be a 1m bar open at or before end_ms")
        if self.limit != self.span.bars or self.limit > GAP_MAX_BARS:
            raise ValueError("limit must be the gap's bar count, at most 1500")

    @property
    def span(self) -> GapSpan:
        """The 1m bar opens this request covers."""
        return GapSpan(
            first_open_ms=self.start_ms,
            last_open_ms=self.end_ms - self.end_ms % MINUTE_MS,
            end_ms=self.end_ms,
        )


class GapReadStatus(StrEnum):
    """Why S13 reads the gap klines, or why it builds no request."""

    READ = "READ"
    NOT_NEEDED = "NOT_NEEDED"
    TOO_LONG = "TOO_LONG"
    OVER_BUDGET = "OVER_BUDGET"


@dataclass(frozen=True, slots=True)
class GapRead:
    """The S13 gap read: ``requests`` is non-empty only when ``status`` is READ.

    READ: one last-price and one mark request per plan symbol, in symbol order, last price before
    mark. NOT_NEEDED: no plan symbol, or ``gap_s`` above 900 s (every plan INVALIDATED_IN_GAP).
    TOO_LONG and OVER_BUDGET: no request, and the invalidation of every plan is UNKNOWN.
    """

    status: GapReadStatus
    gap_s: int
    span: GapSpan
    symbols: tuple[str, ...]
    requests: tuple[GapKlineRequest, ...]


def _symbol_weight(bars: int) -> int:
    """Both series of one symbol, each charged by ``candles.kline_weight``."""
    return kline_weight(bars) * len(GapKlineKind)


def _read_status(gap_s: int, span: GapSpan, symbols: int) -> GapReadStatus:
    if gap_s > PLAN_MAX_GAP_S or not symbols:
        return GapReadStatus.NOT_NEEDED
    if span.bars > GAP_MAX_BARS:
        return GapReadStatus.TOO_LONG
    if symbols > GAP_MAX_SYMBOLS or _symbol_weight(span.bars) > GAP_MAX_WEIGHT_PER_SYMBOL:
        return GapReadStatus.OVER_BUDGET
    return GapReadStatus.READ


def gap_kline_requests(window: OutageWindow, symbols: Collection[str]) -> GapRead:
    """The S13 gap read of the plan symbols: its status and, when READ, its requests.

    Symbols repeated by several plans give one pair of requests each. A gap that cannot be read
    within the bounds builds no request at all (TOO_LONG, OVER_BUDGET): its plans are UNKNOWN,
    never checked against a truncated read.
    """
    span = gap_span(window)
    if isinstance(symbols, str) or not isinstance(symbols, Collection):
        raise TypeError("symbols must be a collection of exchange symbols")
    unique = tuple(sorted({_symbol(symbol) for symbol in symbols}))
    gap_s = gap_seconds(window)
    status = _read_status(gap_s, span, len(unique))
    requests: tuple[GapKlineRequest, ...] = ()
    if status is GapReadStatus.READ:
        requests = tuple(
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
    return GapRead(status=status, gap_s=gap_s, span=span, symbols=unique, requests=requests)


class GapCoverage(StrEnum):
    """What one bound page proves about the gap bars of its request."""

    COVERED = "COVERED"
    MISSING = "MISSING"
    NOT_READY = "NOT_READY"


def _bound_page(request: GapKlineRequest, page: KlinePage | MarkPriceKlinePage) -> None:
    """Refuse a page that is not the answer to ``request``."""
    if type(request) is not GapKlineRequest:
        raise TypeError("request must be a GapKlineRequest")
    if type(page) is not KlinePage and type(page) is not MarkPriceKlinePage:
        raise TypeError("page must be a KlinePage or a MarkPriceKlinePage")
    mark = type(page) is MarkPriceKlinePage
    series = GapKlineKind.MARK_PRICE if mark else GapKlineKind.LAST_PRICE
    if series is not request.kind:
        raise ValueError("the page's series differs from the request")
    for name, answered, asked in (
        ("symbol", page.symbol, request.symbol),
        ("interval", page.interval, request.interval),
        ("end_ms", page.end_ms, request.end_ms),
        ("requested_limit", page.requested_limit, request.limit),
    ):
        if answered != asked:
            raise ValueError(f"the page's {name} differs from the request")


def _ready(span: GapSpan, page: KlinePage | MarkPriceKlinePage) -> bool:
    """Whether every gap bar was closed when the page was read.

    The producer held back every row not closed at its exchange clock cut (``forming_dropped``);
    the request's endTime lies in the last gap bar, so a held-back row means a gap bar was still
    forming. A mark page also carries that cut, which must reach ``all_closed_exch_ms``.
    """
    if type(page.forming_dropped) is not bool:
        raise TypeError("the page must carry a native forming flag")
    if page.forming_dropped:
        return False
    if type(page) is MarkPriceKlinePage:
        return is_bar_closed(span.all_closed_exch_ms, page.exchange_now_ms, page.uncertainty_ms)
    return True


def _minute_bar(bar: KlineBar | MarkPriceBar) -> bool:
    return bar.open_time_ms % MINUTE_MS == 0 and bar.close_time_ms == bar.open_time_ms + (
        MINUTE_MS - 1
    )


def gap_coverage(request: GapKlineRequest, page: KlinePage | MarkPriceKlinePage) -> GapCoverage:
    """COVERED only when every 1m bar of the request's gap is in its page, contiguous and 1m.

    ``page`` is the ``KlinePage`` (LAST_PRICE) or ``MarkPriceKlinePage`` (MARK_PRICE) answering
    ``request``; one of another series, symbol, interval, end_ms or limit is refused. A page read
    before every gap bar closed is NOT_READY. A bar that is not one minute or a missing minute is
    MISSING (the caller's invalidation is then UNKNOWN); a bar outside the gap proves nothing.
    """
    _bound_page(request, page)
    span = request.span
    if not _ready(span, page):
        return GapCoverage.NOT_READY
    if not all(_minute_bar(bar) for bar in page.bars):
        return GapCoverage.MISSING
    inside = tuple(
        bar.open_time_ms
        for bar in page.bars
        if span.first_open_ms <= bar.open_time_ms <= span.last_open_ms
    )
    return GapCoverage.COVERED if inside == span.opens else GapCoverage.MISSING


@dataclass(frozen=True, slots=True)
class GapSeries:
    """One series' S13 evidence for one plan: its request, its page's coverage, its bar results.

    ``crossed`` holds one ``(open_time_ms, result)`` pair per gap bar of ``request``, in open
    order; ``result`` is the plan invalidation's crossing on that bar, None when undecided.
    """

    request: GapKlineRequest
    coverage: GapCoverage
    crossed: tuple[tuple[int, bool | None], ...]


def _bar_result(row: object) -> bool:
    return (
        type(row) is tuple
        and len(row) == _PAIR
        and type(row[0]) is int
        and (row[1] is None or type(row[1]) is bool)
    )


def _series_results(series: object, kind: GapKlineKind) -> tuple[bool | None, ...]:
    """The bar results of one series: exactly one per gap bar, in open order."""
    if type(series) is not GapSeries or type(series.request) is not GapKlineRequest:
        raise TypeError("each series must be a GapSeries of a GapKlineRequest")
    if series.request.kind is not kind:
        raise ValueError(f"the {kind} series must carry a {kind} request")
    if type(series.coverage) is not GapCoverage:
        raise TypeError("coverage must be a GapCoverage")
    rows = series.crossed
    if type(rows) is not tuple or not all(_bar_result(row) for row in rows):
        raise TypeError("crossed must be a tuple of (open_time_ms, bool | None) pairs")
    span = series.request.span
    if len(rows) != span.bars:
        raise ValueError("crossed must hold exactly one result per gap bar")
    if tuple(moment for moment, _ in rows) != span.opens:
        raise ValueError("crossed must follow the gap bar opens in open order")
    return tuple(result for _, result in rows)


def gap_invalidation(*, last_price: GapSeries, mark_price: GapSeries) -> InvalidationState:
    """CROSSED on any crossing; NOT_CROSSED only when both series are COVERED and all bars False.

    Both series are required, each with exactly one result per gap bar in open order, for the same
    symbol and gap; a missing, extra or reordered result is a ValueError, never NOT_CROSSED. A None
    or a series that is MISSING or NOT_READY is UNKNOWN; UNKNOWN is never read as NOT_CROSSED.
    """
    results: list[bool | None] = []
    for series, kind in (
        (last_price, GapKlineKind.LAST_PRICE),
        (mark_price, GapKlineKind.MARK_PRICE),
    ):
        results.extend(_series_results(series, kind))
    last, mark = last_price.request, mark_price.request
    if (last.symbol, last.start_ms, last.end_ms) != (mark.symbol, mark.start_ms, mark.end_ms):
        raise ValueError("both series must be of the same symbol and gap")
    if any(value is True for value in results):
        return InvalidationState.CROSSED
    covered = all(series.coverage is GapCoverage.COVERED for series in (last_price, mark_price))
    if not covered or any(value is None for value in results):
        return InvalidationState.UNKNOWN
    return InvalidationState.NOT_CROSSED


@dataclass(frozen=True, slots=True)
class RestartActions:
    """What S13 does after a restart, per plan and per arming, in id order.

    ``gap_s`` is ``gap_seconds`` of the outage window, the gap every decision used;
    ``rearm_requests`` names every arming DISARMED_AFTER_GAP (an immediate re-arm request each);
    ``all_plans_invalidated`` is True when the gap is above 900 s.
    """

    gap_s: int
    plans: tuple[tuple[str, PlanGapDecision], ...]
    armings: tuple[tuple[str, ArmingDecision], ...]
    rearm_requests: tuple[str, ...]
    all_plans_invalidated: bool


def restart_actions(
    window: OutageWindow, plans: Mapping[str, InvalidationState], armings: Collection[str]
) -> RestartActions:
    """Apply ``evaluate_plan_gap`` to every pre-gap plan and ``evaluate_arming`` to every arming.

    The gap is ``gap_seconds(window)``, never a free number. ``plans`` maps each unexpired pre-gap
    plan id to its gap invalidation (``gap_invalidation``, UNKNOWN when it was not read);
    ``armings`` are the arm ids valid before the gap.
    """
    gap_s = gap_seconds(window)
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
        gap_s=gap_s,
        plans=plan_rows,
        armings=arming_rows,
        rearm_requests=rearm,
        all_plans_invalidated=gap_s > PLAN_MAX_GAP_S,
    )
