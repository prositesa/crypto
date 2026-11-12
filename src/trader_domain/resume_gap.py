"""Pure S13 gap evidence for FN25: the gap klines to read, their coverage and the restart actions.

Owner document: .cache/p17-design/PLAN.md task FN25, S13 (amends P10 :1592 and brain AMENDMENT 4),
and the Binance request-weight table (:1727, one IP pool for fapi and dapi; :1737):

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

S13 reads the gap on Binance only (USD-M and COIN-M, one IP pool): the mark klines page
(``MarkPriceKlinePage``) exists for the Binance segments only. Two venues list BTCUSDT, so every
plan symbol is a closed (venue, symbol) row, ``venues.InstrumentKey``. A plan instrument of
another venue gets no request (``GapRead.other_venues``) and its plan stays UNKNOWN, so
INVALIDATED_IN_GAP: this module never reads another venue. ``require_binance_segment`` guards
each Binance-only path: a request, the binding of a page to its request, and a plan's evidence.

``gap_kline_requests`` builds requests only when they can change a plan and fit the bounds
(``GapRead.status``): NOT_NEEDED (no Binance plan instrument, or a gap above 900 s that already
invalidates every plan), TOO_LONG (more than 1500 one-minute bars: no single request covers them)
and OVER_BUDGET (above 10 weight per symbol or above 40 instruments) build none. TOO_LONG and
OVER_BUDGET leave the invalidation of every plan UNKNOWN, never a check of a truncated read. The
bounds hold at the decision as well: ``GapKlineRequest`` refuses a request whose two series would
cost above 10 weight, and ``restart_actions`` applies the same ``_read_status`` to the distinct
instruments of the evidence it is given, so evidence outside the bounds leaves every plan UNKNOWN.

The last gap bar is usually still forming when S13 runs, and klines pages carry closed bars only.
``GapSpan.all_closed_exch_ms`` is the earliest exchange time at which every gap bar is closed. A
page read before it is NOT_READY (``gap_coverage``): never missing coverage and never NOT_CROSSED.
``restart_actions`` refuses NOT_READY evidence with a ValueError, never turning it silently into
INVALIDATED_IN_GAP: the runtime waits for ``GapSpan.all_closed_exch_ms`` and reads again.

Each page is bound to its request (venue, symbol, interval, series, end_ms and limit); a page that
differs is refused. The decisions read the pages themselves: a ``GapSeries`` carries its page and
its ``coverage`` is derived from it, never set by the caller; ``gap_invalidation`` derives the
coverage of each series again from its page; ``restart_actions`` takes each plan's
``PlanGapInput`` (its instrument and its ``GapEvidence``, or None: UNKNOWN) and checks that the
evidence is of that instrument and covers this window's gap. RELOADABLE is never reached on a
caller label or a bare InvalidationState. This module evaluates no plan predicate (plan_eval is
Phase 10's): the per-bar crossing results of both series are supplied by the caller, ``None`` for
a bar whose crossing could not be decided, and a decided result is accepted only on a bar its page
contains.

Pure L0: no I/O, no clock, no settings.
"""

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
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
from trader_domain.venues import (
    BINANCE_SEGMENTS,
    ContractVenue,
    InstrumentKey,
    require_binance_segment,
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


def _instrument(value: object) -> InstrumentKey:
    """A closed (venue, symbol) row: an ``InstrumentKey`` with a native segment and symbol."""
    if type(value) is not InstrumentKey or type(value.segment) is not ContractVenue:
        raise TypeError("each plan instrument must be an InstrumentKey (venue and symbol)")
    _symbol(value.symbol)
    return value


def _binance(instrument: InstrumentKey) -> bool:
    """Whether S13 reads ``instrument``: only a Binance segment (one IP pool, PLAN.md :1727)."""
    return instrument.segment in BINANCE_SEGMENTS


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


def _symbol_weight(bars: int) -> int:
    """Both series of one symbol, each charged by ``candles.kline_weight``."""
    return kline_weight(bars) * len(GapKlineKind)


@dataclass(frozen=True, slots=True)
class GapKlineRequest:
    """One Binance REST klines request of the gap: venue, symbol, series, 1m, its span and limit.

    ``venue`` is a Binance listing segment (``require_binance_segment``): S13 reads no other
    venue. ``limit`` is the bar count from the bar open ``start_ms`` to the bar holding ``end_ms``
    (the request's endTime), at most 1500, and the two series of one symbol at that limit cost at
    most 10 weight (PLAN.md :1737, ``candles.kline_weight``): at most 1000 bars. A request that
    disagrees with itself or exceeds that budget is refused.
    """

    venue: ContractVenue
    symbol: str
    kind: GapKlineKind
    interval: str
    start_ms: int
    end_ms: int
    limit: int

    def __post_init__(self) -> None:
        require_binance_segment(self.venue)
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
        if _symbol_weight(self.limit) > GAP_MAX_WEIGHT_PER_SYMBOL:
            raise ValueError("the two series of this gap would cost above 10 weight per symbol")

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

    ``instruments`` are the distinct Binance plan instruments in (venue, symbol) order; READ holds
    one last-price and one mark request for each, last price before mark. ``other_venues`` are the
    plan instruments of another venue: S13 never reads them and their plans stay UNKNOWN.
    NOT_NEEDED: no Binance plan instrument, or ``gap_s`` above 900 s (every plan
    INVALIDATED_IN_GAP). TOO_LONG and OVER_BUDGET: no request, and every plan is UNKNOWN.

    All or nothing: above 40 Binance instruments nothing is read, rather than 40 of them. PLAN.md
    :1737 caps the one-off read at 40 symbols and gives no rule for which plans would be read;
    reading the first 40 would reload plans chosen by their symbol order, not by anything about the
    plan. Leaving every plan UNKNOWN, so INVALIDATED_IN_GAP, is the outcome S13 already takes for
    an unread gap, and ``restart_actions`` applies the same rule to the evidence it is given.
    """

    status: GapReadStatus
    gap_s: int
    span: GapSpan
    instruments: tuple[InstrumentKey, ...]
    other_venues: tuple[InstrumentKey, ...]
    requests: tuple[GapKlineRequest, ...]


def _read_status(gap_s: int, span: GapSpan, symbols: int) -> GapReadStatus:
    """Whether a gap of ``span`` over ``symbols`` distinct Binance (venue, symbol) rows is read."""
    if gap_s > PLAN_MAX_GAP_S or not symbols:
        return GapReadStatus.NOT_NEEDED
    if span.bars > GAP_MAX_BARS:
        return GapReadStatus.TOO_LONG
    if symbols > GAP_MAX_SYMBOLS or _symbol_weight(span.bars) > GAP_MAX_WEIGHT_PER_SYMBOL:
        return GapReadStatus.OVER_BUDGET
    return GapReadStatus.READ


def gap_kline_requests(window: OutageWindow, instruments: Collection[InstrumentKey]) -> GapRead:
    """The S13 gap read of the plan instruments: its status and, when READ, its requests.

    ``instruments`` are closed (venue, symbol) rows, ``InstrumentKey``; one repeated by several
    plans gives one pair of requests. Only the Binance rows are read and counted against the
    bounds; a row of another venue gets no request (``GapRead.other_venues``) and its plans stay
    UNKNOWN. A gap that cannot be read within the bounds builds no request at all (TOO_LONG,
    OVER_BUDGET): its plans are UNKNOWN, never checked against a truncated read.
    """
    span = gap_span(window)
    given: object = instruments
    if isinstance(given, str) or not isinstance(given, Collection):
        raise TypeError("instruments must be a collection of InstrumentKey rows")
    unique = sorted({_instrument(row) for row in given})
    binance = tuple(row for row in unique if _binance(row))
    other = tuple(row for row in unique if not _binance(row))
    gap_s = gap_seconds(window)
    status = _read_status(gap_s, span, len(binance))
    requests: tuple[GapKlineRequest, ...] = ()
    if status is GapReadStatus.READ:
        requests = tuple(
            GapKlineRequest(
                venue=row.segment,
                symbol=row.symbol,
                kind=kind,
                interval=GAP_INTERVAL,
                start_ms=span.first_open_ms,
                end_ms=span.end_ms,
                limit=span.bars,
            )
            for row in binance
            for kind in GapKlineKind
        )
    return GapRead(
        status=status,
        gap_s=gap_s,
        span=span,
        instruments=binance,
        other_venues=other,
        requests=requests,
    )


class GapCoverage(StrEnum):
    """What one bound page proves about the gap bars of its request."""

    COVERED = "COVERED"
    MISSING = "MISSING"
    NOT_READY = "NOT_READY"


def _bound_page(request: GapKlineRequest, page: KlinePage | MarkPriceKlinePage) -> None:
    """Refuse a request of another venue than Binance, or a page that is not its answer."""
    if type(request) is not GapKlineRequest:
        raise TypeError("request must be a GapKlineRequest")
    require_binance_segment(request.venue)
    if type(page) is not KlinePage and type(page) is not MarkPriceKlinePage:
        raise TypeError("page must be a KlinePage or a MarkPriceKlinePage")
    mark = type(page) is MarkPriceKlinePage
    series = GapKlineKind.MARK_PRICE if mark else GapKlineKind.LAST_PRICE
    if series is not request.kind:
        raise ValueError("the page's series differs from the request")
    for name, answered, asked in (
        ("venue", page.venue, request.venue),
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
    ``request``; one of another series, venue, symbol, interval, end_ms or limit is refused, and
    so is a request of a venue other than Binance. A page read before every gap bar closed is
    NOT_READY. A bar that is not one minute or a missing minute is MISSING (the caller's
    invalidation is then UNKNOWN); a bar outside the gap proves nothing.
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
    """One series' S13 evidence for one plan: its request, the page answering it, its bar results.

    ``page`` is the ``KlinePage`` (LAST_PRICE) or ``MarkPriceKlinePage`` (MARK_PRICE) answering
    ``request``; a page of another request is refused here. ``coverage`` is derived from that page
    by ``gap_coverage`` and is never set by the caller; ``gap_invalidation`` derives it again from
    the page and never reads this field. ``crossed`` holds one ``(open_time_ms, result)`` pair per
    gap bar of ``request``, in open order; ``result`` is the plan invalidation's crossing on that
    bar, None when undecided, and always None for a bar the page does not contain.
    """

    request: GapKlineRequest
    page: KlinePage | MarkPriceKlinePage
    crossed: tuple[tuple[int, bool | None], ...]
    coverage: GapCoverage = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "coverage", gap_coverage(self.request, self.page))


def _bar_result(row: object) -> bool:
    return (
        type(row) is tuple
        and len(row) == _PAIR
        and type(row[0]) is int
        and (row[1] is None or type(row[1]) is bool)
    )


def _series_rows(series: object, kind: GapKlineKind) -> tuple[tuple[int, bool | None], ...]:
    """The bar results of one series: exactly one per gap bar, in open order."""
    if type(series) is not GapSeries or type(series.request) is not GapKlineRequest:
        raise TypeError("each series must be a GapSeries of a GapKlineRequest")
    if series.request.kind is not kind:
        raise ValueError(f"the {kind} series must carry a {kind} request")
    rows = series.crossed
    if type(rows) is not tuple or not all(_bar_result(row) for row in rows):
        raise TypeError("crossed must be a tuple of (open_time_ms, bool | None) pairs")
    span = series.request.span
    if len(rows) != span.bars:
        raise ValueError("crossed must hold exactly one result per gap bar")
    if tuple(moment for moment, _ in rows) != span.opens:
        raise ValueError("crossed must follow the gap bar opens in open order")
    return rows


def _page_results(
    page: KlinePage | MarkPriceKlinePage, rows: tuple[tuple[int, bool | None], ...]
) -> tuple[bool | None, ...]:
    """The results of ``rows``; each decided one must be on a bar the bound page contains."""
    present = frozenset(bar.open_time_ms for bar in page.bars)
    if any(result is not None and moment not in present for moment, result in rows):
        raise ValueError("a decided result must be on a bar the page contains")
    return tuple(result for _, result in rows)


def gap_invalidation(*, last_price: GapSeries, mark_price: GapSeries) -> InvalidationState:
    """CROSSED on any crossing; NOT_CROSSED only when both pages are COVERED and all bars False.

    Both series are required, each with exactly one result per gap bar in open order, for the same
    venue, symbol and gap; a missing, extra or reordered result is a ValueError, never NOT_CROSSED.
    The coverage of each series is derived here from its page by ``gap_coverage``, which refuses a
    page of another request; it is never read from a label. A decided result on a bar its page
    does not contain is a ValueError. A None, or a page that is MISSING or NOT_READY, is UNKNOWN;
    UNKNOWN is never read as NOT_CROSSED.
    """
    results: list[bool | None] = []
    coverages: list[GapCoverage] = []
    for series, kind in (
        (last_price, GapKlineKind.LAST_PRICE),
        (mark_price, GapKlineKind.MARK_PRICE),
    ):
        rows = _series_rows(series, kind)
        coverages.append(gap_coverage(series.request, series.page))
        results.extend(_page_results(series.page, rows))
    last, mark = last_price.request, mark_price.request
    if last.venue != mark.venue:
        raise ValueError("both series must be of the same venue")
    if (last.symbol, last.start_ms, last.end_ms) != (mark.symbol, mark.start_ms, mark.end_ms):
        raise ValueError("both series must be of the same symbol and gap")
    if any(value is True for value in results):
        return InvalidationState.CROSSED
    covered = all(coverage is GapCoverage.COVERED for coverage in coverages)
    if not covered or any(value is None for value in results):
        return InvalidationState.UNKNOWN
    return InvalidationState.NOT_CROSSED


@dataclass(frozen=True, slots=True)
class GapEvidence:
    """One plan's S13 gap evidence: the LAST_PRICE and MARK_PRICE series of its instrument's gap.

    A plain pair: ``restart_actions`` checks it and derives the plan's invalidation from its pages
    through ``gap_invalidation`` at the decision; nothing is trusted from its construction. Both
    pages must have been read once every gap bar closed (``GapSpan.all_closed_exch_ms``): evidence
    with a NOT_READY page is refused at the decision with a ValueError, never read as
    INVALIDATED_IN_GAP, so the runtime waits and reads again. A plan whose gap was not read has no
    evidence: None, which stays UNKNOWN.
    """

    last_price: GapSeries
    mark_price: GapSeries


@dataclass(frozen=True, slots=True)
class PlanGapInput:
    """One unexpired pre-gap plan at S13: its instrument (venue and symbol) and its gap evidence.

    ``evidence`` is the plan's ``GapEvidence``, or None when its gap was not read (NOT_NEEDED,
    TOO_LONG, OVER_BUDGET, a venue other than Binance, or not read yet): None is UNKNOWN. A plain
    record like ``GapEvidence``: ``restart_actions`` checks every field at the decision.
    """

    instrument: InstrumentKey
    evidence: GapEvidence | None


def _plan_input(value: object) -> tuple[InstrumentKey, object]:
    """A plan's instrument, checked, and its evidence, checked later by ``_plan_invalidation``."""
    if type(value) is not PlanGapInput:
        raise TypeError("each plan maps to its PlanGapInput (instrument and evidence)")
    return _instrument(value.instrument), value.evidence


def _plan_invalidation(
    instrument: InstrumentKey, evidence: object, span: GapSpan, status: GapReadStatus
) -> InvalidationState:
    """A plan's gap invalidation, derived from its evidence; None (gap not read) is UNKNOWN.

    The evidence must be Binance evidence of the plan's own instrument, cover this window's gap
    and have been read once every gap bar closed; anything else is refused. ``status`` is
    ``_read_status`` of this window over the distinct instruments of all the evidence: when it is
    not READ the gap could not be read within the bounds and the invalidation is UNKNOWN.
    """
    if evidence is None:
        return InvalidationState.UNKNOWN
    if type(evidence) is not GapEvidence:
        raise TypeError("a plan's evidence is a GapEvidence, or None when its gap was not read")
    require_binance_segment(instrument.segment)
    state = gap_invalidation(last_price=evidence.last_price, mark_price=evidence.mark_price)
    if evidence.last_price.request.span != span:
        raise ValueError("the gap evidence must cover this outage window's gap")
    plan_row = (instrument.segment, instrument.symbol)
    pair = (evidence.last_price, evidence.mark_price)
    if any((series.request.venue, series.request.symbol) != plan_row for series in pair):
        raise ValueError("the gap evidence must be of the plan's venue and symbol")
    if any(gap_coverage(series.request, series.page) is GapCoverage.NOT_READY for series in pair):
        raise ValueError(
            "the gap evidence was read before every gap bar closed: "
            "wait for GapSpan.all_closed_exch_ms and read it again"
        )
    if status is not GapReadStatus.READ:
        return InvalidationState.UNKNOWN
    return state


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
    window: OutageWindow, plans: Mapping[str, PlanGapInput], armings: Collection[str]
) -> RestartActions:
    """Apply ``evaluate_plan_gap`` to every pre-gap plan and ``evaluate_arming`` to every arming.

    The gap is ``gap_seconds(window)``, never a free number. ``plans`` maps each unexpired pre-gap
    plan id to its ``PlanGapInput``: its instrument (venue and symbol) and its ``GapEvidence``, or
    None when its gap was not read (NOT_NEEDED, TOO_LONG, OVER_BUDGET, a venue other than Binance):
    None is UNKNOWN. The invalidation is derived here from the evidence by ``gap_invalidation``.
    Evidence is refused (ValueError) when it is of another venue or symbol than its plan, when it
    does not cover this window's gap, or when one of its pages is NOT_READY: the runtime must wait
    for ``GapSpan.all_closed_exch_ms`` and read again before it decides, because a decision taken
    earlier would turn every plan INVALIDATED_IN_GAP for good. The bounds hold here too:
    ``_read_status`` of this window over the distinct instruments of the evidence must be READ, so
    evidence of more than 40 instruments, or of a gap above the bar or weight bounds, leaves every
    plan UNKNOWN. A bare InvalidationState is refused, so RELOADABLE is never reached without pages
    bound to the gap's requests. ``armings`` are the arm ids valid before the gap.
    """
    gap_s = gap_seconds(window)
    span = gap_span(window)
    if not isinstance(plans, Mapping):
        raise TypeError("plans must map plan ids to their PlanGapInput")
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
    rows = {plan_id: _plan_input(plans[plan_id]) for plan_id in plans}
    evidence_rows = {instrument for instrument, evidence in rows.values() if evidence is not None}
    status = _read_status(gap_s, span, len(evidence_rows))
    plan_rows = tuple(
        (plan_id, evaluate_plan_gap(gap_s, _plan_invalidation(*rows[plan_id], span, status)))
        for plan_id in sorted(rows)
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
