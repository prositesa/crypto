"""The reconciler: REST proofs of the streams, and what is done when a stream is behind.

"The streams say the market is quiet. Is it?" A book top that has not changed for a long time is
either a quiet symbol or a dead stream, and the stream cannot tell the two apart (silence is not
evidence of health, decision D10). The reconciler asks the exchange: every
``data.verify_interval_s`` (60 s) one all-symbol ``bookTicker`` per host (weight 5 each, the header
is unreliable so the budget charges its own estimate) and a comparison, per tracked TRADING symbol,
of the REST row with the local state. The rows are kept as PROOFS (``RestProof`` of the
data-quality model); the model turns a silence into QUIET only when a proof covers it, and into
STALE when no proof does (rules MD-11 and MD-30 to MD-35).

Owner document: MARKET_INTELLIGENCE.md section 11 (rule MD-11 and DQ-12: the REST proof of a silent
    book top); research/binance.md BX-RL-01 and BX-RL-03 (the shared weight pool, 429 and 418); the
    Phase 3 design of 2026-10-10 (decisions D11, D12 and D23, tasks T12 and T13).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Only ``fetch_book_tickers`` is called: a public GET.

What a row means (LIVE 2026-10-10):

* The row's ``lastUpdateId`` is the update id of the newest ``bookTicker`` event, the same counter
  as the stream's ``u`` (28 of 28 comparable cases of one capture). The stream may legitimately
  be BEHIND a REST row for a moment: the all-symbol ``!bookTicker`` sends a symbol at most every
  5 s, so a row is judged only after the GRACE of decision D12: ``data.verify_grace_ms`` (2 s) for
  a real-time stream, ``data.verify_grace_throttled_ms`` (30 s) for the throttled one. Before that
  it is not evidence of anything. (The captures of 2026-10-10 show the throttled stream catching up
  with a change after up to 14.4 s, ETHUSDT_270326, and 9.05 s for TSLAUSDT: the 8 s of D12 were
  too short, hardening findings H1-01 and H4-F2.)
* REST NEWER than the local state after the grace is a GAP; the SAME id with a different top is a
  DESYNC; REST OLDER than the local state is fine. Rows of symbols that are not in the listing (the
  expired delivery contracts, five on COIN-M, two on USD-M with a bid of 0) and rows of symbols that
  are not TRADING are counted and ignored.
* A symbol that has no book top at all (32 of 217 TradFi perpetuals sent nothing on ``!bookTicker``
  in 90 s) is SEEDED from the row, so that it can become FRESH and later QUIET (the model says "the
  reconciler seeds it from REST"). A seeded or reseeded top carries the class of the stream that
  will feed it next: REALTIME for a watched symbol (it has a per-symbol ``bookTicker``), THROTTLED
  for every other one, so that its grace is the throttled one (hardening finding H4-F2: a REST row
  stored as REALTIME gave a ``!bookTicker``-only symbol the 2 s grace, and a false GAP).

What is done about a GAP. The verdict side needs no help: the model compares the proofs with the
local state itself (``TopFacts.proofs``). The reconciler only acts, once, one publisher period
after the grace has elapsed (so that the verdict has shown the GAP at least once): it RESEEDS the
book top from the row, and for a watched symbol it asks the hub to resubscribe the stream of that
symbol or, if the hub cannot, demands a resync of its book. A row where the book is behind while
the top is current (a dead depth stream) is handled the same way, and a mismatch demands a resync
of the book. Every recovery is rationed: ``book.max_resyncs_per_hour`` per symbol per hour, then
only counted (the verdict stays as it is: fail closed).

Early proofs (decision D10: "silence beyond an adaptive timeout triggers a REST proof instead of a
verdict"; hardening finding H4-F1). Real-time book tops arrive in bursts, so a silence longer than
the limit of rule MD-11 is common on a healthy symbol, and a proof every 60 s left busy watched
symbols STALE most of the time. When the verdict publisher finds a REAL-TIME top silent beyond its
limit with no proof to cover it, it asks for an early read of the symbol's host (``ask_proof``);
the read comes at once or, at the latest, ``EARLY_PROOF_SPACING_NS`` after the previous read of
that host, never inside the wait a failure or a 429/418 imposed, and the top stays FRESH while it is
on its way (bounded by ``EARLY_PROOF_WAIT_NS``). One all-symbol read proves every symbol of the
host, so the cost is at most six extra reads a minute per host (weight 30 a minute each, 2.5
percent of the 1200 the pool allows this process). Throttled tops never ask: the regular proof
covers them (their limit is a minute or more).

A REST failure is not a proof and is not hidden: the proofs simply age out after
``data.verify_max_age_s`` and the QUIET symbols turn STALE (intended). A 429, a 418 or a refusal of
the budget stops the reconciler for the wait the answer names (30 s and 120 s when it names none); a
refusal by the pool is a refusal for both hosts because they share one pool.

Not thread safe: one owner, the asyncio loop of the hub.
"""

import heapq
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Final, Protocol

from trader.marketdata.book_sync import SyncReason
from trader.marketdata.health import SampleTally
from trader.marketdata.publisher import local_update_id
from trader.marketdata.state import MarketStateStore, Receipt, SourceClass
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import BookTop, BookTopBatch, SymbolSnapshot
from trader_domain.market_ports import (
    BookTopEvent,
    ListingSource,
    MarketRest,
    MarketRestError,
    MarketRestFault,
    Waiter,
)
from trader_domain.market_quality import QualityPolicy, RestProof
from trader_domain.market_source import MarketControlKind, _SourceFamily, _SourceOperations
from trader_domain.order_book import BookView

TICK_NS: Final = NS_PER_S
"""Engineering bound, no document id: how often the reconciler looks at the clock."""

FAILURE_RETRY_NS: Final = 10 * NS_PER_S
"""Engineering bound, no document id: the wait after a REST read that failed for a reason that a
retry may repair (a timeout, a server error, an unreadable answer). It keeps three tries inside the
proof's life of ``data.verify_max_age_s``."""

THROTTLE_DEFAULT_WAIT_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: the wait after a 429 or a budget refusal without a wait."""

BAN_DEFAULT_WAIT_NS: Final = 120 * NS_PER_S
"""Engineering bound, no document id: the wait after a 418 without a wait (BX-RL-03: two minutes
to three days)."""

FOLLOW_UP_SLACK_NS: Final = NS_PER_S
"""One publisher period: the follow-up of a row that was behind runs this long after its grace, so
that the verdict has shown the GAP at least once before the reseed removes it."""

MAX_PENDING: Final = 4096
"""Engineering bound, no document id: follow-ups waiting at the same time (the listing is under
1,000 symbols and most rows are current)."""

RECOVERY_WINDOW_NS: Final = 3600 * NS_PER_S
"""The sliding hour of ``book.max_resyncs_per_hour``."""

ROWS_PER_SYMBOL: Final = 2
"""Engineering bound, no document id: the least number of REST rows kept per symbol (the model uses
the newest one that is past its grace and no older than ``data.verify_max_age_s``). The reconciler
keeps more when early proofs can come faster than the longer grace (``rows_for``)."""

EARLY_PROOF_SPACING_NS: Final = 10 * NS_PER_S
"""Engineering bound, no document id: an early read of a host comes at least this long after the
previous read of that host (at most six a minute, weight 5 each; hardening finding H4-F1)."""

EARLY_PROOF_WAIT_NS: Final = 2 * EARLY_PROOF_SPACING_NS
"""Engineering bound, no document id: how long an early proof may be on its way (the spacing, then
the read itself) before the silence it was asked for is STALE after all."""

RESEED_STREAM: Final = "rest/bookTicker"
"""The name under which a REST row enters the state store (printable, no whitespace)."""

VENUES: Final = (ContractVenue.USD_M, ContractVenue.COIN_M)
_POOL_FAULTS: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)


class BookHooks(Protocol):
    """What the reconciler needs of the order books (the book synchroniser fits)."""

    def has_target(self, symbol: str) -> bool:
        """True when ``symbol`` keeps (or is to keep) a local book."""
        ...

    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:
        """Withdraw and rebuild the book of ``symbol``; False when it has no usable book."""
        ...

    def note_verified(self, symbol: str, now_mono_ns: int) -> bool:
        """A REST proof agrees with the book of ``symbol``; False when it has no usable book."""
        ...


# ---------------------------------------------------------------------------------------------
# Rows and what they say about the local state
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RestRow:
    """One REST ``bookTicker`` row and the monotonic reading at which its answer arrived."""

    top: BookTop
    verified_at_mono_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Standing:
    """How the local state of a symbol compares with one REST row (before any grace).

    ``top_ahead``: the row is newer than the top and the book. ``book_behind``: the row is newer
    than the book (the top may be current). ``mismatch``: the same update id and a different top.
    """

    top_ahead: bool
    book_behind: bool
    mismatch: bool

    @property
    def current(self) -> bool:
        """True when the local state is not behind the row and nothing differs."""
        return not (self.top_ahead or self.book_behind or self.mismatch)


def same_top(first: BookTop, second: BookTop) -> bool:
    """True when two tops have the same bid, ask and quantities (ids and times are not compared)."""
    return (
        first.bid == second.bid
        and first.bid_qty == second.bid_qty
        and first.ask == second.ask
        and first.ask_qty == second.ask_qty
    )


def _book_differs(book: BookView | None, row: BookTop) -> bool:
    """True when a book view at the row's update id has another best bid or ask."""
    if book is None or book.last_update_id != row.update_id or not book.bids or not book.asks:
        return False
    (bid, bid_qty), (ask, ask_qty) = book.bids[0], book.asks[0]
    return (bid, bid_qty, ask, ask_qty) != (row.bid, row.bid_qty, row.ask, row.ask_qty)


def standing_of(snapshot: SymbolSnapshot, book: BookView | None, row: BookTop) -> Standing:
    """Compare one REST row with the local state of its symbol.

    A top compared at the same update id must be the same top; a row that is newer than the local
    state cannot be compared at all (the stream is behind, or dead). A symbol without a top has
    nothing to be behind: the reconciler seeds it.
    """
    local = local_update_id(snapshot)
    rest_id = row.update_id
    book_id = snapshot.book_last_update_id
    top = snapshot.top
    differs = top is not None and top.update_id == rest_id and not same_top(top, row)
    return Standing(
        top_ahead=local is not None and rest_id > local,
        book_behind=book_id is not None and rest_id > book_id,
        mismatch=differs or _book_differs(book, row),
    )


class ProofLedger:
    """The newest REST rows of each symbol, bounded in rows per symbol and in age."""

    def __init__(self, rows_per_symbol: int = ROWS_PER_SYMBOL) -> None:
        """Create an empty ledger that keeps ``rows_per_symbol`` rows of each symbol."""
        if type(rows_per_symbol) is not int or rows_per_symbol < 1:
            raise ValueError("rows_per_symbol must be an int of at least 1")
        self._size = rows_per_symbol
        self._rows: dict[str, deque[RestRow]] = {}

    def __len__(self) -> int:
        """How many symbols hold at least one row."""
        return len(self._rows)

    def add(self, symbol: str, row: RestRow) -> None:
        """Keep ``row`` as the newest row of ``symbol``."""
        rows = self._rows.get(symbol)
        if rows is None:
            rows = self._rows[symbol] = deque(maxlen=self._size)
        rows.append(row)

    def rows(self, symbol: str) -> tuple[RestRow, ...]:
        """The rows of ``symbol``, oldest first."""
        return tuple(self._rows.get(symbol, ()))

    def latest(self, symbol: str) -> RestRow | None:
        """The newest row of ``symbol``, or None."""
        rows = self._rows.get(symbol)
        return rows[-1] if rows else None

    def forget(self, symbols: Iterable[str]) -> None:
        """Drop the rows of symbols that left the universe."""
        for symbol in symbols:
            self._rows.pop(symbol, None)

    def clear(self) -> None:
        """Drop every row."""
        self._rows.clear()

    def expire(self, now_mono_ns: int, max_age_ns: int) -> int:
        """Drop the rows older than ``max_age_ns``; return how many symbols were emptied."""
        horizon = now_mono_ns - max_age_ns
        emptied = 0
        for symbol in tuple(self._rows):
            rows = self._rows[symbol]
            while rows and rows[0].verified_at_mono_ns < horizon:
                rows.popleft()
            if not rows:
                del self._rows[symbol]
                emptied += 1
        return emptied


# ---------------------------------------------------------------------------------------------
# Settings and counters
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ReconcileSettings:
    """The numbers of the reconciler, NO defaults: the composition root fills them from the keys.

    ``interval_ns`` is ``data.verify_interval_s``, ``max_age_ns`` ``data.verify_max_age_s``,
    ``grace_ns`` ``data.verify_grace_ms``, ``grace_throttled_ns`` ``data.verify_grace_throttled_ms``
    and ``max_recoveries_per_hour`` ``book.max_resyncs_per_hour``.
    """

    interval_ns: int
    max_age_ns: int
    grace_ns: int
    grace_throttled_ns: int
    max_recoveries_per_hour: int

    def __post_init__(self) -> None:
        """Refuse a number that no configuration could hold."""
        for label, value in (
            ("interval_ns", self.interval_ns),
            ("max_age_ns", self.max_age_ns),
            ("grace_ns", self.grace_ns),
            ("grace_throttled_ns", self.grace_throttled_ns),
            ("max_recoveries_per_hour", self.max_recoveries_per_hour),
        ):
            if type(value) is not int or value < 1:
                raise ValueError(f"{label} must be an int of at least 1")
        if self.interval_ns >= self.max_age_ns:
            raise ValueError("a proof must outlive the interval between two proofs")

    @classmethod
    def from_policy(
        cls, policy: QualityPolicy, max_recoveries_per_hour: int
    ) -> "ReconcileSettings":
        """The settings from the ``data.verify_*`` policy and the hourly recovery allowance."""
        return cls(
            interval_ns=policy.verify_interval_s * NS_PER_S,
            max_age_ns=policy.verify_max_age_s * NS_PER_S,
            grace_ns=policy.verify_grace_ms * NS_PER_MS,
            grace_throttled_ns=policy.verify_grace_throttled_ms * NS_PER_MS,
            max_recoveries_per_hour=max_recoveries_per_hour,
        )


@dataclass(slots=True)
class ReconcileCounters:
    """Everything the reconciler read, ignored, found and did, as plain counts.

    ``failures`` is by ``MarketRestFault`` value. A copy is handed out by ``Reconciler.counters``.
    """

    passes: int = 0
    passes_failed: int = 0
    early_proofs_asked: int = 0
    early_proofs_refused: int = 0
    rows: int = 0
    rows_rejected: int = 0
    rows_unlisted: int = 0
    rows_not_trading: int = 0
    seeded: int = 0
    current: int = 0
    followed_up: int = 0
    gaps: int = 0
    books_behind: int = 0
    mismatches: int = 0
    reseeds: int = 0
    resubscribes: int = 0
    resyncs_demanded: int = 0
    recoveries_limited: int = 0
    pending_overflow: int = 0
    throttled: int = 0
    stale_epoch_batches: int = 0
    failures: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class _Followup:
    """A row that was behind and is to be looked at again once its grace has elapsed."""

    symbol: str
    verified_at_mono_ns: int


def rows_for(settings: ReconcileSettings) -> int:
    """Rows kept per symbol: enough that one is past the longer grace while early proofs come
    every ``EARLY_PROOF_SPACING_NS`` (5 at the defaults: 30 s of grace, a read every 10 s)."""
    grace = max(settings.grace_ns, settings.grace_throttled_ns)
    return max(ROWS_PER_SYMBOL, -(-grace // EARLY_PROOF_SPACING_NS) + 2)


# ---------------------------------------------------------------------------------------------
# The reconciler
# ---------------------------------------------------------------------------------------------


class Reconciler:
    """Keeps the REST proofs and acts on streams that are behind (see the module docstring)."""

    def __init__(
        self,
        rest: MarketRest,
        clock: Clock,
        waiter: Waiter,
        store: MarketStateStore,
        listings: ListingSource,
        books: BookHooks,
        settings: ReconcileSettings,
    ) -> None:
        """Create a reconciler; nothing is read before ``run`` or ``reconcile_once``."""
        self._source_operations = _SourceOperations(self)
        self._rest = rest
        self._clock = clock
        self._waiter = waiter
        self._store = store
        self._listings = listings
        self._books = books
        self._settings = settings
        self._resubscribe: Callable[[str], bool] | None = None
        self._ledger = ProofLedger(rows_for(settings))
        self._pending: list[tuple[int, int, _Followup]] = []
        self._sequence = 0
        self._next_at: dict[ContractVenue, int] = {}
        self._blocked_until: dict[ContractVenue, int] = {}
        self._last_attempt: dict[ContractVenue, int] = {}
        self._asked_at: dict[ContractVenue, int] = {}
        self._failed_last: set[ContractVenue] = set()
        self._last_success: dict[ContractVenue, int] = {}
        self._recoveries: dict[str, deque[int]] = {}
        self._counters = ReconcileCounters()
        self._unlisted = SampleTally()
        self._failure_samples = SampleTally()

    # -- wiring and reading -------------------------------------------------------------------

    def set_resubscribe(self, hook: Callable[[str], bool] | None) -> None:
        """Choose how a watched symbol's streams are resubscribed (the hub); None: not at all."""
        self._resubscribe = hook

    @property
    def counters(self) -> ReconcileCounters:
        """A copy of the counters."""
        return replace(self._counters, failures=dict(self._counters.failures))

    @property
    def unlisted_samples(self) -> tuple[str, ...]:
        """Up to three symbols of REST rows that are not in the listing."""
        return self._unlisted.samples

    @property
    def failure_samples(self) -> tuple[str, ...]:
        """Up to three printable notes on failed reads."""
        return self._failure_samples.samples

    @property
    def pending(self) -> int:
        """How many follow-ups wait."""
        return len(self._pending)

    @property
    def tracked(self) -> int:
        """How many symbols hold at least one proof row (bounded by the listing)."""
        return len(self._ledger)

    def proven(self, venue: ContractVenue) -> bool:
        """True when at least one read of ``venue`` succeeded since the last reset."""
        return venue in self._last_success

    def last_success_mono_ns(self, venue: ContractVenue) -> int | None:
        """When the newest successful read of ``venue`` arrived, or None."""
        return self._last_success.get(venue)

    def next_pass_mono_ns(self, venue: ContractVenue) -> int:
        """The earliest moment the next read of ``venue`` may be made (0: now)."""
        return self._next_at.get(venue, 0)

    def proofs(self, symbol: str) -> tuple[RestProof, ...]:
        """The proofs of ``symbol`` for the data-quality model, oldest first.

        ``top_matches`` is False only when a row has the same update id as the local top (or book)
        and a different top. The grace and the age are the model's business.
        """
        rows = self._ledger.rows(symbol)
        snapshot = self._store.snapshot(symbol)
        if not rows or snapshot is None:
            return ()
        book = self._store.book_view(symbol, 1)
        return tuple(
            RestProof(
                verified_at_mono_ns=row.verified_at_mono_ns,
                rest_update_id=row.top.update_id,
                top_matches=not standing_of(snapshot, book, row.top).mismatch,
            )
            for row in rows
        )

    def forget(self, symbols: Iterable[str]) -> None:
        """Drop everything kept for symbols that left the universe."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.PROOF,
            ("*",),
            "Reconciler.forget",
            control=MarketControlKind.PROOF_UNAVAILABLE,
        )
        try:
            gone = tuple(symbols)
            self._ledger.forget(gone)
            for symbol in gone:
                self._recoveries.pop(symbol, None)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def reset(self) -> None:
        """Distrust every row (a resume, a clock step, an invalidation): read again at once."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.PROOF,
            ("*",),
            "Reconciler.reset",
            control=MarketControlKind.PROOF_UNAVAILABLE,
        )
        try:
            self._ledger.clear()
            self._pending.clear()
            self._last_success.clear()
            self._next_at.clear()
            self._asked_at.clear()
            self._failed_last.clear()
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def ask_proof(self, venue: ContractVenue, now_mono_ns: int) -> bool:
        """An early proof of ``venue`` is wanted (a real-time top is silent with no proof).

        True while one is on its way: asked now (the read is due at once, or
        ``EARLY_PROOF_SPACING_NS`` after the previous read of the host), or asked earlier and not
        yet answered, for at most ``EARLY_PROOF_WAIT_NS``. False when none can come in time: the
        host has no listing yet, its last read failed (a REST outage must not keep a silence
        FRESH by asking again and again: fail closed), a failure or a 429/418 holds its reads back
        longer than the spacing, or the one asked for is overdue. The verdict publisher keeps the
        top FRESH only while this says True (hardening finding H4-F1).
        """
        asked = self._asked_at.get(venue)
        if asked is not None:
            return now_mono_ns - asked <= EARLY_PROOF_WAIT_NS
        if not self._listings.listing(venue) or venue in self._failed_last:
            self._counters.early_proofs_refused += 1
            return False
        last = self._last_attempt.get(venue)
        due = max(
            now_mono_ns,
            self._blocked_until.get(venue, 0),
            now_mono_ns if last is None else last + EARLY_PROOF_SPACING_NS,
        )
        if due - now_mono_ns > EARLY_PROOF_SPACING_NS:
            self._counters.early_proofs_refused += 1
            return False
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.PROOF,
            (venue.value, "*"),
            "Reconciler.ask_proof",
            control=MarketControlKind.PROOF_UNAVAILABLE,
        )
        try:
            self._asked_at[venue] = now_mono_ns
            self._next_at[venue] = min(self._next_at.get(venue, due), due)
            self._counters.early_proofs_asked += 1
            return True  # noqa: TRY300 - return evaluation remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    # -- reading REST -------------------------------------------------------------------------

    async def run(self) -> None:
        """Read the proofs on schedule and follow up, until cancelled."""
        while True:
            now = self._clock.monotonic_ns()
            await self.step(now)
            await self._waiter.wait_until(now + TICK_NS)

    async def step(self, now_mono_ns: int) -> None:
        """One turn: read every host that is due, follow up the rows that were behind, expire."""
        for venue in VENUES:
            if now_mono_ns >= self._next_at.get(venue, 0) and self._listings.listing(venue):
                await self.reconcile_once(venue)
        after = self._clock.monotonic_ns()
        self.follow_up(after)
        self._ledger.expire(after, self._settings.max_age_ns)

    async def reconcile_once(self, venue: ContractVenue) -> bool:
        """Read the all-symbol ``bookTicker`` of one host and take its rows; False on a failure.

        A read that was in flight when the store was invalidated (a resume from sleep, a clock
        step) is dropped and counted: its rows describe the market before the stall, and taking
        them would reseed the cleared tops and stamp a fresh proof on pre-stall data
        (chunk B concurrency review F3). The next pass reads again at once.
        """
        epoch = self._store.epoch
        started = self._clock.monotonic_ns()
        self._last_attempt[venue] = started
        try:
            batch = await self._rest.fetch_book_tickers(venue)
        except MarketRestError as error:
            self._asked_at.pop(venue, None)  # no early proof comes from a failing host: fail closed
            self._failed_last.add(venue)
            self._note_failure(venue, error)
            return False
        self._answered(venue, started)
        self._failed_last.discard(venue)
        if self._store.epoch != epoch:
            self._counters.stale_epoch_batches += 1
            return False
        now = self._clock.monotonic_ns()
        self._take(venue, batch, now)
        self._last_success[venue] = now
        self._next_at[venue] = now + self._settings.interval_ns
        if venue in self._asked_at:  # asked while this read was out: the next read answers it
            self._next_at[venue] = min(self._next_at[venue], started + EARLY_PROOF_SPACING_NS)
        self._counters.passes += 1
        return True

    def _answered(self, venue: ContractVenue, started: int) -> None:
        """A read that began at ``started`` answered: it answers an early proof asked before it.

        An ask made while the read was already out stays on its way (the rows were not read for
        it) and the next read is kept due ``EARLY_PROOF_SPACING_NS`` after this one began.
        """
        asked = self._asked_at.get(venue)
        if asked is not None and asked <= started:
            del self._asked_at[venue]

    def _note_failure(self, venue: ContractVenue, error: MarketRestError) -> None:
        now = self._clock.monotonic_ns()
        fault = error.fault
        counters = self._counters
        counters.passes_failed += 1
        counters.failures[fault.value] = counters.failures.get(fault.value, 0) + 1
        self._failure_samples.record(f"{venue.value} {fault.value}")
        if fault in _POOL_FAULTS:
            banned = fault is MarketRestFault.BANNED
            default = BAN_DEFAULT_WAIT_NS if banned else THROTTLE_DEFAULT_WAIT_NS
            wait = error.retry_after_ns or default
            counters.throttled += 1
            for each in VENUES:  # one pool pays for both hosts
                self._next_at[each] = max(self._next_at.get(each, 0), now + wait)
                self._blocked_until[each] = self._next_at[each]  # an early proof waits too
        elif fault is MarketRestFault.REJECTED:
            self._next_at[venue] = now + self._settings.interval_ns
            self._blocked_until[venue] = self._next_at[venue]
        else:
            self._next_at[venue] = now + FAILURE_RETRY_NS
            self._blocked_until[venue] = self._next_at[venue]

    # -- taking the rows ----------------------------------------------------------------------

    def _take(self, venue: ContractVenue, batch: BookTopBatch, now: int) -> None:
        counters = self._counters
        counters.rows_rejected += batch.rejected_rows
        for top in batch.tops:
            record = self._listings.record(top.symbol)
            if record is None or record.venue is not venue:
                counters.rows_unlisted += 1
                self._unlisted.record(top.symbol)
            elif not record.is_trading:
                counters.rows_not_trading += 1
            else:
                counters.rows += 1
                self._take_row(top, now)

    def _take_row(self, top: BookTop, now: int) -> None:
        source_record = self._store.record(top.symbol)
        if source_record is None:
            self._ledger.add(top.symbol, RestRow(top=top, verified_at_mono_ns=now))
            return
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.PROOF,
            (source_record.venue.value, top.symbol),
            "Reconciler._take_row",
        )
        try:
            symbol = top.symbol
            self._ledger.add(symbol, RestRow(top=top, verified_at_mono_ns=now))
            snapshot = self._store.snapshot(symbol)
            if snapshot is None:
                return
            if snapshot.top is None:
                self._reseed(top, now)
                self._counters.seeded += 1
                return
            standing = standing_of(snapshot, self._store.book_view(symbol, 1), top)
            if standing.current:
                self._counters.current += 1
                self._confirm(symbol, snapshot, top, now)
                self._source_operations._complete(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            else:
                self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
                self._schedule(symbol, snapshot, now)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _confirm(self, symbol: str, snapshot: SymbolSnapshot, row: BookTop, now: int) -> None:
        """The row agrees with the local state: a book that is not behind it is verified."""
        book_id = snapshot.book_last_update_id
        if book_id is not None and row.update_id <= book_id and self._books.has_target(symbol):
            self._books.note_verified(symbol, now)

    def _reseed(self, top: BookTop, now: int) -> None:
        """Give the store the REST row as its book top (the stream is behind, or sent nothing).

        The row is stored with the class of the stream that feeds the symbol: REALTIME when it is
        watched (a per-symbol ``bookTicker`` stream, the symbols that keep a book), else
        THROTTLED (only the all-symbol ``!bookTicker``), so that the grace of decision D12 that
        applies to it is the right one (hardening finding H4-F2).
        """
        receipt = Receipt(mono_ns=now, utc_ns=self._clock.now_utc_ns())
        realtime = self._books.has_target(top.symbol)
        self._store.apply_book_top(
            BookTopEvent(stream=RESEED_STREAM, top=top),
            receipt,
            source_class=SourceClass.REALTIME if realtime else SourceClass.THROTTLED,
            connection=None,
        )

    # -- following up -------------------------------------------------------------------------

    def _schedule(self, symbol: str, snapshot: SymbolSnapshot, now: int) -> None:
        """Look at this row again once its grace (and one publisher period) has elapsed."""
        if len(self._pending) >= MAX_PENDING:
            self._counters.pending_overflow += 1
            return
        grace = (
            self._settings.grace_throttled_ns if snapshot.top_throttled else self._settings.grace_ns
        )
        self._sequence += 1
        heapq.heappush(
            self._pending,
            (now + grace + FOLLOW_UP_SLACK_NS, self._sequence, _Followup(symbol, now)),
        )

    def follow_up(self, now_mono_ns: int) -> int:
        """Look again at every row whose grace has elapsed; return how many were looked at.

        Of the rows of one symbol that are due together only the newest is judged (it replaces
        the look at an older one). A row that is due while a NEWER row of its symbol is still
        inside its grace is judged all the same, against the local state now: with early proofs
        every 10 s and the throttled grace of 30 s the newest row is never past its grace, and a
        stream that is really behind would never be repaired (hardening findings H1-01, H4-F1).
        """
        due: dict[str, _Followup] = {}
        while self._pending and self._pending[0][0] <= now_mono_ns:
            _, _, item = heapq.heappop(self._pending)
            held = due.get(item.symbol)
            if held is None or item.verified_at_mono_ns > held.verified_at_mono_ns:
                due[item.symbol] = item
        looked = 0
        for item in due.values():
            row = next(
                (
                    kept
                    for kept in self._ledger.rows(item.symbol)
                    if kept.verified_at_mono_ns == item.verified_at_mono_ns
                ),
                None,
            )
            snapshot = self._store.snapshot(item.symbol)
            if row is None or snapshot is None:
                continue  # expired or gone
            looked += 1
            self._counters.followed_up += 1
            self._judge(item.symbol, snapshot, row.top, now_mono_ns)
        return looked

    def _judge(self, symbol: str, snapshot: SymbolSnapshot, row: BookTop, now: int) -> None:
        standing = standing_of(snapshot, self._store.book_view(symbol, 1), row)
        if standing.current:
            self._counters.current += 1
            self._confirm(symbol, snapshot, row, now)
        elif not self._recovery_allowed(symbol, now):
            self._counters.recoveries_limited += 1
        elif standing.top_ahead:
            self._counters.gaps += 1
            self._reseed(row, now)
            self._counters.reseeds += 1
            self._restart(symbol, SyncReason.REST_AHEAD)
        elif standing.book_behind:
            self._counters.books_behind += 1
            self._restart(symbol, SyncReason.REST_AHEAD)
        else:
            self._counters.mismatches += 1
            if self._books.has_target(symbol) and self._books.demand_resync(
                symbol, SyncReason.TOP_MISMATCH
            ):
                self._counters.resyncs_demanded += 1

    def _restart(self, symbol: str, reason: SyncReason) -> None:
        """Repair the streams of a watched symbol: resubscribe, or else rebuild its book."""
        if not self._books.has_target(symbol):
            return
        if self._resubscribe is not None and self._resubscribe(symbol):
            self._counters.resubscribes += 1
        elif self._books.demand_resync(symbol, reason):
            self._counters.resyncs_demanded += 1

    def _recovery_allowed(self, symbol: str, now: int) -> bool:
        """True while the symbol has had fewer than the allowance of recoveries in the last hour."""
        times = self._recoveries.get(symbol)
        if times is None:
            times = self._recoveries[symbol] = deque()
        while times and now - times[0] >= RECOVERY_WINDOW_NS:
            times.popleft()
        if len(times) >= self._settings.max_recoveries_per_hour:
            return False
        times.append(now)
        return True
