"""BT6 Stage 0 REST gap fills behind injected ports: plan, pace, fetch, validate, normalise.

Owner document: .cache/p12-design/PLAN.md BT6 ("REST gap fills of Stage 0, paced in the DATA
lane", key ``lab.backfill.max_weight_per_min`` 300 in the night window only, "funding interval
derived from rows", mutation "8 h funding assumed"), section 4.7 Stages, Stage 0 row (BTC 1m
2019-09-08..2019-12-30, "about 327 pages", an ESTIMATE; USD-M funding gaps; the current-day
tail) and the cost table row "night REST backfill <= 300 weight per minute, Stage 0 only";
laws S2, S3, S6, S10.

Every effect is INJECTED (AR-P-12-LABDATA forbids ``trader.adapters``, network, clock and
configuration imports here): the kline and funding fetch ports, the already-held bars and the
sink. The weight cap is a supplied VALUE (the composition root reads the key), the current time
is an argument, nothing reads a clock or sleeps. Only GET reads are planned (S3).

1. ``plan_backfill`` (pure, deterministic): typed gaps become page requests in canonical order.
   A kline page asks for ``limit`` bars ending at ``end_ms`` (the exchange ``endTime``, as
   ``MarketRest.fetch_klines`` takes it): the newest page ends at ``bar_close_ms`` of the last
   missing bar and each older page ends at ``earlier_page_end_ms`` of the page after it, so the
   pages tile a gap without overlap or hole; the oldest page asks only for what remains. The
   weight of a page is ``kline_weight(limit)``. A funding window is one existing L0
   ``UsdFundingHistoryRequest`` (USD-M, inclusive window, at most 1000 rows); it spans at most
   ``limit - 1`` settlements at the supplied densest spacing, so a full answer means a denser
   series than declared and is refused, never silently truncated.
2. ``schedule_requests`` (pure): each request in order gets a minute slot; no slot's weight
   exceeds ``max_weight_per_min`` and every slot lies wholly inside a supplied night window.
   Slots are calendar minutes, the window the exchange's per-minute weight counter uses.
3. ``BackfillExecutor``: runs one due slot at a time (``now_ms`` inside the slot minute; a slot
   is claimed before its first await, so it never runs twice at once), calls the injected port
   per request and validates every answer completely before keeping any of it: a page whose
   newest bar is not closed at ``now_ms`` and a funding window that ends after ``now_ms`` are
   never sent; closed bars only, none newer than the requested range, strictly increasing, no
   duplicates, the series (venue, symbol, interval, kind) and the request echo match,
   already-held overlap equal in the stored int64 columns or refused. ``finish`` normalises new
   bars into one ``BarChunk`` per (series, epoch, UTC day) and funding rows into
   ``FundingSettled`` with the interval observed from the rows
   (``universe.observed_funding_spacing``), never an assumed 8 h and never across a funding
   window that came back empty. Bars no page returned are reported as NO_DATA with their exact
   intervals, never interpolated.

The kline port answers the way ``MarketClient.fetch_klines`` asks: ``limit`` and ``endTime``
only, no start time, so the venue returns the newest ``limit`` bars that open at or before
``end_ms``. A bar newer than the page's own range is refused (OUT_OF_RANGE). When the venue lacks
bars of the range, the answer reaches OLDER bars instead: the bars of the range are kept, its
missing open times stay missing and are reported as NO_DATA, and nothing older is written from
that page (never stitched). Older bars inside the gap are a second reading of the older pages
that cover them: ``finish`` refuses the run (ANSWER_CONFLICT) unless those pages answered
exactly the same bars there, byte-equal in the stored columns. Older bars before the gap are
counted (``bars_outside_gap``) and not kept. A short answer holds the whole venue history up to
``end_ms`` (``page_ends_history``, the existing L0 rule for a new listing): in a BACKWARD run the
older pages of that gap are not requested, except a page that holds one of the older bars an
answer showed, which is still sent to confirm them; the bars of the pages not requested are
reported as NO_DATA.

A refusal raises ``BackfillRefusedError`` (a ValueError) and fails the executor closed: the sink
is written only by ``finish``, after every chunk and event is built, so nothing of a refused run
reaches it.
"""

import hashlib
import zlib
from bisect import bisect_left, bisect_right
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final, Protocol

from trader.labdata.universe import observed_funding_spacing
from trader_domain.bar_chunk import (
    DAY_MS,
    DEFAULT_COMPRESSION_LEVEL,
    MAX_CHUNK_ROWS,
    BarChunk,
    ChunkSpec,
)
from trader_domain.candles import (
    KLINE_MAX_LIMIT,
    MAX_PLAN_PAGES,
    PAGE_LIMIT,
    Candle,
    CandleKind,
    CandleSource,
    Timeframe,
    bar_close_ms,
    earlier_page_end_ms,
    is_bar_closed,
    kline_weight,
    page_ends_history,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.funding_history import FUNDING_HISTORY_MAX_LIMIT
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.manage_vocab import FundingModel as ReplayFundingModel
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.replay_events import CandleData, FundingSettled
from trader_domain.risk_money import FundingModel, funding_model_of
from trader_domain.usdm_funding_history import (
    UsdFundingHistoryPage,
    UsdFundingHistoryRequest,
    UsdFundingHistoryRow,
)
from trader_domain.venues import InstrumentKey, margin_model_of

MINUTE_MS: Final = 60_000
"""One weight slot: the calendar minute of the exchange's per-minute weight counter."""
HOUR_MS: Final = 3_600_000
FUNDING_MIN_INTERVAL_MS: Final = HOUR_MS
"""The densest funding spacing a window is sized for by default (1 h, the shortest interval of the
plan's 1 h / 4 h / 8 h fixtures). It sizes windows only; an emitted interval is always observed."""
FUNDING_WEIGHT: Final = 1
"""Match USD_M_FUNDING_HISTORY minimum weight 1 as conservative request overhead.
The adapter separately enforces the shared fundingRate/fundingInfo request quota; this is
not a claim that Binance documents a per-request weight of 1. The injected port uses that
existing adapter and quota, with no new downloader.
"""
MAX_GAPS: Final = 10_000
"""Engineering bound, no document id: gaps of one kind in one plan."""
MAX_WINDOWS: Final = 10_000
"""Engineering bound, no document id: night windows of one schedule."""
MAX_PLAN_BARS: Final = 500_000
"""Engineering bound, no document id: kline bars one run holds before ``finish`` writes them.
The Stage 0 BTC window is 162,720 one-minute bars; a larger backfill is split into runs."""
MAX_TIME_MS: Final = INT64_MAX // NS_PER_MS
SOURCE_REF: Final = "rest-backfill:fundingRate"
"""The ``source_ref`` of every FundingSettled this module emits (the REST funding history)."""


class Direction(StrEnum):
    """BACKWARD: newest page of a gap first (a short page ends history). FORWARD: oldest first."""

    BACKWARD = "BACKWARD"
    FORWARD = "FORWARD"


class BackfillRefusal(StrEnum):
    GAP_INVALID = "GAP_INVALID"
    GAP_OVERLAP = "GAP_OVERLAP"
    PLAN_INVALID = "PLAN_INVALID"
    PLAN_TOO_LARGE = "PLAN_TOO_LARGE"
    WINDOW_INVALID = "WINDOW_INVALID"
    WINDOW_EXHAUSTED = "WINDOW_EXHAUSTED"
    REQUEST_OVER_CAP = "REQUEST_OVER_CAP"
    SCHEDULE_INVALID = "SCHEDULE_INVALID"
    SLOT_ORDER = "SLOT_ORDER"
    SLOT_NOT_DUE = "SLOT_NOT_DUE"
    PORT_ASYNC = "PORT_ASYNC"
    PAGE_TYPE = "PAGE_TYPE"
    PAGE_SERIES = "PAGE_SERIES"
    PAGE_REQUEST = "PAGE_REQUEST"
    PAGE_INVALID = "PAGE_INVALID"
    PAGE_ORDER = "PAGE_ORDER"
    DUPLICATE = "DUPLICATE"
    FORMING_BAR = "FORMING_BAR"
    FUTURE_WINDOW = "FUTURE_WINDOW"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    OFF_SCALE = "OFF_SCALE"
    HELD_INVALID = "HELD_INVALID"
    OVERLAP_CONFLICT = "OVERLAP_CONFLICT"
    ANSWER_CONFLICT = "ANSWER_CONFLICT"
    FUNDING_TYPE = "FUNDING_TYPE"
    FUNDING_REQUEST = "FUNDING_REQUEST"
    FUNDING_PAGE_FULL = "FUNDING_PAGE_FULL"
    NOT_COMPLETE = "NOT_COMPLETE"
    EXECUTOR_CLOSED = "EXECUTOR_CLOSED"


class BackfillRefusedError(ValueError):
    """A plan, schedule, answer or run refused for a typed reason; the sink is not written."""

    def __init__(self, reason: BackfillRefusal, detail: str) -> None:
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason
        self.detail = detail


def _refuse(reason: BackfillRefusal, detail: str) -> BackfillRefusedError:
    return BackfillRefusedError(reason, detail)


def _time(value: object, reason: BackfillRefusal, name: str) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TIME_MS:
        raise _refuse(reason, f"{name} is a plain int millisecond time")
    return value


def _count(value: object, reason: BackfillRefusal, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise _refuse(reason, f"{name} is an int from {low} to {high}")
    return value


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


# ---------------------------------------------------------------------------------------------
# Gaps and requests
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class KlineGap:
    """Missing bars of one series: open times ``start_ms`` (inclusive) to ``end_ms`` (exclusive).

    The ``ChunkSpec`` carries the key, family, epoch, timeframe, kind (TRADE, MARK or INDEX; the
    spec refuses PREMIUM), the REST source and the explicit storage scales of the chunks.
    """

    spec: ChunkSpec
    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        """Refuse a gap that is not an aligned, non-empty interval of one REST series."""
        if type(self.spec) is not ChunkSpec:
            raise _refuse(BackfillRefusal.GAP_INVALID, "a kline gap carries a typed ChunkSpec")
        try:
            ChunkSpec.model_validate(self.spec)
        except ValueError:
            raise _refuse(BackfillRefusal.GAP_INVALID, "the gap ChunkSpec is invalid") from None
        if self.spec.source is not CandleSource.REST:
            raise _refuse(BackfillRefusal.GAP_INVALID, "REST backfill writes REST-sourced bars")
        start = _time(self.start_ms, BackfillRefusal.GAP_INVALID, "start_ms")
        end = _time(self.end_ms, BackfillRefusal.GAP_INVALID, "end_ms")
        length = self.spec.timeframe.milliseconds
        if start % length or end % length or end <= start:
            raise _refuse(
                BackfillRefusal.GAP_INVALID, "a gap is a non-empty interval of bar open times"
            )

    @property
    def bar_count(self) -> int:
        """How many bars the gap misses."""
        return (self.end_ms - self.start_ms) // self.spec.timeframe.milliseconds

    def series(self) -> tuple[InstrumentKey, int, str]:
        """The series identity two gaps must not share at overlapping times."""
        return (self.spec.key, self.spec.timeframe.milliseconds, self.spec.kind.value)


@dataclass(frozen=True, slots=True)
class FundingGap:
    """Missing settled funding of one USD-M crypto perpetual in ``[start_ms, end_ms)``.

    The REST funding history read is the existing USD-M ``UsdFundingHistoryRequest``.
    ``previous_settlement_ms`` is the held settlement just before the gap when one is known; it
    lets the first fetched row's interval be observed instead of assumed.
    """

    key: InstrumentKey
    family: ContractFamily
    epoch_id: str
    start_ms: int
    end_ms: int
    previous_settlement_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a gap that is not a typed USD-M interval with DISCRETE funding."""
        if (
            type(self.key) is not InstrumentKey
            or type(self.family) is not ContractFamily
            or self.family is ContractFamily.UNKNOWN
            or type(self.epoch_id) is not str
            or not 0 < len(self.epoch_id) <= MAX_REF_CHARS
        ):
            raise _refuse(BackfillRefusal.GAP_INVALID, "a funding gap has typed identities")
        if (
            self.key.segment is not ContractVenue.USD_M
            or self.family is not ContractFamily.CRYPTO_PERPETUAL
        ):
            raise _refuse(
                BackfillRefusal.GAP_INVALID,
                "REST funding history reads USD-M crypto perpetuals only",
            )
        try:
            UsdFundingHistoryRequest(venue=self.key.segment, symbol=self.key.symbol, limit=1)
        except ValueError:
            raise _refuse(
                BackfillRefusal.GAP_INVALID, "the symbol is not a history symbol"
            ) from None
        if self.funding_model is not FundingModel.DISCRETE:
            raise _refuse(BackfillRefusal.GAP_INVALID, "funding history is DISCRETE funding")
        start = _time(self.start_ms, BackfillRefusal.GAP_INVALID, "start_ms")
        end = _time(self.end_ms, BackfillRefusal.GAP_INVALID, "end_ms")
        if end <= start:
            raise _refuse(BackfillRefusal.GAP_INVALID, "a funding gap is a non-empty interval")
        if self.previous_settlement_ms is not None and (
            _time(self.previous_settlement_ms, BackfillRefusal.GAP_INVALID, "previous") >= start
        ):
            raise _refuse(BackfillRefusal.GAP_INVALID, "the previous settlement precedes the gap")

    @property
    def funding_model(self) -> FundingModel:
        """The funding model of the key's segment (``funding_model_of(margin_model_of(...))``)."""
        return funding_model_of(margin_model_of(self.key.segment))


@dataclass(frozen=True, slots=True)
class KlineRequest:
    """One klines page: ``limit`` bars ending at ``end_ms`` (the close of its newest bar).

    ``page_index`` is 0 for the newest page of its gap and counts backwards in time. The page's
    own range is ``first_open_ms`` to ``last_open_ms``; the venue answers the newest ``limit``
    bars that open at or before ``end_ms``, so an answer for a range with a hole reaches older
    bars.
    """

    gap_index: int
    page_index: int
    spec: ChunkSpec
    end_ms: int
    limit: int

    @property
    def first_open_ms(self) -> int:
        """The open time of the oldest bar of the page's own range."""
        return self.end_ms + 1 - self.limit * self.spec.timeframe.milliseconds

    @property
    def last_open_ms(self) -> int:
        """The open time of the newest bar this page may hold."""
        return self.end_ms + 1 - self.spec.timeframe.milliseconds

    @property
    def weight(self) -> int:
        """The weight charged for this page (``kline_weight``)."""
        return kline_weight(self.limit)


@dataclass(frozen=True, slots=True)
class FundingRequest:
    """One funding window ``[start_ms, end_ms)``, sent as the inclusive L0 ``history`` request.

    ``page_index`` is 0 for the newest window of its gap and counts backwards in time.
    """

    gap_index: int
    page_index: int
    gap: FundingGap
    start_ms: int
    end_ms: int
    history: UsdFundingHistoryRequest
    weight: int


type BackfillRequest = KlineRequest | FundingRequest


@dataclass(frozen=True, slots=True)
class BackfillPlan:
    """Canonically ordered gaps and requests (kline gaps first) and the parameters that made
    them; the executor runs only a plan that ``plan_backfill`` reproduces exactly."""

    kline_gaps: tuple[KlineGap, ...]
    funding_gaps: tuple[FundingGap, ...]
    requests: tuple[BackfillRequest, ...]
    direction: Direction
    page_limit: int
    funding_limit: int
    funding_min_interval_ms: int
    funding_weight: int

    @property
    def total_weight(self) -> int:
        """The weight of every request (a MAXIMUM: an ended history skips older pages)."""
        return sum(request.weight for request in self.requests)

    @property
    def kline_pages(self) -> int:
        """The number of kline page requests."""
        return sum(1 for request in self.requests if type(request) is KlineRequest)


def _gap_tuple[T](values: object, kind: type[T], name: str) -> tuple[T, ...]:
    if type(values) is not tuple or len(values) > MAX_GAPS:
        raise _refuse(BackfillRefusal.GAP_INVALID, f"{name} are a bounded immutable tuple")
    checked: list[T] = []
    for value in values:
        if type(value) is not kind:
            raise _refuse(BackfillRefusal.GAP_INVALID, f"{name} are typed {kind.__name__}")
        checked.append(value)
    return tuple(checked)


def _kline_pages(gap: KlineGap, gap_index: int, page_limit: int) -> list[KlineRequest]:
    """Pages newest first: the newest ends at the last missing bar's close, each older page at
    ``earlier_page_end_ms`` of the page after it; the oldest page asks only for what remains."""
    length = gap.spec.timeframe.milliseconds
    end = bar_close_ms(gap.end_ms - length, gap.spec.timeframe)
    remaining = gap.bar_count
    pages: list[KlineRequest] = []
    while remaining > 0:
        limit = min(page_limit, remaining)
        page = KlineRequest(gap_index, len(pages), gap.spec, end, limit)
        pages.append(page)
        remaining -= limit
        if remaining > 0:
            end = earlier_page_end_ms(page.first_open_ms)
    return pages


def _funding_pages(
    gap: FundingGap, gap_index: int, limit: int, spacing_ms: int, weight: int
) -> list[FundingRequest]:
    """Windows newest first; each spans ``(limit - 1)`` settlements at the densest spacing."""
    span = (limit - 1) * spacing_ms
    bounds: list[tuple[int, int]] = []
    start = gap.start_ms
    while start < gap.end_ms:
        end = min(start + span, gap.end_ms)
        bounds.append((start, end))
        start = end
    return [
        FundingRequest(
            gap_index,
            index,
            gap,
            start,
            end,
            UsdFundingHistoryRequest(
                venue=gap.key.segment,
                symbol=gap.key.symbol,
                limit=limit,
                start_ms=start,
                end_ms=end - 1,
            ),
            weight,
        )
        for index, (start, end) in enumerate(reversed(bounds))
    ]


def _check_overlaps(spans: tuple[tuple[object, int, int], ...]) -> None:
    """``spans`` are (series, start, end) sorted by series then start; none may overlap."""
    previous: dict[object, int] = {}
    for identity, start, end in spans:
        if identity in previous and previous[identity] > start:
            raise _refuse(BackfillRefusal.GAP_OVERLAP, f"two gaps overlap in {identity!r}")
        previous[identity] = end


def _check_size(
    klines: tuple[KlineGap, ...], funding: tuple[FundingGap, ...], page_limit: int, span: int
) -> None:
    """Refuse a plan beyond ``MAX_PLAN_PAGES`` requests or ``MAX_PLAN_BARS`` bars, up front."""
    bars = sum(gap.bar_count for gap in klines)
    pages = sum(_ceil_div(gap.bar_count, page_limit) for gap in klines)
    pages += sum(_ceil_div(gap.end_ms - gap.start_ms, span) for gap in funding)
    if bars > MAX_PLAN_BARS or pages > MAX_PLAN_PAGES:
        raise _refuse(BackfillRefusal.PLAN_TOO_LARGE, "the plan exceeds its page or bar bound")


def plan_backfill(
    kline_gaps: tuple[KlineGap, ...],
    funding_gaps: tuple[FundingGap, ...] = (),
    *,
    direction: Direction = Direction.BACKWARD,
    page_limit: int = PAGE_LIMIT,
    funding_limit: int = FUNDING_HISTORY_MAX_LIMIT,
    funding_min_interval_ms: int = FUNDING_MIN_INTERVAL_MS,
    funding_weight: int = FUNDING_WEIGHT,
) -> BackfillPlan:
    """The page requests that fill every gap, in canonical order (pure and deterministic).

    Kline gaps are sorted by (key, timeframe, kind, start, epoch) and funding gaps by (key,
    start, epoch); the input order never changes the plan. Within a gap BACKWARD gives the
    newest page first and FORWARD the oldest. ``page_limit`` defaults to ``PAGE_LIMIT`` (499,
    weight 2: decision D1). ``funding_min_interval_ms`` is the densest spacing the caller
    declares possible; it sizes windows only, intervals are always observed from rows.

    Raises:
        BackfillRefusedError: an invalid or overlapping gap, an invalid parameter, or a plan
            larger than ``MAX_PLAN_PAGES`` requests or ``MAX_PLAN_BARS`` bars.
    """
    if type(direction) is not Direction:
        raise _refuse(BackfillRefusal.PLAN_INVALID, "direction is a Direction")
    limit = _count(page_limit, BackfillRefusal.PLAN_INVALID, "page_limit", 1, KLINE_MAX_LIMIT)
    rows = _count(
        funding_limit, BackfillRefusal.PLAN_INVALID, "funding_limit", 2, FUNDING_HISTORY_MAX_LIMIT
    )
    spacing = _count(
        funding_min_interval_ms, BackfillRefusal.PLAN_INVALID, "funding_min_interval_ms", 1, DAY_MS
    )
    weight = _count(funding_weight, BackfillRefusal.PLAN_INVALID, "funding_weight", 1, INT64_MAX)
    klines = tuple(
        sorted(
            _gap_tuple(kline_gaps, KlineGap, "kline gaps"),
            key=lambda g: (g.series(), g.start_ms, g.spec.epoch_id),
        )
    )
    funding = tuple(
        sorted(
            _gap_tuple(funding_gaps, FundingGap, "funding gaps"),
            key=lambda g: (g.key, g.start_ms, g.epoch_id),
        )
    )
    _check_overlaps(tuple((g.series(), g.start_ms, g.end_ms) for g in klines))
    _check_overlaps(tuple((g.key, g.start_ms, g.end_ms) for g in funding))
    _check_size(klines, funding, limit, (rows - 1) * spacing)
    requests: list[BackfillRequest] = []
    for index, kline_gap in enumerate(klines):
        pages = _kline_pages(kline_gap, index, limit)
        requests.extend(pages if direction is Direction.BACKWARD else reversed(pages))
    for index, funding_gap in enumerate(funding):
        windows = _funding_pages(funding_gap, index, rows, spacing, weight)
        requests.extend(windows if direction is Direction.BACKWARD else reversed(windows))
    return BackfillPlan(klines, funding, tuple(requests), direction, limit, rows, spacing, weight)


def _replanned(plan: BackfillPlan) -> BackfillPlan:
    """What ``plan_backfill`` makes from the plan's own gaps and parameters."""
    return plan_backfill(
        plan.kline_gaps,
        plan.funding_gaps,
        direction=plan.direction,
        page_limit=plan.page_limit,
        funding_limit=plan.funding_limit,
        funding_min_interval_ms=plan.funding_min_interval_ms,
        funding_weight=plan.funding_weight,
    )


# ---------------------------------------------------------------------------------------------
# The weight schedule
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NightWindow:
    """One supplied UTC interval ``[start_ms, end_ms)`` in which backfill may spend weight."""

    start_ms: int
    end_ms: int


@dataclass(frozen=True, slots=True)
class ScheduledSlot:
    """The requests charged to the minute ``[slot_start_ms, slot_start_ms + 60 s)``."""

    slot_start_ms: int
    requests: tuple[BackfillRequest, ...]

    @property
    def weight(self) -> int:
        """The weight this minute spends."""
        return sum(request.weight for request in self.requests)


@dataclass(frozen=True, slots=True)
class BackfillSchedule:
    """Minute slots in time order; constructing one checks the cap and the windows."""

    max_weight_per_min: int
    windows: tuple[NightWindow, ...]
    slots: tuple[ScheduledSlot, ...]

    def __post_init__(self) -> None:
        """Refuse a schedule over the cap, outside the windows or out of order."""
        check_schedule(self)

    @property
    def requests(self) -> tuple[BackfillRequest, ...]:
        """Every scheduled request in execution order."""
        return tuple(request for slot in self.slots for request in slot.requests)


def _slot_has_room(used: int, added: int, cap: int) -> bool:
    """True when a minute that already spent ``used`` can also spend ``added``."""
    return used + added <= cap


def _windows(values: object) -> tuple[NightWindow, ...]:
    if type(values) is not tuple or not 0 < len(values) <= MAX_WINDOWS:
        raise _refuse(BackfillRefusal.WINDOW_INVALID, "night windows are a bounded tuple")
    checked: list[NightWindow] = []
    previous_end = -1
    for window in values:
        if type(window) is not NightWindow:
            raise _refuse(BackfillRefusal.WINDOW_INVALID, "a night window is a NightWindow")
        start = _time(window.start_ms, BackfillRefusal.WINDOW_INVALID, "start_ms")
        end = _time(window.end_ms, BackfillRefusal.WINDOW_INVALID, "end_ms")
        if end <= start or start < previous_end:
            raise _refuse(
                BackfillRefusal.WINDOW_INVALID, "night windows are non-empty, sorted, disjoint"
            )
        previous_end = end
        checked.append(window)
    return tuple(checked)


def _inside_window(slot_start: int, windows: tuple[NightWindow, ...]) -> bool:
    """True when the whole minute from ``slot_start`` lies inside one night window."""
    return any(w.start_ms <= slot_start and slot_start + MINUTE_MS <= w.end_ms for w in windows)


def _next_slot(cursor: int, windows: tuple[NightWindow, ...]) -> int | None:
    """The first minute-aligned slot at or after ``cursor`` that lies wholly in a window."""
    for window in windows:
        start = max(cursor, window.start_ms)
        start += -start % MINUTE_MS
        if start + MINUTE_MS <= window.end_ms:
            return start
    return None


def _request_weight(request: object) -> int:
    """The weight of one typed request; anything else is SCHEDULE_INVALID."""
    if type(request) is KlineRequest:
        try:
            return request.weight
        except ValueError:
            raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "a page limit is invalid") from None
    if type(request) is FundingRequest:
        return _count(request.weight, BackfillRefusal.SCHEDULE_INVALID, "weight", 1, INT64_MAX)
    raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "requests are typed")


def _check_slot(slot: object, previous: int, windows: tuple[NightWindow, ...], cap: int) -> int:
    if type(slot) is not ScheduledSlot or type(slot.requests) is not tuple or not slot.requests:
        raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "a slot holds a tuple of requests")
    start = _time(slot.slot_start_ms, BackfillRefusal.SCHEDULE_INVALID, "slot_start_ms")
    if start % MINUTE_MS or start <= previous:
        raise _refuse(
            BackfillRefusal.SCHEDULE_INVALID, "slots are minute aligned and strictly later"
        )
    if not _inside_window(start, windows):
        raise _refuse(BackfillRefusal.WINDOW_INVALID, "a slot lies outside the night windows")
    used = 0
    for request in slot.requests:
        weight = _request_weight(request)
        if not _slot_has_room(used, weight, cap):
            raise _refuse(BackfillRefusal.REQUEST_OVER_CAP, "a slot exceeds the weight cap")
        used += weight
    return start


def check_schedule(schedule: BackfillSchedule) -> None:
    """Every slot non-empty, minute aligned, strictly later, inside a window, within the cap.

    Raises:
        BackfillRefusedError: SCHEDULE_INVALID, WINDOW_INVALID or REQUEST_OVER_CAP.
    """
    cap = _count(
        schedule.max_weight_per_min,
        BackfillRefusal.SCHEDULE_INVALID,
        "max_weight_per_min",
        1,
        INT64_MAX,
    )
    windows = _windows(schedule.windows)
    if type(schedule.slots) is not tuple:
        raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "slots are an immutable tuple")
    previous = -1
    for slot in schedule.slots:
        previous = _check_slot(slot, previous, windows, cap)


def schedule_requests(
    requests: tuple[BackfillRequest, ...],
    *,
    now_ms: int,
    windows: tuple[NightWindow, ...],
    max_weight_per_min: int,
) -> BackfillSchedule:
    """Assign each request, in order, to the earliest minute slot that keeps the cap.

    ``max_weight_per_min`` is the supplied value of ``lab.backfill.max_weight_per_min`` (300 in
    the plan); ``now_ms`` is the caller's time, never read here. The first slot starts at or
    after ``now_ms``; every slot lies wholly inside a supplied night window.

    Raises:
        BackfillRefusedError: WINDOW_INVALID, REQUEST_OVER_CAP (one request alone exceeds the
            cap) or WINDOW_EXHAUSTED (the windows end before every request has a slot).
    """
    cap = _count(
        max_weight_per_min, BackfillRefusal.SCHEDULE_INVALID, "max_weight_per_min", 1, INT64_MAX
    )
    now = _time(now_ms, BackfillRefusal.SCHEDULE_INVALID, "now_ms")
    checked = _windows(windows)
    if type(requests) is not tuple or len(requests) > MAX_PLAN_PAGES:
        raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "requests are a bounded tuple")
    slots: list[ScheduledSlot] = []
    current: list[BackfillRequest] = []
    used = 0
    slot_start: int | None = None
    for request in requests:
        weight = _request_weight(request)
        if not _slot_has_room(0, weight, cap):
            raise _refuse(BackfillRefusal.REQUEST_OVER_CAP, "one request exceeds the weight cap")
        if current and _slot_has_room(used, weight, cap):
            current.append(request)
            used += weight
            continue
        cursor = now if slot_start is None else slot_start + MINUTE_MS
        if slot_start is not None:
            slots.append(ScheduledSlot(slot_start, tuple(current)))
        slot_start = _next_slot(cursor, checked)
        if slot_start is None:
            raise _refuse(
                BackfillRefusal.WINDOW_EXHAUSTED, "the night windows end before the plan does"
            )
        current = [request]
        used = weight
    if slot_start is not None:
        slots.append(ScheduledSlot(slot_start, tuple(current)))
    return BackfillSchedule(cap, checked, tuple(slots))


# ---------------------------------------------------------------------------------------------
# Ports
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FetchedKlines:
    """A kline answer: the existing L0 ``KlinePage`` plus the kind of the endpoint it came from
    (``klines`` TRADE, ``markPriceKlines`` MARK, ``indexPriceKlines`` INDEX), because the page
    itself carries no kind."""

    kind: CandleKind
    page: KlinePage


class BackfillSink(Protocol):
    def put_chunk(self, digest: str, data: bytes) -> None:
        """Store compressed chunk bytes under the digest of their uncompressed form (the same
        contract as the BT5 ``ImportSink.put_chunk``)."""
        ...

    def put_funding(self, events: tuple[FundingSettled, ...]) -> None:
        """Store the settled funding events of one funding gap, oldest first."""
        ...


@dataclass(frozen=True, slots=True)
class BackfillPorts:
    fetch_klines: Callable[[KlineRequest], object]
    """Sends ``limit`` and ``endTime = end_ms`` (``MarketClient.fetch_klines``); returns
    ``FetchedKlines`` or an awaitable of it (``run_slot_async`` only)."""
    fetch_funding: Callable[[FundingRequest], object]
    """Sends ``request.history``; returns the ``UsdFundingHistoryPage`` or an awaitable of it."""
    held_bars: Callable[[KlineGap], object]
    """The bars already held inside the gap interval, ``tuple[CandleData, ...]`` oldest first."""
    sink: BackfillSink


# ---------------------------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------------------------


class ResidualKind(StrEnum):
    KLINES = "KLINES"
    FUNDING = "FUNDING"


@dataclass(frozen=True, slots=True)
class NoData:
    """An interval no answer covered; it stays missing (never interpolated)."""

    series: ResidualKind
    key: InstrumentKey
    epoch_id: str
    timeframe: Timeframe | None
    kind: CandleKind | None
    start_ms: int
    end_ms: int


@dataclass(frozen=True, slots=True)
class BackfillReport:
    chunk_digests: tuple[str, ...]
    bars_written: int
    bars_already_held: int
    funding_events: int
    no_data: tuple[NoData, ...]
    funding_interval_unknown: tuple[tuple[InstrumentKey, int], ...]
    """Settlements whose interval could not be observed (no earlier one known, or a funding
    window reported empty lies between it and the earlier one); not emitted."""
    skipped_requests: int
    bars_outside_gap: int
    """Bars older than their gap that answers reached through a hole; counted, never kept."""


# ---------------------------------------------------------------------------------------------
# Pure helpers (each a single mutation point of the S10 controls)
# ---------------------------------------------------------------------------------------------


def _request_closed(request: KlineRequest, now_ms: int) -> bool:
    """True when the newest bar a page may hold is closed at ``now_ms``."""
    return is_bar_closed(request.end_ms, now_ms, 0)


def _window_settled(request: FundingRequest, now_ms: int) -> bool:
    """True when the last millisecond of a funding window is not after ``now_ms``."""
    return request.end_ms - 1 <= now_ms


def _no_slot_running(running: ScheduledSlot | None) -> bool:
    """True when no slot is running: a slot is claimed before its first port call or await."""
    return running is None


def _page_reached_present(page: KlinePage) -> bool:
    """True when the answer left a forming bar out (it reached the present)."""
    return page.forming_dropped


def _newer_than_page(request: KlineRequest, open_ms: int) -> bool:
    """True when a bar opens after the newest bar the page may hold (no ``endTime`` answer can
    hold it)."""
    return open_ms > request.last_open_ms


def _older_than_page(request: KlineRequest, open_ms: int) -> bool:
    """True when a bar opens before the page's own range: the ``endTime`` answer reached older
    bars because the venue lacks some bars of the range."""
    return open_ms < request.first_open_ms


def _held_equal(held: tuple[int, ...], fetched: tuple[int, ...]) -> bool:
    """True when an already-held bar and a fetched one have identical stored int64 columns."""
    return held == fetched


def _page_of(gap: KlineGap, page_limit: int, open_ms: int) -> int:
    """The ``page_index`` of the planned page whose own range holds ``open_ms`` (in the gap).

    Page ``j`` covers ``gap.end_ms - (j + 1) * page_limit * length`` up to, excluding,
    ``gap.end_ms - j * page_limit * length``, the oldest one cut at ``gap.start_ms``
    (``_kline_pages``)."""
    return (gap.end_ms - 1 - open_ms) // (page_limit * gap.spec.timeframe.milliseconds)


@dataclass(frozen=True, slots=True)
class _Spill:
    """What one answer showed OLDER than its own range, inside the gap: every venue bar that
    opens in ``[low_ms, high_ms)`` with its stored columns (the answer holds them all there:
    it is the newest ``limit`` bars up to its ``end_ms``, or all of them when short)."""

    low_ms: int
    high_ms: int
    values: dict[int, tuple[int, ...]]


def _spill_agrees(
    spill: _Spill, answered: dict[int, tuple[int, ...]], answered_times: list[int]
) -> bool:
    """True when the pages that cover a spill answered exactly its bars there: each spilled bar
    was answered with byte-equal stored columns, and no other bar was answered inside the
    interval the spill holds completely (``answered_times`` is ``sorted(answered)``)."""
    if any(answered.get(moment) != stored for moment, stored in spill.values.items()):
        return False
    inside = bisect_left(answered_times, spill.high_ms) - bisect_left(answered_times, spill.low_ms)
    return inside == len(spill.values)


def _window_end(window: tuple[int, int]) -> int:
    return window[1]


def _crosses_no_data(previous_ms: int, moment_ms: int, empty: tuple[tuple[int, int], ...]) -> bool:
    """True when a funding window that came back empty (reported NO_DATA) lies between two
    settlements: the interval between them was not observed. ``empty`` holds the sorted,
    disjoint ``[start, end)`` windows of one gap."""
    index = bisect_right(empty, previous_ms, key=_window_end)
    return index < len(empty) and empty[index][0] < moment_ms


def _residual_intervals(
    start_ms: int, end_ms: int, step_ms: int, present: frozenset[int]
) -> tuple[tuple[int, int], ...]:
    """The maximal ``[start, end)`` runs of bar open times that are not ``present``."""
    runs: list[tuple[int, int]] = []
    run_start: int | None = None
    for open_ms in range(start_ms, end_ms, step_ms):
        if open_ms in present:
            if run_start is not None:
                runs.append((run_start, open_ms))
                run_start = None
        elif run_start is None:
            run_start = open_ms
    if run_start is not None:
        runs.append((run_start, end_ms))
    return tuple(runs)


def _funding_interval_ns(times_ns: tuple[int, ...], model: FundingModel) -> int | None:
    """The observed spacing ending at the last of ``times_ns`` (``observed_funding_spacing``)."""
    observed = observed_funding_spacing(times_ns, as_of_ns=times_ns[-1], funding_model=model)
    return None if observed is None else observed.spacing_ns


def _chunk_values(spec: ChunkSpec, rows: tuple[CandleData, ...]) -> tuple[tuple[int, ...], ...]:
    """The stored int64 columns of ``rows`` on the spec's explicit scales, or ValueError."""
    if not rows:
        return ()
    chunk = BarChunk(spec=spec, bars=rows)
    return tuple(chunk.row_values(row) for row in chunk.bars)


# ---------------------------------------------------------------------------------------------
# Answer checks
# ---------------------------------------------------------------------------------------------


def _synchronous(result: object) -> object:
    """A port answer for ``run_slot``; an awaitable is closed and refused."""
    if isinstance(result, Awaitable):
        if isinstance(result, Coroutine):
            result.close()
        raise _refuse(BackfillRefusal.PORT_ASYNC, "use run_slot_async for this port")
    return result


def _checked_page(request: KlineRequest, result: object) -> KlinePage:
    """The page of an answer whose series, request echo and closed-only flag match."""
    spec = request.spec
    if type(result) is not FetchedKlines or type(result.page) is not KlinePage:
        raise _refuse(BackfillRefusal.PAGE_TYPE, "a kline answer is FetchedKlines")
    page = result.page
    if (
        result.kind is not spec.kind
        or page.venue is not spec.key.segment
        or page.symbol != spec.key.symbol
        or page.interval != spec.timeframe.value
    ):
        raise _refuse(BackfillRefusal.PAGE_SERIES, "the page is another series")
    if page.requested_limit != request.limit or page.end_ms != request.end_ms:
        raise _refuse(BackfillRefusal.PAGE_REQUEST, "the page answers another request")
    if _page_reached_present(page):
        raise _refuse(BackfillRefusal.FORMING_BAR, "a backfill page reached the forming bar")
    return page


def _bar_row(spec: ChunkSpec, bar: object) -> CandleData:
    """One closed bar of the gap's series, validated by the existing Candle."""
    if type(bar) is not KlineBar:
        raise _refuse(BackfillRefusal.PAGE_INVALID, "a page row is a KlineBar")
    try:
        candle = Candle.from_bar(
            symbol=spec.key.symbol,
            timeframe=spec.timeframe,
            kind=spec.kind,
            source=spec.source,
            bar=bar,
            closed=True,
        )
        return CandleData.from_candle(candle)
    except ValueError:
        raise _refuse(
            BackfillRefusal.PAGE_INVALID, "a page row is not a bar of the series"
        ) from None


def _page_rows(
    request: KlineRequest, page: KlinePage
) -> tuple[tuple[CandleData, ...], tuple[CandleData, ...]]:
    """The bars of a page, strictly increasing, no duplicate, none newer than the requested
    range, split into the page's own range and the older bars the answer reached."""
    own: list[CandleData] = []
    older: list[CandleData] = []
    previous = -1
    for bar in page.bars:
        row = _bar_row(request.spec, bar)
        if row.open_time_ms == previous:
            raise _refuse(BackfillRefusal.DUPLICATE, "a page repeats a bar")
        if row.open_time_ms < previous:
            raise _refuse(BackfillRefusal.PAGE_ORDER, "page bars are strictly increasing")
        if _newer_than_page(request, row.open_time_ms):
            raise _refuse(BackfillRefusal.OUT_OF_RANGE, "a bar is newer than its page range")
        previous = row.open_time_ms
        (older if _older_than_page(request, row.open_time_ms) else own).append(row)
    return tuple(own), tuple(older)


def _checked_funding(request: FundingRequest, result: object) -> tuple[UsdFundingHistoryRow, ...]:
    """The rows of an answer to exactly ``request.history``: strictly increasing, not full."""
    if type(result) is not UsdFundingHistoryPage:
        raise _refuse(BackfillRefusal.FUNDING_TYPE, "a funding answer is a UsdFundingHistoryPage")
    if result.request != request.history:
        raise _refuse(BackfillRefusal.FUNDING_REQUEST, "the page answers another request")
    try:
        # The original validator again: native rows, instrument and inclusive window.
        page = UsdFundingHistoryPage(request=request.history, rows=result.rows)
    except ValueError:
        raise _refuse(BackfillRefusal.FUNDING_TYPE, "the funding rows are invalid") from None
    if len(page.rows) >= request.history.limit:
        raise _refuse(BackfillRefusal.FUNDING_PAGE_FULL, "a full funding window may be truncated")
    previous = -1
    for row in page.rows:
        if row.funding_time_ms == previous:
            raise _refuse(BackfillRefusal.DUPLICATE, "a funding page repeats a settlement")
        if row.funding_time_ms < previous:
            raise _refuse(BackfillRefusal.PAGE_ORDER, "funding rows are strictly increasing")
        previous = row.funding_time_ms
    return page.rows


# ---------------------------------------------------------------------------------------------
# The executor
# ---------------------------------------------------------------------------------------------


type _GroupKey = tuple[tuple[InstrumentKey, int, str], str, bytes, int]
"""(series, epoch, canonical spec bytes, UTC day): one chunk each."""


@dataclass(slots=True)
class _KlineState:
    held: dict[int, tuple[int, ...]] | None = None
    held_overlap: int = 0
    history_end_page: int | None = None
    accepted: dict[int, CandleData] = field(default_factory=dict)
    answered: dict[int, tuple[int, ...]] = field(default_factory=dict)
    """Every bar a page answered in its own range (new or already held), stored columns."""
    spills: list[_Spill] = field(default_factory=list)
    spill_pages: set[int] = field(default_factory=set)
    """The pages whose own range holds a bar some answer showed older than its range."""
    outside: int = 0


@dataclass(slots=True)
class _FundingState:
    rows: dict[int, UsdFundingHistoryRow] = field(default_factory=dict)
    empty: list[tuple[int, int]] = field(default_factory=list)


class BackfillExecutor:
    """Runs a scheduled plan one due slot at a time through the injected ports."""

    __slots__ = (
        "_closed",
        "_funding",
        "_klines",
        "_next_slot",
        "_plan",
        "_ports",
        "_running",
        "_schedule",
        "_skipped",
    )

    def __init__(
        self, plan: BackfillPlan, schedule: BackfillSchedule, ports: BackfillPorts
    ) -> None:
        if type(plan) is not BackfillPlan or type(schedule) is not BackfillSchedule:
            raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "the executor takes a typed plan")
        if type(ports) is not BackfillPorts:
            raise TypeError("the executor consumes the typed BackfillPorts")
        if _replanned(plan) != plan:
            raise _refuse(
                BackfillRefusal.SCHEDULE_INVALID, "the plan is not what plan_backfill makes"
            )
        check_schedule(schedule)
        if schedule.requests != plan.requests:
            raise _refuse(
                BackfillRefusal.SCHEDULE_INVALID, "the schedule is not exactly the plan's requests"
            )
        self._plan = plan
        self._schedule = schedule
        self._ports = ports
        self._next_slot = 0
        self._running: ScheduledSlot | None = None
        self._closed = False
        self._skipped = 0
        self._klines = [_KlineState() for _ in plan.kline_gaps]
        self._funding = [_FundingState() for _ in plan.funding_gaps]

    # -- slot control -------------------------------------------------------------------------

    def _begin(self, index: int, now_ms: int) -> ScheduledSlot:
        """Check and CLAIM the slot before any port call or await: a second call while it runs
        is refused (SLOT_ORDER) and leaves the running slot and the executor as they are."""
        if self._closed:
            raise _refuse(BackfillRefusal.EXECUTOR_CLOSED, "the executor is finished or failed")
        if (
            not _no_slot_running(self._running)
            or type(index) is not int
            or index != self._next_slot
            or index >= len(self._schedule.slots)
        ):
            raise _refuse(BackfillRefusal.SLOT_ORDER, "slots run once each, in schedule order")
        now = _time(now_ms, BackfillRefusal.SLOT_NOT_DUE, "now_ms")
        slot = self._schedule.slots[index]
        if not slot.slot_start_ms <= now < slot.slot_start_ms + MINUTE_MS:
            raise _refuse(BackfillRefusal.SLOT_NOT_DUE, "now_ms is not inside the slot minute")
        self._running = slot
        return slot

    def _end(self) -> None:
        """The claimed slot completed: the next one may run."""
        self._running = None
        self._next_slot += 1

    def _skip(self, request: BackfillRequest) -> bool:
        """True for a page older than a short page of its gap (BACKWARD) whose own range holds
        no bar an answer showed; such a page could only answer what is already known."""
        if type(request) is not KlineRequest:
            return False
        state = self._klines[request.gap_index]
        end = state.history_end_page
        return (
            end is not None
            and request.page_index > end
            and request.page_index not in state.spill_pages
        )

    def _send(self, request: BackfillRequest, now_ms: int) -> object:
        if isinstance(request, KlineRequest):
            if not _request_closed(request, now_ms):
                raise _refuse(BackfillRefusal.FORMING_BAR, "the page would reach a forming bar")
            return self._ports.fetch_klines(request)
        if not _window_settled(request, now_ms):
            raise _refuse(BackfillRefusal.FUTURE_WINDOW, "the window reaches past now_ms")
        return self._ports.fetch_funding(request)

    def _consume(self, request: BackfillRequest, result: object) -> None:
        if isinstance(request, KlineRequest):
            self._accept_page(request, result)
        else:
            self._accept_funding(request, result)

    def run_slot(self, index: int, now_ms: int) -> None:
        """Run the due slot ``index`` with synchronous ports; an awaitable answer is refused.

        Raises:
            BackfillRefusedError: the slot is not next or not due, or an answer is refused; the
                executor is then closed and ``finish`` refuses.
        """
        slot = self._begin(index, now_ms)
        try:
            for request in slot.requests:
                if self._skip(request):
                    self._skipped += 1
                    continue
                self._consume(request, _synchronous(self._send(request, now_ms)))
        except BaseException:
            self._closed = True
            raise
        self._end()

    async def run_slot_async(self, index: int, now_ms: int) -> None:
        """Run the due slot ``index``, awaiting ports that return awaitables (see ``run_slot``).

        The slot is claimed before the first await, so a concurrent call for any slot is refused
        (SLOT_ORDER) while this one runs; ``finish`` refuses (NOT_COMPLETE) until every slot ran.
        """
        slot = self._begin(index, now_ms)
        try:
            for request in slot.requests:
                if self._skip(request):
                    self._skipped += 1
                    continue
                result = self._send(request, now_ms)
                if isinstance(result, Awaitable):
                    result = await result
                self._consume(request, result)
        except BaseException:
            self._closed = True
            raise
        self._end()

    # -- klines -------------------------------------------------------------------------------

    def _held(self, gap_index: int) -> dict[int, tuple[int, ...]]:
        state = self._klines[gap_index]
        if state.held is not None:
            return state.held
        gap = self._plan.kline_gaps[gap_index]
        rows = self._ports.held_bars(gap)
        if type(rows) is not tuple or any(type(row) is not CandleData for row in rows):
            raise _refuse(BackfillRefusal.HELD_INVALID, "held bars are a tuple of CandleData")
        previous = -1
        for row in rows:
            if not previous < row.open_time_ms or not gap.start_ms <= row.open_time_ms < gap.end_ms:
                raise _refuse(BackfillRefusal.HELD_INVALID, "held bars are ascending, in the gap")
            previous = row.open_time_ms
        values: list[tuple[int, ...]] = []
        for first in range(0, len(rows), MAX_CHUNK_ROWS):
            try:
                values.extend(_chunk_values(gap.spec, rows[first : first + MAX_CHUNK_ROWS]))
            except ValueError:
                raise _refuse(
                    BackfillRefusal.HELD_INVALID, "held bars are not this series on its scales"
                ) from None
        state.held = {row.open_time_ms: value for row, value in zip(rows, values, strict=True)}
        return state.held

    def _accept_page(self, request: KlineRequest, result: object) -> None:
        """Keep the bars of the page's own range; record what it showed older than the range.

        The missing open times of the own range stay missing (NO_DATA in ``finish``): an
        ``endTime`` answer that lacks them holds every venue bar from its oldest bar up to
        ``end_ms``, so they do not exist at the venue. Older bars are never kept from this page.
        """
        page = _checked_page(request, result)
        own, older = _page_rows(request, page)
        gap = self._plan.kline_gaps[request.gap_index]
        inside = tuple(row for row in older if row.open_time_ms >= gap.start_ms)
        try:
            values = _chunk_values(request.spec, own)
            spilled = _chunk_values(request.spec, inside)
        except ValueError:
            raise _refuse(BackfillRefusal.OFF_SCALE, "a bar is off the chunk scales") from None
        held = self._held(request.gap_index)
        fresh: list[CandleData] = []
        overlap = 0
        for row, stored in zip(own, values, strict=True):
            known = held.get(row.open_time_ms)
            if known is None:
                fresh.append(row)
            elif _held_equal(known, stored):
                overlap += 1
            else:
                raise _refuse(
                    BackfillRefusal.OVERLAP_CONFLICT, "a fetched bar differs from a held bar"
                )
        short = page_ends_history(page)
        # A short answer holds everything up to end_ms; a full one everything from its oldest bar.
        if short:
            low: int | None = gap.start_ms
        else:
            low = max(older[0].open_time_ms, gap.start_ms) if older else None
        # The whole page was valid: only now does it change the run state.
        state = self._klines[request.gap_index]
        state.accepted.update((row.open_time_ms, row) for row in fresh)
        state.answered.update(
            (row.open_time_ms, stored) for row, stored in zip(own, values, strict=True)
        )
        state.held_overlap += overlap
        state.outside += len(older) - len(inside)
        if low is not None and low < request.first_open_ms:
            state.spills.append(
                _Spill(
                    low,
                    request.first_open_ms,
                    {row.open_time_ms: stored for row, stored in zip(inside, spilled, strict=True)},
                )
            )
            state.spill_pages.update(
                _page_of(gap, self._plan.page_limit, row.open_time_ms) for row in inside
            )
        if self._plan.direction is Direction.BACKWARD and short and state.history_end_page is None:
            state.history_end_page = request.page_index

    # -- funding ------------------------------------------------------------------------------

    def _accept_funding(self, request: FundingRequest, result: object) -> None:
        rows = _checked_funding(request, result)
        state = self._funding[request.gap_index]
        state.rows.update((row.funding_time_ms, row) for row in rows)
        if not rows:
            state.empty.append((request.start_ms, request.end_ms))

    # -- the end of a run ---------------------------------------------------------------------

    def _cross_check(self) -> None:
        """Every older bar an answer showed agrees with the pages that cover it (``_Spill``)."""
        for state in self._klines:
            if not state.spills:
                continue
            answered_times = sorted(state.answered)
            for spill in state.spills:
                if not _spill_agrees(spill, state.answered, answered_times):
                    raise _refuse(
                        BackfillRefusal.ANSWER_CONFLICT,
                        "two answers disagree about the bars of one page range",
                    )

    def _chunks(self) -> tuple[list[tuple[str, bytes, int]], list[NoData], int]:
        """Every (digest, compressed bytes, rows) of the new bars, the kline residuals and the
        count of already-held bars the pages confirmed."""
        groups: dict[_GroupKey, tuple[ChunkSpec, list[CandleData]]] = {}
        residuals: list[NoData] = []
        held_total = 0
        for gap, state in zip(self._plan.kline_gaps, self._klines, strict=True):
            spec = gap.spec
            spec_bytes = spec.canonical_bytes()
            for open_ms in sorted(state.accepted):
                key: _GroupKey = (gap.series(), spec.epoch_id, spec_bytes, open_ms // DAY_MS)
                groups.setdefault(key, (spec, []))[1].append(state.accepted[open_ms])
            held_total += state.held_overlap
            present = frozenset(state.accepted) | frozenset(state.held or {})
            residuals.extend(
                NoData(
                    ResidualKind.KLINES,
                    spec.key,
                    spec.epoch_id,
                    spec.timeframe,
                    spec.kind,
                    start,
                    end,
                )
                for start, end in _residual_intervals(
                    gap.start_ms, gap.end_ms, spec.timeframe.milliseconds, present
                )
            )
        built: list[tuple[str, bytes, int]] = []
        for key in sorted(groups):
            spec, bars = groups[key]
            raw = BarChunk(spec=spec, bars=tuple(sorted(bars, key=_open_time))).canonical_bytes()
            built.append(
                (
                    hashlib.sha256(raw).hexdigest(),
                    zlib.compress(raw, DEFAULT_COMPRESSION_LEVEL),
                    len(bars),
                )
            )
        return built, residuals, held_total

    def _funding_events(
        self,
    ) -> tuple[list[tuple[FundingSettled, ...]], list[NoData], list[tuple[InstrumentKey, int]]]:
        batches: list[tuple[FundingSettled, ...]] = []
        residuals: list[NoData] = []
        unknown: list[tuple[InstrumentKey, int]] = []
        for gap, state in zip(self._plan.funding_gaps, self._funding, strict=True):
            empty = tuple(sorted(state.empty))
            prefix = () if gap.previous_settlement_ms is None else (gap.previous_settlement_ms,)
            times_ns = tuple(moment * NS_PER_MS for moment in (*prefix, *sorted(state.rows)))
            events: list[FundingSettled] = []
            for position in range(len(prefix), len(times_ns)):
                moment_ns = times_ns[position]
                row = state.rows[moment_ns // NS_PER_MS]
                # No interval is observed across a window reported NO_DATA: it is unknown there.
                crossed = position > 0 and _crosses_no_data(
                    times_ns[position - 1] // NS_PER_MS, row.funding_time_ms, empty
                )
                interval = (
                    None
                    if crossed
                    else _funding_interval_ns(
                        times_ns[max(0, position - 1) : position + 1], gap.funding_model
                    )
                )
                if interval is None:
                    unknown.append((gap.key, row.funding_time_ms))
                    continue
                events.append(
                    FundingSettled(
                        exchange_ns=moment_ns,
                        available_ns=moment_ns,
                        key=gap.key,
                        family=gap.family,
                        epoch_id=gap.epoch_id,
                        source_ref=SOURCE_REF,
                        seq=0,
                        rate=row.funding_rate,
                        interval_ns=interval,
                        funding_model=ReplayFundingModel(gap.funding_model.value),
                    )
                )
            if events:
                batches.append(tuple(events))
            residuals.extend(
                NoData(ResidualKind.FUNDING, gap.key, gap.epoch_id, None, None, start, end)
                for start, end in empty
            )
        return batches, residuals, unknown

    def finish(self) -> BackfillReport:
        """Normalise and write every result, and report what stays missing.

        Every older bar an answer showed is cross-checked first, and every chunk and event is
        built before the first sink write.

        Raises:
            BackfillRefusedError: a slot has not run or is still running (NOT_COMPLETE), the
                executor is closed, or two answers disagree (ANSWER_CONFLICT; the executor is
                then closed and the sink not written).
        """
        if self._closed:
            raise _refuse(BackfillRefusal.EXECUTOR_CLOSED, "the executor is finished or failed")
        if self._running is not None or self._next_slot != len(self._schedule.slots):
            raise _refuse(BackfillRefusal.NOT_COMPLETE, "not every scheduled slot has run")
        self._closed = True
        self._cross_check()
        chunks, kline_residuals, held_total = self._chunks()
        batches, funding_residuals, unknown = self._funding_events()
        for digest, data, _ in chunks:
            self._ports.sink.put_chunk(digest, data)
        for batch in batches:
            self._ports.sink.put_funding(batch)
        return BackfillReport(
            chunk_digests=tuple(digest for digest, _, _ in chunks),
            bars_written=sum(rows for _, _, rows in chunks),
            bars_already_held=held_total,
            funding_events=sum(len(batch) for batch in batches),
            no_data=(*kline_residuals, *funding_residuals),
            funding_interval_unknown=tuple(unknown),
            skipped_requests=self._skipped,
            bars_outside_gap=sum(state.outside for state in self._klines),
        )


def _open_time(bar: CandleData) -> int:
    return bar.open_time_ms
