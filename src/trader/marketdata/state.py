"""The state store: the latest state of every symbol, replaced atomically, and the view of it.

"What does the hub know about BTCUSDT right now, how did it get it, and what did it refuse?" This
module is the single place where decoded events become state. ``MarketStateStore`` takes the decoded
frames of ``trader_domain.market_ports`` (book tops, mark prices, sessions, klines) together with
the moment they were RECEIVED, filters what must not become state (rows of symbols that are not
listed, rows of the other host family, elements that were already too old, ids that go backwards),
counts every refusal, and replaces the immutable ``SymbolSnapshot`` of the symbol as a whole (745
stores cost 0.03 ms, LIVE benchmark of 2026-10-10; no copy of the map). ``MarketViewImpl`` is the
read side that Phase 4 and later phases use: it implements the ``MarketView`` port of
``market_ports``.

Owner document: MARKET_INTELLIGENCE.md section 3 (the data flow, sources and snapshots) and section
    11 (MI-Q01 to MI-Q03, MD-16, MD-20, MD-23); master-prompt.md M§55 (stale market data, invalid
    price and abnormal latency mean no trade) and M§66 (never assume what happened while
    disconnected); the Phase 3 design of 2026-10-10 (decisions D10, D12, D18, D22 and D23, rule
    MD-10 and task T10).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Rules the store enforces, and where the evidence comes from:

* GHOST rows. A symbol that is not in the listing is counted and dropped, and the first ten names
  are kept (LIVE 2026-10-10: the mark array carries 8 such symbols all the time, AERGOUSDT,
  BDXNUSDT, BNBBTC, BTCSTUSDT, EOSUSDT, FRONTUSDT, MATICUSDT and SXPUSDT; expired delivery contracts
  appear in the bulk REST answers).
* The ``st`` field. A row whose ``st`` names the other host family (USD-M 1, COIN-M 2) is counted
  and dropped. A row without ``st`` is accepted: the field appeared during the last year and older
  frames do not carry it.
* OVERAGE. An element already older than ``data.max_msg_age_ms`` at receipt is counted and dropped
  (MD-10). Its lag is SAMPLED first: a feed that is 15 s late must show up as abnormal latency and
  not only as dropped data. Without a usable clock estimate the age cannot be computed, the element
  is accepted and ``age_unchecked`` counts it (the latency verdict is UNKNOWN meanwhile). REST rows
  are never age-checked (a fallback row is up to 2 s old by construction).
* Monotonic ids. A top whose update id is below the one held is a REGRESSION and one that equals it
  a DUPLICATE: both are counted and dropped, and the receipt time of a duplicate does not count as a
  change (silence is measured from the last CHANGE). A mark price whose event time is below the one
  held is a regression; an equal one is accepted (a second source of the same heartbeat).
* Zero prices. A top with a zero price or quantity of a LISTED symbol is counted and STORED: the
  price rules must see it to call it INVALID or CROSSED (MD-20, MD-23). Deviation from the design
  text "zero or negative prices counted", which read as "dropped" would turn an invalid price into
  silence.
* Status. A symbol whose status is not TRADING keeps its record; the view answers EXCLUDED for it
  (SETTLING 134 and PENDING_TRADING 1 have mark rows and no book rows, LIVE) and its mark rows are
  still stored.
* Unproven data. ``mark_connection_down`` and ``invalidate_all`` remove what a dead (or untrusted)
  link delivered from the snapshots: the book top and mark price come back as None, the order book
  is detached and its state is DESYNC, and the published verdicts of the affected symbols are
  dropped, so the next verdict is UNKNOWN until the data is reconfirmed by a fresh element (M§66). A
  symbol that is not reconfirmed is never served from before the outage.

Everything is synchronous and not thread safe: one owner, the asyncio loop of the hub. The store
reads the injected ``Clock`` only for its own actions (a listing, a connection loss, an
invalidation); the moment of an element is the ``Receipt`` that the seam stamped when the frame
arrived.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

from trader.marketdata.health import GHOST_SAMPLES, SampleTally, StoreCounters
from trader.marketdata.loopmon import LagMonitor
from trader_domain.clock import NS_PER_S, Clock
from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    SessionGroup,
)
from trader_domain.market_models import (
    MAX_INT64,
    MAX_SAMPLE_CHARS,
    DataSource,
    Listing,
    MarkPriceTick,
    SessionState,
    SymbolSnapshot,
    safe_sample,
)
from trader_domain.market_ports import (
    BookTopEvent,
    KlineEvent,
    MarkPriceEvents,
    SessionEvent,
)
from trader_domain.market_quality import (
    MAX_NAME_CHARS,
    ActivityRate,
    Admission,
    GlobalVerdict,
    QualityPolicy,
    Reason,
    SymbolRequirements,
    SymbolVerdict,
    aggregate_global,
    aggregate_symbol,
    excluded_verdict,
    is_overage_message,
)
from trader_domain.market_source import (
    MarketControlKind,
    MarketQualityPass,
    MarketSourceWriter,
    _ProducerInvocation,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.order_book import BookState, BookView, LocalOrderBook
from trader_domain.quality_publication import (
    QualityPassPublication,
    QualityPublicationStatus,
    copy_global_verdict,
    copy_quality_pass,
    copy_symbol_verdict,
)
from trader_domain.stream_seam import StreamFrame
from trader_domain.venues import require_binance_segment

USD_M_VENUE_TAG: Final = 1
"""The ``st`` field of a USD-M stream row (LIVE 2026-10-10)."""
COIN_M_VENUE_TAG: Final = 2
"""The ``st`` field of a COIN-M stream row (LIVE 2026-10-10)."""

_VENUE_TAGS: Final = MappingProxyType(
    {ContractVenue.USD_M: USD_M_VENUE_TAG, ContractVenue.COIN_M: COIN_M_VENUE_TAG}
)

VERDICT_MAX_AGE_NS: Final = 5 * NS_PER_S
"""Engineering bound, no document id: a published verdict that is older than this is not served as
current (the publisher runs once per second, so five missed passes mean it has stopped). Silence is
not health: the view answers a fresh UNKNOWN instead."""


class SourceClass(StrEnum):
    """How often a book top stream sends: REALTIME (per-symbol ``bookTicker``) or THROTTLED.

    The all-symbol ``!bookTicker`` sends at most one row per symbol every 5 s and only on change
    (LIVE 2026-10-10), so its silence floor and its REST grace are longer (D10, D12).
    """

    REALTIME = "REALTIME"
    THROTTLED = "THROTTLED"


class ApplyResult(StrEnum):
    """What the store did with one element."""

    APPLIED = "APPLIED"
    GHOST = "GHOST"
    VENUE_MISMATCH = "VENUE_MISMATCH"
    OVERAGE = "OVERAGE"
    REGRESSION = "REGRESSION"
    DUPLICATE = "DUPLICATE"


_DIAG_RING: list = []  # DIAG
_DIAG_STARTED = [False]  # DIAG


def _diag_start_sampler() -> None:  # DIAG
    if _DIAG_STARTED[0]:
        return
    _DIAG_STARTED[0] = True
    import sys as _ds  # noqa
    import threading as _dth  # noqa
    import time as _dt  # noqa
    main = _dth.main_thread().ident

    def run() -> None:
        while True:
            _dt.sleep(0.05)
            f = _ds._current_frames().get(main)
            chain = []
            while f is not None and len(chain) < 4:
                chain.append(f"{f.f_code.co_filename.rsplit('/', 1)[-1]}:{f.f_code.co_name}:{f.f_lineno}")
                f = f.f_back
            _DIAG_RING.append((_dt.monotonic(), " < ".join(chain)))
            if len(_DIAG_RING) > 600:
                del _DIAG_RING[:200]

    _dth.Thread(target=run, daemon=True, name="diag-loop-sampler").start()

@dataclass(frozen=True, slots=True)
class Receipt:
    """When a frame was received: the monotonic reading and the UTC reading, in nanoseconds.

    The seam stamps both IMMEDIATELY after the frame arrives (``StreamFrame``); the store uses these
    and never its own clock for an element, so a queue between the reader and the store does not
    make a late element look fresh.
    """

    mono_ns: int
    utc_ns: int

    def __post_init__(self) -> None:
        """Refuse a reading that no clock could give."""
        for label, value in (("mono_ns", self.mono_ns), ("utc_ns", self.utc_ns)):
            if type(value) is not int or not 0 <= value <= MAX_INT64:
                raise ValueError(f"{label} must be a non-negative int")

    @classmethod
    def from_frame(cls, frame: StreamFrame) -> "Receipt":
        """The receipt of a frame of the stream seam."""
        return cls(mono_ns=frame.received_mono_ns, utc_ns=frame.received_utc_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkApply:
    """What one mark price frame did: how many elements were stored and how many were refused."""

    applied: int
    ghosts: int
    venue_mismatches: int
    overage: int
    regressions: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ListingApplied:
    """What ``set_listing`` changed: the symbols added, removed and updated (sorted)."""

    added: tuple[str, ...]
    removed: tuple[str, ...]
    updated: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolLinks:
    """The connections that delivered the current components of a symbol (None: none, or REST)."""

    top: str | None
    mark: str | None
    book: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Invalidation:
    """The last call of ``invalidate_all``: its reason, when, how many symbols, and the epoch."""

    reason: str
    at_mono_ns: int
    symbols: int
    epoch: int


type KlineHandler = Callable[[KlineEvent, Receipt], None]
"""Where the candle keeper (task T14) takes a stream kline from the store."""


@dataclass(slots=True)
class _Meta:
    """What the store keeps beside the snapshot of one symbol (never handed out)."""

    activity: ActivityRate
    tracked_since_ns: int
    top_connection: str | None = None
    mark_connection: str | None = None
    book_connection: str | None = None
    last_top_id: int | None = None
    last_mark_event_ms: int | None = None
    book: LocalOrderBook | None = None
    resyncs: int = 0


def _check_connection(connection: str | None) -> None:
    if connection is not None and (
        type(connection) is not str
        or not connection
        or len(connection) > MAX_NAME_CHARS
        or not connection.isprintable()
    ):
        raise ValueError("a connection is named by a short printable text")


@dataclass(frozen=True, slots=True)
class _PublishedQuality:
    """One publication pointer; its private control identity detects reentrant writes."""

    control: object
    verdicts: Mapping[str, SymbolVerdict]
    global_verdict: GlobalVerdict | None
    publication: QualityPassPublication | None


@dataclass(frozen=True, slots=True)
class _QualityPassWriter:
    """Internal producer seam, not source authentication or thread synchronization."""

    store: "MarketStateStore"
    predecessor: object
    invocation: _ProducerInvocation
    source_pass: MarketQualityPass

    def publish(self, publication: QualityPassPublication) -> QualityPublicationStatus:
        """Copy first, compare the actual predecessor last, then swap one shell."""
        try:
            copied = copy_quality_pass(publication)
            legacy = MappingProxyType(
                {
                    row.final.symbol: copy_symbol_verdict(row.final)
                    for row in copied.rows
                    if not row.final.excluded
                }
            )
            global_verdict = copy_global_verdict(copied.global_verdict)
            associated = _PublishedQuality(object(), legacy, global_verdict, copied)
            invalidated = _PublishedQuality(object(), legacy, global_verdict, None)
            # Native publication consumes only this actual prepared candidate.
            self.store._quality_candidate = copied  # noqa: SLF001 - same-module producer staging
            if self.store._quality.control is self.predecessor:  # noqa: SLF001
                self.source_pass.publish()
            else:
                self.store._source_operations._abort(self.invocation)  # noqa: SLF001
            # All graph work and both shells precede this final reentrancy check.
            if self.store._quality.control is self.predecessor:  # noqa: SLF001 - same-module seam
                self.store._quality = associated  # noqa: SLF001 - one complete publication
                return QualityPublicationStatus.ASSOCIATED
            self.store._quality = invalidated  # noqa: SLF001 - preserve legacy output only
            return QualityPublicationStatus.INVALIDATED_DURING_PASS  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self.store._source_operations._abort(self.invocation)  # noqa: SLF001
            raise
        finally:
            self.store._quality_candidate = None  # noqa: SLF001
            self.store._source_operations._end(self.invocation)  # noqa: SLF001


class MarketStateStore:
    """The latest state of every listed symbol, and the counters of everything the store refused.

    ``policy`` supplies ``data.max_msg_age_ms`` and ``data.activity_window_s``; ``lag`` is the event
    lag monitor (it holds the clock estimate and the latency window). The store never fetches and
    never sleeps. Every ``apply_*`` method returns what it did, so the ingest path and the tests can
    see each decision.
    """

    def __init__(
        self,
        clock: Clock,
        policy: QualityPolicy,
        lag: LagMonitor,
        *,
        source_writer: MarketSourceWriter,
    ) -> None:
        """Create an empty store (without a listing every element is a ghost)."""
        self._source_operations = _SourceOperations(self)
        self._source_writer = source_writer
        self._source_operations._bind(source_writer)  # noqa: SLF001 - fixed native producer/controller private protocol
        self._source_sessions: dict[SessionGroup, tuple[SessionState, Receipt]] = {}
        self._source_session_streams: dict[SessionGroup, str] = {}
        self._source_points: dict[str, int] = {}
        self._quality_candidate: QualityPassPublication | None = None
        self._quality_source_invocation: _ProducerInvocation | None = None
        self._clock = clock
        _diag_start_sampler()  # DIAG
        self._policy = policy
        self._lag = lag
        self._records: dict[str, ContractRecord] = {}
        self._snapshots: dict[str, SymbolSnapshot] = {}
        self._meta: dict[str, _Meta] = {}
        self._group_symbols: dict[SessionGroup, set[str]] = {}
        self._sessions: dict[SessionGroup, tuple[SessionState, int]] = {}
        self._quality = _PublishedQuality(object(), MappingProxyType({}), None, None)
        self._symbols_cache: dict[ContractFamily | None, tuple[str, ...]] = {}
        self._counters = StoreCounters()
        self._ghosts = SampleTally(GHOST_SAMPLES)
        self._mismatches = SampleTally()
        self._malformed = SampleTally()
        self._kline_handler: KlineHandler | None = None
        self._epoch = 0
        self._last_invalidation: Invalidation | None = None

    # -- the listing --------------------------------------------------------------------------

    def set_listing(self, listing: Listing) -> ListingApplied:
        """Take the listing of one host: add new symbols, update changed records, drop removed ones.

        A removed symbol loses its snapshot, its book and its verdict at once. A symbol whose record
        changed (a status, a relabel) keeps its data. Symbols of the other host are untouched.

        Raises:
            ValueError: the listing is of a Bybit or OKX segment: this store keys its rows by the
                bare symbol and the stream tags of the two Binance hosts (multi-venue task MV0).
        """
        require_binance_segment(listing.venue)
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.LISTING,
            ("LISTING_READ", listing.venue.value),
            "MarketStateStore.set_listing",
            control=MarketControlKind.LISTING_CHANGED if self._listing_changed(listing) else None,
        )
        try:
            now = self._clock.monotonic_ns()
            fresh = {item.symbol: item for item in listing.records}
            gone = sorted(
                symbol
                for symbol, record in self._records.items()
                if record.venue is listing.venue and symbol not in fresh
            )
            if gone or any(self._records.get(symbol) != record for symbol, record in fresh.items()):
                self._clear_quality_provenance()
            for symbol in gone:
                self._forget(symbol)
            added: list[str] = []
            updated: list[str] = []
            for symbol, record in fresh.items():
                existing = self._snapshots.get(symbol)
                if existing is None:
                    self._records[symbol] = record
                    self._meta[symbol] = _Meta(
                        ActivityRate(self._policy.activity_window_s), tracked_since_ns=now
                    )
                    self._snapshots[symbol] = self._with_session(SymbolSnapshot(record=record))
                    self._group_symbols.setdefault(record.session_group, set()).add(symbol)
                    added.append(symbol)
                elif existing.record != record:
                    self._records[symbol] = record
                    self._regroup(symbol, existing.record.session_group, record.session_group)
                    self._snapshots[symbol] = self._with_session(replace(existing, record=record))
                    updated.append(symbol)
            for symbol in fresh:
                self._source_points[symbol] = now
            self._symbols_cache.clear()
            self._counters.listing_updates += 1
            return ListingApplied(
                added=tuple(sorted(added)), removed=tuple(gone), updated=tuple(sorted(updated))
            )
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _listing_changed(self, listing: Listing) -> bool:
        """Actual descriptor difference, separate from an equal metadata refresh."""
        fresh = {row.symbol: row for row in listing.records}
        return any(
            row.venue is listing.venue and symbol not in fresh
            for symbol, row in self._records.items()
        ) or any(self._records.get(symbol) != row for symbol, row in fresh.items())

    def _forget(self, symbol: str) -> None:
        record = self._records.pop(symbol)
        self._snapshots.pop(symbol, None)
        self._meta.pop(symbol, None)
        self._source_points.pop(symbol, None)
        self._remove_quality_row(symbol)
        self._group_symbols.get(record.session_group, set()).discard(symbol)

    def _regroup(self, symbol: str, before: SessionGroup, after: SessionGroup) -> None:
        if before is not after:
            self._group_symbols.get(before, set()).discard(symbol)
            self._group_symbols.setdefault(after, set()).add(symbol)

    def _with_session(self, snapshot: SymbolSnapshot) -> SymbolSnapshot:
        """The snapshot carrying the current session of its record's group (if one is known)."""
        known = self._sessions.get(snapshot.record.session_group)
        if known is None:
            return replace(snapshot, session=None, session_received_mono_ns=None)
        state, received = known
        return replace(snapshot, session=state, session_received_mono_ns=received)

    # -- reading ------------------------------------------------------------------------------

    def record(self, symbol: str) -> ContractRecord | None:
        """The contract record of a listed symbol, or None."""
        return self._records.get(symbol)

    def snapshot(self, symbol: str) -> SymbolSnapshot | None:
        """The latest snapshot of a listed symbol, or None."""
        return self._snapshots.get(symbol)

    def snapshots(self) -> tuple[SymbolSnapshot, ...]:
        """Every snapshot, in listing order (a tuple: the store may change while it is read)."""
        return tuple(self._snapshots.values())

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        """The listed symbols of one family (None: all), sorted; cached until the listing moves."""
        cached = self._symbols_cache.get(family)
        if cached is None:
            cached = tuple(
                sorted(
                    symbol
                    for symbol, record in self._records.items()
                    if family is None or record.family is family
                )
            )
            self._symbols_cache[family] = cached
        return cached

    def is_excluded(self, symbol: str) -> bool:
        """True for a symbol that is not TRADING (shown, never scored); also for an unknown one."""
        record = self._records.get(symbol)
        return record is None or not record.is_trading

    def activity_rate(self, symbol: str, now_mono_ns: int) -> float:
        """Book top changes per second (an exponentially decaying average); 0.0 if unknown."""
        meta = self._meta.get(symbol)
        return 0.0 if meta is None else meta.activity.rate_per_s(now_mono_ns)

    def tracked_since_mono_ns(self, symbol: str) -> int | None:
        """When the store began to expect rows for the symbol (it joined, or was invalidated)."""
        meta = self._meta.get(symbol)
        return None if meta is None else meta.tracked_since_ns

    def links(self, symbol: str) -> SymbolLinks | None:
        """The connections behind the current top, mark and book of a symbol, or None if unknown."""
        meta = self._meta.get(symbol)
        if meta is None:
            return None
        return SymbolLinks(
            top=meta.top_connection, mark=meta.mark_connection, book=meta.book_connection
        )

    @property
    def counters(self) -> StoreCounters:
        """A copy of the counters, with the kept samples."""
        return replace(
            self._counters,
            ghost_samples=self._ghosts.samples,
            mismatch_samples=self._mismatches.samples,
            malformed_samples=self._malformed.samples,
        )

    @property
    def epoch(self) -> int:
        """Increases with every ``invalidate_all``; a holder of derived state compares it."""
        return self._epoch

    @property
    def last_invalidation(self) -> Invalidation | None:
        """The last ``invalidate_all``, or None."""
        return self._last_invalidation

    def resyncs(self) -> Mapping[str, int]:
        """Resyncs per symbol (only symbols that resynced), a read-only copy."""
        return MappingProxyType(
            {symbol: meta.resyncs for symbol, meta in self._meta.items() if meta.resyncs}
        )

    # -- screening ----------------------------------------------------------------------------

    def _screen(self, symbol: str, venue_tag: int | None) -> ContractRecord | ApplyResult:
        """The record of a row's symbol, or the reason the row is refused (counted, sampled)."""
        record = self._records.get(symbol)
        if record is None:
            self._counters.ghost_rows += 1
            self._ghosts.record(symbol)
            return ApplyResult.GHOST
        if venue_tag is not None and venue_tag != _VENUE_TAGS[record.venue]:
            self._counters.st_mismatches += 1
            self._mismatches.record(f"{symbol} st={venue_tag}")
            return ApplyResult.VENUE_MISMATCH
        return record

    def _is_overage(self, receipt: Receipt, event_ms: int, *, sample: bool) -> bool:
        """True when the element was already too old at receipt (counted); samples its lag first."""
        if sample:
            lag = self._lag.observe(receipt.mono_ns, receipt.utc_ns, event_ms)
        else:
            lag = self._lag.lag_ms(receipt.utc_ns, event_ms)
        if lag is None:
            self._counters.age_unchecked += 1
            return False
        if is_overage_message(lag, self._policy):
            self._counters.overage_dropped += 1
            return True
        return False

    # -- applying events ----------------------------------------------------------------------

    def apply_book_top(
        self,
        event: BookTopEvent,
        receipt: Receipt,
        *,
        source_class: SourceClass,
        connection: str | None,
    ) -> ApplyResult:
        """Store a book top (``bookTicker`` or one row of ``!bookTicker``), or refuse it.

        A top that changed nothing (the same update id) and one that goes backwards are not stored.
        ``connection`` names the link that delivered it (None for a REST row).
        """
        _check_connection(connection)
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.INSTRUMENT,
            (event.top.symbol,),
            "MarketStateStore.apply_book_top",
        )
        try:
            top = event.top
            screened = self._screen(top.symbol, top.venue_tag)
            if isinstance(screened, ApplyResult):
                return screened
            if top.source is DataSource.STREAM and self._is_overage(
                receipt, top.event_ms, sample=True
            ):
                return ApplyResult.OVERAGE
            if min(top.bid, top.ask, top.bid_qty, top.ask_qty) <= 0:
                self._counters.nonpositive_quotes += 1
            meta = self._meta[top.symbol]
            last = meta.last_top_id
            if last is not None and top.update_id <= last:
                if top.update_id < last:
                    self._counters.id_regressions += 1
                    return ApplyResult.REGRESSION
                self._counters.duplicate_tops += 1
                return ApplyResult.DUPLICATE
            self._snapshots[top.symbol] = replace(
                self._snapshots[top.symbol],
                top=top,
                top_received_mono_ns=receipt.mono_ns,
                top_throttled=source_class is SourceClass.THROTTLED,
            )
            meta.last_top_id = top.update_id
            meta.top_connection = connection
            meta.activity.observe(receipt.mono_ns)
            self._counters.tops_applied += 1
            self._source_points[top.symbol] = receipt.mono_ns
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            return ApplyResult.APPLIED  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def apply_mark(
        self, event: MarkPriceEvents, receipt: Receipt, *, connection: str | None
    ) -> MarkApply:
        """Store the mark prices of one frame (a single object or an array), element by element.

        An element of a symbol that is not listed (a ghost), of the other host family, already too
        old, or older than the one held is refused and counted; the rest of the frame is stored. The
        lag of the frame is sampled once, from its first listed element. Elements the decoder could
        not read (``event.rejected``) are counted as ``mark_rows_rejected``.
        """
        _check_connection(connection)
        self._counters.mark_rows_rejected += event.rejected
        for sample in event.samples:
            self._malformed.record(sample)
        results: dict[ApplyResult, int] = dict.fromkeys(ApplyResult, 0)
        sampled = False
        for tick in event.ticks:
            result, took_sample = self._apply_one_mark(
                tick, receipt, connection, sample=not sampled
            )
            sampled = sampled or took_sample
            results[result] += 1
        return MarkApply(
            applied=results[ApplyResult.APPLIED],
            ghosts=results[ApplyResult.GHOST],
            venue_mismatches=results[ApplyResult.VENUE_MISMATCH],
            overage=results[ApplyResult.OVERAGE],
            regressions=results[ApplyResult.REGRESSION],
        )

    def _apply_one_mark(
        self, tick: MarkPriceTick, receipt: Receipt, connection: str | None, *, sample: bool
    ) -> tuple[ApplyResult, bool]:
        """Apply one mark element; also say whether it took the frame's lag sample."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.INSTRUMENT,
            (tick.symbol,),
            "MarketStateStore._apply_one_mark",
        )
        try:
            screened = self._screen(tick.symbol, tick.venue_tag)
            if isinstance(screened, ApplyResult):
                return screened, False
            took_sample = False
            if tick.source is DataSource.STREAM:
                took_sample = sample
                if self._is_overage(receipt, tick.event_ms, sample=sample):
                    return ApplyResult.OVERAGE, took_sample
            meta = self._meta[tick.symbol]
            last = meta.last_mark_event_ms
            if last is not None and tick.event_ms < last:
                self._counters.mark_regressions += 1
                return ApplyResult.REGRESSION, took_sample
            self._snapshots[tick.symbol] = replace(
                self._snapshots[tick.symbol], mark=tick, mark_received_mono_ns=receipt.mono_ns
            )
            meta.last_mark_event_ms = tick.event_ms
            meta.mark_connection = connection
            self._counters.marks_applied += 1
            self._source_points[tick.symbol] = receipt.mono_ns
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            return ApplyResult.APPLIED, took_sample  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def apply_session(self, event: SessionEvent, receipt: Receipt) -> int:
        """Store the session of a market group and give it to every symbol of the group.

        Returns how many symbols carry it now. A session only ANNOTATES a quiet symbol (D18); it
        never turns a stale one into a quiet one.
        """
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.SESSION,
            (event.state.group.value,),
            "MarketStateStore.apply_session",
            control=MarketControlKind.SESSION_CHANGED
            if self._sessions.get(event.state.group, (None, 0))[0] != event.state
            else None,
        )
        try:
            state = event.state
            self._sessions[state.group] = (state, receipt.mono_ns)
            self._source_sessions[state.group] = (state, receipt)
            self._source_session_streams[state.group] = event.stream
            members = self._group_symbols.get(state.group, set())
            for symbol in members:
                self._snapshots[symbol] = replace(
                    self._snapshots[symbol], session=state, session_received_mono_ns=receipt.mono_ns
                )
            self._counters.sessions_applied += 1
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            return len(members)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def set_kline_handler(self, handler: KlineHandler | None) -> None:
        """Choose where stream klines go (the candle keeper of task T14); None: nowhere."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CANDLE_BINDING,
            ("HANDLER",),
            "MarketStateStore.set_kline_handler",
            control=MarketControlKind.SOURCE_REPLACED,
        )
        try:
            self._kline_handler = handler
            self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def apply_kline(self, event: KlineEvent, receipt: Receipt) -> ApplyResult:
        """Pass a stream kline of a listed symbol to the handler; a ghost is counted, dropped."""
        self._counters.klines_seen += 1
        if event.symbol not in self._records:
            self._counters.ghost_rows += 1
            self._ghosts.record(event.symbol)
            return ApplyResult.GHOST
        if self._kline_handler is None:
            self._counters.klines_unhandled += 1
        else:
            self._kline_handler(event, receipt)
        return ApplyResult.APPLIED

    # -- counting what the ingest path found ---------------------------------------------------

    def note_malformed(self, reason: str, sample: str) -> None:
        """Count a frame the decoder could not read, and keep up to three samples of it."""
        self._counters.malformed_frames += 1
        self._malformed.record(f"{reason}: {sample}")

    def note_unknown_event(self) -> None:
        """Count a well-formed frame of a kind Phase 3 does not read."""
        self._counters.unknown_events += 1

    def note_resync(self, symbol: str) -> None:
        """Count a resync of the book of ``symbol`` (an unknown symbol is ignored)."""
        meta = self._meta.get(symbol)
        if meta is not None:
            meta.resyncs += 1

    def note_overflow_resync(self, symbol: str) -> None:
        """Count a depth buffer overflow that ended in a resync (also counted as a resync)."""
        self._counters.overflow_resyncs += 1
        self.note_resync(symbol)

    # -- order books --------------------------------------------------------------------------

    def attach_book(
        self, symbol: str, book: LocalOrderBook, connection: str | None
    ) -> LocalOrderBook | None:
        """Make ``book`` the local book of ``symbol`` (a new generation replaces the old one).

        Returns the book that was replaced, or None. ``connection`` names the link whose depth
        stream feeds it.

        Raises:
            ValueError: the symbol is not listed, or the book belongs to another symbol.
        """
        _check_connection(connection)
        meta = self._meta.get(symbol)
        if meta is None:
            raise ValueError("a book is attached to a listed symbol")
        if book.symbol != symbol:
            raise ValueError("the book belongs to another symbol")
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (symbol,),
            "MarketStateStore.attach_book",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            replaced = meta.book
            meta.book = book
            meta.book_connection = connection
            self.refresh_book(symbol)
            return replaced  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def detach_book(self, symbol: str) -> LocalOrderBook | None:
        """Remove the local book of ``symbol`` (its state goes back to EMPTY); return it."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (symbol,),
            "MarketStateStore.detach_book",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            meta = self._meta.get(symbol)
            if meta is None or meta.book is None:
                return None
            detached = meta.book
            meta.book = None
            meta.book_connection = None
            self._set_book_fields(symbol, BookState.EMPTY, None)
            return detached  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def refresh_book(self, symbol: str) -> None:
        """Copy the state and the last update id of the attached book into the snapshot."""
        meta = self._meta.get(symbol)
        if meta is None or meta.book is None:
            return
        book = meta.book
        self._set_book_fields(symbol, book.state, book.last_update_id if book.is_usable else None)

    def _set_book_fields(self, symbol: str, state: BookState, last_update_id: int | None) -> None:
        snapshot = self._snapshots[symbol]
        if snapshot.book_state is not state or snapshot.book_last_update_id != last_update_id:
            self._snapshots[symbol] = replace(
                snapshot, book_state=state, book_last_update_id=last_update_id
            )

    def book_view(self, symbol: str, levels: int | None) -> BookView | None:
        """An immutable view of the local book of ``symbol`` (cached per book version), or None."""
        meta = self._meta.get(symbol)
        if meta is None or meta.book is None:
            return None
        return meta.book.view(levels)

    # -- unproven data ------------------------------------------------------------------------

    def mark_connection_down(self, connection: str) -> tuple[str, ...]:
        """A link is down: remove what it delivered. Returns the symbols that were affected.

        The book top and the mark price that came over ``connection`` are removed from the
        snapshots (None again, and the id guards reset), the books fed by it are detached and show
        DESYNC, and the published verdicts of these symbols are dropped until the next pass. A
        component that came over another link or from REST stays. The caller (the connection
        supervisor) rebuilds the books and resubscribes.
        """
        if type(connection) is not str:
            raise ValueError("a connection is named")
        _check_connection(connection)
        # Even a valid down-link with no current rows invalidates full provenance.
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.CONNECTION,
            (connection,),
            "MarketStateStore.mark_connection_down",
            control=MarketControlKind.LINK_LOST,
        )
        try:
            self._clear_quality_provenance()
            self._counters.connection_downs += 1
            affected = [symbol for symbol in self._meta if self._drop_from(symbol, connection)]
            return tuple(affected)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _drop_from(self, symbol: str, connection: str | None) -> bool:
        """Remove the components of ``symbol`` delivered by ``connection`` (None: all of them)."""
        meta = self._meta[symbol]
        snapshot = self._snapshots[symbol]
        changes: dict[str, Any] = {}
        if snapshot.top is not None and (connection is None or meta.top_connection == connection):
            changes.update(top=None, top_received_mono_ns=None, top_throttled=False)
            meta.top_connection = None
            meta.last_top_id = None
        if snapshot.mark is not None and (connection is None or meta.mark_connection == connection):
            changes.update(mark=None, mark_received_mono_ns=None)
            meta.mark_connection = None
            meta.last_mark_event_ms = None
        if meta.book is not None and (connection is None or meta.book_connection == connection):
            changes.update(book_state=BookState.DESYNC, book_last_update_id=None)
            meta.book = None
            meta.book_connection = None
        if connection is None:
            meta.tracked_since_ns = self._clock.monotonic_ns()
        if not changes:
            return False
        self._snapshots[symbol] = replace(snapshot, **changes)
        self._remove_quality_row(symbol)
        return True

    def invalidate_all(self, reason: str) -> int:
        """Distrust everything (a resume from sleep, a clock step): the port for Power (Phase 19).

        Every book top and mark price is removed, every book is detached and shows DESYNC, every
        published verdict is dropped, and the epoch increases. Each symbol is STALE or UNKNOWN until
        a fresh element reconfirms it. Returns the number of symbols. The caller resubscribes and
        resyncs the books.

        Raises:
            ValueError: ``reason`` is empty.
        """
        print("DIAG-I invalidate_all", self._clock.monotonic_ns(), "reason=", reason, flush=True)  # DIAG
        if "LATE_TICK" in reason:  # DIAG
            import time as _dt  # noqa
            _now = _dt.monotonic()
            _hist: dict = {}
            for _t, _k in list(_DIAG_RING):
                if _now - _t <= 12.0:
                    _hist[_k] = _hist.get(_k, 0) + 1
            for _k, _v in sorted(_hist.items(), key=lambda kv: -kv[1])[:14]:
                print("DIAG-L loop sample", _v, _k, flush=True)
            _win = [(t, k) for t, k in list(_DIAG_RING) if _now - t <= 12.0]
            _gaps = sorted(((b[0] - a2[0], a2[1], b[1]) for a2, b in zip(_win, _win[1:], strict=False)), reverse=True)[:3]
            for _g in _gaps:
                print("DIAG-L sampler gap s=", round(_g[0], 3), "before=", _g[1], "after=", _g[2], flush=True)
        if type(reason) is not str or not reason.strip():
            raise ValueError("an invalidation names its reason")
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.INSTRUMENT,
            ("*",),
            "MarketStateStore.invalidate_all",
            control=MarketControlKind.STORE_INVALIDATED,
        )
        try:
            text = safe_sample(reason.strip(), MAX_SAMPLE_CHARS)
            self._clear_quality_provenance()
            for symbol in self._meta:
                self._drop_from(symbol, None)
            self._quality = _PublishedQuality(object(), MappingProxyType({}), None, None)
            self._epoch += 1
            self._counters.invalidations += 1
            self._last_invalidation = Invalidation(
                reason=text,
                at_mono_ns=self._clock.monotonic_ns(),
                symbols=len(self._meta),
                epoch=self._epoch,
            )
            return len(self._meta)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    # -- verdicts (written by the publisher, read through the view) ---------------------------

    def _clear_quality_provenance(self) -> None:
        current = self._quality
        self._quality = _PublishedQuality(object(), current.verdicts, current.global_verdict, None)

    def _remove_quality_row(self, symbol: str) -> None:
        current = self._quality
        verdicts = dict(current.verdicts)
        verdicts.pop(symbol, None)
        self._quality = _PublishedQuality(
            object(), MappingProxyType(verdicts), current.global_verdict, None
        )

    def _begin_quality_pass(self) -> _QualityPassWriter:
        """Capture a private predecessor before any synchronous producer callbacks."""
        predecessor = self._quality.control
        invocation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.QUALITY,
            ("PASS",),
            "MarketStateStore._begin_quality_pass",
            control=MarketControlKind.QUALITY_CLOSED,
        )
        self._quality_source_invocation = invocation
        try:
            source_pass = self._source_writer.begin_quality_pass()
        except BaseException:
            self._source_operations._abort(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            self._source_operations._end(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        return _QualityPassWriter(self, predecessor, invocation, source_pass)

    def _abort_quality_pass(self, writer: _QualityPassWriter) -> None:
        self._source_operations._abort(writer.invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        self._source_operations._end(writer.invocation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _end_quality_pass(self, writer: _QualityPassWriter) -> None:
        self._source_operations._end(writer.invocation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _published_quality_values(self) -> tuple[Mapping[str, SymbolVerdict], GlobalVerdict]:
        """Capture the actual legacy result graph, separate from private provenance."""
        current = self._quality
        if current.global_verdict is None:
            raise ValueError("no legacy global judgment was published")
        return current.verdicts, current.global_verdict

    def capture_quality_pass(self) -> QualityPassPublication | None:
        """Detach original structural evidence; no clock, renewal or authority."""
        current = self._quality
        return None if current.publication is None else copy_quality_pass(current.publication)

    def publish_verdicts(
        self, verdicts: Mapping[str, SymbolVerdict], global_verdict: GlobalVerdict
    ) -> None:
        """Replace the published verdicts as a whole (one pass of the verdict publisher).

        Raises:
            ValueError: a verdict is filed under another symbol's name.
        """
        for symbol, item in verdicts.items():
            if item.symbol != symbol:
                raise ValueError("a verdict is filed under its own symbol")
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.QUALITY,
            ("PASS",),
            "MarketStateStore.publish_verdicts",
            control=MarketControlKind.LEGACY_QUALITY_REPLACED,
        )
        try:
            copied = MappingProxyType(dict(verdicts))
            self._quality = _PublishedQuality(object(), copied, global_verdict, None)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def stored_verdict(self, symbol: str) -> SymbolVerdict | None:
        """The verdict the publisher stored for a symbol, or None (before the first pass)."""
        current = self._quality
        return current.verdicts.get(symbol)

    def stored_global_verdict(self) -> GlobalVerdict | None:
        """The global verdict the publisher stored, or None."""
        current = self._quality
        return current.global_verdict


class MarketViewImpl:
    """The read side of the hub: implements the ``MarketView`` port of ``market_ports``.

    Reads are synchronous and cheap and every value is immutable. A verdict is never None and is
    never better than the evidence: a symbol that is not listed or not TRADING is EXCLUDED (gate
    closed), a symbol without a published verdict yet is UNKNOWN (gate closed), and a verdict older
    than ``verdict_max_age_ns`` is replaced by that same UNKNOWN, so a publisher that has stopped
    cannot leave a symbol looking FRESH. The gate is an ENTRY gate only (RK-11, RK-81, RK-92).
    """

    def __init__(
        self,
        store: MarketStateStore,
        clock: Clock,
        *,
        verdict_max_age_ns: int = VERDICT_MAX_AGE_NS,
    ) -> None:
        """Create the view over ``store``; ``clock`` stamps the fresh UNKNOWN verdicts."""
        if type(verdict_max_age_ns) is not int or verdict_max_age_ns <= 0:
            raise ValueError("verdict_max_age_ns must be a positive int")
        self._store = store
        self._clock = clock
        self._verdict_max_age_ns = verdict_max_age_ns

    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        """The latest snapshot of a symbol, or None if the hub does not know it."""
        return self._store.snapshot(symbol)

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        """The symbols the hub knows, of one family or (None) of all, sorted."""
        return self._store.symbols(family)

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        """The local book of a watched symbol as an immutable view, or None when there is none."""
        return self._store.book_view(symbol, levels)

    def verdict(self, symbol: str) -> SymbolVerdict:
        """The data-quality verdict of a symbol (never None; see the class docstring)."""
        now = self._clock.monotonic_ns()
        record = self._store.record(symbol)
        if record is None:
            return excluded_verdict(symbol, now)
        if not record.is_trading:
            return excluded_verdict(
                symbol,
                now,
                family=record.family,
                session_group=record.session_group,
                reason=Reason.STATUS_NOT_TRADING,
            )
        stored = self._store.stored_verdict(symbol)
        if stored is not None and now - stored.as_of_mono_ns <= self._verdict_max_age_ns:
            return stored
        return aggregate_symbol(
            record,
            Admission.SCORED,
            [],
            SymbolRequirements(book=False, candles=True),
            None,
            now,
        )

    def global_verdict(self) -> GlobalVerdict:
        """The data-quality verdict of the feed as a whole (UNKNOWN until one is published)."""
        now = self._clock.monotonic_ns()
        stored = self._store.stored_global_verdict()
        if stored is not None and now - stored.as_of_mono_ns <= self._verdict_max_age_ns:
            return stored
        return aggregate_global([], [], None, now)
