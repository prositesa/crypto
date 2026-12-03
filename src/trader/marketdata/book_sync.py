"""The book synchroniser: local order books for the watch set, built and kept honest (synchronous).

"Which symbols keep a local order book, how does each get one, and how does the hub know it is still
right?" For every watched symbol and every connection generation that carries its diff depth stream
there is a ``LocalOrderBook`` (``trader_domain.order_book``: the Futures synchronisation rule). This
module owns the life of those books and nothing that needs a clock to wait or a socket to speak:
it is fed the depth events and the ``bookTicker`` rows by the ingest path, told by the connection
supervisor when a link is live, lost or replaced, and asked by the snapshot scheduler (module
``snapshots``) which REST snapshots it wants. Everything here is synchronous and deterministic; the
asyncio shell, the pacing of the REST calls and the make-before-break hook are in ``snapshots``.

Owner document: MARKET_INTELLIGENCE.md MI-Q03 (book integrity) and section 11 rules MD-30 to MD-35;
    research/binance.md section 13 (the order book row) and BX-DC-19; master-prompt.md M§55 (a
    missing order book means no trade) and M§66 (never assume what happened while disconnected);
    the Phase 3 design of 2026-10-10 (decision D2, task T12, chunk A hand-offs H2-F1, H2-F3, H2-F5
    and H2-F6).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

How a book is built (one BUILD per book): events are buffered from the first one that arrives; once
the link is LIVE and at least one event is buffered, or after ``QUIET_SEED_NS`` (5 s) without any
event (a quiet book can be silent for 46 s while healthy), one REST snapshot
(``book.snapshot_limit`` levels) is requested and loaded. The outcome decides: SYNCED or SEEDED
make the book usable; NEEDS_NEW_SNAPSHOT fetches another (bounded by ``MAX_SNAPSHOT_ATTEMPTS`` and
``book.align_deadline_s`` from the first request; the book is UNKNOWN, reason BOOK_SYNCING,
meanwhile); GAP, INVALID or an
exhausted alignment is a failure that the resync policy (module ``resync``) rations. A REST failure
is NOT a book anomaly: the same build waits (jittered by nothing: 1 s doubling to 60 s, so at most
60 requests an hour per symbol) and tries again.

How a book is kept: every depth event goes to the SERVING book; GAP, CROSSED, THIN and INVALID are
its own findings. The hub adds two: the top cross-check (two mismatches with the ``bookTicker``
stream in a row, module ``topcheck``) and NO PROGRESS (twenty events in a row ignored as old on a
synced book, or a seeded book that only ever ignores events for ``book.align_deadline_s``: chunk A
hand-off H2-F3). Two more guard the case where NO event reaches the book at all (hardening finding
H2-1: a diff depth frame the decoder refused left the book SYNCED and wrong until the next event, 46
s on a healthy quiet stream, or forever when every frame was refused): DEPTH_LOST (the ingest path
names the stream of a frame it could not decode, ``on_malformed``) and TICKER_AHEAD (a real-time
``bookTicker`` row of the same connection carried an update id beyond the book's, and the connection
went on delivering for longer than ``data.verify_grace_ms`` without the book reaching it; LIVE
2026-10-10 the depth batch follows its ticker by at most 501 ms). The serving book is withdrawn
(DESYNC) and rebuilt after the wait the policy gives. A rebuild is a second book, the BUILD, fed
with the same events; when it is usable it REPLACES the serving book at once. The same mechanism
refreshes a healthy book PROACTIVELY (hand-off H2-F1): the known depth range of a book erodes with
price drift, and when a censored side holds fewer than twice ``book.min_levels`` levels the hub
builds a new one before the side turns THIN (counted, at most once a minute per book).

Generations: a connection is a generation of its link (the supervisor numbers them). The books of
the ACTIVE generation are the ones the store shows. A rotation builds a STANDBY generation in
parallel, on the replacement connection, and ``commit_generation`` switches the store to it when the
caller (module ``snapshots``) found it ready. A lost link drops all its generations: after any
reconnect the books are rebuilt from scratch (the first event after a subscription carries an
unrelated ``pu``), and that is not charged to the resync allowance.

Not thread safe: one owner, the asyncio loop of the hub. The clock is read only through the
injected ``Clock`` (and the receipt stamps of the frames).
"""

from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Final

from trader.marketdata.ingest import IngestSource
from trader.marketdata.link import LinkFailure
from trader.marketdata.paper_capture import BookOrigin
from trader.marketdata.resync import ResyncPolicy, ResyncSettings, ResyncVerdict
from trader.marketdata.settings import MarketSettings
from trader.marketdata.state import (
    COIN_M_VENUE_TAG,
    USD_M_VENUE_TAG,
    MarketStateStore,
    Receipt,
)
from trader.marketdata.subscriptions import ConnectionKey
from trader.marketdata.topcheck import CheckResult, TopCrossCheck
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.market_models import StreamKind, safe_sample, stream_host_for
from trader_domain.market_ports import (
    BookTopEvent,
    DepthEvent,
    ListingSource,
    MarketRestFault,
    StreamCatalog,
)
from trader_domain.market_quality import (
    MAX_NAME_CHARS,
    TOPCHECK_MISMATCH_LIMIT,
    BookFacts,
    QualityPolicy,
)
from trader_domain.market_source import (
    MarketControlKind,
    _ProducerInvocation,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.order_book import (
    ApplyOutcome,
    BookJoin,
    BookState,
    BookView,
    DepthDelta,
    DepthSnapshot,
    LocalOrderBook,
    SyncOutcome,
)
from trader_domain.venues import InstrumentKey, require_binance_segment

# ---------------------------------------------------------------------------------------------
# Engineering bounds (no document id unless stated)
# ---------------------------------------------------------------------------------------------

QUIET_SEED_NS: Final = 5 * NS_PER_S
"""Phase 3 plan task T12: a book that has seen no event this long after its link went live gets its
snapshot anyway and becomes SEEDED (LIVE 2026-10-10: one depth stream was silent for 46 s while
healthy)."""

MAX_BUFFER_EVENTS: Final = 1000
"""Engineering bound, no document id: depth events a book buffers while it waits for its snapshot.
At the fastest speed (100 ms) that is 100 s of events; a full buffer restarts the build (counted as
an overflow resync) and is the sign of a snapshot that does not come."""

MAX_SNAPSHOT_ATTEMPTS: Final = 5
"""Engineering bound, no document id: snapshots a build may load that turn out to be older than the
buffered events (NEEDS_NEW_SNAPSHOT) before the build is called failed."""

FETCH_BACKOFF_INITIAL_NS: Final = NS_PER_S
"""Engineering bound, no document id: the first wait after a failed snapshot request."""

FETCH_BACKOFF_MAX_NS: Final = 60 * NS_PER_S
"""Engineering bound, no document id: the longest wait after failed snapshot requests; it bounds a
symbol to 60 requests an hour while the REST side is down."""

FETCH_BACKOFF_MAX_EXPONENT: Final = 6
"""Engineering bound, no document id: the backoff stops doubling after this many failures."""

REFUSAL_DEFAULT_WAIT_NS: Final = 30 * NS_PER_S
"""Engineering bound, no document id: the wait after a 429, a 418 or a budget refusal that carries
no ``Retry-After`` (the same default the connection links use)."""

MAX_AHEAD_TICKERS: Final = 4096
"""Engineering bound, no document id: real-time ``bookTicker`` ids kept per book while they are
ahead of it (the OLDEST is the one that matters; a full list takes no newer one). LIVE 2026-10-10
BTCUSDT sent up to 3,834 rows in one second, and a depth batch follows within 0.5 s."""
MAX_CONSECUTIVE_IGNORED: Final = 20
"""Engineering bound, no document id (hand-off H2-F3): events in a row ignored as old on a SYNCED
book before it is called stuck. A duplicate is rare; twenty in a row (about 2 s at 100 ms) means the
exchange's counter went backwards or the book was joined to the wrong id."""

REFRESH_LEVELS_FACTOR: Final = 2
"""Hand-off H2-F1: a censored side with fewer than this many times ``book.min_levels`` levels is
refreshed before it can turn THIN."""

REFRESH_CHECK_NS: Final = NS_PER_S
"""Engineering bound, no document id: a serving book is looked at for erosion at most this often."""

REFRESH_MIN_INTERVAL_NS: Final = 60 * NS_PER_S
"""Engineering bound, no document id: the shortest time between two proactive refreshes of one book
(a refresh costs a snapshot, 20 weight at the default depth)."""

ABANDON_FACTOR: Final = 2
"""Engineering bound, no document id: a snapshot request that has no answer after this many times
``book.align_deadline_s`` is given up (its late answer is discarded)."""

_VENUE_TAGS: Final = {ContractVenue.USD_M: USD_M_VENUE_TAG, ContractVenue.COIN_M: COIN_M_VENUE_TAG}
_BUFFERING: Final = frozenset({BookState.EMPTY, BookState.BUFFERING, BookState.STALE_SNAPSHOT})
_REFUSED_WAITING: Final = frozenset(
    {MarketRestFault.THROTTLED, MarketRestFault.BANNED, MarketRestFault.BUDGET_REFUSED}
)

type LinkFaultSink = Callable[[str, int, tuple[str, ...]], None]
"""Told when many books of one link broke together: ``(link, generation, symbols)``. The caller
ends that connection (``ConnectionSupervisor.restart_link``)."""


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class SyncReason(StrEnum):
    """Why a book was withdrawn or a build failed (a closed vocabulary; counted by reason)."""

    GAP = "GAP"
    """The ``pu`` chain broke, or no event joined the snapshot."""
    CROSSED = "CROSSED"
    """The best bid reached the best ask."""
    THIN = "THIN"
    """A side fell below ``book.min_levels``."""
    INVALID = "INVALID"
    """An event or a snapshot the book refused."""
    TOP_MISMATCH = "TOP_MISMATCH"
    """Two top cross-checks against ``bookTicker`` in a row failed."""
    STUCK = "STUCK"
    """The book ignores every event (hand-off H2-F3)."""
    ALIGN_FAILED = "ALIGN_FAILED"
    """Snapshots kept coming back older than the buffered events, or the deadline passed."""
    REST_AHEAD = "REST_AHEAD"
    """A REST proof is newer than the book (the reconciler, task T13)."""
    DEPTH_LOST = "DEPTH_LOST"
    """A frame of the book's diff depth stream could not be decoded: an event is lost (H2-1)."""
    TICKER_AHEAD = "TICKER_AHEAD"
    """A real-time ``bookTicker`` row stayed ahead of the book past the grace (H2-1)."""
    REQUESTED = "REQUESTED"
    """Somebody outside asked for a resync."""


class BuildPurpose(StrEnum):
    """Why a book is being built."""

    INITIAL = "INITIAL"
    RESYNC = "RESYNC"
    REFRESH = "REFRESH"


class GenerationState(StrEnum):
    """Where a generation of a link is, for the make-before-break hook."""

    GONE = "GONE"
    BUILDING = "BUILDING"
    READY = "READY"


# ---------------------------------------------------------------------------------------------
# What goes in and what comes out
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BookTarget:
    """A symbol that keeps a book, the REST venue it is read from, and the link that carries it."""

    symbol: str
    venue: ContractVenue
    link: str

    def __post_init__(self) -> None:
        """Refuse a name that no stream or REST call could use."""
        symbol, link = self.symbol, self.link
        if (
            type(symbol) is not str
            or not symbol
            or len(symbol) > SYMBOL_MAX_LENGTH
            or not symbol.isprintable()
            or any(char.isspace() for char in symbol)
        ):
            raise ValueError("a book target names a symbol")
        if (
            type(link) is not str
            or not link
            or len(link) > MAX_NAME_CHARS
            or not link.isprintable()
        ):
            raise ValueError("a book target names a link")
        if not isinstance(self.venue, ContractVenue):
            raise TypeError("a book target names a venue")
        # the venue tags of this hub are those of the two Binance hosts (multi-venue task MV0)
        require_binance_segment(self.venue)


def book_targets(
    listings: ListingSource,
    watched: Sequence[str],
    catalog: StreamCatalog,
    settings: MarketSettings,
) -> tuple[BookTarget, ...]:
    """The books to keep for ``watched``: each TRADING symbol with the link that carries its depth.

    The link is the one the subscription plan puts the diff depth stream on (``fstream/public`` for
    USD-M, ``stream.coinm_host`` for COIN-M), found through the same catalog; a symbol that is
    unlisted or not TRADING gets no book (the plan reports it as an issue).
    """
    found: list[BookTarget] = []
    for symbol in dict.fromkeys(watched):
        record = listings.record(symbol)
        if record is None or not record.is_trading:
            continue
        host = stream_host_for(record.venue, settings.coinm_host)
        key = ConnectionKey(host, catalog.route_for(host, StreamKind.DEPTH))
        found.append(BookTarget(symbol=record.symbol, venue=record.venue, link=key.name))
    return tuple(found)


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotRequest:
    """One REST depth snapshot that a build wants. ``ticket`` identifies it for the answer."""

    ticket: int
    symbol: str
    venue: ContractVenue
    limit: int
    link: str
    generation: int
    attempt: int
    issued_mono_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SnapshotOutcome:
    """The answer to a ``SnapshotRequest``: a snapshot, or the fault that prevented it.

    Exactly one of ``snapshot`` and ``fault`` is set. ``retry_after_ns`` is the wait that the REST
    side asked for (zero when it did not); ``elapsed_ns`` is how long the request took.
    """

    snapshot: DepthSnapshot | None
    fault: MarketRestFault | None
    retry_after_ns: int = 0
    elapsed_ns: int = 0
    receipt: Receipt | None = None

    def __post_init__(self) -> None:
        """Refuse an outcome that is both or neither."""
        if (self.snapshot is None) == (self.fault is None):
            raise ValueError("an outcome holds a snapshot or a fault")
        if self.retry_after_ns < 0 or self.elapsed_ns < 0:
            raise ValueError("an outcome holds no negative time")


@dataclass(frozen=True, slots=True, kw_only=True)
class TargetsApplied:
    """What ``set_targets`` changed: symbols that got a book and symbols that lost theirs."""

    added: tuple[str, ...]
    removed: tuple[str, ...]


@dataclass(slots=True)
class SyncCounters:
    """Everything the synchroniser filtered, refused, rebuilt or lost, as plain counts.

    ``desyncs`` is by ``SyncReason`` value. ``snapshot_faults`` is by ``MarketRestFault`` value.
    A copy is handed out by ``BookSynchroniser.counters``.
    """

    depth_events: int = 0
    depth_unwatched: int = 0
    depth_stale_generation: int = 0
    depth_venue_mismatches: int = 0
    depth_dropped_while_withdrawn: int = 0
    events_applied: int = 0
    events_ignored_old: int = 0
    book_tops_checked: int = 0
    desyncs: dict[str, int] = field(default_factory=dict)
    resyncs_scheduled: int = 0
    resyncs_limited: int = 0
    common_cause_events: int = 0
    link_restarts_asked: int = 0
    fault_sink_errors: int = 0
    snapshots_requested: int = 0
    snapshots_loaded: int = 0
    snapshots_stale: int = 0
    snapshots_failed: int = 0
    snapshots_discarded: int = 0
    snapshots_abandoned: int = 0
    snapshot_faults: dict[str, int] = field(default_factory=dict)
    builds_started: int = 0
    builds_completed: int = 0
    builds_failed: int = 0
    build_overflows: int = 0
    fetch_deadline_restarts: int = 0
    proactive_refreshes: int = 0
    refresh_failures: int = 0
    links_lost: int = 0
    generations_committed: int = 0
    generations_discarded: int = 0
    attach_refused: int = 0
    books_restarted: int = 0
    depth_frames_lost: int = 0

    def copy(self) -> "SyncCounters":
        """An independent copy (changing it changes nothing in the synchroniser)."""
        return replace(self, desyncs=dict(self.desyncs), snapshot_faults=dict(self.snapshot_faults))


@dataclass(frozen=True, slots=True, kw_only=True)
class BookHealth:
    """One book at one moment, for ``HubHealth`` and the displays."""

    symbol: str
    link: str
    generation: int
    standby: bool
    state: BookState
    last_update_id: int | None
    buffered_events: int
    building: bool
    verified_age_ms: int | None
    resyncs_in_window: int
    limited_until_mono_ns: int | None
    top_matched: int
    top_mismatched: int
    top_streak: int
    last_anomaly: str | None
    join: BookJoin | None = None
    """How the book was joined to its snapshot (None: no snapshot was loaded yet); for ``market
    book``."""


# ---------------------------------------------------------------------------------------------
# The inside: generations, entries, builds
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Build:
    """A book under construction: its buffer, its snapshot attempts and its timers."""

    book: LocalOrderBook
    purpose: BuildPurpose
    started_ns: int
    quiet_at_ns: int | None
    fetch_after_ns: int
    first_request_ns: int | None = None
    ticket: int | None = None
    ticket_issued_ns: int = 0
    requests: int = 0
    loads: int = 0
    stale_loads: int = 0
    fetch_failures: int = 0
    overflows_seen: int = 0
    snapshot_origin: tuple[DepthSnapshot, Receipt | None] | None = None


class _Generation:
    """The books of one connection (a generation of a link)."""

    __slots__ = (
        "created_ns",
        "entries",
        "fault_reported",
        "last_frame_ns",
        "link",
        "live",
        "number",
        "standby",
    )

    def __init__(self, link: str, number: int, *, standby: bool, created_ns: int) -> None:
        """Create the generation ``number`` of ``link``; it holds no book until entries are made.

        ``last_frame_ns`` is the receipt stamp of the newest depth or ``bookTicker`` frame of the
        connection (its canary included): a ticker ahead of a book is judged against the frames the
        connection went on to deliver, never against a clock that a stalled loop moved on.
        """
        self.link = link
        self.number = number
        self.standby = standby
        self.live = False
        self.created_ns = created_ns
        self.fault_reported = False
        self.last_frame_ns = created_ns
        self.entries: dict[str, _Entry] = {}


class _Entry:
    """One symbol's book in one generation: what serves, what is being built, what is pending."""

    __slots__ = (
        "ahead",
        "build",
        "generation",
        "ignored_streak",
        "last_refresh_check_ns",
        "last_refresh_ns",
        "limited_until_ns",
        "rebuild_at_ns",
        "rebuild_reason",
        "seeded_ignored",
        "seeded_since_ns",
        "serving",
        "serving_origin",
        "source_facts_ns",
        "source_receipt_ns",
        "target",
        "topcheck",
        "verified_ns",
    )

    def __init__(self, generation: _Generation, target: BookTarget) -> None:
        """Create the entry of ``target`` in ``generation``: nothing serves or is built yet."""
        self.generation = generation
        self.target = target
        self.serving: LocalOrderBook | None = None
        self.serving_origin: BookOrigin | None = None
        self.build: _Build | None = None
        self.topcheck: TopCrossCheck | None = None
        self.verified_ns: int | None = None
        self.source_receipt_ns: int | None = None
        self.source_facts_ns: int | None = None
        self.ignored_streak = 0
        self.rebuild_at_ns: int | None = None
        self.rebuild_reason: SyncReason | None = None
        self.limited_until_ns: int | None = None
        self.last_refresh_check_ns = 0
        self.last_refresh_ns: int | None = None
        self.seeded_since_ns: int | None = None
        self.seeded_ignored = 0
        self.ahead: deque[tuple[int, int]] = deque()
        """``(update id, receipt)`` of the real-time tickers ahead of the serving book, oldest
        first."""

    def reported(self) -> LocalOrderBook | None:
        """The book whose state is the state of this symbol: the serving one, else the build."""
        if self.serving is not None:
            return self.serving
        return None if self.build is None else self.build.book


class BookSynchroniser:
    """The local order books of the watch set (see the module docstring).

    ``store`` receives the ACTIVE generation's books (``attach_book``) so that the view and the
    snapshots show them; ``settings`` supplies the ``book.*`` numbers, ``policy`` the grace of the
    top check and the fraction of a common cause. ``fault_sink`` may be set later.
    """

    def __init__(
        self,
        clock: Clock,
        store: MarketStateStore,
        settings: MarketSettings,
        policy: QualityPolicy,
        *,
        fault_sink: LinkFaultSink | None = None,
        depth_stream_of: Callable[[str], str] | None = None,
    ) -> None:
        """Create a synchroniser with no targets; it does nothing until ``set_targets``.

        ``depth_stream_of`` names the diff depth stream of a symbol (the catalog of the hub, at the
        configured speed) so that ``on_malformed`` can tell which book lost an event; without it
        only the ticker guard sees a lost event.
        """
        self._source_operations = _SourceOperations(self)
        self._source_entry: _Entry | None = None
        self._clock = clock
        self._store = store
        self._settings = settings
        self._policy = policy
        self._fault_sink = fault_sink
        self._depth_stream_of = depth_stream_of
        self._depth_symbols: dict[str, str] = {}
        self._resync = ResyncPolicy(
            ResyncSettings(
                max_per_hour=settings.book_max_resyncs_per_hour,
                cooloff_ns=settings.book_resync_cooloff_s * NS_PER_S,
                common_fraction=policy.global_stale_frac,
            )
        )
        self._align_deadline_ns = settings.book_align_deadline_s * NS_PER_S
        self._grace_ns = policy.verify_grace_ms * NS_PER_MS
        self._targets: dict[str, BookTarget] = {}
        self._by_link: dict[str, dict[str, BookTarget]] = {}
        self._generations: dict[tuple[str, int], _Generation] = {}
        self._active: dict[str, int] = {}
        self._tickets: dict[int, _Entry] = {}
        self._next_ticket = 1
        self._counters = SyncCounters()

    # -- wiring -------------------------------------------------------------------------------

    def set_fault_sink(self, sink: LinkFaultSink | None) -> None:
        """Choose who is told when many books of one link broke together; None: nobody."""
        self._fault_sink = sink

    def book_origin(self, key: InstrumentKey, book: BookView) -> BookOrigin | None:
        """Original reception and active visibility of this serving coordinate.

        Legacy or buffered builds without an exact source join remain unknown.
        Equal copied views retain the same coordinate. No quality or financial
        permission is granted by this read-only metadata.
        """
        entry = self._active_entry(key.symbol)
        if (
            entry is None
            or key.segment != entry.target.venue
            or entry.serving is None
            or not entry.serving.is_usable
            or book.symbol != key.symbol
            or book.version != entry.serving.version
            or book.last_update_id != entry.serving.last_update_id
        ):
            return None
        return entry.serving_origin

    def _book_origin(
        self,
        entry: _Entry,
        book: LocalOrderBook,
        original: DepthDelta | DepthSnapshot,
        receipt: Receipt | None,
    ) -> BookOrigin | None:
        if book.last_update_id is None:
            return None
        return BookOrigin(
            key=InstrumentKey(entry.target.venue, entry.target.symbol),
            book_version=book.version,
            last_update_id=book.last_update_id,
            receipt=receipt,
            serving_visible_at_mono_ns=None,
            connection=entry.generation.link if isinstance(original, DepthDelta) else None,
            generation=entry.generation.number if isinstance(original, DepthDelta) else None,
            original=original,
        )

    @property
    def resync_policy(self) -> ResyncPolicy:
        """The policy that rations the rebuilds (for the displays and the tests)."""
        return self._resync

    @property
    def counters(self) -> SyncCounters:
        """A copy of the counters."""
        return self._counters.copy()

    def set_targets(self, targets: Iterable[BookTarget]) -> TargetsApplied:
        """Replace the set of symbols that keep a book.

        A symbol that is no longer wanted (or moved to another link) loses its books in every
        generation and is detached from the store; a new one gets a book in every generation of its
        link that exists.

        Raises:
            ValueError: more targets than ``book.max_symbols``, or one symbol twice.
        """
        wanted = list(targets)
        if len({item.symbol for item in wanted}) != len(wanted):
            raise ValueError("a symbol is a book target once")
        if len(wanted) > self._settings.book_max_symbols:
            raise ValueError("more book targets than book.max_symbols")
        fresh = {item.symbol: item for item in wanted}
        removed = sorted(
            symbol
            for symbol, old in self._targets.items()
            if symbol not in fresh or fresh[symbol] != old
        )
        for symbol in removed:
            self._remove_symbol(symbol)
        added = sorted(symbol for symbol in fresh if symbol not in self._targets)
        self._targets = fresh
        self._by_link = {}
        for item in wanted:
            self._by_link.setdefault(item.link, {})[item.symbol] = item
        self._depth_symbols = self._depth_names(wanted)
        now = self._clock.monotonic_ns()
        for symbol in added:
            item = fresh[symbol]
            for generation in self._generations_of(item.link):
                self._make_entry(generation, item, now)
        return TargetsApplied(added=tuple(added), removed=tuple(removed))

    def _depth_names(self, targets: Sequence[BookTarget]) -> dict[str, str]:
        """The diff depth stream name of every target, to the symbol (empty without a namer)."""
        namer = self._depth_stream_of
        if namer is None:
            return {}
        names: dict[str, str] = {}
        for item in targets:
            try:
                names[namer(item.symbol)] = item.symbol
            except ValueError:  # a name no stream can carry: the ticker guard still watches it
                continue
        return names

    def _remove_symbol(self, symbol: str) -> None:
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (symbol,),
            "BookSynchroniser._remove_symbol",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            for generation in self._generations.values():
                entry = generation.entries.pop(symbol, None)
                if entry is not None and entry.build is not None and entry.build.ticket is not None:
                    self._tickets.pop(entry.build.ticket, None)
            self._targets.pop(symbol, None)
            self._resync.forget(symbol)
            self._store.detach_book(symbol)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def has_target(self, symbol: str) -> bool:
        """True when ``symbol`` keeps (or is to keep) a local book."""
        return symbol in self._targets

    @property
    def targets(self) -> tuple[BookTarget, ...]:
        """The symbols that keep a book, in the order they were given."""
        return tuple(self._targets.values())

    # -- generations --------------------------------------------------------------------------

    def _generations_of(self, link: str) -> list[_Generation]:
        return [item for (name, _), item in self._generations.items() if name == link]

    def _admit(self, link: str, number: int, now: int) -> _Generation | None:
        """The generation ``number`` of ``link``, created if it is new; None when it cannot be one.

        A link without targets has no books; a number below the active one is a connection that
        was already replaced. The first generation of a link is the active one; a higher number
        while another is active is the STANDBY of a rotation.
        """
        existing = self._generations.get((link, number))
        if existing is not None:
            return existing
        targets = self._by_link.get(link)
        if not targets:
            return None
        active = self._active.get(link)
        if active is not None and number < active:
            return None
        generation = _Generation(link, number, standby=active is not None, created_ns=now)
        self._generations[(link, number)] = generation
        if active is None:
            self._active[link] = number
        for target in targets.values():
            self._make_entry(generation, target, now)
        return generation

    def _make_entry(self, generation: _Generation, target: BookTarget, now: int) -> None:
        entry = _Entry(generation, target)
        generation.entries[target.symbol] = entry
        self._start_build(entry, BuildPurpose.INITIAL, now)

    def _drop_link(self, link: str) -> None:
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            ("*",),
            "BookSynchroniser._drop_link",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            for key in [key for key in self._generations if key[0] == link]:
                self._drop_generation(self._generations.pop(key))
            self._active.pop(link, None)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _drop_generation(self, generation: _Generation) -> None:
        for entry in generation.entries.values():
            if entry.build is not None and entry.build.ticket is not None:
                self._tickets.pop(entry.build.ticket, None)
        generation.entries.clear()

    def link_live(self, link: str, generation: int) -> None:
        """The subscription of ``link`` was listed in full: its books may ask for snapshots."""
        now = self._clock.monotonic_ns()
        active = self._active.get(link)
        if active is not None and active < generation:
            self._drop_link(link)  # a reconnect that was never reported lost: start again
        found = self._admit(link, generation, now)
        if found is None:
            return
        found.live = True
        for entry in found.entries.values():
            build = entry.build
            if build is not None and build.quiet_at_ns is None:
                build.quiet_at_ns = now + QUIET_SEED_NS

    def link_lost(self, link: str, generation: int, failure: LinkFailure) -> None:
        """The link failed: its books are gone, rebuilt from scratch on the next connection."""
        del generation, failure
        self._counters.links_lost += 1
        self._drop_link(link)

    def link_stopped(self, link: str) -> None:
        """The link was stopped on purpose: its books are dropped."""
        self._drop_link(link)

    def begin_generation(self, link: str, generation: int) -> GenerationState:
        """The replacement connection is live and delivering: build its books in parallel."""
        now = self._clock.monotonic_ns()
        if not self._by_link.get(link):
            return GenerationState.READY
        found = self._admit(link, generation, now)
        if found is None:
            return GenerationState.GONE
        if not found.live:
            found.live = True
            for entry in found.entries.values():
                if entry.build is not None and entry.build.quiet_at_ns is None:
                    entry.build.quiet_at_ns = now + QUIET_SEED_NS
        return self.generation_state(link, generation)

    def generation_state(self, link: str, generation: int) -> GenerationState:
        """READY when every book of the generation is usable, BUILDING while some is not."""
        if not self._by_link.get(link):
            return GenerationState.READY
        found = self._generations.get((link, generation))
        if found is None:
            return GenerationState.GONE
        usable = all(
            entry.serving is not None and entry.serving.is_usable
            for entry in found.entries.values()
        )
        return GenerationState.READY if usable else GenerationState.BUILDING

    def commit_generation(self, link: str, generation: int) -> bool:
        """Make ``generation`` the active one: the store shows its books, the old are dropped."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            ("*",),
            "BookSynchroniser.commit_generation",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            found = self._generations.get((link, generation))
            if found is None:
                return not self._by_link.get(link)
            found.standby = False
            found.live = True
            self._active[link] = generation
            for entry in found.entries.values():
                book = entry.reported()
                if book is not None:
                    self._attach(entry.target, book)
                    if entry.serving_origin is not None and entry.serving is book:
                        entry.serving_origin = replace(
                            entry.serving_origin,
                            serving_visible_at_mono_ns=self._clock.monotonic_ns(),
                        )
            for key in [
                key for key in self._generations if key[0] == link and key[1] != generation
            ]:
                self._drop_generation(self._generations.pop(key))
            self._counters.generations_committed += 1
            return True  # noqa: TRY300 - return remains inside the producer failure fence
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def discard_generation(self, link: str, generation: int) -> bool:
        """Drop a standby generation that will not be used (the rotation was given up)."""
        found = self._generations.get((link, generation))
        if found is None or self._active.get(link) == generation:
            return False
        self._drop_generation(self._generations.pop((link, generation)))
        self._counters.generations_discarded += 1
        return True

    # -- the store ----------------------------------------------------------------------------

    def _attach(self, target: BookTarget, book: LocalOrderBook) -> None:
        if self._store.record(target.symbol) is None:
            self._counters.attach_refused += 1
            return
        self._store.attach_book(target.symbol, book, target.link)

    def _refresh_store(self, entry: _Entry) -> None:
        if not entry.generation.standby:
            self._store.refresh_book(entry.target.symbol)

    # -- builds -------------------------------------------------------------------------------

    def _start_build(self, entry: _Entry, purpose: BuildPurpose, now: int) -> None:
        generation = entry.generation
        book = LocalOrderBook(
            entry.target.symbol, MAX_BUFFER_EVENTS, self._settings.book_min_levels
        )
        entry.build = _Build(
            book=book,
            purpose=purpose,
            started_ns=now,
            quiet_at_ns=now + QUIET_SEED_NS if generation.live else None,
            fetch_after_ns=now,
        )
        self._counters.builds_started += 1
        if entry.serving is None and not generation.standby:
            self._attach(entry.target, book)

    def _complete_source_entry(
        self, invocation: _ProducerInvocation, entry: _Entry, now: int
    ) -> None:
        entry.source_receipt_ns = now
        entry.source_facts_ns = now
        if self._active_entry(entry.target.symbol) is not entry:
            return
        previous = self._source_entry
        self._source_entry = entry
        try:
            self._source_operations._complete(invocation)  # noqa: SLF001 - fixed native producer/controller private protocol
        finally:
            self._source_entry = previous

    def _finish_build(self, entry: _Entry, now: int) -> None:
        """The build is usable: it becomes the serving book."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (entry.target.symbol,),
            "BookSynchroniser._finish_build",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            build = entry.build
            if build is None:
                return
            entry.build = None
            entry.serving = build.book
            snapshot_origin = build.snapshot_origin
            entry.serving_origin = (
                self._book_origin(entry, build.book, *snapshot_origin)
                if snapshot_origin is not None
                and snapshot_origin[0].last_update_id == build.book.last_update_id
                else None
            )
            entry.ahead.clear()
            entry.topcheck = TopCrossCheck(self._grace_ns)
            entry.verified_ns = now
            entry.ignored_streak = 0
            entry.rebuild_at_ns = None
            entry.rebuild_reason = None
            entry.limited_until_ns = None
            entry.seeded_since_ns = now if build.book.state is BookState.SEEDED else None
            entry.seeded_ignored = 0
            entry.last_refresh_check_ns = now  # the first look at erosion is a check interval away
            self._counters.builds_completed += 1
            if build.purpose is BuildPurpose.REFRESH:
                self._counters.proactive_refreshes += 1
                entry.last_refresh_ns = now
            if not entry.generation.standby:
                self._attach(entry.target, build.book)
                self._refresh_store(entry)
                if entry.serving_origin is not None:
                    entry.serving_origin = replace(
                        entry.serving_origin,
                        serving_visible_at_mono_ns=self._clock.monotonic_ns(),
                    )
            self._complete_source_entry(source_operation, entry, now)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _build_failed(self, entry: _Entry, reason: SyncReason, now: int) -> None:
        """The build cannot join its snapshot: drop it; a failed build counts as an anomaly."""
        build = entry.build
        if build is None:
            return
        if build.ticket is not None:
            self._tickets.pop(build.ticket, None)
        entry.build = None
        self._counters.builds_failed += 1
        serving = entry.serving
        if build.purpose is BuildPurpose.REFRESH and serving is not None and serving.is_usable:
            self._counters.refresh_failures += 1
            entry.last_refresh_ns = now
            return
        if serving is None:
            build.book.mark_desync(f"build failed: {reason.value}")
            entry.serving = build.book
            entry.topcheck = None
            self._refresh_store(entry)
        self._count_desync(reason)
        self._schedule_rebuild(entry, reason, now)

    def _count_desync(self, reason: SyncReason) -> None:
        desyncs = self._counters.desyncs
        desyncs[reason.value] = desyncs.get(reason.value, 0) + 1

    def _schedule_rebuild(self, entry: _Entry, reason: SyncReason, now: int) -> None:
        """Ask the policy when the book of ``entry`` may be rebuilt, and act on the answer."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (entry.target.symbol,),
            "BookSynchroniser._schedule_rebuild",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            generation = entry.generation
            decision = self._resync.request(
                entry.target.symbol,
                generation.link,
                now,
                len(self._by_link.get(generation.link, {})),
            )
            entry.rebuild_reason = reason
            if decision.common_cause:
                self._report_common_cause(generation, decision.common_symbols)
            if decision.verdict is ResyncVerdict.LIMITED:
                self._counters.resyncs_limited += 1
                entry.limited_until_ns = decision.start_at_ns
                entry.rebuild_at_ns = decision.start_at_ns
                if entry.build is not None:
                    if entry.build.ticket is not None:
                        self._tickets.pop(entry.build.ticket, None)
                    entry.build = None
                if entry.serving is not None:
                    entry.serving.mark_resync_limited()
                    self._refresh_store(entry)
                return
            self._counters.resyncs_scheduled += 1
            self._store.note_resync(entry.target.symbol)
            if entry.build is not None:
                entry.rebuild_at_ns = None
            elif decision.start_at_ns <= now:
                entry.rebuild_at_ns = None
                self._start_build(
                    entry, BuildPurpose.RESYNC, now
                )  # repaired at once: lose no event
            else:
                entry.rebuild_at_ns = decision.start_at_ns
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _report_common_cause(self, generation: _Generation, symbols: tuple[str, ...]) -> None:
        if generation.fault_reported:
            return
        generation.fault_reported = True
        self._counters.common_cause_events += 1
        sink = self._fault_sink
        if sink is None:
            return
        self._counters.link_restarts_asked += 1
        try:
            sink(generation.link, generation.number, symbols)
        except Exception:  # noqa: BLE001 - the sink is another task's code; counted, never fatal
            self._counters.fault_sink_errors += 1

    def _pull_book(self, entry: _Entry, reason: SyncReason, now: int) -> None:
        """The serving book is wrong (or says so): take it out of use and plan its rebuild."""
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (entry.target.symbol,),
            "BookSynchroniser._pull_book",
            control=MarketControlKind.BOOK_UNAVAILABLE,
        )
        try:
            serving = entry.serving
            if serving is None:
                return
            if serving.is_usable:
                serving.mark_desync(f"withdrawn: {reason.value}")
            entry.topcheck = None
            entry.ahead.clear()
            self._count_desync(reason)
            self._refresh_store(entry)
            self._schedule_rebuild(entry, reason, now)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    # -- the event path -----------------------------------------------------------------------

    def on_depth(self, event: DepthEvent, receipt: Receipt, source: IngestSource) -> None:
        """One diff depth event of a connection: to its book, whichever state the book is in.

        This is the ``DepthSink`` of the ingest path: O(1) per event, never blocks.
        """
        counters = self._counters
        counters.depth_events += 1
        now = receipt.mono_ns
        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            generation = self._admit(source.name, source.generation, now)
            if generation is None:
                counters.depth_stale_generation += 1
                return
        generation.last_frame_ns = max(generation.last_frame_ns, now)
        delta = event.delta
        entry = generation.entries.get(delta.symbol)
        if entry is None:
            counters.depth_unwatched += 1
            return
        if event.venue_tag is not None and event.venue_tag != _VENUE_TAGS[entry.target.venue]:
            counters.depth_venue_mismatches += 1
            return
        serving = entry.serving
        if serving is not None:
            if serving.is_usable:
                self._apply_serving(entry, serving, delta, now, receipt=receipt)
            elif entry.build is None:
                counters.depth_dropped_while_withdrawn += 1  # no rebuild is buffering it yet
        build = entry.build
        if build is not None:
            self._feed_build(entry, build, delta, now)

    def _apply_serving(
        self,
        entry: _Entry,
        serving: LocalOrderBook,
        delta: DepthDelta,
        now: int,
        *,
        receipt: Receipt | None = None,
    ) -> None:
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.BOOK,
            (entry.target.symbol,),
            "BookSynchroniser._apply_serving",
        )
        try:
            counters = self._counters
            outcome = serving.apply(delta)
            if outcome is ApplyOutcome.APPLIED:
                counters.events_applied += 1
                entry.ignored_streak = 0
                entry.seeded_since_ns = None
                _settle_ahead(entry.ahead, serving.last_update_id)
                top = serving.top()
                if entry.topcheck is not None and top is not None:
                    entry.topcheck.record_book(delta.last_id, top, now)
                self._refresh_store(entry)
                entry.serving_origin = self._book_origin(entry, serving, delta, receipt)
                if entry.serving_origin is not None and not entry.generation.standby:
                    entry.serving_origin = replace(
                        entry.serving_origin,
                        serving_visible_at_mono_ns=self._clock.monotonic_ns(),
                    )
                self._complete_source_entry(source_operation, entry, now)
            elif outcome is ApplyOutcome.IGNORED_OLD:
                counters.events_ignored_old += 1
                entry.ignored_streak += 1
                if serving.state is BookState.SEEDED:
                    entry.seeded_ignored += 1
                elif entry.ignored_streak >= MAX_CONSECUTIVE_IGNORED:
                    self._pull_book(entry, SyncReason.STUCK, now)
            else:
                self._pull_after(entry, outcome, now)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _pull_after(self, entry: _Entry, outcome: ApplyOutcome, now: int) -> None:
        """The book moved itself to DESYNC (GAP, CROSSED, THIN, INVALID): plan the rebuild."""
        reasons = {
            ApplyOutcome.GAP: SyncReason.GAP,
            ApplyOutcome.CROSSED: SyncReason.CROSSED,
            ApplyOutcome.THIN: SyncReason.THIN,
        }
        entry.topcheck = None
        self._count_desync(reasons.get(outcome, SyncReason.INVALID))
        self._refresh_store(entry)
        self._schedule_rebuild(entry, reasons.get(outcome, SyncReason.INVALID), now)

    def _feed_build(self, entry: _Entry, build: _Build, delta: DepthDelta, now: int) -> None:
        book = build.book
        if book.state not in _BUFFERING:
            return
        before = book.state
        after = book.buffer(delta)
        if after is BookState.DESYNC:
            overflows = book.counters.buffer_overflows
            if overflows > build.overflows_seen:
                self._restart_build_after_overflow(entry, build, now)
            else:
                self._build_failed(entry, SyncReason.INVALID, now)
        elif after is not before and entry.serving is None:
            self._refresh_store(entry)

    def _restart_build_after_overflow(self, entry: _Entry, build: _Build, now: int) -> None:
        """The buffer filled before a snapshot arrived: start the same build again (counted)."""
        self._counters.build_overflows += 1
        self._store.note_overflow_resync(entry.target.symbol)
        if build.ticket is not None:
            self._tickets.pop(build.ticket, None)
        book = LocalOrderBook(
            entry.target.symbol, MAX_BUFFER_EVENTS, self._settings.book_min_levels
        )
        entry.build = replace(
            build,
            book=book,
            ticket=None,
            first_request_ns=None,
            loads=0,
            stale_loads=0,
            overflows_seen=0,
            snapshot_origin=None,
            fetch_after_ns=now + self._fetch_backoff(build.fetch_failures + 1),
        )
        if entry.serving is None:
            self._attach(entry.target, book)

    def on_book_top(self, event: BookTopEvent, receipt: Receipt, source: IngestSource) -> None:
        """One ``bookTicker`` row: it checks the top of the book at the same update id.

        This is the ``BookTopSink`` of the ingest path. Rows of the throttled all-symbol stream
        prove nothing about ordering and are ignored (they only show that the connection
        delivers); so are rows of a connection that has no book for the symbol. A real-time row
        whose update id is beyond the book's is remembered until the book reaches it (the ticker
        guard of ``_watch_serving``).
        """
        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            return
        now = receipt.mono_ns
        generation.last_frame_ns = max(generation.last_frame_ns, now)
        if event.stream in source.throttled:
            return
        entry = generation.entries.get(event.top.symbol)
        if entry is None:
            return
        tag = event.top.venue_tag
        if tag is not None and tag != _VENUE_TAGS[entry.target.venue]:
            return
        _note_ahead(entry, event.top.update_id, now)
        if entry.topcheck is None:
            return
        results = entry.topcheck.record_ticker(event.top, now)
        if not results:
            return
        self._counters.book_tops_checked += len(results)
        if CheckResult.MATCH in results and entry.topcheck.streak == 0:
            entry.verified_ns = now
        if entry.topcheck.streak >= TOPCHECK_MISMATCH_LIMIT:
            self._pull_book(entry, SyncReason.TOP_MISMATCH, now)

    # -- time: what is due --------------------------------------------------------------------

    def poll(self, now_mono_ns: int) -> tuple[SnapshotRequest, ...]:
        """Do what time requires and return the snapshots that are due now.

        Per book: expire the unresolved top checks, start a rebuild whose wait is over, look for a
        stuck seeded book and for erosion (a proactive refresh), give up requests that were never
        answered, restart a build whose deadline passed, and issue the request of a build that is
        ready (its link is live and it holds an event, or it has waited ``QUIET_SEED_NS``).
        """
        requests: list[SnapshotRequest] = []
        for generation in tuple(self._generations.values()):
            for entry in tuple(generation.entries.values()):
                self._tick(entry, now_mono_ns, requests)
        return tuple(requests)

    def _tick(self, entry: _Entry, now: int, requests: list[SnapshotRequest]) -> None:
        if entry.topcheck is not None:
            entry.topcheck.expire(now)
        self._start_due_rebuild(entry, now)
        self._watch_serving(entry, now)
        build = entry.build
        if build is None:
            return
        self._watch_build(entry, build, now)
        build = entry.build
        if build is None or build.ticket is not None:
            return
        generation = entry.generation
        if not generation.live or now < build.fetch_after_ns:
            return
        ready = build.book.buffered_events > 0 or (
            build.quiet_at_ns is not None and now >= build.quiet_at_ns
        )
        if ready:
            requests.append(self._issue(entry, build, now))

    def _issue(self, entry: _Entry, build: _Build, now: int) -> SnapshotRequest:
        ticket = self._next_ticket
        self._next_ticket += 1
        build.ticket = ticket
        build.ticket_issued_ns = now
        build.requests += 1
        if build.first_request_ns is None:
            build.first_request_ns = now
        self._tickets[ticket] = entry
        self._counters.snapshots_requested += 1
        return SnapshotRequest(
            ticket=ticket,
            symbol=entry.target.symbol,
            venue=entry.target.venue,
            limit=self._settings.book_snapshot_limit,
            link=entry.generation.link,
            generation=entry.generation.number,
            attempt=build.requests,
            issued_mono_ns=now,
        )

    def _start_due_rebuild(self, entry: _Entry, now: int) -> None:
        due = entry.rebuild_at_ns
        if due is None or entry.build is not None or now < due:
            return
        if entry.limited_until_ns is not None:
            entry.limited_until_ns = None
            self._schedule_rebuild(entry, entry.rebuild_reason or SyncReason.REQUESTED, now)
            due = entry.rebuild_at_ns
            if due is None or now < due or entry.build is not None:
                return
        entry.rebuild_at_ns = None
        self._start_build(entry, BuildPurpose.RESYNC, now)

    def _watch_serving(self, entry: _Entry, now: int) -> None:
        serving = entry.serving
        if serving is None or not serving.is_usable:
            return
        ahead = entry.ahead
        if ahead and entry.generation.last_frame_ns - ahead[0][1] > self._grace_ns:
            self._pull_book(entry, SyncReason.TICKER_AHEAD, now)
            return
        if (
            serving.state is BookState.SEEDED
            and entry.seeded_since_ns is not None
            and entry.seeded_ignored > 0
            and now - entry.seeded_since_ns > self._align_deadline_ns
        ):
            self._pull_book(entry, SyncReason.STUCK, now)
            return
        if (
            entry.build is None
            and entry.rebuild_at_ns is None
            and now - entry.last_refresh_check_ns >= REFRESH_CHECK_NS
        ):
            entry.last_refresh_check_ns = now
            if self._erosion_due(entry, serving, now):
                self._start_build(entry, BuildPurpose.REFRESH, now)

    def _erosion_due(self, entry: _Entry, serving: LocalOrderBook, now: int) -> bool:
        """True when a censored side holds so few levels that THIN is near (hand-off H2-F1)."""
        last = entry.last_refresh_ns
        if last is not None and now - last < REFRESH_MIN_INTERVAL_NS:
            return False
        need = REFRESH_LEVELS_FACTOR * self._settings.book_min_levels
        view = serving.view(need)
        if view is None:
            return False
        return (len(view.bids) < need and not view.complete_bid) or (
            len(view.asks) < need and not view.complete_ask
        )

    def _watch_build(self, entry: _Entry, build: _Build, now: int) -> None:
        if build.ticket is not None:
            if now - build.ticket_issued_ns > ABANDON_FACTOR * self._align_deadline_ns:
                self._tickets.pop(build.ticket, None)
                build.ticket = None
                build.fetch_failures += 1
                build.fetch_after_ns = now + self._fetch_backoff(build.fetch_failures)
                self._counters.snapshots_abandoned += 1
            return
        first = build.first_request_ns
        if first is None or now - first <= self._align_deadline_ns:
            return
        if build.loads == 0:
            build.first_request_ns = None
            self._counters.fetch_deadline_restarts += 1
        else:
            self._build_failed(entry, SyncReason.ALIGN_FAILED, now)

    @staticmethod
    def _fetch_backoff(failures: int) -> int:
        """1 s doubling per failure, up to ``FETCH_BACKOFF_MAX_NS`` (no jitter: one requester)."""
        exponent = min(max(failures - 1, 0), FETCH_BACKOFF_MAX_EXPONENT)
        return min(FETCH_BACKOFF_MAX_NS, FETCH_BACKOFF_INITIAL_NS << exponent)

    # -- the answers --------------------------------------------------------------------------

    def is_wanted(self, request: SnapshotRequest) -> bool:
        """True while the build that asked for ``request`` still waits for it."""
        entry = self._tickets.get(request.ticket)
        return (
            entry is not None and entry.build is not None and entry.build.ticket == request.ticket
        )

    def snapshot_arrived(self, request: SnapshotRequest, outcome: SnapshotOutcome) -> None:
        """The answer to a request: load the snapshot, or note the fault and wait."""
        entry = self._tickets.pop(request.ticket, None)
        build = None if entry is None else entry.build
        if entry is None or build is None or build.ticket != request.ticket:
            self._counters.snapshots_discarded += 1
            return
        build.ticket = None
        now = self._clock.monotonic_ns()
        snapshot = outcome.snapshot
        if snapshot is None:
            self._snapshot_failed(build, outcome, now)
            return
        if snapshot.requested_limit is None:
            snapshot = replace(snapshot, requested_limit=request.limit)
        build.loads += 1
        self._counters.snapshots_loaded += 1
        build.snapshot_origin = (snapshot, outcome.receipt)
        result = build.book.load_snapshot(snapshot)
        if result in (SyncOutcome.SYNCED, SyncOutcome.SEEDED):
            self._finish_build(entry, now)
        elif result is SyncOutcome.NEEDS_NEW_SNAPSHOT:
            build.stale_loads += 1
            self._counters.snapshots_stale += 1
            if build.stale_loads >= MAX_SNAPSHOT_ATTEMPTS:
                self._build_failed(entry, SyncReason.ALIGN_FAILED, now)
            else:
                build.fetch_after_ns = now
        elif result is SyncOutcome.GAP:
            self._build_failed(entry, SyncReason.GAP, now)
        else:
            self._build_failed(entry, SyncReason.INVALID, now)
        if entry.build is None:
            self._refresh_store(entry)

    def _snapshot_failed(self, build: _Build, outcome: SnapshotOutcome, now: int) -> None:
        """A request produced no snapshot: wait, then ask again. The book is not at fault."""
        counters = self._counters
        counters.snapshots_failed += 1
        fault = outcome.fault
        if fault is not None:
            counters.snapshot_faults[fault.value] = counters.snapshot_faults.get(fault.value, 0) + 1
        build.fetch_failures += 1
        wait = self._fetch_backoff(build.fetch_failures)
        if fault in _REFUSED_WAITING:
            wait = max(wait, outcome.retry_after_ns or REFUSAL_DEFAULT_WAIT_NS)
        build.fetch_after_ns = now + wait

    # -- outside demands ----------------------------------------------------------------------

    def on_sink_failure(self, kind: str, symbol: str) -> None:
        """A depth or book top sink raised for ``symbol``: withdraw its book (concurrency F6).

        The link is not ended for a bug in this code; the book it touched may be half applied, so
        it is rebuilt from a snapshot like any other book that the chain check does not trust.
        """
        del kind  # the same repair for both: the book is no longer known to be right
        self.demand_resync(symbol, SyncReason.INVALID)

    def on_malformed(self, stream: str, receipt: Receipt, source: IngestSource) -> None:
        """A frame of ``stream`` on a connection could not be decoded (the ``MalformedSink``).

        When it is the diff depth stream of a book of that connection, an event of the book is
        LOST: the serving book is withdrawn (DEPTH_LOST) and rebuilt like any other book the chain
        no longer proves (hardening finding H2-1). Other streams change nothing here.
        """
        symbol = self._depth_symbols.get(stream)
        if symbol is None:
            return
        generation = self._generations.get((source.name, source.generation))
        if generation is None:
            return
        entry = generation.entries.get(symbol)
        if entry is None:
            return
        self._counters.depth_frames_lost += 1
        serving = entry.serving
        if serving is not None and serving.is_usable:
            self._pull_book(entry, SyncReason.DEPTH_LOST, receipt.mono_ns)

    def demand_resync(self, symbol: str, reason: SyncReason) -> bool:
        """Withdraw and rebuild the book of ``symbol`` (the reconciler found it behind, task T13).

        Returns False when the symbol keeps no book here or its book is not in use (a book that
        is already being rebuilt needs no second request).
        """
        entry = self._active_entry(symbol)
        if entry is None or entry.serving is None or not entry.serving.is_usable:
            return False
        self._pull_book(entry, reason, self._clock.monotonic_ns())
        return True

    def note_verified(self, symbol: str, now_mono_ns: int) -> bool:
        """A REST proof agrees with the book of ``symbol``: it is verified now.

        Returns False when the symbol has no usable book.
        """
        entry = self._active_entry(symbol)
        if entry is None or entry.serving is None or not entry.serving.is_usable:
            return False
        entry.verified_ns = now_mono_ns
        entry.source_facts_ns = now_mono_ns
        return True

    def restart_books(self) -> int:
        """Throw every book away and build them all again from scratch (not charged as resyncs).

        For ``invalidate_all`` (a resume from sleep, a clock step): nothing the books held can be
        trusted. Returns the number of books restarted.
        """
        now = self._clock.monotonic_ns()
        restarted = 0
        for generation in self._generations.values():
            for entry in generation.entries.values():
                if entry.build is not None and entry.build.ticket is not None:
                    self._tickets.pop(entry.build.ticket, None)
                if entry.serving is not None and entry.serving.is_usable:
                    entry.serving.mark_desync("restarted: invalidate_all")
                entry.serving = None
                entry.build = None
                entry.topcheck = None
                entry.verified_ns = None
                entry.rebuild_at_ns = None
                entry.limited_until_ns = None
                self._start_build(entry, BuildPurpose.INITIAL, now)
                restarted += 1
        self._counters.books_restarted += restarted
        return restarted

    # -- reading ------------------------------------------------------------------------------

    def _active_entry(self, symbol: str) -> _Entry | None:
        target = self._targets.get(symbol)
        if target is None:
            return None
        number = self._active.get(target.link)
        if number is None:
            return None
        generation = self._generations.get((target.link, number))
        return None if generation is None else generation.entries.get(symbol)

    def facts(self, symbol: str, now_mono_ns: int) -> BookFacts | None:
        """What ``evaluate_book`` reads for ``symbol``; None when it keeps no book."""
        if symbol not in self._targets:
            return None
        entry = self._active_entry(symbol)
        book = None if entry is None else entry.reported()
        return BookFacts(
            state=BookState.EMPTY if book is None else book.state,
            last_verified_mono_ns=None if entry is None else entry.verified_ns,
            top_mismatch_streak=0
            if entry is None or entry.topcheck is None
            else entry.topcheck.streak,
            resyncs_in_window=self._resync.in_window(symbol, now_mono_ns),
        )

    def health(self, now_mono_ns: int) -> tuple[BookHealth, ...]:
        """One row per book of every generation, sorted by symbol then generation."""
        rows: list[BookHealth] = []
        for generation in self._generations.values():
            for symbol, entry in generation.entries.items():
                book = entry.reported()
                topcheck = entry.topcheck
                counters = None if topcheck is None else topcheck.counters
                verified = entry.verified_ns
                rows.append(
                    BookHealth(
                        symbol=symbol,
                        link=generation.link,
                        generation=generation.number,
                        standby=generation.standby,
                        state=BookState.EMPTY if book is None else book.state,
                        last_update_id=None if book is None else book.last_update_id,
                        buffered_events=0 if book is None else book.buffered_events,
                        building=entry.build is not None,
                        verified_age_ms=None
                        if verified is None
                        else max(0, now_mono_ns - verified) // NS_PER_MS,
                        resyncs_in_window=self._resync.in_window(symbol, now_mono_ns),
                        limited_until_mono_ns=self._resync.limited_until(symbol, now_mono_ns),
                        top_matched=0 if counters is None else counters.matched,
                        top_mismatched=0 if counters is None else counters.mismatched,
                        top_streak=0 if topcheck is None else topcheck.streak,
                        last_anomaly=None if book is None else _anomaly_text(book),
                        join=None if book is None else book.last_join,
                    )
                )
        return tuple(sorted(rows, key=lambda row: (row.symbol, row.generation)))

    def book_states(self) -> Mapping[str, BookState]:
        """The state of the book of every watched symbol in its active generation."""
        found: dict[str, BookState] = {}
        for symbol in self._targets:
            entry = self._active_entry(symbol)
            book = None if entry is None else entry.reported()
            found[symbol] = BookState.EMPTY if book is None else book.state
        return found


def _note_ahead(entry: _Entry, update_id: int, now: int) -> None:
    """Remember a real-time ticker whose update id the serving book has not reached yet."""
    serving = entry.serving
    if serving is None or not serving.is_usable:
        return
    book_id = serving.last_update_id
    ahead = entry.ahead
    if book_id is None or update_id <= book_id or (ahead and update_id <= ahead[-1][0]):
        return
    if len(ahead) < MAX_AHEAD_TICKERS:
        ahead.append((update_id, now))


def _settle_ahead(ahead: deque[tuple[int, int]], book_id: int | None) -> None:
    """Forget the tickers the book has now reached."""
    if book_id is None:
        return
    while ahead and ahead[0][0] <= book_id:
        ahead.popleft()


def _anomaly_text(book: LocalOrderBook) -> str | None:
    text = book.last_anomaly
    return None if text is None else safe_sample(text)
