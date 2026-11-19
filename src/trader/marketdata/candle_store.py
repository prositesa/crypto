"""The candle store: the closed bars of the watch set, fed by the stream and by REST (synchronous).

"Which bars of BTCUSDT are closed, are they all there, and are they the bars the exchange says?"
``CandleStore`` keeps, per tracked symbol and per timeframe of M§13 (1m, 3m, 5m, 15m, 30m, 1h, 4h,
1d), a bounded series of CLOSED bars and, separately, the FORMING bar. Nothing here fetches or
waits: the stream hands closed and forming klines to ``on_kline``, REST pages come in through
``add_history`` (the bootstrap) and through ``complete`` (the answers to the small reads the store
asks for), and ``poll`` hands out those small reads as ``FetchTask`` values for the asynchronous
shell (``candle_keeper``) to run. The store is also the ``CandleFactsSource`` of the verdict
publisher: ``series_facts`` turns what it holds into the facts of rules MD-13, MD-41 and MD-42.

Owner document: MARKET_INTELLIGENCE.md section 5.1 (the candle pipeline, MI-D03: the 1m stream is
    aggregated upward on UTC epoch buckets and verified against REST) and section 11 (MD-13, MD-41,
    MD-42, MI-Q05); master-prompt.md M§13 (the eight timeframes), M§66 (never assume what happened
    while disconnected), M§73 (no invented market data) and M§75 (only closed bars, no look-ahead);
    the Phase 3 design of 2026-10-10 (decision D1 and task T14).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Memory only: nothing is persisted (decision D24).

The rules, in the order the data takes:

* NO LOOK-AHEAD. A series holds closed bars only. A forming bar (a stream message with ``x``
  false) lives in its own slot and is never part of a series or of an aggregate. A coarser bar is
  built from 1m bars only when EVERY 1m bar of its bucket is held and closed (a partial bucket is
  left alone).
* CONTINUITY (MD-41). Every minute has a bar (LIVE: a quiet symbol gets a flat zero-volume bar), so
  a missing bar is always a data fault. A bar that opens more than one step after the newest bar
  leaves a HOLE; the hole is remembered with the moment it was seen, the series is INCOMPLETE, and
  ONE REST read (``klines`` of that frame, ``limit`` 2 to 499, weight 1 or 2) is issued to fill it.
  A hole that is unresolved after ``data.backfill_deadline_s`` is a GAP for the verdict. A read that
  covers the newest part of a hole and finds nothing marks the hole ABSENT (the exchange has no
  such bar): it stays a fault and is not read again.
* A LATE CLOSE (MD-13). A bar of any frame that is not there ``data.max_age_ms.bar_close`` after its
  close is looked up ONCE in REST (``limit`` 2): found, it is filled and shown as filled late until
  the next bar closes; not found, it is shown as missing. A coarse frame waits while the 1m series
  is itself behind (the 1m repair fills the buckets first).
* VERIFICATION (MD-42). Each aggregated 1h, 4h and 1d bar is compared once with the REST bar; a
  difference beyond one tick of price or ``data.candle_vol_tol_frac`` of volume replaces the bar by
  the REST bar, counts, and shows the series as REST-corrected until the next bar. REST is the
  authority, then the stream, then our own aggregate (``CandleSource.authority``).
* RECONNECT (M§66). ``request_recheck`` marks a symbol: the 1m series is read again from the newest
  bar held up to now, and until that read is applied the series show a pending back-fill.

Time. The store reads the injected ``Clock`` for its own actions and an injected ``ExchangeClock``
(the host clock plus the estimated offset, None when the estimate is unusable) for what must be
compared with the exchange's close times; without a usable exchange time nothing time-dependent is
issued (counted), and UNKNOWN is the verdict (``evaluate_candles``). Not thread safe: one owner,
the asyncio loop of the hub.
"""

import sys
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import StrEnum
from itertools import repeat
from operator import is_
from types import (
    CellType,
    CodeType,
    FunctionType,
    GetSetDescriptorType,
    MemberDescriptorType,
    MethodType,
    ModuleType,
)
from typing import Any, Final, Protocol, cast

from trader.marketdata.candle_series import GapState, PackedSeries, sync_gap_states
from trader.marketdata.health import SampleTally
from trader.marketdata.state import Receipt
from trader_domain.candles import (
    PAGE_LIMIT,
    TIMEFRAMES,
    Candle,
    CandleGap,
    CandleKind,
    CandleSource,
    Timeframe,
    aggregate_candles,
    bar_close_ms,
    bucket_open_ms,
    is_bar_closed,
    kline_weight,
    last_closed_open_ms,
    merge_candles,
    pages_for_days,
    parse_timeframe,
)
from trader_domain.clock import NS_PER_S, Clock, ClockBracketRead, ClockOffsetSnapshot
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage
from trader_domain.market_ports import KlineEvent, MarketRestError, MarketRestFault
from trader_domain.market_quality import CRITICAL_TIMEFRAMES, BarLookup, QualityPolicy, SeriesFacts
from trader_domain.market_source import (
    _CONTRACT_DATA_ROLES,
    _CONTRACT_NATIVE_SOURCE_READ_ROLE,
    _CONTRACT_SOURCE_OPERATIONS,
    _CONTRACT_VALUE_ROLES,
    MarketControlKind,
    MarketSourcePublishStatus,
    OwnedContractPrice,
    OwnedSeries,
    _ProducerInvocation,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.venues import InstrumentKey

_SERIES_MAPPING_ARITY: Final = 3
_SERIES_FUNCTION_ARITY: Final = 10
_SERIES_BODY_ARITY: Final = 10
_SERIES_IMAGE_ARITY: Final = 5  # symbol, timeframe, open times, sources, text rows
_SERIES_CLOCK_ARITY: Final = 7
_SERIES_OBSERVATION_ARITY: Final = 3

M1_CAPACITY: Final = 1_500
"""Engineering bound, no document id: bars kept of the 1m frame. A day is 1,440, and the 1d bucket
needs all of them to be aggregated; the extra 60 cover a late hour."""

MAX_SERIES_BARS: Final = 10_000
"""Engineering bound, no document id: the most bars one series may be asked to hold (90 days of 15m
are 8,982 bars when read in pages of 499)."""

MAX_TRACKED_SYMBOLS: Final = 1_000
"""Engineering bound, no document id: symbols the store tracks. The watch set holds at most 100;
``market bootstrap --scope universe`` (task T17) tracks every TRADING symbol of both hosts (819 on
2026-10-10) in one store, so the bound leaves room above that."""

VERIFY_TIMEFRAMES: Final = (Timeframe.H1, Timeframe.H4, Timeframe.D1)
"""MARKET_INTELLIGENCE section 5.1 step 3: each close of 1h and above is compared with REST."""

MAX_PENDING_VERIFY: Final = 2
"""Engineering bound, no document id: closes waiting for their REST comparison, per series."""

LOOKUP_LIMIT: Final = 2
"""MD-13 and MD-42: the late-close look-up and the comparison read two bars (weight 1)."""

RETRY_INITIAL_NS: Final = 2 * NS_PER_S
"""Engineering bound, no document id: the first wait after a failed read."""

RETRY_MAX_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: the longest wait after repeated failures."""

RETRY_MAX_EXPONENT: Final = 4
"""Engineering bound, no document id: the wait stops doubling after this many failures."""

IN_FLIGHT_MAX_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: a read that has not come back after this long is written off
(the shell that issued it is gone), so that the series is not blocked for ever."""

_COARSE_TIMEFRAMES: Final = tuple(frame for frame in TIMEFRAMES if frame is not Timeframe.M1)
_MINUTE_MS: Final = Timeframe.M1.milliseconds
_CONTRACT_CONTEXT_ROLE_SIZE: Final = 3  # function, original Code, defining namespace.
_POOL_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)


def series_capacity(timeframe: Timeframe, min_days: int) -> int:
    """The bars one series of ``timeframe`` holds (a decision frame: pages for ``min_days``).

    The decision frames (15m, 1h, 4h) hold ``ceil(bars of min_days / 499) * 499`` bars (30 days of
    15m: 2,994), the 1m frame holds 1,500 and every other frame one page of 499.
    """
    if timeframe is Timeframe.M1:
        return M1_CAPACITY
    if timeframe in CRITICAL_TIMEFRAMES:
        return min(MAX_SERIES_BARS, PAGE_LIMIT * pages_for_days(timeframe, min_days))
    return PAGE_LIMIT


def frame_pages(timeframe: Timeframe, min_days: int) -> int:
    """The pages of 499 bars the bootstrap reads of a frame (``min_days`` deep if it decides)."""
    return pages_for_days(timeframe, min_days) if timeframe in CRITICAL_TIMEFRAMES else 1


# ---------------------------------------------------------------------------------------------
# What the composition root hands in
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExchangeNow:
    """The exchange clock now, in milliseconds, and the half-width of the estimate."""

    now_ms: int
    uncertainty_ms: int

    def __post_init__(self) -> None:
        """Refuse a reading that no clock could give."""
        for label, value in (("now_ms", self.now_ms), ("uncertainty_ms", self.uncertainty_ms)):
            if type(value) is not int or value < 0:
                raise ValueError(f"{label} must be a non-negative int")


type ExchangeClock = Callable[[], ExchangeNow | None]
"""The exchange time, or None while the clock estimate is unusable (the store then waits)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CandleSettings:
    """The numbers of the store, NO defaults (the composition root fills them from the registry).

    ``min_days`` is ``intel.history.min_days``; ``bar_close_grace_ms`` is
    ``data.max_age_ms.bar_close``; ``volume_tolerance`` is ``data.candle_vol_tol_frac`` as a
    Decimal fraction. ``from_policy`` takes the last two from the quality policy.
    """

    min_days: int
    bar_close_grace_ms: int
    volume_tolerance: Decimal

    def __post_init__(self) -> None:
        """Refuse numbers the store cannot work with."""
        for label, value in (
            ("min_days", self.min_days),
            ("bar_close_grace_ms", self.bar_close_grace_ms),
        ):
            if type(value) is not int or value < 1:
                raise ValueError(f"{label} must be an int of at least 1")
        tolerance: object = self.volume_tolerance
        if not (isinstance(tolerance, Decimal) and tolerance.is_finite() and 0 <= tolerance < 1):
            raise ValueError("volume_tolerance must be a finite Decimal from 0 up to 1")

    @classmethod
    def from_policy(cls, policy: QualityPolicy, min_days: int) -> "CandleSettings":
        """The settings for ``min_days`` and the candle thresholds of ``policy``."""
        return cls(
            min_days=min_days,
            bar_close_grace_ms=policy.max_age_bar_close_ms,
            volume_tolerance=Decimal(str(policy.candle_vol_tol_frac)),
        )


# ---------------------------------------------------------------------------------------------
# Work for the shell, results, counters
# ---------------------------------------------------------------------------------------------


class TaskKind(StrEnum):
    """Why the store wants a REST read."""

    DUE = "DUE"
    """MD-13: the newest bar of a frame is overdue; look it up once."""
    RECHECK = "RECHECK"
    """M§66: read the 1m series again after a reconnect or an invalidation."""
    GAP = "GAP"
    """MD-41: fill a hole between two held bars."""
    VERIFY = "VERIFY"
    """MD-42: compare an aggregated 1h, 4h or 1d bar with the REST bar."""


@dataclass(frozen=True, slots=True)
class FetchTask:
    """One klines read the store wants: ``limit`` bars of ``timeframe`` ending at ``end_ms``.

    ``end_ms`` is always explicit (the close of the newest bar that may be asked for), so the answer
    holds closed bars only. ``target_ms`` is the open time the read is about: the newest bar of the
    hole (GAP), the overdue bar (DUE), the bar to compare (VERIFY), or the newest closed 1m bar
    (RECHECK).
    """

    ticket: int
    kind: TaskKind
    symbol: str
    timeframe: Timeframe
    limit: int
    end_ms: int
    target_ms: int
    issued_mono_ns: int

    @property
    def weight(self) -> int:
        """The weight the read costs (the DOC table: 1 below 100 bars, 2 below 500)."""
        return kline_weight(self.limit)


class TaskResult(StrEnum):
    """What ``complete`` did with an answer."""

    APPLIED = "APPLIED"
    DROPPED = "DROPPED"
    """The symbol is not tracked any more, or the answer was for another series."""


class PutKind(StrEnum):
    """What the store did with one closed bar."""

    ADDED = "ADDED"
    SAME = "SAME"
    """A bar of that open time was held and agreed within the tolerance: the held one stays."""
    REPLACED = "REPLACED"
    """A bar was held and differed beyond the tolerance: the incoming bar (same or higher
    authority) replaced it."""
    REFUSED = "REFUSED"
    """A bar was held, differed, and has HIGHER authority: it stays."""
    TOO_OLD = "TOO_OLD"
    """The series is full and the bar is older than all of it."""


@dataclass(slots=True)
class CandleCounters:
    """Everything the store did or refused, as counts (a copy is handed out; G13)."""

    klines_seen: int = 0
    closed_seen: int = 0
    forming_seen: int = 0
    untracked: int = 0
    rejected_bars: int = 0
    bad_pages: int = 0
    beyond_end: int = 0
    added: int = 0
    same: int = 0
    replaced: int = 0
    refused: int = 0
    too_old: int = 0
    trimmed: int = 0
    aggregated: int = 0
    gaps_found: int = 0
    absent_gaps: int = 0
    history_added: int = 0
    tasks_issued: int = 0
    tasks_done: int = 0
    tasks_failed: int = 0
    tasks_lost: int = 0
    late_fills: int = 0
    lookups_found: int = 0
    lookups_missing: int = 0
    verified_ok: int = 0
    verify_replaced: int = 0
    verify_missing: int = 0
    rechecks: int = 0
    clock_unusable: int = 0
    reject_samples: tuple[str, ...] = field(default=())

    def copy(self) -> "CandleCounters":
        """An independent copy (changing it changes nothing in the store)."""
        return replace(self)


@dataclass(frozen=True, slots=True)
class HistoryMerge:
    """What ``add_history`` did with a block of bars."""

    added: int = 0
    unchanged: int = 0
    replaced: int = 0
    refused: int = 0
    trimmed: int = 0


@dataclass(frozen=True, slots=True)
class SeriesCoverage:
    """What one series holds: how many bars, from where to where, and its holes."""

    count: int
    first_open_ms: int | None
    last_open_ms: int | None
    gaps: tuple[CandleGap, ...]
    incomplete: bool


# ---------------------------------------------------------------------------------------------
# Internal state
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Retry:
    """How often a read of one kind failed on one frame, and when the next try is allowed."""

    attempts: int = 0
    next_ns: int = 0


@dataclass(slots=True)
class _Frame:
    """One timeframe of one symbol: its closed bars, its forming bar and what is known of them."""

    series: PackedSeries
    gaps: list[GapState] = field(default_factory=list)
    forming: Candle | None = None
    contract_price: tuple[OwnedContractPrice, KlineEvent, Receipt, Candle] | None = None
    contract_published: tuple[OwnedContractPrice, tuple[object, ...], object] | None = None
    lookup: BarLookup = BarLookup.NOT_ASKED
    lookup_open_ms: int | None = None
    asked_open_ms: int | None = None
    mismatch_open_ms: int | None = None
    verified_open_ms: int | None = None
    pending_verify: dict[int, int] = field(default_factory=dict)
    retries: dict[TaskKind, _Retry] = field(default_factory=dict)
    observation: "_SeriesObservation | None" = None


@dataclass(slots=True)
class _Sym:
    """One tracked symbol."""

    symbol: str
    venue: ContractVenue
    tick_size: Decimal
    frames: dict[Timeframe, _Frame]
    in_flight: dict[Timeframe, FetchTask] = field(default_factory=dict)
    recheck_since_ns: int | None = None
    recheck_retry: _Retry = field(default_factory=_Retry)
    bootstrapped: bool = False


def _retry_wait_ns(attempts: int, error: MarketRestError | None) -> int:
    """The wait after the ``attempts``-th failure: 2 s doubling to 30 s, or what the answer says."""
    exponent = min(max(attempts - 1, 0), RETRY_MAX_EXPONENT)
    wait = min(RETRY_MAX_NS, RETRY_INITIAL_NS << exponent)
    named = 0 if error is None else (error.retry_after_ns or 0)
    return max(wait, named)


# ---------------------------------------------------------------------------------------------
# The store
# ---------------------------------------------------------------------------------------------


class CandleStore:
    """The closed bars of the tracked symbols, and the small reads that keep them honest."""

    def __init__(self, clock: Clock, settings: CandleSettings, exchange: ExchangeClock) -> None:
        """Create an empty store; ``exchange`` tells the exchange time (None: not usable)."""
        if type(self) is not CandleStore or any(
            vars(base).get(name) is not value for base, name, value in _CONTRACT_CANDLE_LOOKUPS
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
        self._source_operations = _SourceOperations(self)
        self._source_aggregate_changes: list[set[Timeframe]] = []
        self._source_series_terminal: tuple[_ProducerInvocation, tuple[Timeframe, ...]] | None = (
            None
        )
        self._source_raw_contract: tuple[KlineEvent, Receipt, Candle] | None = None
        self._source_contract_terminal: tuple[_ProducerInvocation, OwnedContractPrice] | None = None
        self._clock = clock
        self._settings = settings
        self._exchange = exchange
        self._grace_ms = settings.bar_close_grace_ms
        self._tolerance = settings.volume_tolerance
        self._symbols: dict[str, _Sym] = {}
        self._next_ticket = 0
        self._counters = CandleCounters()
        self._rejects = SampleTally()
        operation, code, home = _CONTRACT_CANDLE_READ_ROLE
        if operation.__code__ is not code or operation.__globals__ is not home:
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        operation(self, "")
        self._observation_clock = _series_clock_origin(clock)

    # -- tracking -----------------------------------------------------------------------------

    def track(self, symbol: str, venue: ContractVenue, tick_size: Decimal) -> None:
        """Keep candles for ``symbol`` (idempotent; a known symbol only gets its tick size updated).

        Raises:
            ValueError: the symbol is empty, the tick size is not a finite Decimal above zero, or
                too many symbols are tracked.
        """
        if type(symbol) is not str or not symbol:
            raise ValueError("a tracked symbol is a non-empty text")
        tick: object = tick_size
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (symbol, "*"),
            "CandleStore.track",
            control=MarketControlKind.SERIES_UNAVAILABLE,
        )
        try:
            if not (isinstance(tick, Decimal) and tick.is_finite() and tick > 0):
                raise ValueError("tick_size must be a finite Decimal above zero")  # noqa: TRY301 - original validation is inside the producer failure fence
            known = self._symbols.get(symbol)
            if known is not None:
                known.frames[Timeframe.M1].contract_price = None
                known.tick_size = tick_size
                known.venue = venue
                return
            if len(self._symbols) >= MAX_TRACKED_SYMBOLS:
                raise ValueError("too many symbols are tracked")  # noqa: TRY301 - original validation is inside the producer failure fence
            frames = {
                timeframe: _Frame(
                    PackedSeries(
                        symbol, timeframe, series_capacity(timeframe, self._settings.min_days)
                    )
                )
                for timeframe in TIMEFRAMES
            }
            self._symbols[symbol] = _Sym(symbol, venue, tick_size, frames)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def untrack(self, symbol: str) -> bool:
        """Stop keeping candles for ``symbol`` and drop them; False when it was not tracked."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (symbol, "*"),
            "CandleStore.untrack",
            control=MarketControlKind.SERIES_UNAVAILABLE,
        )
        try:
            return self._symbols.pop(symbol, None) is not None
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    @property
    def tracked(self) -> tuple[str, ...]:
        """The tracked symbols, sorted."""
        return tuple(sorted(self._symbols))

    def venue_of(self, symbol: str) -> ContractVenue | None:
        """The venue a tracked symbol was tracked with, or None."""
        sym = self._symbols.get(symbol)
        return None if sym is None else sym.venue

    def mark_bootstrapped(self, symbol: str) -> None:
        """The history of ``symbol`` was read (the keeper does not read it again)."""
        sym = self._symbols.get(symbol)
        if sym is not None:
            sym.bootstrapped = True

    def needs_history(self) -> tuple[str, ...]:
        """The tracked symbols whose history was not read yet, sorted."""
        return tuple(sorted(s.symbol for s in self._symbols.values() if not s.bootstrapped))

    def is_bootstrapped(self, symbol: str) -> bool:
        """True when the history of a tracked symbol was read."""
        sym = self._symbols.get(symbol)
        return sym is not None and sym.bootstrapped

    @property
    def counters(self) -> CandleCounters:
        """A copy of the counters, with the kept samples of rejected bars."""
        return replace(self._counters, reject_samples=self._rejects.samples)

    # -- reading ------------------------------------------------------------------------------

    def closed(
        self, symbol: str, timeframe: Timeframe, limit: int | None = None
    ) -> tuple[Candle, ...]:
        """The newest ``limit`` CLOSED bars (all for None), oldest first; empty if not tracked."""
        sym = self._symbols.get(symbol)
        if sym is None:
            return ()
        return sym.frames[timeframe].series.newest(limit)

    def series_observation(self, symbol: str, timeframe: Timeframe) -> ClockBracketRead | None:
        """Stored verification DATA for this exact series; reading never samples Clock."""
        operation, code, home = _CONTRACT_CANDLE_READ_ROLE
        if operation.__code__ is not code or operation.__globals__ is not home:
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        operation(self, symbol)
        return self._read_observation(symbol, timeframe)

    def series_observation_publication(
        self, symbol: str, timeframe: Timeframe
    ) -> tuple[ClockBracketRead, ClockOffsetSnapshot, int, OwnedSeries] | None:
        """The same actual observation mapped at its successful original Source publication."""
        operation, code, home = _CONTRACT_CANDLE_READ_ROLE
        if operation.__code__ is not code or operation.__globals__ is not home:
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        operation(self, symbol)
        reading = self._read_observation(symbol, timeframe)
        if reading is None:
            return None
        held = self._symbols[symbol].frames[timeframe].observation
        if held is None or type(held[2]) is not tuple or len(held[2]) != _SERIES_MAPPING_ARITY:
            return None
        snapshot, corrected, published = held[2]
        if (
            type(snapshot) is not ClockOffsetSnapshot
            or type(corrected) is not int
            or type(published) is not OwnedSeries
            or published.original_observed_mono_ns != reading.monotonic_after_ns
            or published.key != InstrumentKey(held[0][4], symbol)
            or published.timeframe is not timeframe
        ):
            return None
        return reading, snapshot, corrected, published

    def latest(self, symbol: str, timeframe: Timeframe) -> Candle | None:
        """The newest closed bar, or None."""
        bars = self.closed(symbol, timeframe, 1)
        return bars[0] if bars else None

    def contract_publication(self, symbol: str) -> OwnedContractPrice | None:
        """Accepted raw1m PRICE only; never exposes a forming decision bar."""
        operation, code, namespace = _CONTRACT_CANDLE_READ_ROLE
        if operation.__code__ is not code or operation.__globals__ is not namespace:
            raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
        return operation(self, symbol)

    def forming(self, symbol: str, timeframe: Timeframe) -> Candle | None:
        """The forming bar of a frame (a stream message with ``x`` false), or None.

        It is NOT a closed bar: no decision may read it (M§75). Only frames that the stream
        carries (1m) have one.
        """
        sym = self._symbols.get(symbol)
        return None if sym is None else sym.frames[timeframe].forming

    def count(self, symbol: str, timeframe: Timeframe) -> int:
        """How many closed bars a frame holds."""
        sym = self._symbols.get(symbol)
        return 0 if sym is None else len(sym.frames[timeframe].series)

    def coverage(self, symbol: str, timeframe: Timeframe) -> SeriesCoverage | None:
        """What a frame holds and where it has holes, or None for a symbol that is not tracked."""
        sym = self._symbols.get(symbol)
        if sym is None:
            return None
        frame = sym.frames[timeframe]
        length = timeframe.milliseconds
        gaps = tuple(
            CandleGap(
                first_missing_open_ms=g.first_ms,
                last_missing_open_ms=g.last_ms,
                missing_count=g.missing(length),
            )
            for g in frame.gaps
        )
        return SeriesCoverage(
            count=len(frame.series),
            first_open_ms=frame.series.first_open,
            last_open_ms=frame.series.last_open,
            gaps=gaps,
            incomplete=bool(gaps) or sym.recheck_since_ns is not None,
        )

    def series_facts(self, symbol: str) -> tuple[SeriesFacts, ...] | None:
        """The facts of every frame of a tracked symbol for rules MD-13, MD-41 and MD-42.

        None for a symbol that is not tracked (the hub then does not judge its bars). A frame with
        no closed bar yet has ``latest_closed_open_ms`` None, which the model reads as UNKNOWN: a
        symbol is never admissible before its history was read.
        """
        sym = self._symbols.get(symbol)
        if sym is None:
            return None
        return tuple(self._facts_of(sym, timeframe) for timeframe in TIMEFRAMES)

    def _facts_of(self, sym: _Sym, timeframe: Timeframe) -> SeriesFacts:
        frame = sym.frames[timeframe]
        latest = frame.series.last_open
        lookup = BarLookup.NOT_ASKED
        if frame.lookup is BarLookup.FOUND and latest == frame.lookup_open_ms:
            lookup = BarLookup.FOUND
        elif (
            frame.lookup is BarLookup.NOT_FOUND
            and frame.lookup_open_ms is not None
            and (latest is None or latest < frame.lookup_open_ms)
        ):
            lookup = BarLookup.NOT_FOUND
        since = [gap.since_mono_ns for gap in frame.gaps]
        if sym.recheck_since_ns is not None:
            since.append(sym.recheck_since_ns)
        return SeriesFacts(
            timeframe=timeframe,
            latest_closed_open_ms=latest,
            lookup=lookup,
            hole_since_mono_ns=min(since) if since else None,
            rest_mismatch=frame.mismatch_open_ms is not None and frame.mismatch_open_ms == latest,
        )

    # -- the stream ---------------------------------------------------------------------------

    def on_kline(self, event: KlineEvent, receipt: Receipt) -> None:
        """Take a stream kline (the ``KlineHandler`` of the state store).

        A forming message goes to the forming slot. A closed message is appended after the
        continuity checks of ``_put``; a closed 1m bar also completes the coarser buckets it ends.
        A symbol that is not tracked, an interval of none of the eight frames and a bar that does
        not fit its frame are counted and dropped.
        """
        counters = self._counters
        counters.klines_seen += 1
        sym = self._symbols.get(event.symbol)
        if sym is None:
            counters.untracked += 1
            return
        timeframe = parse_timeframe(event.interval)
        if timeframe is None:
            self._reject(f"{event.symbol} interval {event.interval}")
            return
        try:
            candle = Candle.from_bar(
                symbol=event.symbol,
                timeframe=timeframe,
                kind=CandleKind.TRADE,
                source=CandleSource.STREAM,
                bar=event.bar,
                closed=event.closed,
            )
        except ValueError:
            self._reject(f"{event.symbol} {event.interval} bar {event.bar.open_time_ms}")
            return
        if any(vars(base).get(name) is not value for base, name, value in _CONTRACT_CANDLE_LOOKUPS):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
        previous_raw = self._source_raw_contract
        self._source_raw_contract = event, receipt, candle
        try:
            frame = sym.frames[timeframe]
            if not event.closed:
                counters.forming_seen += 1
                self._note_forming(frame, candle)
                if frame.forming is candle:
                    stage, code, namespace = _CONTRACT_CANDLE_ROLES[0]
                    if (
                        stage is not _CONTRACT_CANDLE_STAGE
                        or stage.__code__ is not code
                        or stage.__globals__ is not namespace
                    ):
                        raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
                    stage(self, sym, frame, candle)
                return
            counters.closed_seen += 1
            if frame.forming is not None and frame.forming.open_time_ms <= candle.open_time_ms:
                frame.forming = None
            self._take_closed(sym, frame, candle, receipt.mono_ns)
        finally:
            self._source_raw_contract = previous_raw

    def _reject(self, sample: str) -> None:
        self._counters.rejected_bars += 1
        self._rejects.record(sample)

    @staticmethod
    def _note_forming(frame: _Frame, candle: Candle) -> None:
        """Keep the newest forming bar, unless a closed bar of that minute is held already."""
        last = frame.series.last_open
        if last is not None and candle.open_time_ms <= last:
            return
        current = frame.forming
        if current is None or candle.open_time_ms >= current.open_time_ms:
            frame.forming = candle

    def _observation_reading(self) -> ClockBracketRead:
        guard, _code, _home = _CONTRACT_CANDLE_READ_ROLE
        guard(self, "")
        retained = self._observation_clock
        _series_clock_current(self._clock, retained)
        functions: list[object] = [guard]
        functions.extend(
            cell.cell_contents
            for cell in guard.__closure__ or ()
            if type(cell.cell_contents) is FunctionType
        )
        functions.extend(
            operation for operation in vars(type(self)).values() if type(operation) is FunctionType
        )
        functions.extend(
            globals()[name]
            for name in (
                "_series_observation_fence",
                "_series_builtins",
                "_series_function_image",
                "_series_function_current",
                "_series_callback_images",
                "_series_callback_subjects",
                "_series_clock_links",
                "_series_clock_origin",
                "_series_clock_current",
                "_series_clock_callbacks",
                "_series_callback_matches",
                "_series_native_function",
                "_series_native_pairs",
                "_series_image_shape",
                "_series_clock_shape",
            )
        )
        require_originals = _series_observation_fence(functions)

        error = ValueError
        # Only the actual configured Clock lookup supplies operations; cached tuple DATA cannot.
        mono = self._clock.monotonic_ns
        require_originals()
        guard(self, "")
        _series_clock_current(self._clock, retained)
        utc = self._clock.now_utc_ns
        require_originals()
        guard(self, "")
        _series_clock_current(self._clock, retained)
        if not _series_callback_matches(retained[4], mono) or not _series_callback_matches(
            retained[5], utc
        ):
            raise error("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
        origin = _series_clock_callbacks(self._clock, mono, utc)
        first = mono()
        require_originals()
        guard(self, "")
        _series_clock_current(self._clock, origin)
        host = utc()
        require_originals()
        guard(self, "")
        _series_clock_current(self._clock, origin)
        last = mono()
        require_originals()
        guard(self, "")
        _series_clock_current(self._clock, origin)
        if (
            self._observation_clock is not retained
            or any(type(value) is not int for value in (first, host, last))
            or not 0 <= first <= last
        ):
            raise error("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
        return ClockBracketRead(
            monotonic_before_ns=first, host_utc_ns=host, monotonic_after_ns=last
        )

    def _observation_body(self, symbol: str, timeframe: Timeframe) -> "_SeriesBody | None":
        sym = self._symbols.get(symbol)
        if sym is None:
            return None
        coverage, facts = self.coverage(symbol, timeframe), self.series_facts(symbol)
        if coverage is None or facts is None:
            return None
        frame = sym.frames[timeframe]
        # The exact packed state of the closed bars, not a fresh unpack of every bar on each
        # verification read: equal images unpack to equal bars (exponents included), and the
        # one producer read of the bars still unpacks and validates every row.
        return (
            self,
            sym,
            frame,
            self._clock,
            sym.venue,
            symbol,
            timeframe,
            frame.series.image(),
            coverage,
            next(row for row in facts if row.timeframe is timeframe),
        )

    def _observe_series(self, invocation: _ProducerInvocation, frames: set[Timeframe]) -> None:
        """Record a verification only at the original closed/history/REST producer boundary."""
        symbol = invocation.key[0]
        bodies = tuple(
            body
            for frame in TIMEFRAMES
            if frame in frames
            if (body := self._observation_body(symbol, frame)) is not None
        )
        reading = self._observation_reading()
        current = next(
            operation
            for name, operation, _code, _home in _CONTRACT_SOURCE_OPERATIONS
            if name == "_current"
        )
        if not current(self._source_operations, invocation):
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        for body in bodies:
            if self._observation_body(symbol, body[6]) != body:
                raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            frame = body[2]
            frame.observation = body, reading, None

    def _read_observation(self, symbol: str, timeframe: Timeframe) -> ClockBracketRead | None:
        body = self._observation_body(symbol, timeframe)
        if body is None:
            return None
        held: object = body[2].observation
        if (
            type(held) is not tuple
            or len(held) != _SERIES_OBSERVATION_ARITY
            or type(held[0]) is not tuple
        ):
            return None
        original = held[0]
        if len(original) != _SERIES_BODY_ARITY or any(
            original[index] is not body[index] for index in range(4)
        ):
            return None
        if (
            original[4] is not body[4]
            or type(original[5]) is not str
            or original[5] != body[5]
            or original[6] is not body[6]
            or type(original[7]) is not tuple
            or len(original[7]) != _SERIES_IMAGE_ARITY
            or type(original[7][0]) is not str
            or type(original[7][1]) is not Timeframe
            or type(original[7][2]) is not bytes
            or type(original[7][3]) is not bytes
            or type(original[7][4]) is not tuple
            or not all(map(is_, map(type, original[7][4]), repeat(str)))
            or type(original[8]) is not SeriesCoverage
            or type(original[9]) is not SeriesFacts
            or original[7:] != body[7:]
        ):
            return None
        reading = held[1]
        if type(reading) is not ClockBracketRead:
            return None
        _series_clock_current(self._clock, self._observation_clock)
        return reading

    def _complete_source_series(
        self, invocation: _ProducerInvocation, changed: set[Timeframe]
    ) -> None:
        frames = changed | {Timeframe(invocation.key[1])}
        operation, code, home = _CONTRACT_CANDLE_READ_ROLE
        if operation.__code__ is not code or operation.__globals__ is not home:
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        operation(self, invocation.key[0])
        self._observe_series(invocation, frames)
        previous = self._source_series_terminal
        self._source_series_terminal = (invocation, tuple(tf for tf in TIMEFRAMES if tf in frames))
        try:
            self._source_operations._complete(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        finally:
            self._source_series_terminal = previous

    def _take_closed(self, sym: _Sym, frame: _Frame, candle: Candle, mono_ns: int) -> None:
        """A closed bar of a live source: put it, find holes, aggregate, schedule the comparison."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (candle.symbol, candle.timeframe.value),
            "CandleStore._take_closed",
        )
        source_changes: set[Timeframe] = set()
        self._source_aggregate_changes.append(source_changes)
        try:
            kind = self._put(sym, frame, candle)
            if kind not in (PutKind.ADDED, PutKind.REPLACED):
                return
            self._sync_gaps(frame, mono_ns)
            if candle.timeframe is Timeframe.M1:
                self._aggregate_from(
                    sym, candle.open_time_ms, mono_ns, refresh=kind is PutKind.REPLACED
                )
            if kind is PutKind.ADDED:
                self._after_live_add(frame, candle)
            self._complete_source_series(source_operation, source_changes)
            stage, code, namespace = _CONTRACT_CANDLE_ROLES[0]
            if (
                stage is not _CONTRACT_CANDLE_STAGE
                or stage.__code__ is not code
                or stage.__globals__ is not namespace
            ):
                raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")  # noqa: TRY301 -- Preserve the original closed-bar producer abort on changed scalar metadata.
            stage(self, sym, frame, candle)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_aggregate_changes.pop()
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    # -- putting one closed bar ---------------------------------------------------------------

    def _put(self, sym: _Sym, frame: _Frame, candle: Candle) -> PutKind:
        """Put a closed bar into its series: add it, or decide against the bar held at that time."""
        series = frame.series
        opened = candle.open_time_ms
        index = series.find(opened)
        if index is not None:
            return self._collide(sym, series, index, candle)
        first, last = series.first_open, series.last_open
        if series.is_full and first is not None and opened < first:
            self._counters.too_old += 1
            return PutKind.TOO_OLD
        if last is None or opened > last:
            series.append(candle)
        else:
            series.insert_at(series.insertion_index(opened), candle)
        self._counters.added += 1
        self._counters.trimmed += series.trim()
        return PutKind.ADDED

    def _collide(self, sym: _Sym, series: PackedSeries, index: int, candle: Candle) -> PutKind:
        """A bar of this open time is held: keep, replace or refuse, by tolerance and authority."""
        held = series.candle_at(index)
        merged = merge_candles(
            [held], [candle], tick_size=sym.tick_size, volume_tolerance=self._tolerance
        )
        if merged.replaced:
            series.replace_at(index, candle)
            self._counters.replaced += 1
            return PutKind.REPLACED
        if merged.refused:
            self._counters.refused += 1
            return PutKind.REFUSED
        self._counters.same += 1
        return PutKind.SAME

    def _sync_gaps(self, frame: _Frame, mono_ns: int) -> None:
        frame.gaps, created = sync_gap_states(frame.gaps, frame.series.gaps(), mono_ns)
        self._counters.gaps_found += created

    def _after_live_add(self, frame: _Frame, candle: Candle) -> None:
        """A new bar from a live source: note a late arrival, schedule its comparison with REST."""
        exchange = self._exchange()
        if exchange is not None and exchange.now_ms > candle.close_time_ms + self._grace_ms:
            frame.lookup = BarLookup.FOUND
            frame.lookup_open_ms = candle.open_time_ms
            self._counters.late_fills += 1
        if candle.timeframe in VERIFY_TIMEFRAMES and candle.source is not CandleSource.REST:
            frame.pending_verify[candle.open_time_ms] = candle.close_time_ms + self._grace_ms
            while len(frame.pending_verify) > MAX_PENDING_VERIFY:
                del frame.pending_verify[min(frame.pending_verify)]

    # -- aggregation --------------------------------------------------------------------------

    def _aggregate_from(self, sym: _Sym, open_1m_ms: int, mono_ns: int, *, refresh: bool) -> None:
        """Build the coarser bars whose bucket holds the 1m bar and is complete (never partial)."""
        minutes = sym.frames[Timeframe.M1].series
        for timeframe in _COARSE_TIMEFRAMES:
            frame = sym.frames[timeframe]
            bucket = bucket_open_ms(open_1m_ms, timeframe)
            held = frame.series.find(bucket)
            if held is not None and not (
                refresh and frame.series.source_at(held) is CandleSource.AGGREGATED
            ):
                continue
            count = timeframe.one_minute_bars
            start = minutes.run_start(bucket, count)
            if start is None:
                continue
            built = aggregate_candles(minutes.candles(start, start + count), timeframe)
            for candle in built.candles:
                aggregate_outcome = self._put(sym, frame, candle)
                if aggregate_outcome in (PutKind.ADDED, PutKind.REPLACED):
                    for source_changes in self._source_aggregate_changes:
                        source_changes.add(timeframe)
                if aggregate_outcome is PutKind.ADDED:
                    self._counters.aggregated += 1
                    self._sync_gaps(frame, mono_ns)
                    self._after_live_add(frame, candle)

    # -- history ------------------------------------------------------------------------------

    def add_history(
        self, symbol: str, timeframe: Timeframe, candles: Sequence[Candle]
    ) -> HistoryMerge:
        """Add a block of closed bars read from REST (ascending, unique), idempotently.

        A block older than everything held is put in front in one step; any other block is merged
        bar by bar with the rules of ``_put``. The oldest bars are dropped when the series would
        grow beyond its capacity. A bar that is held and agrees changes nothing, so adding a block
        twice leaves the series as adding it once.

        Raises:
            ValueError: the symbol is not tracked, or the block holds a bar that is not a closed
                TRADE bar of this symbol and timeframe, or is not strictly ascending.
        """
        sym = self._symbols.get(symbol)
        if sym is None:
            raise ValueError("track the symbol before adding history")
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (symbol, timeframe.value),
            "CandleStore.add_history",
        )
        source_changes: set[Timeframe] = set()
        self._source_aggregate_changes.append(source_changes)
        try:
            _check_block(symbol, timeframe, candles)
            if not candles:
                return HistoryMerge()
            frame = sym.frames[timeframe]
            if timeframe is Timeframe.M1:
                frame.contract_price = None
            first = frame.series.first_open
            if first is None or candles[-1].open_time_ms < first:
                merge = self._prepend(frame, candles)
            else:
                merge = self._merge_block(sym, frame, candles)
            self._counters.history_added += merge.added
            self._sync_gaps(frame, self._clock.monotonic_ns())
            self._complete_source_series(source_operation, source_changes)
            return merge  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_aggregate_changes.pop()
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _prepend(self, frame: _Frame, candles: Sequence[Candle]) -> HistoryMerge:
        series = frame.series
        space = series.capacity - len(series)
        kept = candles[len(candles) - space :] if 0 < space < len(candles) else candles
        if space <= 0:
            kept = []
        series.prepend_block(kept)
        dropped = len(candles) - len(kept)
        self._counters.added += len(kept)
        self._counters.trimmed += dropped
        return HistoryMerge(added=len(kept), trimmed=dropped)

    def _merge_block(self, sym: _Sym, frame: _Frame, candles: Sequence[Candle]) -> HistoryMerge:
        tally = dict.fromkeys(PutKind, 0)
        for candle in candles:
            tally[self._put(sym, frame, candle)] += 1
        return HistoryMerge(
            added=tally[PutKind.ADDED],
            unchanged=tally[PutKind.SAME],
            replaced=tally[PutKind.REPLACED],
            refused=tally[PutKind.REFUSED],
            trimmed=tally[PutKind.TOO_OLD],
        )

    # -- reconnect ----------------------------------------------------------------------------

    def request_recheck(self, symbols: Iterable[str]) -> int:
        """Read the 1m series of these symbols again (a link came back, or everything is invalid).

        Until the read is applied, the frames of the symbol show a pending back-fill (M§66: never
        assume what happened while disconnected). Returns how many tracked symbols were marked.
        """
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            ("*",),
            "CandleStore.request_recheck",
            control=MarketControlKind.SERIES_UNAVAILABLE,
        )
        try:
            now = self._clock.monotonic_ns()
            marked = 0
            for name in symbols:
                sym = self._symbols.get(name)
                if sym is None:
                    continue
                sym.frames[Timeframe.M1].contract_price = None
                marked += 1
                if sym.recheck_since_ns is None:
                    sym.recheck_since_ns = now
                    sym.recheck_retry = _Retry()
                    self._counters.rechecks += 1
            return marked  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    # -- the reads the store wants ------------------------------------------------------------

    def poll(self, now_mono_ns: int, limit: int) -> tuple[FetchTask, ...]:
        """Hand out up to ``limit`` reads that are due, most urgent first, and mark them in flight.

        Order: an overdue bar (DUE), a re-check after a reconnect, a hole (GAP), a comparison with
        REST (VERIFY). At most one read per (symbol, frame) is in flight. The caller must end each
        task with ``complete``, ``fail`` or ``abandon``; a task not ended within two minutes is
        written off.

        Raises:
            ValueError: ``limit`` is not an int of at least 1.
        """
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be an int of at least 1")
        self._write_off_lost(now_mono_ns)
        exchange = self._exchange()
        if exchange is None:
            self._counters.clock_unusable += 1
        issued: list[FetchTask] = []
        for finder in (self._find_due, self._find_recheck, self._find_gap, self._find_verify):
            for task in finder(now_mono_ns, exchange):
                if len(issued) >= limit:
                    return tuple(issued)
                self._symbols[task.symbol].in_flight[task.timeframe] = task
                self._counters.tasks_issued += 1
                issued.append(task)
        return tuple(issued)

    def in_flight(self) -> int:
        """How many reads are on their way."""
        return sum(len(sym.in_flight) for sym in self._symbols.values())

    def _write_off_lost(self, now_mono_ns: int) -> None:
        for sym in self._symbols.values():
            for timeframe, task in tuple(sym.in_flight.items()):
                if now_mono_ns - task.issued_mono_ns > IN_FLIGHT_MAX_NS:
                    del sym.in_flight[timeframe]
                    self._counters.tasks_lost += 1

    def _ordered(self) -> Iterator[_Sym]:
        for name in sorted(self._symbols):
            yield self._symbols[name]

    def _make_task(
        self, kind: TaskKind, sym: _Sym, timeframe: Timeframe, limit: int, target_ms: int, now: int
    ) -> FetchTask:
        self._next_ticket += 1
        return FetchTask(
            ticket=self._next_ticket,
            kind=kind,
            symbol=sym.symbol,
            timeframe=timeframe,
            limit=limit,
            end_ms=bar_close_ms(target_ms, timeframe),
            target_ms=target_ms,
            issued_mono_ns=now,
        )

    def _one_minute_current(self, sym: _Sym, exchange: ExchangeNow) -> bool:
        """True when the 1m series is up to date and has no hole that a read could still fill."""
        frame = sym.frames[Timeframe.M1]
        expected = last_closed_open_ms(exchange.now_ms, Timeframe.M1, self._grace_ms)
        last = frame.series.last_open
        if last is None or expected is None or last < expected:
            return False
        return all(gap.absent for gap in frame.gaps)

    def _find_due(self, now: int, exchange: ExchangeNow | None) -> Iterator[FetchTask]:
        if exchange is None:
            return
        for sym in self._ordered():
            current = self._one_minute_current(sym, exchange)
            for timeframe in TIMEFRAMES:
                frame = sym.frames[timeframe]
                last = frame.series.last_open
                retry = frame.retries.get(TaskKind.DUE)
                if last is None or timeframe in sym.in_flight:
                    continue
                if retry is not None and now < retry.next_ns:
                    continue
                if timeframe is Timeframe.M1 and sym.recheck_since_ns is not None:
                    continue  # the re-check reads the minutes, and more than two of them
                expected = last_closed_open_ms(exchange.now_ms, timeframe, self._grace_ms)
                if expected is None or last >= expected or frame.asked_open_ms == expected:
                    continue
                if timeframe is not Timeframe.M1 and not current:
                    continue  # the 1m repair fills the buckets first
                yield self._make_task(TaskKind.DUE, sym, timeframe, LOOKUP_LIMIT, expected, now)

    def _find_recheck(self, now: int, exchange: ExchangeNow | None) -> Iterator[FetchTask]:
        if exchange is None:
            return
        for sym in self._ordered():
            if sym.recheck_since_ns is None or Timeframe.M1 in sym.in_flight:
                continue
            if now < sym.recheck_retry.next_ns:
                continue
            series = sym.frames[Timeframe.M1].series
            expected = last_closed_open_ms(exchange.now_ms, Timeframe.M1, exchange.uncertainty_ms)
            last = series.last_open
            if last is None or expected is None:
                sym.recheck_since_ns = None  # nothing is held: the bootstrap reads it all
                continue
            behind = max(0, (expected - last) // _MINUTE_MS)
            limit = min(PAGE_LIMIT, max(LOOKUP_LIMIT, behind + LOOKUP_LIMIT))
            yield self._make_task(TaskKind.RECHECK, sym, Timeframe.M1, limit, expected, now)

    @staticmethod
    def _minutes_settled(sym: _Sym) -> bool:
        """True when no read of the 1m series is on its way or still possible (holes are absent)."""
        frame = sym.frames[Timeframe.M1]
        return Timeframe.M1 not in sym.in_flight and all(gap.absent for gap in frame.gaps)

    def _find_gap(self, now: int, exchange: ExchangeNow | None) -> Iterator[FetchTask]:
        del exchange
        for sym in self._ordered():
            settled = self._minutes_settled(sym)
            for timeframe in TIMEFRAMES:
                frame = sym.frames[timeframe]
                retry = frame.retries.get(TaskKind.GAP)
                if timeframe in sym.in_flight or (retry is not None and now < retry.next_ns):
                    continue
                if timeframe is not Timeframe.M1 and not settled:
                    continue  # the 1m repair fills the buckets of the coarser frames first
                gap = next((g for g in reversed(frame.gaps) if not g.absent), None)
                if gap is None:
                    continue
                limit = min(PAGE_LIMIT, max(LOOKUP_LIMIT, gap.missing(timeframe.milliseconds) + 1))
                yield self._make_task(TaskKind.GAP, sym, timeframe, limit, gap.last_ms, now)

    def _find_verify(self, now: int, exchange: ExchangeNow | None) -> Iterator[FetchTask]:
        if exchange is None:
            return
        for sym in self._ordered():
            for timeframe in VERIFY_TIMEFRAMES:
                frame = sym.frames[timeframe]
                retry = frame.retries.get(TaskKind.VERIFY)
                if timeframe in sym.in_flight or (retry is not None and now < retry.next_ns):
                    continue
                due = [o for o, at in frame.pending_verify.items() if at <= exchange.now_ms]
                due = [o for o in due if frame.series.find(o) is not None]
                if not due:
                    continue
                yield self._make_task(TaskKind.VERIFY, sym, timeframe, LOOKUP_LIMIT, min(due), now)

    # -- the answers --------------------------------------------------------------------------

    def complete(self, task: FetchTask, page: KlinePage) -> TaskResult:
        """Apply the answer to a read: merge its bars and settle what the read was about."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (task.symbol, task.timeframe.value),
            "CandleStore.complete",
        )
        source_changes: set[Timeframe] = set()
        self._source_aggregate_changes.append(source_changes)
        try:
            sym = self._symbols.get(task.symbol)
            if sym is None:
                return TaskResult.DROPPED
            sym.in_flight.pop(task.timeframe, None)
            frame = sym.frames[task.timeframe]
            candles = self._page_candles(task, page)
            if candles is None:
                self._counters.bad_pages += 1
                self._fail_kind(sym, frame, task, None)
                return TaskResult.DROPPED
            if task.timeframe is Timeframe.M1:
                frame.contract_price = None
            mono = self._clock.monotonic_ns()
            outcomes = {candle.open_time_ms: self._put(sym, frame, candle) for candle in candles}
            self._sync_gaps(frame, mono)
            if task.timeframe is Timeframe.M1:
                for candle in candles:
                    kind = outcomes[candle.open_time_ms]
                    if kind in (PutKind.ADDED, PutKind.REPLACED):
                        self._aggregate_from(
                            sym, candle.open_time_ms, mono, refresh=kind is PutKind.REPLACED
                        )
            frame.retries.pop(task.kind, None)
            self._counters.tasks_done += 1
            self._settle(sym, frame, task, outcomes)
            self._complete_source_series(source_operation, source_changes)
            return TaskResult.APPLIED  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_aggregate_changes.pop()
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _page_candles(self, task: FetchTask, page: KlinePage) -> list[Candle] | None:
        """The closed REST bars of an answer; None when the answer is for another series."""
        if page.symbol != task.symbol or page.interval != task.timeframe.value:
            return None
        exchange = self._exchange()
        found: list[Candle] = []
        for bar in page.bars:
            beyond = bar.close_time_ms > task.end_ms or (
                exchange is not None
                and not is_bar_closed(bar.close_time_ms, exchange.now_ms, exchange.uncertainty_ms)
            )
            if beyond:
                self._counters.beyond_end += 1
                continue
            try:
                found.append(
                    Candle.from_bar(
                        symbol=task.symbol,
                        timeframe=task.timeframe,
                        kind=CandleKind.TRADE,
                        source=CandleSource.REST,
                        bar=bar,
                        closed=True,
                    )
                )
            except ValueError:
                self._reject(f"{task.symbol} {task.timeframe.value} rest bar {bar.open_time_ms}")
        return found

    def _settle(
        self, sym: _Sym, frame: _Frame, task: FetchTask, outcomes: dict[int, PutKind]
    ) -> None:
        """Record what a read found out: the gap, the lookup, the comparison, the re-check."""
        if task.kind is TaskKind.GAP:
            self._settle_gap(frame, task)
        elif task.kind is TaskKind.DUE:
            found = frame.series.find(task.target_ms) is not None
            frame.lookup = BarLookup.FOUND if found else BarLookup.NOT_FOUND
            frame.lookup_open_ms = task.target_ms
            frame.asked_open_ms = task.target_ms
            counters = self._counters
            counters.lookups_found += int(found)
            counters.lookups_missing += int(not found)
        elif task.kind is TaskKind.RECHECK:
            sym.recheck_since_ns = None
        else:
            self._settle_verify(frame, task, outcomes)

    def _settle_gap(self, frame: _Frame, task: FetchTask) -> None:
        """The newest bar of the hole is there now (progress), or the exchange does not have it."""
        if frame.series.find(task.target_ms) is not None:
            return
        for gap in frame.gaps:
            if gap.first_ms <= task.target_ms <= gap.last_ms and not gap.absent:
                gap.absent = True
                self._counters.absent_gaps += 1

    def _settle_verify(self, frame: _Frame, task: FetchTask, outcomes: dict[int, PutKind]) -> None:
        frame.pending_verify.pop(task.target_ms, None)
        outcome = outcomes.get(task.target_ms)
        counters = self._counters
        if outcome is None:
            counters.verify_missing += 1
        elif outcome is PutKind.REPLACED:
            counters.verify_replaced += 1
            frame.mismatch_open_ms = task.target_ms
        else:
            counters.verified_ok += 1
            frame.verified_open_ms = task.target_ms

    def fail(self, task: FetchTask, error: MarketRestError | None) -> None:
        """A read failed (``error`` None: it failed in a way the shell could not name).

        The read is tried again after a wait (2 s doubling to 30 s, or what the answer names),
        except when the exchange rejected the request: that is not repeated.
        """
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (task.symbol, task.timeframe.value),
            "CandleStore.fail",
            control=MarketControlKind.SERIES_UNAVAILABLE,
        )
        try:
            sym = self._symbols.get(task.symbol)
            if sym is None:
                return
            sym.in_flight.pop(task.timeframe, None)
            self._counters.tasks_failed += 1
            self._fail_kind(sym, sym.frames[task.timeframe], task, error)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def abandon(self, task: FetchTask) -> None:
        """A read was cancelled before it had an answer: free its slot, change nothing else."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SERIES,
            (task.symbol, task.timeframe.value),
            "CandleStore.abandon",
            control=MarketControlKind.SERIES_UNAVAILABLE,
        )
        try:
            sym = self._symbols.get(task.symbol)
            if sym is not None:
                sym.in_flight.pop(task.timeframe, None)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _fail_kind(
        self, sym: _Sym, frame: _Frame, task: FetchTask, error: MarketRestError | None
    ) -> None:
        if error is not None and error.fault is MarketRestFault.REJECTED:
            self._give_up(sym, frame, task)
            return
        retry = (
            sym.recheck_retry
            if task.kind is TaskKind.RECHECK
            else frame.retries.setdefault(task.kind, _Retry())
        )
        retry.attempts += 1
        retry.next_ns = self._clock.monotonic_ns() + _retry_wait_ns(retry.attempts, error)

    def _give_up(self, sym: _Sym, frame: _Frame, task: FetchTask) -> None:
        """The exchange rejected the request: do not ask again."""
        if task.kind is TaskKind.GAP:
            self._settle_gap(frame, task)
        elif task.kind is TaskKind.DUE:
            frame.asked_open_ms = task.target_ms
        elif task.kind is TaskKind.RECHECK:
            sym.recheck_since_ns = None
        else:
            frame.pending_verify.pop(task.target_ms, None)


def _check_block(symbol: str, timeframe: Timeframe, candles: Sequence[Candle]) -> None:
    previous = -1
    for candle in candles:
        if (
            candle.symbol != symbol
            or candle.timeframe is not timeframe
            or candle.kind is not CandleKind.TRADE
            or not candle.closed
        ):
            raise ValueError("a block holds closed TRADE bars of one symbol and one timeframe")
        if candle.open_time_ms <= previous:
            raise ValueError("a block is strictly ascending")
        previous = candle.open_time_ms


class _ContractSourceView(Protocol):
    candles: CandleStore
    repository: dict[str, Any]
    binding_stamp: tuple[object, ...]


type _SeriesBody = tuple[
    CandleStore,
    _Sym,
    _Frame,
    Clock,
    ContractVenue,
    str,
    Timeframe,
    tuple[str, Timeframe, bytes, bytes, tuple[str, ...]],
    SeriesCoverage,
    SeriesFacts,
]
type _SeriesMapping = tuple[ClockOffsetSnapshot, int, OwnedSeries]
type _SeriesObservation = tuple[_SeriesBody, ClockBracketRead, _SeriesMapping | None]
type _SeriesFunction = tuple[
    FunctionType,
    CodeType,
    dict[str, Any],
    tuple[CellType, ...] | None,
    tuple[object, ...],
    tuple[object, ...] | None,
    dict[str, Any] | None,
    tuple[tuple[str, object], ...],
    tuple[tuple[str, object], ...],
    tuple[tuple[ModuleType, tuple[tuple[str, object], ...]], ...],
]
type _SeriesLayout = tuple[tuple[type, tuple[tuple[str, object], ...]], ...]
type _SeriesClock = tuple[
    Clock,
    tuple[type, ...],
    _SeriesLayout,
    tuple[_SeriesFunction, ...],
    Callable[[], int],
    Callable[[], int],
    tuple[tuple[object, tuple[tuple[str, object], ...]], ...],
]


def _series_builtins(function: FunctionType) -> dict[str, Any]:
    value = object.__getattribute__(function, "__builtins__")
    if type(value) is not dict:
        raise TypeError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
    original: dict[str, Any] = value
    return original


def _series_native_function(function: object) -> bool:
    if type(function) is not FunctionType:
        return False
    namespace = function.__globals__
    builtins = object.__getattribute__(function, "__builtins__")
    keywords = function.__kwdefaults__
    return (
        type(namespace) is dict
        and all(type(name) is str for name in namespace)
        and type(builtins) is dict
        and all(type(name) is str for name in builtins)
        and (function.__defaults__ is None or type(function.__defaults__) is tuple)
        and (
            keywords is None
            or (type(keywords) is dict and all(type(name) is str for name in keywords))
        )
    )


def _series_native_pairs(value: object) -> bool:
    return type(value) is tuple and all(
        type(row) is tuple and len(row) == len(("name", "value")) and type(row[0]) is str
        for row in value
    )


def _series_image_shape(image: object) -> bool:
    if type(image) is not tuple or len(image) != _SERIES_FUNCTION_ARITY:
        return False
    if not _series_native_function(image[0]) or type(image[4]) is not tuple:
        return False
    if not _series_native_pairs(image[7]) or not _series_native_pairs(image[8]):
        return False
    if type(image[9]) is not tuple:
        return False
    return all(
        type(row) is tuple
        and len(row) == len(("name", "value"))
        and type(row[0]) is ModuleType
        and all(type(name) is str for name in vars(row[0]))
        and _series_native_pairs(row[1])
        for row in image[9]
    )


def _series_clock_shape(origin: object) -> bool:
    if type(origin) is not tuple or len(origin) != _SERIES_CLOCK_ARITY:
        return False
    _clock, lineage, layout, images, _mono, _utc, links = origin
    if (
        type(lineage) is not tuple
        or type(layout) is not tuple
        or not layout
        or type(images) is not tuple
        or type(links) is not tuple
        or not links
    ):
        return False
    if not all(
        type(row) is tuple
        and len(row) == len(("name", "value"))
        and issubclass(type(row[0]), type)
        and _series_native_pairs(row[1])
        for row in layout
    ):
        return False
    return all(_series_image_shape(image) for image in images) and all(
        type(row) is tuple and len(row) == len(("name", "value")) and _series_native_pairs(row[1])
        for row in links
    )


def _series_function_image(function: object) -> _SeriesFunction:
    if type(function) is not FunctionType:
        raise TypeError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
    if not _series_native_function(function):
        raise TypeError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
    return (
        function,
        function.__code__,
        function.__globals__,
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
        function.__defaults__,
        function.__kwdefaults__,
        tuple((function.__kwdefaults__ or {}).items()),
        tuple(
            (name, function.__globals__.get(name, _series_builtins(function).get(name)))
            for name in function.__code__.co_names
        ),
        tuple(
            (value, tuple((name, vars(value).get(name)) for name in function.__code__.co_names))
            for name in function.__code__.co_names
            if type(value := function.__globals__.get(name)) is ModuleType
        ),
    )


def _series_function_current(image: object) -> bool:
    if (
        type(image) is not tuple
        or len(image) != _SERIES_FUNCTION_ARITY
        or type(image[4]) is not tuple
    ):
        return False
    if not _series_image_shape(image):
        return False
    function = image[0]
    if type(function) is not FunctionType:
        return False
    return (
        function.__code__ is image[1]
        and function.__globals__ is image[2]
        and function.__closure__ is image[3]
        and function.__defaults__ is image[5]
        and function.__kwdefaults__ is image[6]
        and len(function.__closure__ or ()) == len(image[4])
        and all(
            cell.cell_contents is original
            for cell, original in zip(function.__closure__ or (), image[4], strict=True)
        )
        and len(function.__kwdefaults__ or {}) == len(image[7])
        and all(
            (function.__kwdefaults__ or {}).get(name) is original for name, original in image[7]
        )
        and all(
            function.__globals__.get(name, _series_builtins(function).get(name)) is original
            for name, original in image[8]
        )
        and all(
            type(module) is ModuleType and vars(module).get(name) is original
            for module, rows in image[9]
            for name, original in rows
        )
    )


def _series_callback_images(value: object) -> tuple[_SeriesFunction, ...]:
    subjects = _series_callback_subjects(value)
    functions = tuple(subject for subject in subjects if type(subject) is FunctionType)
    functions += tuple(
        operation
        for subject in subjects
        for base in type.__getattribute__(type(subject), "__mro__")
        for name in ("__call__", "__getattribute__", "__getattr__")
        if type(operation := type.__getattribute__(base, "__dict__").get(name)) is FunctionType
    )
    return tuple(_series_function_image(function) for function in functions)


def _series_callback_subjects(value: object) -> tuple[object, ...]:
    subjects = [value]
    while type(value) is MethodType:
        value = value.__func__
        subjects.append(value)
    return tuple(subjects)


def _series_clock_links(value: object) -> tuple[tuple[str, object], ...]:
    """Read native storage only, never a configured Clock/property callback."""
    fields: dict[str, object] = {}
    for base in type.__dict__["__mro__"].__get__(type(value)):
        for name, descriptor in type.__dict__["__dict__"].__get__(base).items():
            if type(descriptor) is GetSetDescriptorType and name == "__dict__":
                raw = descriptor.__get__(value, type(value))
                if type(raw) is not dict or any(type(key) is not str for key in raw):
                    raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
                fields.update(raw)
            elif type(descriptor) is MemberDescriptorType:
                try:
                    fields[name] = descriptor.__get__(value, type(value))
                except AttributeError:
                    continue  # A native, unrelated optional slot can be genuinely uninitialised.
    return tuple((name, item) for name, item in fields.items() if callable(item))


def _series_observation_fence(functions: Sequence[object]) -> Callable[[], None]:
    """Private caller-local DATA comparison across the three real Clock callbacks."""
    images = tuple(_series_function_image(function) for function in functions)
    kind_of, get_native, module_kind, error, zip_of = (
        type,
        object.__getattribute__,
        ModuleType,
        ValueError,
        zip,
    )

    def require_originals() -> None:
        """Refuse unless every held series observation function is its unchanged original."""
        for image in images:
            function = image[0]
            if (
                function.__code__ is not image[1]
                or function.__globals__ is not image[2]
                or function.__closure__ is not image[3]
                or function.__defaults__ is not image[5]
                or function.__kwdefaults__ is not image[6]
            ):
                raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            for cell, original in zip_of(function.__closure__ or (), image[4], strict=True):
                if cell.cell_contents is not original:
                    raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            namespace = function.__globals__
            builtins = get_native(function, "__builtins__")
            for name, original in image[8]:
                if namespace.get(name, builtins.get(name)) is not original:
                    raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
            for module, fields in image[9]:
                if kind_of(module) is not module_kind:
                    raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
                values = get_native(module, "__dict__")
                for name, original in fields:
                    if values.get(name) is not original:
                        raise error("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")

    return require_originals


def _series_callback_matches(retained: object, actual: object) -> bool:
    """Compare native bindings only; a matching DATA image never supplies dispatch."""
    if retained is actual:
        return True
    if type(retained) is MethodType and type(actual) is MethodType:
        return retained.__self__ is actual.__self__ and _series_callback_matches(
            retained.__func__, actual.__func__
        )
    if type(retained) is FunctionType and type(actual) is FunctionType:
        return (
            _series_native_function(retained)
            and _series_native_function(actual)
            and (
                retained.__code__ is actual.__code__
                and retained.__globals__ is actual.__globals__
                and len(retained.__defaults__ or ()) == len(actual.__defaults__ or ())
                and all(
                    a is b
                    for a, b in zip(
                        retained.__defaults__ or (), actual.__defaults__ or (), strict=True
                    )
                )
                and len(retained.__kwdefaults__ or {}) == len(actual.__kwdefaults__ or {})
                and all(
                    type(name) is str and (actual.__kwdefaults__ or {}).get(name) is value
                    for name, value in (retained.__kwdefaults__ or {}).items()
                )
                and len(retained.__closure__ or ()) == len(actual.__closure__ or ())
                and all(
                    left.cell_contents is right.cell_contents
                    for left, right in zip(
                        retained.__closure__ or (), actual.__closure__ or (), strict=True
                    )
                )
            )
        )
    if type(retained) is not type(actual):
        return False
    left, right = _series_callback_images(retained), _series_callback_images(actual)
    return len(left) == len(right) and all(a[0] is b[0] for a, b in zip(left, right, strict=True))


def _series_clock_origin(clock: Clock) -> _SeriesClock:
    """Capture only the two configured Clock callbacks, before producer use."""
    names = ("__getattribute__", "__getattr__", "__dict__", "monotonic_ns", "now_utc_ns")
    lineage = type.__getattribute__(type(clock), "__mro__")
    layout = tuple(
        (base, tuple((name, type.__getattribute__(base, "__dict__").get(name)) for name in names))
        for base in lineage
    )
    getters = tuple(
        value.fget
        for _base, rows in layout
        for _name, value in rows
        if type(value) is property and value.fget is not None
    )
    lookup = tuple(
        value
        for _base, rows in layout
        for name, value in rows
        if name in ("__getattribute__", "__getattr__") and type(value) is FunctionType
    )
    require_originals = _series_observation_fence(
        (
            *getters,
            *lookup,
            _series_clock_callbacks,
            _series_callback_images,
            _series_callback_subjects,
            _series_clock_links,
            _series_function_image,
            _series_function_current,
            _series_builtins,
        )
    )
    callbacks = _series_clock_callbacks
    native_fields, error = type.__getattribute__, ValueError

    def require_lookup() -> None:
        """Refuse unless the held originals and every recorded clock class member are unchanged."""
        require_originals()
        for base, rows in layout:
            fields = native_fields(base, "__dict__")
            for name, original in rows:
                if fields.get(name) is not original:
                    raise error("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")

    mono = clock.monotonic_ns
    require_lookup()
    utc = clock.now_utc_ns
    require_lookup()
    return callbacks(clock, mono, utc)


def _series_clock_callbacks(
    clock: Clock, mono: Callable[[], int], utc: Callable[[], int]
) -> _SeriesClock:
    """Snapshot only already-held supplier callbacks; this DATA helper invokes no getter."""
    names = ("__getattribute__", "__getattr__", "__dict__", "monotonic_ns", "now_utc_ns")
    lineage = type.__getattribute__(type(clock), "__mro__")
    layout = tuple(
        (base, tuple((name, type.__getattribute__(base, "__dict__").get(name)) for name in names))
        for base in lineage
    )
    getters = tuple(
        value.fget
        for _base, rows in layout
        for _name, value in rows
        if type(value) is property and value.fget is not None
    )
    lookup = tuple(
        value
        for _base, rows in layout
        for name, value in rows
        if name in ("__getattribute__", "__getattr__") and type(value) is FunctionType
    )
    own_links = _series_clock_links(clock)
    subjects = (*_series_callback_subjects(mono), *_series_callback_subjects(utc))
    layout += tuple(
        (
            base,
            tuple(
                (name, type.__getattribute__(base, "__dict__").get(name))
                for name in (*names, "__call__")
            ),
        )
        for subject in subjects
        for base in type.__getattribute__(type(subject), "__mro__")
    )
    images = tuple(_series_function_image(fn) for fn in (*getters, *lookup))
    images += _series_callback_images(mono) + _series_callback_images(utc)
    links = ((clock, own_links), *((subject, _series_clock_links(subject)) for subject in subjects))
    return clock, lineage, layout, images, mono, utc, links


def _series_clock_current(clock: Clock, origin: object) -> None:
    if type(origin) is not tuple or len(origin) != _SERIES_CLOCK_ARITY or origin[0] is not clock:
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
    if not _series_clock_shape(origin):
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
    _clock, lineage, layout, images, mono, utc, links = origin
    actual_lineage = type.__dict__["__mro__"].__get__(type(clock))
    if (
        len(actual_lineage) != len(lineage)
        or any(a is not b for a, b in zip(actual_lineage, lineage, strict=True))
        or type(layout) is not tuple
        or type(images) is not tuple
        or not layout
        or type(links) is not tuple
        or not links
    ):
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
    if any(
        type.__dict__["__dict__"].__get__(base).get(name) is not value
        for base, rows in layout
        for name, value in rows
    ):
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
    if any(not _series_function_current(image) for image in images):
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
    if any(
        any(dict(_series_clock_links(subject)).get(name) is not item for name, item in original)
        or len(_series_clock_links(subject)) != len(original)
        for subject, original in links
    ):
        raise ValueError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")
    # Avoid a second property lookup: the already-captured original callbacks are consumed below.
    if not callable(mono) or not callable(utc):
        raise TypeError("CANDLE_ORIGINAL_OBSERVATION_CLOCK_REQUIRED")


def _make_contract_candle_ports() -> tuple[  # noqa: C901, PLR0915 -- Defining closure keeps its private original roles through stage, receipt check, installed-row witness and retirement.
    Callable[[CandleStore, _Sym, _Frame, Candle], None],
    Callable[[CandleStore, str], OwnedContractPrice | None],
    Callable[[CandleStore, str], tuple[OwnedContractPrice, tuple[object, ...], object] | None],
    Callable[[object | None], None],
]:
    """Defining originals for this finite new scalar path, before consumer import."""
    kind = CandleStore
    descriptor = vars(kind)["__dict__"]
    names = (
        "__getattribute__",
        "__getattr__",
        "__dict__",
        "_symbols",
        "_source_operations",
        "_source_raw_contract",
        "_source_contract_terminal",
        "__init__",
        "on_kline",
        "_take_closed",
        "_note_forming",
        "contract_publication",
        "series_observation",
        "series_observation_publication",
        "_complete_source_series",
        "_observation_clock",
        "_observation_reading",
        "_observation_body",
        "_observe_series",
        "_read_observation",
        "closed",
        "coverage",
        "series_facts",
        "venue_of",
        "_facts_of",
        "track",
        "untrack",
        "add_history",
        "complete",
        "request_recheck",
    )
    mro = kind.__mro__
    layout = tuple((base, tuple((name, vars(base).get(name)) for name in names)) for base in mro)
    functions = tuple(
        (operation, operation.__code__, operation.__globals__)
        for name in names
        for value in (vars(kind).get(name),)
        for operation in (value.__func__ if type(value) is staticmethod else value,)
        if isinstance(operation, FunctionType)
    )
    data_layouts = tuple(
        (
            data_kind,
            data_kind.__mro__,
            tuple(
                (base, name, vars(base).get(name))
                for base in data_kind.__mro__
                for name in ("__getattribute__", "__getattr__", *data_names)
            ),
        )
        for data_kind, data_names in (
            (_Sym, ("symbol", "venue", "frames")),
            (_Frame, ("forming", "contract_price", "contract_published", "series", "observation")),
            (KlineEvent, ("symbol", "interval", "bar", "closed", "event_ms")),
            (Receipt, ("mono_ns", "utc_ns")),
            (Candle, tuple(Candle.__dataclass_fields__)),
            (ClockBracketRead, tuple(ClockBracketRead.__dataclass_fields__)),
            (SeriesCoverage, tuple(SeriesCoverage.__dataclass_fields__)),
            (SeriesFacts, tuple(SeriesFacts.__dataclass_fields__)),
            (OwnedSeries, tuple(OwnedSeries.__dataclass_fields__)),
            (OwnedContractPrice, tuple(OwnedContractPrice.__dataclass_fields__)),
            (
                _SourceOperations,
                ("__dict__", "_owner", "_sink", "_slots", "_revision", "_active"),
            ),
        )
    )
    operations = {name: original for name, original, _code, _globals in _CONTRACT_SOURCE_OPERATIONS}
    observation_home = globals()
    observation_roles = tuple(
        (name, _series_function_image(globals()[name]))
        for name in (
            "_series_observation_fence",
            "_series_builtins",
            "_series_function_image",
            "_series_function_current",
            "_series_callback_images",
            "_series_callback_subjects",
            "_series_clock_links",
            "_series_clock_origin",
            "_series_clock_current",
            "_series_clock_callbacks",
            "_series_callback_matches",
            "_series_native_function",
            "_series_native_pairs",
            "_series_image_shape",
            "_series_clock_shape",
        )
    )

    observation_methods: tuple[tuple[str, _SeriesFunction], ...] = ()
    observation_sealed = False
    source_keeper: list[tuple[object, ...]] = []
    native_type: Callable[[object], type[object]] = ().__class__.__class__
    native_metaclass: object = ().__class__.__class__
    module_kind, function_kind = ModuleType, FunctionType
    module_cache = sys.modules
    native_size, native_zip, native_next, native_any = len, zip, next, any
    list_kind: type[list[object]] = [].__class__
    tuple_kind: type[tuple[object, ...]] = ().__class__
    str_kind: type[str] = "".__class__
    completion_error, source_error = RuntimeError, ValueError

    def seal_observation_methods(source_role: object | None = None) -> None:
        """Seal the original observation methods once, then accept the one Source completion."""
        nonlocal observation_methods, observation_sealed
        if source_role is None:
            if observation_sealed:
                raise completion_error("candle observation originals already completed")
            observation_methods = tuple(
                (name, _series_function_image(vars(kind)[name]))
                for name in (
                    "closed",
                    "coverage",
                    "series_facts",
                    "venue_of",
                    "_facts_of",
                    "series_observation",
                    "series_observation_publication",
                    "_observation_reading",
                    "_observation_body",
                    "_observe_series",
                    "_read_observation",
                )
            )
            observation_sealed = True
            source_keeper.append(
                (
                    seal_observation_methods,
                    seal_observation_methods.__code__,
                    seal_observation_methods.__globals__,
                    seal_observation_methods.__closure__,
                    tuple(c.cell_contents for c in seal_observation_methods.__closure__ or ()),
                    seal_observation_methods.__defaults__,
                    seal_observation_methods.__kwdefaults__,
                    tuple((seal_observation_methods.__kwdefaults__ or {}).items()),
                )
            )
            return
        if (
            not observation_sealed
            or native_type(source_keeper) is not list_kind
            or native_size(source_keeper) != 1
        ):
            raise completion_error("candle Source originals already completed")
        if (
            native_type(source_role) is not tuple_kind
            or source_role.__class__ is not tuple_kind
            or native_size(source_role)
            != native_size(
                ("fn", "code", "home", "closure", "contents", "defaults", "keywords", "items")
            )
        ):
            raise source_error("CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED")
        operation = source_role[0]
        module = module_cache.get("trader.admin.ctl.market_source")
        if (
            native_type(operation) is not function_kind
            or operation.__class__ is not function_kind
            or module is None
            or native_type(module) is not module_kind
            or operation.__globals__ is not module.__dict__
        ):
            raise source_error("CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED")
        source_kind = module.__dict__.get("BinanceMarketSource")
        if source_kind is None or native_type(source_kind) is not native_metaclass:
            raise source_error("CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED")
        value = source_kind.__dict__.get("_candle_read_context")
        for name in ("checker", "completed"):
            if native_type(value) is not function_kind or value.__class__ is not function_kind:
                raise source_error("CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED")
            if native_any(native_type(n) is not str for n in value.__code__.co_freevars):
                raise source_error("CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED")
            value = native_next(
                (
                    cell.cell_contents
                    for field_name, cell in native_zip(
                        value.__code__.co_freevars, value.__closure__ or (), strict=True
                    )
                    if field_name == name
                ),
                None,
            )
        if (
            native_type(value) is not list_kind
            or value.__class__ is not list_kind
            or native_size(value) != 1
            or value[0] is not source_role
        ):
            raise source_error("CANDLE_ORIGINAL_SOURCE_COMPLETION_REQUIRED")
        source_keeper.append(source_role)

    observation_data = tuple(
        (owner, name, _series_function_image(operation))
        for owner in (SeriesCoverage, SeriesFacts, Candle, ClockBracketRead, OwnedSeries)
        for name in ("__init__", "__post_init__", "__eq__")
        if type(operation := vars(owner).get(name)) is FunctionType
    )

    def body(value: OwnedContractPrice) -> tuple[object, ...]:
        """The comparable field tuple of one owned contract price."""
        return (
            value.key.segment,
            value.key.symbol,
            value.price.as_tuple(),
            value.event_ms,
            value.received_mono_ns,
            value.received_utc_ns,
            value.open_time_ms,
            value.closed,
            value.connection,
            value.generation,
            value.frame_sequence,
        )

    def source_context(sink: object) -> _ContractSourceView | None:
        """The original admin Source's contract view of ``sink``, after its roles are rechecked."""
        module = module_cache.get("trader.admin.ctl.market_source")
        if module is None or native_type(module) is not module_kind:
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        namespace = module.__dict__
        native_read, native_code, native_globals = _CONTRACT_NATIVE_SOURCE_READ_ROLE
        if (
            native_read.__code__ is not native_code
            or native_read.__globals__ is not native_globals
            or native_globals.get("_READ_NATIVE_QUALITY_OPERATIONS") is not native_read
        ):
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        native = native_read()
        original_run = native[1]
        if not isinstance(original_run, FunctionType):
            raise TypeError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        if native_type(sink) is not native[0] or original_run.__globals__ is not namespace:
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        storage = type.__getattribute__(native[0], "__dict__").get("__dict__")
        if native_type(storage) is not GetSetDescriptorType:
            raise TypeError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        source_fields = storage.__get__(sink, native[0])
        if native_type(source_fields) is not dict or source_fields.get("_ready") is not True:
            return None  # Original bind captures pre-existing DATA before exposing the Source.
        if (
            native_type(source_keeper) is not list_kind
            or native_size(source_keeper) != native_size(("definition", "Source"))
            or native_type(kept := source_keeper[1]) is not tuple_kind
            or kept.__class__ is not tuple_kind
            or native_size(kept)
            != native_size(
                ("fn", "code", "home", "closure", "contents", "defaults", "keywords", "items")
            )
        ):
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        operation, code, home, cells, contents, defaults, keywords, items = kept
        if native_type(operation) is not function_kind or operation.__class__ is not function_kind:
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        original_operation: FunctionType = operation
        if (
            home is not namespace
            or operation.__code__ is not code
            or operation.__globals__ is not home
            or operation.__closure__ is not cells
            or operation.__defaults__ is not defaults
            or operation.__kwdefaults__ is not keywords
            or native_type(contents) is not tuple_kind
            or contents.__class__ is not tuple_kind
            or native_size(operation.__closure__ or ()) != native_size(contents)
            or native_any(
                c.cell_contents is not v
                for c, v in native_zip(operation.__closure__ or (), contents, strict=True)
            )
            or native_type(items) is not tuple_kind
            or items.__class__ is not tuple_kind
        ):
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        actual_keywords = operation.__kwdefaults__ or {}
        if native_size(actual_keywords) != native_size(items) or native_any(
            native_type(pair) is not tuple_kind
            or pair.__class__ is not tuple_kind
            or native_size(pair) != native_size(("name", "value"))
            or native_type(pair[0]) is not str_kind
            or pair[0].__class__ is not str_kind
            or actual_keywords.get(pair[0]) is not pair[1]
            for pair in items
        ):
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        role = namespace.get("_CONTRACT_SOURCE_CONTEXT_ROLE")
        if (
            native_type(role) is not tuple
            or role is None
            or role.__class__ is not tuple_kind
            or native_size(role) != _CONTRACT_CONTEXT_ROLE_SIZE
            or namespace.get("_CONTRACT_SOURCE_CONTEXT") is not operation
            or role[0] is not operation
            or role[1] is not code
            or role[2] is not home
        ):
            raise source_error("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        return cast("_ContractSourceView | None", original_operation(sink))

    def current(store: CandleStore) -> dict[str, Any]:
        """The raw fields of ``store`` after the original observation, layout and role checks."""
        if not observation_sealed:
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        if (
            any(
                observation_home.get(name) is not image[0]
                or image[0].__code__ is not image[1]
                or image[0].__globals__ is not image[2]
                for name, image in observation_roles
            )
            or any(
                vars(kind).get(name) is not image[0] or image[0].__code__ is not image[1]
                for name, image in observation_methods
            )
            or any(
                vars(owner).get(name) is not image[0] or image[0].__code__ is not image[1]
                for owner, name, image in observation_data
            )
            or any(
                not _series_function_current(image)
                for image in (
                    *(image for _name, image in observation_roles),
                    *(image for _name, image in observation_methods),
                    *(image for _owner, _name, image in observation_data),
                )
            )
        ):
            raise ValueError("CANDLE_ORIGINAL_SERIES_OBSERVATION_REQUIRED")
        if (
            type(store) is not kind
            or kind.__mro__ != mro
            or any(
                vars(base).get(name) is not value for base, rows in layout for name, value in rows
            )
            or any(
                fn.__code__ is not code or fn.__globals__ is not namespace
                for fn, code, namespace in functions
            )
            or any(
                data_kind.__mro__ != data_mro
                or any(vars(base).get(name) is not value for base, name, value in rows)
                for data_kind, data_mro, rows in data_layouts
            )
            or any(
                vars(_SourceOperations).get(name) is not fn
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                for name, fn, code, namespace in _CONTRACT_SOURCE_OPERATIONS
            )
            or any(
                namespace.get(name) is not fn
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                or fn.__closure__ is not cells
                or len(fn.__closure__ or ()) != len(contents)
                or any(
                    cell.cell_contents is not original
                    for cell, original in zip(fn.__closure__ or (), contents, strict=True)
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                or any(type(key) is not str for key in fn.__kwdefaults__ or {})
                or len(fn.__kwdefaults__ or {}) != len(kwitems)
                or any(
                    (fn.__kwdefaults__ or {}).get(key) is not original for key, original in kwitems
                )
                for name, fn, code, namespace, cells, contents, defaults, kwdefaults, kwitems in (
                    _CONTRACT_VALUE_ROLES
                )
            )
            or any(
                vars(data_kind).get(name) is not fn
                or fn.__code__ is not code
                or fn.__globals__ is not namespace
                for data_kind, name, fn, code, namespace in _CONTRACT_DATA_ROLES
            )
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
        raw = descriptor.__get__(store, kind)
        if (
            type(raw) is not dict
            or any(type(key) is not str for key in raw)
            or any(
                name in raw
                for name in names
                if type(vars(kind).get(name)) in (FunctionType, staticmethod)
            )
        ):
            raise ValueError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
        sink = vars(raw["_source_operations"]).get("_sink")
        context = None if sink is None else source_context(sink)
        if context is not None and context.candles is not store:
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        return raw

    def read(store: CandleStore, symbol: str) -> OwnedContractPrice | None:
        """The owned M1 contract price held for ``symbol`` if it matches its event and candle."""
        raw = current(store)
        sym = raw["_symbols"].get(symbol)
        if type(sym) is not _Sym:
            return None
        frame = sym.frames[Timeframe.M1]
        held = frame.contract_price
        if held is None:
            return None
        price, event, receipt, candle = held
        if (
            type(price) is not OwnedContractPrice
            or type(event) is not KlineEvent
            or type(receipt) is not Receipt
            or type(candle) is not Candle
            or price.key != InstrumentKey(sym.venue, symbol)
            or event.symbol != symbol
            or event.interval != Timeframe.M1.value
            or price.price.as_tuple() != event.bar.close.as_tuple()
            or price.price.as_tuple() != candle.close.as_tuple()
            or price.event_ms != event.event_ms
            or price.received_mono_ns != receipt.mono_ns
            or price.received_utc_ns != receipt.utc_ns
            or price.open_time_ms != event.bar.open_time_ms
            or price.open_time_ms != candle.open_time_ms
            or price.closed is not event.closed
            or price.closed is not candle.closed
            or (not price.closed and frame.forming is not candle)
        ):
            return None
        return price

    def stage(store: CandleStore, sym: _Sym, frame: _Frame, candle: Candle) -> None:
        """Hold and publish the pending raw M1 contract price of ``candle`` if newer than held."""
        raw = current(store)
        pending = raw["_source_raw_contract"]
        if candle.timeframe is not Timeframe.M1 or pending is None or pending[2] is not candle:
            return
        event, receipt, _candidate = pending
        previous = frame.contract_price
        if previous is not None and (
            event.event_ms <= previous[0].event_ms
            or receipt.mono_ns <= previous[0].received_mono_ns
            or candle.open_time_ms < previous[0].open_time_ms
            or (
                previous[0].closed
                and candle.open_time_ms == previous[0].open_time_ms
                and not event.closed
            )
        ):
            return
        price = OwnedContractPrice(
            InstrumentKey(sym.venue, sym.symbol),
            candle.close,
            event.event_ms,
            receipt.mono_ns,
            receipt.utc_ns,
            candle.open_time_ms,
            event.closed,
        )
        producer = raw["_source_operations"]
        sink = vars(producer).get("_sink")
        context = None if sink is None else source_context(sink)
        if sink is not None and context is None:
            return
        if context is not None and context.candles is not store:
            raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
        invocation = operations["_begin"](
            producer,
            _SourceFamily.SERIES,
            (sym.symbol, "CONTRACT_PRICE"),
            "CandleStore.on_kline.contract_price",
        )
        old_terminal = raw["_source_contract_terminal"]
        try:
            frame.contract_price = price, event, receipt, candle
            frame.contract_published = None
            raw["_source_contract_terminal"] = invocation, price
            result = operations["_complete"](producer, invocation)
            if result is MarketSourcePublishStatus.PUBLISHED and context is not None:
                context = source_context(sink)
                if context is None:
                    raise ValueError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")  # noqa: TRY301 -- Preserve abort/end if the native graph disappears after actual publication.
                root = context.repository["_root"]
                series = root.market.observations.series.get((price.key, Timeframe.M1))
                issued = None if series is None else series.contract_price
                if (
                    type(issued) is not OwnedContractPrice
                    or body(issued)[:8] != body(price)[:8]
                    or issued.connection is None
                    or issued.generation is None
                    or issued.frame_sequence is None
                ):
                    raise ValueError("PAPER_CONTRACT_PUBLISHED_PRICE_REQUIRED")  # noqa: TRY301 -- The actual original abort/end must observe a failed post-install witness.
                frame.contract_published = issued, body(issued), context.binding_stamp
        except BaseException:
            frame.contract_price = None
            frame.contract_published = None
            operations["_abort"](producer, invocation)
            raise
        finally:
            raw["_source_contract_terminal"] = old_terminal
            operations["_end"](producer, invocation)

    def published(
        store: CandleStore, symbol: str
    ) -> tuple[OwnedContractPrice, tuple[object, ...], object] | None:
        """The published M1 contract price of ``symbol``, its body and binding, while current."""
        raw = current(store)
        sym = raw["_symbols"].get(symbol)
        if type(sym) is not _Sym or read(store, symbol) is None:
            return None
        held = sym.frames[Timeframe.M1].contract_published
        if held is None or body(held[0]) != held[1]:
            return None
        return held

    return stage, read, published, seal_observation_methods


_CONTRACT_CANDLE_LOOKUPS = tuple(
    (base, name, vars(base).get(name))
    for base in CandleStore.__mro__
    for name in (
        "__dict__",
        "__getattribute__",
        "__getattr__",
        "_source_raw_contract",
        "_source_contract_terminal",
    )
)
_CONTRACT_CANDLE_DICT = vars(CandleStore)["__dict__"]
(
    _CONTRACT_CANDLE_STAGE,
    _CONTRACT_CANDLE_READ,
    _CONTRACT_CANDLE_PUBLISHED,
    _SERIES_OBSERVATION_SEAL,
) = _make_contract_candle_ports()
_CONTRACT_CANDLE_ROLES = tuple(
    (operation, operation.__code__, operation.__globals__)
    for operation in (_CONTRACT_CANDLE_STAGE, _CONTRACT_CANDLE_READ, _CONTRACT_CANDLE_PUBLISHED)
)

_CONTRACT_CANDLE_READ_ROLE = (
    _CONTRACT_CANDLE_READ,
    _CONTRACT_CANDLE_READ.__code__,
    _CONTRACT_CANDLE_READ.__globals__,
)
_CONTRACT_CANDLE_PUBLISHED_ROLE = (
    _CONTRACT_CANDLE_PUBLISHED,
    _CONTRACT_CANDLE_PUBLISHED.__code__,
    _CONTRACT_CANDLE_PUBLISHED.__globals__,
)


# All actual late role bindings exist before the one defining-original metadata completion.
_SERIES_OBSERVATION_SEAL(None)
