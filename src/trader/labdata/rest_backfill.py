"""BT6 Stage 0 REST gap fills behind injected ports: plan, pace, fetch, validate, normalise.

Owner document: .cache/p12-design/PLAN.md BT6 ("REST gap fills of Stage 0, paced in the DATA
lane", key ``lab.backfill.max_weight_per_min`` 300 in the night window only, "funding interval
derived from rows", mutation "8 h funding assumed") and section 4.7 Stages, Stage 0 row (BTC 1m
2019-09-08..2019-12-30, about 327 pages; COIN-M funding gaps); laws S2, S3, S6, S10.

Every effect is INJECTED (AR-P-12-LABDATA forbids ``trader.adapters``, network, clock and
configuration imports here): the kline and funding fetch ports, the already-held bars and the
sink. The weight cap is a supplied VALUE (the composition root reads the key), the current
time is an argument, nothing reads a clock or sleeps.

1. ``plan_backfill`` (pure, deterministic): typed gaps become page requests in canonical order.
   A kline page asks for ``limit`` bars ending at ``end_ms`` (the exchange ``endTime``): the
   newest page ends at ``bar_close_ms`` of the last missing bar and each older page ends at
   ``earlier_page_end_ms`` of the page after it, so pages tile a gap without overlap or hole.
   The weight of a page is ``kline_weight(limit)``. A funding window holds at most
   ``funding_limit - 1`` settlements at the supplied minimum spacing, so a full answer means a
   denser series than declared and is refused, never silently truncated.
2. ``schedule_requests`` (pure): each request in order gets a minute slot; no slot's weight
   exceeds ``max_weight_per_min`` and every slot lies wholly inside a supplied night window.
3. ``BackfillExecutor``: runs one due slot at a time (``now_ms`` inside the slot), calls the
   injected port per request and validates every answer completely before keeping any of it:
   closed bars only, inside the requested range, strictly increasing, no duplicates, the
   series (venue, symbol, interval, kind) and the request echo match, already-held overlap
   equal in stored columns or refused. ``finish`` normalises new bars into one ``BarChunk``
   per (epoch, UTC day) and funding rows into ``FundingSettled`` with the interval observed
   from the rows (``universe.observed_funding_spacing``), never an assumed 8 h. Bars that no
   page returned are reported as NO_DATA with their exact intervals, never interpolated.

A refusal raises ``BackfillRefusedError`` (a ValueError) and fails the executor closed: the
sink is written only by ``finish`` and nothing of a refused run reaches it.
"""

from collections.abc import Awaitable, Callable, Coroutine, Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, Protocol

from trader.labdata.universe import observed_funding_spacing
from trader_domain.bar_chunk import DAY_MS, BarChunk, ChunkSpec
from trader_domain.candles import (
    KLINE_MAX_LIMIT,
    MAX_PLAN_PAGES,
    PAGE_LIMIT,
    Candle,
    CandleKind,
    CandleSource,
    bar_close_ms,
    earlier_page_end_ms,
    is_bar_closed,
    kline_weight,
    page_ends_history,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.manage_vocab import FundingModel as ReplayFundingModel
from trader_domain.market_models import KlineBar, KlinePage
from trader_domain.replay_events import CandleData, FundingSettled
from trader_domain.risk_money import FundingModel
from trader_domain.venues import InstrumentKey

MINUTE_MS: Final = 60_000
MAX_GAPS: Final = 100_000
MAX_WINDOWS: Final = 10_000
MAX_FUNDING_LIMIT: Final = 1_000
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
    FORMING_BAR = "FORMING_BAR"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    DUPLICATE = "DUPLICATE"
    OFF_SCALE = "OFF_SCALE"
    HELD_INVALID = "HELD_INVALID"
    OVERLAP_CONFLICT = "OVERLAP_CONFLICT"
    FUNDING_TYPE = "FUNDING_TYPE"
    FUNDING_SERIES = "FUNDING_SERIES"
    FUNDING_INVALID = "FUNDING_INVALID"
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


# ---------------------------------------------------------------------------------------------
# Gaps and requests
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class KlineGap:
    """Missing bars of one series: open times ``start_ms`` (inclusive) to ``end_ms`` (exclusive).

    The ``ChunkSpec`` carries the key, family, epoch, timeframe, kind (TRADE, MARK or INDEX;
    the spec refuses PREMIUM), the REST source and the explicit storage scales.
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
    """Missing settled funding of one instrument in ``[start_ms, end_ms)``.

    ``previous_settlement_ms`` is the held settlement just before the gap when one is known;
    it lets the first fetched row's interval be observed instead of assumed.
    """

    key: InstrumentKey
    family: ContractFamily
    epoch_id: str
    funding_model: FundingModel
    start_ms: int
    end_ms: int
    previous_settlement_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a gap that is not a typed DISCRETE funding interval."""
        if (
            type(self.key) is not InstrumentKey
            or type(self.family) is not ContractFamily
            or type(self.epoch_id) is not str
            or not 0 < len(self.epoch_id) <= MAX_REF_CHARS
        ):
            raise _refuse(BackfillRefusal.GAP_INVALID, "a funding gap has typed identities")
        if self.funding_model is not FundingModel.DISCRETE:
            raise _refuse(
                BackfillRefusal.GAP_INVALID, "REST funding history is a DISCRETE funding model"
            )
        start = _time(self.start_ms, BackfillRefusal.GAP_INVALID, "start_ms")
        end = _time(self.end_ms, BackfillRefusal.GAP_INVALID, "end_ms")
        if end <= start:
            raise _refuse(BackfillRefusal.GAP_INVALID, "a funding gap is a non-empty interval")
        if self.previous_settlement_ms is not None and (
            _time(self.previous_settlement_ms, BackfillRefusal.GAP_INVALID, "previous") >= start
        ):
            raise _refuse(BackfillRefusal.GAP_INVALID, "the previous settlement precedes the gap")


@dataclass(frozen=True, slots=True)
class KlineRequest:
    """One klines page: ``limit`` bars ending at ``end_ms`` (the close of its newest bar).

    ``page_index`` is 0 for the newest page of its gap and counts backwards in time.
    """

    gap_index: int
    page_index: int
    spec: ChunkSpec
    end_ms: int
    limit: int

    @property
    def first_open_ms(self) -> int:
        """The open time of the oldest bar this page may hold."""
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
    """One funding-history window ``[start_ms, end_ms)`` of at most ``limit`` rows."""

    gap_index: int
    page_index: int
    gap: FundingGap
    start_ms: int
    end_ms: int
    limit: int
    weight: int


type BackfillRequest = KlineRequest | FundingRequest


@dataclass(frozen=True, slots=True)
class BackfillPlan:
    """Canonically ordered gaps and requests: kline gaps first, then funding gaps."""

    kline_gaps: tuple[KlineGap, ...]
    funding_gaps: tuple[FundingGap, ...]
    requests: tuple[BackfillRequest, ...]
    direction: Direction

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
        if type(value) is not kind or not isinstance(value, kind):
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
        if len(pages) > MAX_PLAN_PAGES:
            raise _refuse(BackfillRefusal.PLAN_TOO_LARGE, "the plan exceeds its page bound")
    return pages


def _funding_pages(
    gap: FundingGap, gap_index: int, limit: int, min_interval_ms: int, weight: int
) -> list[FundingRequest]:
    """Windows newest first (page_index 0 is the newest, like a kline page)."""
    span = (limit - 1) * min_interval_ms
    bounds: list[tuple[int, int]] = []
    start = gap.start_ms
    while start < gap.end_ms:
        end = min(start + span, gap.end_ms)
        bounds.append((start, end))
        start = end
        if len(bounds) > MAX_PLAN_PAGES:
            raise _refuse(BackfillRefusal.PLAN_TOO_LARGE, "the plan exceeds its page bound")
    return [
        FundingRequest(gap_index, index, gap, start, end, limit, weight)
        for index, (start, end) in enumerate(reversed(bounds))
    ]


def _check_overlaps(spans: Iterable[tuple[object, int, int]]) -> None:
    """``spans`` are (series, start, end) sorted by series then start; none may overlap."""
    previous: dict[object, int] = {}
    for identity, start, end in spans:
        if identity in previous and previous[identity] > start:
            raise _refuse(BackfillRefusal.GAP_OVERLAP, f"two gaps overlap in {identity!r}")
        previous[identity] = end


def plan_backfill(
    kline_gaps: tuple[KlineGap, ...],
    funding_gaps: tuple[FundingGap, ...] = (),
    *,
    direction: Direction = Direction.BACKWARD,
    page_limit: int = PAGE_LIMIT,
    funding_limit: int = MAX_FUNDING_LIMIT,
    funding_min_interval_ms: int = 3_600_000,
    funding_weight: int = 1,
) -> BackfillPlan:
    """The page requests that fill every gap, in canonical order (pure and deterministic).

    Gaps are sorted by (key, timeframe, kind, start, epoch) and funding gaps by (key, start,
    epoch); the input order never changes the plan. Within a gap BACKWARD gives the newest page
    first and FORWARD the oldest. ``funding_min_interval_ms`` is the densest spacing the caller
    declares possible (it sizes windows only; intervals are always observed from rows).

    Raises:
        BackfillRefusedError: an invalid or overlapping gap, an invalid limit or a plan larger
            than ``MAX_PLAN_PAGES`` requests.
    """
    if not isinstance(direction, Direction):
        raise _refuse(BackfillRefusal.PLAN_INVALID, "direction is a Direction")
    limit = _count(page_limit, BackfillRefusal.PLAN_INVALID, "page_limit", 1, KLINE_MAX_LIMIT)
    rows = _count(
        funding_limit, BackfillRefusal.PLAN_INVALID, "funding_limit", 2, MAX_FUNDING_LIMIT
    )
    spacing = _count(
        funding_min_interval_ms, BackfillRefusal.PLAN_INVALID, "funding_min_interval_ms", 1, DAY_MS
    )
    weight = _count(
        funding_weight, BackfillRefusal.PLAN_INVALID, "funding_weight", 1, KLINE_MAX_LIMIT
    )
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
    _check_overlaps((g.series(), g.start_ms, g.end_ms) for g in klines)
    _check_overlaps((g.key, g.start_ms, g.end_ms) for g in funding)
    requests: list[BackfillRequest] = []
    for index, kline_gap in enumerate(klines):
        pages = _kline_pages(kline_gap, index, limit)
        requests.extend(pages if direction is Direction.BACKWARD else reversed(pages))
        if len(requests) > MAX_PLAN_PAGES:
            raise _refuse(BackfillRefusal.PLAN_TOO_LARGE, "the plan exceeds its page bound")
    for index, funding_gap in enumerate(funding):
        windows = _funding_pages(funding_gap, index, rows, spacing, weight)
        requests.extend(windows if direction is Direction.BACKWARD else reversed(windows))
        if len(requests) > MAX_PLAN_PAGES:
            raise _refuse(BackfillRefusal.PLAN_TOO_LARGE, "the plan exceeds its page bound")
    return BackfillPlan(klines, funding, tuple(requests), direction)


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
    return values


def _inside_window(slot_start: int, windows: tuple[NightWindow, ...]) -> bool:
    return any(w.start_ms <= slot_start and slot_start + MINUTE_MS <= w.end_ms for w in windows)


def _next_slot(cursor: int, windows: tuple[NightWindow, ...]) -> int | None:
    """The first minute-aligned slot at or after ``cursor`` that lies wholly in a window."""
    for window in windows:
        start = max(cursor, window.start_ms)
        start += -start % MINUTE_MS
        if start + MINUTE_MS <= window.end_ms:
            return start
    return None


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
        if type(slot) is not ScheduledSlot or type(slot.requests) is not tuple or not slot.requests:
            raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "a slot holds a tuple of requests")
        start = _time(slot.slot_start_ms, BackfillRefusal.SCHEDULE_INVALID, "slot_start_ms")
        if start % MINUTE_MS or start <= previous:
            raise _refuse(
                BackfillRefusal.SCHEDULE_INVALID, "slots are minute aligned and strictly later"
            )
        if not _inside_window(start, windows):
            raise _refuse(BackfillRefusal.WINDOW_INVALID, "a slot lies outside the night window")
        used = 0
        for request in slot.requests:
            if type(request) not in (KlineRequest, FundingRequest):
                raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "a slot holds typed requests")
            if not _slot_has_room(used, request.weight, cap):
                raise _refuse(BackfillRefusal.REQUEST_OVER_CAP, "a slot exceeds the weight cap")
            used += request.weight
        previous = start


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
    cursor = now
    slot_start: int | None = None
    for request in requests:
        if type(request) not in (KlineRequest, FundingRequest):
            raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "requests are typed")
        if not _slot_has_room(0, request.weight, cap):
            raise _refuse(BackfillRefusal.REQUEST_OVER_CAP, "one request exceeds the weight cap")
        if current and _slot_has_room(used, request.weight, cap):
            current.append(request)
            used += request.weight
            continue
        if slot_start is not None:
            slots.append(ScheduledSlot(slot_start, tuple(current)))
            cursor = slot_start + MINUTE_MS
        slot_start = _next_slot(cursor, checked)
        if slot_start is None:
            raise _refuse(
                BackfillRefusal.WINDOW_EXHAUSTED, "the night windows end before the plan does"
            )
        current = [request]
        used = request.weight
    if slot_start is not None:
        slots.append(ScheduledSlot(slot_start, tuple(current)))
    return BackfillSchedule(cap, checked, tuple(slots))


# ---------------------------------------------------------------------------------------------
# Ports
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FetchedKlines:
    """A kline answer as the adapter states it: the existing L0 ``KlinePage`` plus the kind of
    the endpoint it came from (``klines`` TRADE, ``markPriceKlines`` MARK, ``indexPriceKlines``
    INDEX), because the page itself carries no kind."""

    kind: CandleKind
    page: KlinePage


@dataclass(frozen=True, slots=True)
class FundingRow:
    """One settled funding row of the REST funding history."""

    symbol: str
    funding_time_ms: int
    rate: Decimal


class BackfillSink(Protocol):
    def put_chunk(self, chunk: BarChunk) -> None:
        """Store one normalised (epoch, UTC day) chunk of backfilled bars."""
        ...

    def put_funding(self, events: tuple[FundingSettled, ...]) -> None:
        """Store the settled funding events of one funding gap, oldest first."""
        ...


@dataclass(frozen=True, slots=True)
class BackfillPorts:
    fetch_klines: Callable[[KlineRequest], object]
    """Returns ``FetchedKlines`` or an awaitable of it (``run_slot_async`` only)."""
    fetch_funding: Callable[[FundingRequest], object]
    """Returns ``tuple[FundingRow, ...]`` or an awaitable of it (``run_slot_async`` only)."""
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
    """Rows whose interval could not be observed (no earlier settlement known); not emitted."""
    skipped_requests: int


# ---------------------------------------------------------------------------------------------
# Pure helpers (each a single mutation point of the S10 controls)
# ---------------------------------------------------------------------------------------------


def _row_values(spec: ChunkSpec, bar: CandleData) -> tuple[int, ...]:
    """The stored int64 columns of a bar on the gap's explicit scales."""
    return BarChunk(spec=spec, bars=(bar,)).row_values(bar)


def _held_equal(held: tuple[int, ...], fetched: tuple[int, ...]) -> bool:
    """True when an already-held bar and a fetched one have identical stored columns."""
    return held == fetched


def _residual_intervals(
    start_ms: int, end_ms: int, step_ms: int, present: Iterable[int]
) -> tuple[tuple[int, int], ...]:
    """The maximal ``[start, end)`` runs of bar open times that are not ``present``."""
    have = set(present)
    runs: list[tuple[int, int]] = []
    run_start: int | None = None
    for open_ms in range(start_ms, end_ms, step_ms):
        if open_ms in have:
            if run_start is not None:
                runs.append((run_start, open_ms))
                run_start = None
        elif run_start is None:
            run_start = open_ms
    if run_start is not None:
        runs.append((run_start, end_ms))
    return tuple(runs)


def _funding_interval_ns(times_ms: tuple[int, ...], index: int) -> int | None:
    """The observed spacing before settlement ``index`` (``observed_funding_spacing``)."""
    window = tuple(moment * NS_PER_MS for moment in times_ms[max(0, index - 2) : index + 1])
    observed = observed_funding_spacing(
        window, as_of_ns=window[-1], funding_model=FundingModel.DISCRETE
    )
    if observed is None or observed.last_ns != window[-1]:
        return None
    return observed.spacing_ns


# ---------------------------------------------------------------------------------------------
# The executor
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _KlineState:
    held: dict[int, tuple[int, ...]] | None = None
    held_overlap: int = 0
    history_end_page: int | None = None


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
    if page.forming_dropped:
        raise _refuse(BackfillRefusal.FORMING_BAR, "a backfill page reached the forming bar")
    if type(page.bars) is not tuple or len(page.bars) > request.limit:
        raise _refuse(BackfillRefusal.PAGE_INVALID, "the page holds more than its limit")
    return page


def _page_bar(request: KlineRequest, bar: KlineBar, now_ms: int) -> CandleData:
    """One closed, in-range bar of the requested series."""
    spec = request.spec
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
    except (TypeError, ValueError):
        raise _refuse(BackfillRefusal.PAGE_INVALID, "a page row is not a bar") from None
    if not is_bar_closed(candle.close_time_ms, now_ms, 0):
        raise _refuse(BackfillRefusal.FORMING_BAR, "a page bar is not closed at now_ms")
    if not request.first_open_ms <= candle.open_time_ms <= request.last_open_ms:
        raise _refuse(BackfillRefusal.OUT_OF_RANGE, "a bar is outside its page range")
    return CandleData.from_candle(candle)


class BackfillExecutor:
    """Runs a scheduled plan one due slot at a time through the injected ports."""

    __slots__ = (
        "_closed",
        "_funding_empty",
        "_funding_rows",
        "_klines",
        "_next_slot",
        "_offsets",
        "_plan",
        "_ports",
        "_schedule",
        "_skipped",
        "_state",
    )

    def __init__(
        self, plan: BackfillPlan, schedule: BackfillSchedule, ports: BackfillPorts
    ) -> None:
        if type(plan) is not BackfillPlan or type(schedule) is not BackfillSchedule:
            raise _refuse(BackfillRefusal.SCHEDULE_INVALID, "the executor takes a typed plan")
        if type(ports) is not BackfillPorts:
            raise TypeError("the executor consumes the typed BackfillPorts")
        check_schedule(schedule)
        if schedule.requests != plan.requests:
            raise _refuse(
                BackfillRefusal.SCHEDULE_INVALID, "the schedule is not exactly the plan's requests"
            )
        self._plan = plan
        self._schedule = schedule
        self._ports = ports
        offsets = [0]
        for slot in schedule.slots:
            offsets.append(offsets[-1] + len(slot.requests))
        self._offsets = tuple(offsets)
        self._next_slot = 0
        self._closed = False
        self._skipped = 0
        self._state = [_KlineState() for _ in plan.kline_gaps]
        self._klines: dict[int, dict[int, CandleData]] = {}
        self._funding_rows: dict[int, dict[int, FundingRow]] = {}
        self._funding_empty: list[tuple[int, int, int]] = []

    # -- slot control -------------------------------------------------------------------------

    def _begin(self, index: int, now_ms: int) -> ScheduledSlot:
        if self._closed:
            raise _refuse(BackfillRefusal.EXECUTOR_CLOSED, "the executor is finished or failed")
        if type(index) is not int or index != self._next_slot:
            raise _refuse(BackfillRefusal.SLOT_ORDER, "slots run once each, in schedule order")
        now = _time(now_ms, BackfillRefusal.SLOT_NOT_DUE, "now_ms")
        slot = self._schedule.slots[index]
        if not slot.slot_start_ms <= now < slot.slot_start_ms + MINUTE_MS:
            raise _refuse(BackfillRefusal.SLOT_NOT_DUE, "now_ms is not inside the slot minute")
        if not _inside_window(slot.slot_start_ms, self._schedule.windows):
            raise _refuse(BackfillRefusal.WINDOW_INVALID, "the slot is outside the night window")
        return slot

    def _skip(self, request: BackfillRequest) -> bool:
        if type(request) is not KlineRequest:
            return False
        end = self._state[request.gap_index].history_end_page
        return end is not None and request.page_index > end

    def run_slot(self, index: int, now_ms: int) -> None:
        """Run the due slot ``index`` with synchronous ports; an awaitable answer is refused."""
        slot = self._begin(index, now_ms)
        try:
            for request in slot.requests:
                if self._skip(request):
                    self._skipped += 1
                    continue
                self._consume(request, _synchronous(self._call(request)), now_ms)
        except BaseException:
            self._closed = True
            raise
        self._next_slot += 1

    async def run_slot_async(self, index: int, now_ms: int) -> None:
        """Run the due slot ``index``, awaiting ports that return awaitables."""
        slot = self._begin(index, now_ms)
        try:
            for request in slot.requests:
                if self._skip(request):
                    self._skipped += 1
                    continue
                result = self._call(request)
                if isinstance(result, Awaitable):
                    result = await result
                self._consume(request, result, now_ms)
        except BaseException:
            self._closed = True
            raise
        self._next_slot += 1

    def _call(self, request: BackfillRequest) -> object:
        if isinstance(request, KlineRequest):
            return self._ports.fetch_klines(request)
        return self._ports.fetch_funding(request)

    def _consume(self, request: BackfillRequest, result: object, now_ms: int) -> None:
        if isinstance(request, KlineRequest):
            self._accept_page(request, result, now_ms)
        else:
            self._accept_funding(request, result)

    # -- klines -------------------------------------------------------------------------------

    def _held(self, gap_index: int) -> dict[int, tuple[int, ...]]:
        state = self._state[gap_index]
        if state.held is not None:
            return state.held
        gap = self._plan.kline_gaps[gap_index]
        rows = self._ports.held_bars(gap)
        if type(rows) is not tuple or any(type(row) is not CandleData for row in rows):
            raise _refuse(BackfillRefusal.HELD_INVALID, "held bars are a tuple of CandleData")
        held: dict[int, tuple[int, ...]] = {}
        previous = -1
        for row in rows:
            try:
                checked = CandleData.model_validate(row)
                values = _row_values(gap.spec, checked)
            except ValueError:
                raise _refuse(BackfillRefusal.HELD_INVALID, "a held bar is invalid") from None
            if (
                checked.symbol != gap.spec.key.symbol
                or checked.timeframe is not gap.spec.timeframe
                or checked.kind is not gap.spec.kind
                or not gap.start_ms <= checked.open_time_ms < gap.end_ms
                or checked.open_time_ms <= previous
            ):
                raise _refuse(
                    BackfillRefusal.HELD_INVALID, "held bars are this series, in range, ascending"
                )
            previous = checked.open_time_ms
            held[checked.open_time_ms] = values
        state.held = held
        return held

    def _accept_page(self, request: KlineRequest, result: object, now_ms: int) -> None:
        page = _checked_page(request, result)
        held = self._held(request.gap_index)
        accepted = self._klines.setdefault(request.gap_index, {})
        fresh: list[CandleData] = []
        overlap = 0
        previous = -1
        for bar in page.bars:
            row = _page_bar(request, bar, now_ms)
            if row.open_time_ms <= previous:
                raise _refuse(BackfillRefusal.PAGE_ORDER, "page bars are strictly increasing")
            previous = row.open_time_ms
            if row.open_time_ms in accepted:
                raise _refuse(BackfillRefusal.DUPLICATE, "a bar was already fetched in this run")
            try:
                values = _row_values(request.spec, row)
            except ValueError:
                raise _refuse(BackfillRefusal.OFF_SCALE, "a bar is off the chunk scale") from None
            if row.open_time_ms in held:
                if not _held_equal(held[row.open_time_ms], values):
                    raise _refuse(
                        BackfillRefusal.OVERLAP_CONFLICT, "a fetched bar differs from a held bar"
                    )
                overlap += 1
            else:
                fresh.append(row)
        # The whole page was valid: only now does it change the run state.
        for row in fresh:
            accepted[row.open_time_ms] = row
        state = self._state[request.gap_index]
        state.held_overlap += overlap
        if page_ends_history(page) and self._plan.direction is Direction.BACKWARD:
            state.history_end_page = request.page_index

    # -- funding ------------------------------------------------------------------------------

    def _accept_funding(self, request: FundingRequest, result: object) -> None:
        if type(result) is not tuple or any(type(row) is not FundingRow for row in result):
            raise _refuse(BackfillRefusal.FUNDING_TYPE, "a funding answer is FundingRow rows")
        if len(result) >= request.limit:
            raise _refuse(
                BackfillRefusal.FUNDING_PAGE_FULL, "a full funding window may be truncated"
            )
        rows = self._funding_rows.setdefault(request.gap_index, {})
        previous = -1
        for row in result:
            if type(row.symbol) is not str or row.symbol != request.gap.key.symbol:
                raise _refuse(BackfillRefusal.FUNDING_SERIES, "a funding row is another symbol")
            moment = _time(row.funding_time_ms, BackfillRefusal.FUNDING_INVALID, "funding_time")
            if type(row.rate) is not Decimal or not row.rate.is_finite():
                raise _refuse(BackfillRefusal.FUNDING_INVALID, "a funding rate is a finite Decimal")
            if moment <= previous:
                raise _refuse(BackfillRefusal.PAGE_ORDER, "funding rows are strictly increasing")
            previous = moment
            if not request.start_ms <= moment < request.end_ms:
                raise _refuse(BackfillRefusal.OUT_OF_RANGE, "a funding row is outside its window")
            if moment in rows:
                raise _refuse(BackfillRefusal.DUPLICATE, "a funding row was already fetched")
        for row in result:
            rows[row.funding_time_ms] = row
        if not result:
            self._funding_empty.append((request.gap_index, request.start_ms, request.end_ms))

    # -- the end of a run ---------------------------------------------------------------------

    def finish(self) -> BackfillReport:
        """Normalise and write every result, and report what stays missing.

        Raises:
            BackfillRefusedError: a slot has not run (NOT_COMPLETE) or the executor is closed.
        """
        if self._closed:
            raise _refuse(BackfillRefusal.EXECUTOR_CLOSED, "the executor is finished or failed")
        if self._next_slot != len(self._schedule.slots):
            raise _refuse(BackfillRefusal.NOT_COMPLETE, "not every scheduled slot has run")
        self._closed = True
        digests: list[str] = []
        no_data: list[NoData] = []
        written = 0
        held_total = 0
        for index, gap in enumerate(self._plan.kline_gaps):
            spec = gap.spec
            accepted = self._klines.get(index, {})
            held = self._state[index].held or {}
            held_total += self._state[index].held_overlap
            by_day: dict[int, list[CandleData]] = {}
            for open_ms in sorted(accepted):
                by_day.setdefault(open_ms // DAY_MS, []).append(accepted[open_ms])
            for day in sorted(by_day):
                chunk = BarChunk(spec=spec, bars=tuple(by_day[day]))
                self._ports.sink.put_chunk(chunk)
                digests.append(chunk.digest())
                written += len(chunk.bars)
            present = set(accepted) | set(held)
            no_data.extend(
                NoData(ResidualKind.KLINES, spec.key, spec.epoch_id, spec.kind, start, end)
                for start, end in _residual_intervals(
                    gap.start_ms, gap.end_ms, spec.timeframe.milliseconds, present
                )
            )
        events_total = 0
        unknown: list[tuple[InstrumentKey, int]] = []
        for index, fgap in enumerate(self._plan.funding_gaps):
            rows = self._funding_rows.get(index, {})
            ordered = tuple(rows[moment] for moment in sorted(rows))
            prefix = () if fgap.previous_settlement_ms is None else (fgap.previous_settlement_ms,)
            times = prefix + tuple(row.funding_time_ms for row in ordered)
            events: list[FundingSettled] = []
            for position, row in enumerate(ordered):
                interval = _funding_interval_ns(times, position + len(prefix))
                if interval is None:
                    unknown.append((fgap.key, row.funding_time_ms))
                    continue
                moment_ns = row.funding_time_ms * NS_PER_MS
                events.append(
                    FundingSettled(
                        exchange_ns=moment_ns,
                        available_ns=moment_ns,
                        key=fgap.key,
                        family=fgap.family,
                        epoch_id=fgap.epoch_id,
                        source_ref=SOURCE_REF,
                        seq=0,
                        rate=row.rate,
                        interval_ns=interval,
                        funding_model=ReplayFundingModel(fgap.funding_model.value),
                    )
                )
            if events:
                self._ports.sink.put_funding(tuple(events))
                events_total += len(events)
        for gap_index, start, end in sorted(self._funding_empty):
            fgap = self._plan.funding_gaps[gap_index]
            no_data.append(NoData(ResidualKind.FUNDING, fgap.key, fgap.epoch_id, None, start, end))
        return BackfillReport(
            chunk_digests=tuple(digests),
            bars_written=written,
            bars_already_held=held_total,
            funding_events=events_total,
            no_data=tuple(no_data),
            funding_interval_unknown=tuple(unknown),
            skipped_requests=self._skipped,
        )
