"""The verdict publisher: one pass over every symbol, once per second (synchronous).

"What does the data-quality model say about each symbol, and about the feed as a whole, right now?"
This module is the pass that answers: it reads the FACTS the hub holds (the snapshot of each symbol,
the state of each connection, the REST proofs, the book facts, the clock estimate, the lag and loop
monitors), turns them into input verdicts with the pure evaluators of
``trader_domain.market_quality``, shows each through the hysteresis, aggregates a verdict per symbol
and one for the feed, and stores them for ``MarketView``. The pass order is the one the model
prescribes (module docstring of ``market_quality``): per symbol the inputs, a PROVISIONAL aggregate
for every symbol, the breadth rule over those, the six global inputs through the hysteresis under
the subject ``global``, the global aggregate, and then each symbol again with the global verdict
(its floor, its codes, its entry gate).

Owner document: MARKET_INTELLIGENCE.md section 11 (MI-Q01 to MI-Q09 and rules MD-01 to MD-54);
    master-prompt.md M§55 (stale market data, invalid price, missing order book and abnormal
    latency mean no trade) and M§66 (never assume what happened while disconnected); the Phase 3
    design of 2026-10-10 (decisions D9 to D18, task T13 and the user's amendment of the same day).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Which link a symbol depends on (the CONNECTION input): its book top rides the link that delivered
the newest top (else ``fstream/public``, which carries ``!bookTicker``), its mark price rides the
link that delivered the newest mark (else ``fstream/market``, which carries ``!markPrice@arr``), and
a watched symbol also depends on the link of its depth stream. The state of the symbol's connection
input is the worst of those links; a link that does not exist yet is UNKNOWN. The links themselves
are shown through the hysteresis under the subject ``link:<name>`` for the display, and the symbols
read the RAW verdict of each link, so that a symbol is not delayed twice.

What is critical for a symbol (rule MD-53): connection, mark price, book top and price sanity; the
order book only for a WATCHED symbol (the watch set keeps the requirement even while the book is
being rebuilt, so a symbol never looks healthy because its book is momentarily missing); the closed
bars only when a candle source has series for the symbol (task T14 plugs the keeper in; without
one the hub offers no candles and a consumer that needs them checks them itself).

The pass is one synchronous function: it never awaits, so the model sees one consistent moment.
``VerdictPublisher.run_pass`` reads the clock through the injected ``Clock`` only; the loop that
calls it once per second (never faster) is in ``session``. Not thread safe: one owner, the asyncio
loop of the hub.
"""

from collections import deque
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final, Protocol, cast

from trader.marketdata.loopmon import LagMonitor, LoopLagMonitor
from trader.marketdata.state import MarketStateStore, SymbolLinks
from trader.marketdata.subscriptions import ConnectionKey
from trader.marketdata.universe import UniverseTracker
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, OffsetEstimate
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import DataSource, MarkPriceTick, StreamHost, SymbolSnapshot
from trader_domain.market_quality import (
    ActivityRate,
    Admission,
    BookFacts,
    BookPolicy,
    ConnectionFacts,
    ConnectionVerdict,
    DataState,
    GlobalState,
    GlobalVerdict,
    InputKind,
    InputVerdict,
    LatencyTracker,
    LinkPhase,
    MarkFacts,
    QualityPolicy,
    Reason,
    RestProof,
    RestRttWindow,
    SampleWindow,
    SeriesFacts,
    SymbolRequirements,
    SymbolVerdict,
    TopFacts,
    VerdictHysteresis,
    VerdictStatus,
    _Track,
    aggregate_global,
    aggregate_symbol,
    evaluate_book,
    evaluate_book_top,
    evaluate_breadth,
    evaluate_candles,
    evaluate_connection,
    evaluate_latency,
    evaluate_loop_lag,
    evaluate_mark,
    evaluate_price,
    evaluate_reconnects,
    evaluate_rest_rtt,
    evaluate_resume,
)
from trader_domain.market_source import (
    _READ_NATIVE_QUALITY_OPERATIONS,
    MarketControlKind,
    _NativeQualityOperations,
    _NativeQualityUpdate,
    _ProducerInvocation,
    _SourceFamily,
    _SourceOperations,
)
from trader_domain.order_book import BookState
from trader_domain.quality_publication import (
    LegacyQualityTime,
    NativeQualityPassPublication,
    NativeQualityTime,
    NativeQualityUnavailableError,
    QualityPassPublication,
    QualityPassRow,
    _copy_native_history,
    _NativeQualityHistory,
    _NativeQualityRaw,
    _NativeTrack,
)
from trader_domain.stream_seam import StreamRoute

PUBLISH_PERIOD_NS: Final = NS_PER_S
"""Phase 3 task T13: the verdicts are published once per second, never faster."""

UNIVERSE_TOP_LINK: Final = ConnectionKey(StreamHost.FSTREAM, StreamRoute.PUBLIC).name
"""The link that carries ``!bookTicker``: where a book top comes from when no link is recorded."""

UNIVERSE_MARK_LINK: Final = ConnectionKey(StreamHost.FSTREAM, StreamRoute.MARKET).name
"""The link that carries ``!markPrice@arr``: where a mark price comes from when none is recorded."""

GLOBAL_SUBJECT: Final = "global"
"""The hysteresis subject of the six global inputs (no symbol is spelled like this: they are upper
case)."""

LINK_SUBJECT_PREFIX: Final = "link:"
"""The hysteresis subject of a link is this prefix and the link name."""

_MISSING_LINK: Final = ConnectionFacts(
    phase=LinkPhase.CONNECTING, ever_live=False, last_frame_mono_ns=None, acked_mono_ns=None
)
"""What an unknown link looks like to the model: not live, never was (UNKNOWN, never PASS)."""

_NO_BOOK: Final = BookFacts(
    state=BookState.EMPTY, last_verified_mono_ns=None, top_mismatch_streak=0, resyncs_in_window=0
)
"""What a watched symbol without a book looks like: EMPTY (the verdict is UNKNOWN, BOOK_SYNCING)."""


# ---------------------------------------------------------------------------------------------
# What the pass reads
# ---------------------------------------------------------------------------------------------


class BookSource(Protocol):
    """The order books as the pass needs them (the book synchroniser fits)."""

    def facts(self, symbol: str, now_mono_ns: int) -> BookFacts | None:
        """What ``evaluate_book`` reads for ``symbol``; None when no book is kept for it."""
        ...

    def link_of(self, symbol: str) -> str | None:
        """The link that carries the depth stream of ``symbol``, or None."""
        ...


class LinkSource(Protocol):
    """The connections as the pass needs them (the connection supervisor fits)."""

    def link_facts(self) -> Mapping[str, ConnectionFacts]:
        """The facts of each link, by name."""
        ...

    def reconnect_times(self) -> tuple[int, ...]:
        """The monotonic times of the unplanned reconnects of all links in the last hour."""
        ...


class CandleFactsSource(Protocol):
    """The closed-bar series of a symbol (task T14 builds the keeper that implements this)."""

    def series_facts(self, symbol: str) -> Sequence[SeriesFacts] | None:
        """The series held for ``symbol``, or None when no candles are kept for it."""
        ...


type ProofSource = Callable[[str], tuple[RestProof, ...]]
"""The REST proofs of one symbol (the reconciler's ``proofs`` fits)."""

type ProofRequest = Callable[[ContractVenue, int], bool]
"""Ask for an early REST proof of a host; True while one is on its way (the reconciler's
``ask_proof`` fits; hardening finding H4-F1)."""


def _no_early_proof(venue: ContractVenue, now_mono_ns: int) -> bool:
    """The default: no early proof can be asked for, so a silence without a proof is STALE."""
    del venue, now_mono_ns
    return False


def local_update_id(snapshot: SymbolSnapshot) -> int | None:
    """The newest update id the hub holds for a symbol: the top's or, if newer, the book's.

    None while the symbol has no book top (the model requires a top and an id together). A silent
    depth stream cannot hide behind a lively top, nor the other way round: the reconciler compares
    its REST rows with this number.
    """
    top = snapshot.top
    if top is None:
        return None
    book = snapshot.book_last_update_id
    return top.update_id if book is None else max(top.update_id, book)


def mark_is_from_rest(mark: MarkPriceTick | None) -> bool:
    """True when the mark price of a symbol came from the REST fallback."""
    return mark is not None and mark.source is DataSource.REST


@dataclass(frozen=True, slots=True, kw_only=True)
class PublisherParts:
    """The collaborators of the pass: all injected, nothing created here.

    ``estimate`` returns the current clock estimate (None before the first one); ``resume`` says
    whether a resume, a clock step or an invalidation is still being repaired (rule MD-04);
    ``watched`` is the watch set (the symbols that must keep a book); ``candles`` is None when the
    hub keeps no candles; ``ask_proof`` asks for an early REST proof when a REAL-TIME book top is
    silent beyond its limit with no proof (decision D10, hardening finding H4-F1).
    """

    clock: Clock
    policy: QualityPolicy
    book_policy: BookPolicy
    store: MarketStateStore
    tracker: UniverseTracker
    lag: LagMonitor
    loop_lag: LoopLagMonitor
    rtt: RestRttWindow
    books: BookSource
    links: LinkSource
    proofs: ProofSource
    estimate: Callable[[], OffsetEstimate | None]
    resume: Callable[[int], bool]
    watched: Callable[[], Collection[str]]
    candles: Callable[[], CandleFactsSource | None]
    ask_proof: ProofRequest = _no_early_proof


@dataclass(frozen=True, slots=True, kw_only=True)
class PassResult:
    """What one pass produced.

    ``verdicts`` are the stored verdicts (scored symbols and symbols whose listing is too old); a
    symbol that is not TRADING is answered EXCLUDED by the view and is not stored. ``changed``
    lists the symbols whose state or entry gate differs from the pass before.
    """

    as_of_mono_ns: int
    verdicts: Mapping[str, SymbolVerdict]
    global_verdict: GlobalVerdict
    changed: tuple[str, ...]
    global_changed: bool
    scored: int
    excluded: int
    listing_unknown: int


@dataclass(frozen=True, slots=True)
class _Context:
    """The facts shared by all symbols of one pass.

    ``exchange_now_ms`` is the exchange time when the clock estimate is usable, else None;
    ``present_ms`` is the best present time there is (the exchange's, else the host's).
    """

    now: int
    links: Mapping[str, InputVerdict]
    missing_link: InputVerdict
    estimate: OffsetEstimate | None
    exchange_now_ms: int | None
    present_ms: int
    host_utc_ns: int

    def link_verdict(self, name: str) -> InputVerdict:
        """The raw verdict of a link; a link that does not exist is UNKNOWN."""
        return self.links.get(name, self.missing_link)


@dataclass(slots=True)
class _Work:
    """One symbol between the provisional and the final aggregate."""

    snapshot: SymbolSnapshot
    admission: Admission
    inputs: tuple[InputVerdict, ...]
    requirements: SymbolRequirements


def worst_input(verdicts: Iterable[InputVerdict]) -> InputVerdict:
    """The verdict with the highest rank (the first of equals)."""
    return max(verdicts, key=_rank_of)


def _rank_of(verdict: InputVerdict) -> int:
    return verdict.state.rank


class VerdictPublisher:
    """Runs the pass of the model; remembers only the hysteresis and the last shown states."""

    def __init__(self, parts: PublisherParts) -> None:
        """Create a publisher; nothing is published before ``run_pass``."""
        self._source_operations = _SourceOperations(self)
        self._clock = parts.clock
        self._policy = parts.policy
        self._book_policy = parts.book_policy
        self._store = parts.store
        self._tracker = parts.tracker
        self._lag = parts.lag
        self._loop_lag = parts.loop_lag
        self._rtt = parts.rtt
        self._books = parts.books
        self._links = parts.links
        self._proofs = parts.proofs
        self._estimate = parts.estimate
        self._resume = parts.resume
        self._watched = parts.watched
        self._candles = parts.candles
        self._ask_proof = parts.ask_proof
        self._hysteresis = VerdictHysteresis(parts.policy)
        self._shown: dict[str, tuple[DataState, bool]] = {}
        self._seen: set[tuple[str, InputKind]] = set()
        self._last_global: tuple[GlobalState, bool] | None = None
        self._passes = 0
        self._native_forget_candidate: tuple[object, ...] | None = None
        self._native_quality_candidate: tuple[_ProducerInvocation, _NativeQualityUpdate] | None = (
            None
        )

    @property
    def passes(self) -> int:
        """How many passes ran."""
        return self._passes

    @property
    def hysteresis(self) -> VerdictHysteresis:
        """The memory that stops flapping (for the displays and the tests)."""
        return self._hysteresis

    def reset(self) -> None:
        """Forget everything remembered: a new run of the hub starts with no history to protect.

        The hysteresis exists to stop a verdict from flapping; after a stop and a start there is no
        verdict that could flap. (``invalidate_all`` does NOT reset it: after a resume the shown
        states are held on purpose until the feed has been good for ``data.clear_hold_s``.)
        """
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.QUALITY,
            ("PASS",),
            "VerdictPublisher.reset",
            control=MarketControlKind.QUALITY_CLOSED,
        )
        try:
            self._hysteresis = VerdictHysteresis(self._policy)
            self._shown.clear()
            self._seen.clear()
            self._last_global = None
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def forget(self, symbols: Iterable[str]) -> None:
        """Drop what is remembered about symbols that left the universe."""
        # Held before any Iterable callback: the same premise as _produce_native_quality.
        native_reader = _READ_NATIVE_QUALITY_OPERATIONS
        source_operation = self._source_operations._begin(  # noqa: SLF001 - fixed native producer/controller private protocol
            _SourceFamily.QUALITY,
            ("PASS",),
            "VerdictPublisher.forget",
            control=MarketControlKind.QUALITY_CLOSED,
        )
        try:
            gone = frozenset(symbols)
            for symbol in gone:
                self._hysteresis.forget(symbol)
                self._shown.pop(symbol, None)
            self._seen = {key for key in self._seen if key[0] not in gone}
            # Only after all original local work succeeded; a refusal keeps history closed.
            _offer_native_forget(self, source_operation, tuple(gone), native_reader)
        except BaseException:
            self._source_operations._abort(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol
            raise
        finally:
            self._source_operations._end(source_operation)  # noqa: SLF001 - fixed native producer/controller private protocol

    def _show(self, subject: str, raw: InputVerdict, now: int) -> InputVerdict:
        """The verdict to show for ``raw``: through the hysteresis, once the input was ever PASS.

        An input that has not yet been good (the hub has just started, a link is connecting, a
        symbol has just joined and a part of the universe has no data yet) has no state to
        protect: its verdict is shown as it is, and the hysteresis starts with the first verdict
        that is FRESH or QUIET. Otherwise every start would show UNKNOWN, DISCONNECTED or a
        partial breadth for a further ``data.clear_hold_s`` after the data was good. A verdict
        with an entry hold (a statistical FAIL: a lag, a price deviation) always goes through, so
        that its hold is kept.
        """
        key = (subject, raw.kind)
        if key not in self._seen:
            if raw.state.rank > DataState.QUIET.rank and not raw.enter_hold_ms:
                return raw
            self._seen.add(key)
        return self._hysteresis.apply(subject, raw, now)

    def _show_all(
        self, subject: str, verdicts: Iterable[InputVerdict], now: int
    ) -> tuple[InputVerdict, ...]:
        return tuple(self._show(subject, verdict, now) for verdict in verdicts)

    # -- the pass -----------------------------------------------------------------------------

    def _produce_native_quality(self, bridge: object) -> NativeQualityPassPublication | None:
        kind, run, validate, _lease = _READ_NATIVE_QUALITY_OPERATIONS()
        run_native: Callable[[object, object], NativeQualityPassPublication | None] = run
        if (
            type(bridge) is not kind
            or vars(kind).get("_run_native_quality") is not run
            or vars(kind).get("_validate_native_quality_update") is not validate
        ):
            raise NativeQualityUnavailableError("original native bridge required")
        return run_native(bridge, self)

    def run_pass(self) -> PassResult:
        """Evaluate every symbol and the feed, store the verdicts, return what changed."""
        # Internal reentrancy guard only, never a caller-supplied authority token.
        writer = self._store._begin_quality_pass()  # noqa: SLF001 - concrete producer seam
        try:
            now = self._clock.monotonic_ns()
            context = self._context(now)
            watched = frozenset(self._watched())
            candles = self._candles()
            work: list[_Work] = []
            provisional: dict[str, SymbolVerdict] = {}
            for snapshot in self._store.snapshots():
                item = self._work_for(snapshot, context, watched, candles)
                work.append(item)
                provisional[snapshot.record.symbol] = aggregate_symbol(
                    snapshot.record, item.admission, item.inputs, item.requirements, None, now
                )
            verdict = self._global(tuple(provisional.values()), context)
            stored: dict[str, SymbolVerdict] = {}
            rows: list[QualityPassRow] = []
            excluded = unknown = 0
            for item in work:
                record = item.snapshot.record
                final = aggregate_symbol(
                    record, item.admission, item.inputs, item.requirements, verdict, now
                )
                rows.append(
                    QualityPassRow(
                        snapshot=item.snapshot,
                        admission=item.admission,
                        requirements=item.requirements,
                        inputs=item.inputs,
                        provisional=provisional[record.symbol],
                        final=final,
                    )
                )
                if final.excluded:
                    excluded += 1
                else:
                    stored[record.symbol] = final
                    if item.admission is Admission.LISTING_UNKNOWN:
                        unknown += 1
            writer.publish(
                QualityPassPublication(
                    time=LegacyQualityTime(
                        evaluation_mono_ns=now,
                        later_host_utc_ns=context.host_utc_ns,
                        estimate=context.estimate,
                        exchange_now_ms=context.exchange_now_ms,
                        present_ms=context.present_ms,
                    ),
                    rows=tuple(rows),
                    global_verdict=verdict,
                )
            )
            published, published_global = self._store._published_quality_values()  # noqa: SLF001 - result
            self._passes += 1
            return PassResult(
                as_of_mono_ns=now,
                verdicts=published,
                global_verdict=published_global,
                changed=self._changes(published),
                global_changed=self._global_changed(published_global),
                scored=len(stored) - unknown,
                excluded=excluded,
                listing_unknown=unknown,
            )
        except BaseException:
            self._store._abort_quality_pass(writer)  # noqa: SLF001 - actual producer cleanup
            raise
        finally:
            self._store._end_quality_pass(writer)  # noqa: SLF001 - idempotent cleanup

    def _context(self, now: int) -> _Context:
        estimate = self._estimate()
        offset = None
        if estimate is not None and estimate.usable_for_signing:
            offset = estimate.offset_ns
        host_utc_ns = self._clock.now_utc_ns()
        host_ms = host_utc_ns // NS_PER_MS
        exchange_now_ms = None if offset is None else host_ms + offset // NS_PER_MS
        links = {
            name: evaluate_connection(facts, self._policy, now)
            for name, facts in self._links.link_facts().items()
        }
        return _Context(
            now=now,
            links=links,
            missing_link=evaluate_connection(_MISSING_LINK, self._policy, now),
            estimate=estimate,
            exchange_now_ms=exchange_now_ms,
            present_ms=host_ms if exchange_now_ms is None else exchange_now_ms,
            host_utc_ns=host_utc_ns,
        )

    def _changes(self, stored: Mapping[str, SymbolVerdict]) -> tuple[str, ...]:
        """The symbols whose state or gate differs from the pass before (and remember them)."""
        changed: list[str] = []
        for symbol, verdict in stored.items():
            key = (verdict.state, verdict.gate_open)
            if self._shown.get(symbol) != key:
                changed.append(symbol)
                self._shown[symbol] = key
        for symbol in [name for name in self._shown if name not in stored]:
            del self._shown[symbol]
        return tuple(changed)

    def _global_changed(self, verdict: GlobalVerdict) -> bool:
        key = (verdict.state, verdict.allows_entries)
        changed = self._last_global != key
        self._last_global = key
        return changed

    # -- one symbol ---------------------------------------------------------------------------

    def _work_for(
        self,
        snapshot: SymbolSnapshot,
        context: _Context,
        watched: frozenset[str],
        candles: CandleFactsSource | None,
    ) -> _Work:
        record = snapshot.record
        admission = self._tracker.admission(record, context.now)
        series = None if candles is None else candles.series_facts(record.symbol)
        requirements = SymbolRequirements(book=record.symbol in watched, candles=series is not None)
        if admission is not Admission.SCORED:
            return _Work(snapshot, admission, (), requirements)
        inputs = self._inputs(snapshot, context, requirements, series)
        shown = self._show_all(record.symbol, inputs, context.now)
        return _Work(snapshot, admission, shown, requirements)

    def _inputs(
        self,
        snapshot: SymbolSnapshot,
        context: _Context,
        requirements: SymbolRequirements,
        series: Sequence[SeriesFacts] | None,
    ) -> list[InputVerdict]:
        """The input verdicts of one scored symbol (raw, before the hysteresis)."""
        record, now, policy = snapshot.record, context.now, self._policy
        symbol = record.symbol
        links = self._store.links(symbol)
        top_link = UNIVERSE_TOP_LINK if links is None or links.top is None else links.top
        mark_link = UNIVERSE_MARK_LINK if links is None or links.mark is None else links.mark
        dependencies = [top_link, mark_link]
        book_link = self._books.link_of(symbol) if requirements.book else None
        if book_link is not None:
            dependencies.append(book_link)
        mark = evaluate_mark(
            MarkFacts(
                last_received_mono_ns=snapshot.mark_received_mono_ns,
                from_rest=mark_is_from_rest(snapshot.mark),
            ),
            context.link_verdict(mark_link).state,
            policy,
            now,
        )
        top_facts = self._top_facts(snapshot, context)
        connection = context.link_verdict(top_link).state
        heartbeat_ok = mark.state.rank <= DataState.LAGGING.rank
        top = evaluate_book_top(
            top_facts,
            connection=connection,
            heartbeat_ok=heartbeat_ok,
            policy=policy,
            now_mono_ns=now,
        )
        if _wants_early_proof(top, top_facts) and self._ask_proof(record.venue, now):
            top = evaluate_book_top(
                replace(top_facts, proof_pending=True),
                connection=connection,
                heartbeat_ok=heartbeat_ok,
                policy=policy,
                now_mono_ns=now,
            )
        inputs = [
            worst_input(context.link_verdict(name) for name in dict.fromkeys(dependencies)),
            mark,
            top,
            evaluate_price(record, snapshot.top, snapshot.mark, policy),
        ]
        if requirements.book:
            facts = self._books.facts(symbol, now) or _NO_BOOK
            inputs.append(evaluate_book(facts, self._book_policy, now))
        if series is not None:
            inputs.append(evaluate_candles(series, context.exchange_now_ms, policy, now))
        return inputs

    def _top_facts(self, snapshot: SymbolSnapshot, context: _Context) -> TopFacts:
        symbol = snapshot.record.symbol
        since = self._store.tracked_since_mono_ns(symbol)
        return TopFacts(
            last_change_mono_ns=snapshot.top_received_mono_ns,
            tracking_since_mono_ns=context.now if since is None else since,
            local_update_id=local_update_id(snapshot),
            throttled=snapshot.top_throttled,
            rate_per_s=self._store.activity_rate(symbol, context.now),
            session_no_trading=_session_is_closed(snapshot, context),
            proofs=self._proofs(symbol),
        )

    # -- the feed as a whole ------------------------------------------------------------------

    def _breadth(self, provisional: Collection[SymbolVerdict]) -> InputVerdict:
        """MD-52 over the provisional verdicts (UNKNOWN while nothing has been proven yet)."""
        return _nothing_proven(provisional) or evaluate_breadth(provisional, self._policy)

    def _global(self, provisional: Collection[SymbolVerdict], context: _Context) -> GlobalVerdict:
        """The six global inputs through the hysteresis, and the global aggregate."""
        now, policy = context.now, self._policy
        estimate = context.estimate
        raw = [
            evaluate_latency(self._lag.stats(now), self._lag.uncertainty_ms, policy),
            evaluate_rest_rtt(self._rtt, policy, now),
            evaluate_loop_lag(self._loop_lag.stats(now), policy),
            evaluate_reconnects(self._links.reconnect_times(), policy, now),
            evaluate_resume(
                resync_pending=self._resume(now), estimator=estimate, step_detected=False
            ),
            self._breadth(provisional),
        ]
        shown = self._show_all(GLOBAL_SUBJECT, raw, now)
        connections = tuple(
            ConnectionVerdict(
                connection_id=name,
                verdict=self._show(LINK_SUBJECT_PREFIX + name, verdict, now),
            )
            for name, verdict in context.links.items()
        )
        return aggregate_global(
            shown, connections, None if estimate is None else estimate.state, now
        )


def _wants_early_proof(verdict: InputVerdict, facts: TopFacts) -> bool:
    """True for a real-time book top that is STALE only because no proof covers its silence.

    Such a silence is common on a healthy symbol (real-time tops arrive in bursts) and decision D10
    makes it the trigger of a proof, not a verdict; a throttled top waits for the regular proof
    (its limit is a minute or more). Hardening finding H4-F1.
    """
    return (
        not facts.throttled
        and verdict.state is DataState.STALE
        and verdict.reasons == (Reason.UNVERIFIED_SILENCE,)
    )


def _nothing_proven(verdicts: Collection[SymbolVerdict]) -> InputVerdict | None:
    """UNKNOWN (not a feed fault) when no scored symbol has been proven yet, else None.

    The hub has just started, or everything was just invalidated: every symbol is UNKNOWN and the
    breadth rule would call that a feed fault (STALE), which the hysteresis would then hold for
    ``data.clear_hold_s`` after the data was good. Nothing is known yet; that is UNKNOWN, which is
    just as closed to entries and does not outlive the first good data.
    """
    scored = [item for item in verdicts if not item.excluded]
    if not scored or any(item.own_state is not DataState.UNKNOWN for item in scored):
        return None
    return InputVerdict(
        kind=InputKind.BREADTH,
        state=DataState.UNKNOWN,
        status=VerdictStatus.UNKNOWN,
        reasons=(Reason.BREADTH_NO_SYMBOLS,),
        evidence=(("scored", len(scored)),),
    )


def _session_is_closed(snapshot: SymbolSnapshot, context: _Context) -> bool:
    """True when the underlying market of a symbol is closed right now (an annotation only).

    The session must be NO_TRADING and must still contain the present, judged on the exchange time
    when the clock estimate allows it and on the host time otherwise: an annotation that has ended
    describes nothing.
    """
    session = snapshot.session
    return session is not None and session.is_no_trading and session.contains(context.present_ms)


class ResumeTracker:
    """Rule MD-04: after a resume, a clock step or an invalidation, everything is UNKNOWN until the
    feed has been proven again.

    ``update`` is called once per pass with the epoch of the store (``invalidate_all`` raises it)
    and a function that says whether the repair is complete since the given moment (every link
    live and carrying frames, a REST proof taken, every book usable). The tracker is PENDING from
    the first pass that sees a new epoch until the repair is complete.
    """

    def __init__(self) -> None:
        """Create a tracker that is not pending."""
        self._epoch = 0
        self._since: int | None = None

    @property
    def pending(self) -> bool:
        """True while a repair is outstanding."""
        return self._since is not None

    def update(self, epoch: int, now_mono_ns: int, repaired_since: Callable[[int], bool]) -> bool:
        """Take the epoch of this pass; return True while the repair is outstanding."""
        if epoch != self._epoch:
            self._epoch = epoch
            self._since = now_mono_ns
        since = self._since
        if since is not None and repaired_since(since):
            self._since = None
        return self._since is not None


class _NativeFrozenPorts:
    """Pure adapters over the already frozen graph, never a source backend."""

    def __init__(self, raw: _NativeQualityRaw) -> None:
        """Rebuild detached mathematical windows from the frozen raw graph."""
        if type(raw) is not _NativeQualityRaw:
            raise TypeError("exact native raw quality is required")
        self.raw = raw
        self.rows = {item.snapshot.record.symbol: item for item in raw.symbols}
        self.resume = ResumeTracker()
        self.latency = LatencyTracker(raw.lag_window.span_ns, raw.lag_baseline_ns)
        self.latency._window = SampleWindow(raw.lag_window.span_ns, raw.lag_window.maximum)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        self.latency._window._samples = deque(raw.lag_window.samples)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        self.latency._points = deque(raw.lag_baseline_points)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        self.loop = SampleWindow(raw.loop_window.span_ns, raw.loop_window.maximum)
        self.loop._samples = deque(raw.loop_window.samples)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        self.rtt = RestRttWindow()
        self.rtt._hosts = {host: deque(samples) for host, samples in raw.rtt}  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        self.activity = {}
        for item in raw.symbols:
            tau, weight, last = item.activity
            activity = ActivityRate(raw.policy.activity_window_s)
            activity._tau_ns, activity._weight, activity._last_ns = tau, weight, last  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            self.activity[item.snapshot.record.symbol] = activity

    def admission(self, record: ContractRecord, now: int) -> Admission:
        """Evaluate captured listing admission at the supplied monotonic sample."""
        from trader_domain.market_quality import evaluate_admission  # noqa: PLC0415

        item = self.rows[record.symbol]
        fetched = item.listing_fetched_mono_ns
        age = None if fetched is None else max(0, now - fetched)
        return evaluate_admission(
            record, listing_age_ns=age, listing_max_age_ns=self.raw.listing_max_age_ns
        )

    def links(self, symbol: str) -> SymbolLinks:
        """Return the captured top, mark and depth links for one symbol."""
        item = self.rows[symbol]
        return SymbolLinks(top=item.top_link, mark=item.mark_link, book=item.depth_link)

    def tracked_since_mono_ns(self, symbol: str) -> int | None:
        """Return captured tracking start without consulting a live source."""
        return self.rows[symbol].tracked_since_ns

    def activity_rate(self, symbol: str, now: int) -> float:
        """Evaluate the copied activity accumulator at the supplied time."""
        return self.activity[symbol].rate_per_s(now)

    def proofs(self, symbol: str) -> tuple[RestProof, ...]:
        """Return the captured REST proof rows for one symbol."""
        return self.rows[symbol].proofs

    def link_of(self, symbol: str) -> str | None:
        """Return the captured depth link if one exists."""
        return self.rows[symbol].depth_link

    def facts(self, symbol: str, now: int) -> BookFacts | None:
        """Project captured book facts at the supplied monotonic time."""
        item = self.rows[symbol]
        facts = item.book
        if facts is None:
            return None
        return replace(
            facts, resyncs_in_window=sum(t > now - 3600 * NS_PER_S for t in item.resync_times)
        )

    def repaired(self, since: int) -> bool:
        """Judge captured links, proofs and books against the repair boundary."""
        raw = self.raw
        if not raw.streaming or not raw.connections:
            return False
        if any(
            facts.phase is not LinkPhase.LIVE
            or facts.last_frame_mono_ns is None
            or facts.last_frame_mono_ns < since
            for _name, facts in raw.connections
        ):
            return False
        if any(stamp is None or stamp < since for _venue, stamp in raw.proof_success):
            return False
        return all(state in {BookState.SEEDED, BookState.SYNCED} for state in raw.book_states)

    def resume_pending(self, now: int) -> bool:
        """Update only the detached resume tracker at the supplied time."""
        return self.resume.update(self.raw.store_epoch, now, self.repaired)

    def pending_proof(self, venue: ContractVenue, now: int) -> bool:
        """Check the captured proof-wait request at the supplied time."""
        from trader.marketdata.reconcile import EARLY_PROOF_WAIT_NS  # noqa: PLC0415

        asked = dict(self.raw.asked).get(venue)
        return asked is not None and now - asked <= EARLY_PROOF_WAIT_NS


class _NativeEvaluation:
    """Private mathematical scratch; never used as a producer or authority."""

    _show = VerdictPublisher._show  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    _show_all = VerdictPublisher._show_all  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    _work_for = VerdictPublisher._work_for  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    _inputs = VerdictPublisher._inputs  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    _top_facts = VerdictPublisher._top_facts  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    _breadth = VerdictPublisher._breadth  # noqa: SLF001 - fixed native capture or detached mathematical scratch


def _evaluate_native_quality(
    raw: _NativeQualityRaw,
    original: _NativeQualityHistory,
    time: NativeQualityTime,
) -> tuple[NativeQualityPassPublication, _NativeQualityHistory]:

    if type(raw) is not _NativeQualityRaw or type(time) is not NativeQualityTime:
        raise TypeError("exact native inputs/time required")
    history = _copy_native_history(original)
    ports = _NativeFrozenPorts(raw)
    ports.resume._epoch, ports.resume._since = history.resume_epoch, history.resume_since_ns  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work = cast("VerdictPublisher", _NativeEvaluation())
    work._policy, work._book_policy = raw.policy, raw.book_policy  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._store = cast("MarketStateStore", ports)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._tracker = cast("UniverseTracker", ports)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._books = ports  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._proofs = ports.proofs  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._ask_proof = ports.pending_proof  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._seen = set(history.seen)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._hysteresis = VerdictHysteresis(raw.policy)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    work._hysteresis.backward_steps = history.backward_steps  # noqa: SLF001 - fixed native capture or detached mathematical scratch
    for subject, kind, track in history.tracks:
        work._hysteresis._tracks[subject, kind] = _Track(  # noqa: SLF001 - fixed native capture or detached mathematical scratch
            track.effective,
            track.last_ns,
            track.pending_since_ns,
            track.clearing_since_ns,
            track.clearing_worst,
            track.long_clear,
            track.transitions,
        )
    now = time.evaluation_mono_ns
    estimate = time.estimate
    connections = {
        name: evaluate_connection(facts, raw.policy, now) for name, facts in raw.connections
    }
    context = _Context(
        now,
        connections,
        evaluate_connection(_MISSING_LINK, raw.policy, now),
        estimate,
        None,
        0,
        time.observation_utc_ns,
    )
    provisional = {}
    items = []
    for row in raw.symbols:
        item = work._work_for(row.snapshot, context, frozenset(raw.watched), None)  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        items.append(item)
        provisional[row.snapshot.record.symbol] = aggregate_symbol(
            row.snapshot.record, item.admission, item.inputs, item.requirements, None, now
        )
    shown = work._show_all(  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        GLOBAL_SUBJECT,
        (
            evaluate_latency(ports.latency.stats(now), raw.lag_uncertainty_ms, raw.policy),
            evaluate_rest_rtt(ports.rtt, raw.policy, now),
            evaluate_loop_lag(ports.loop.stats(now), raw.policy),
            evaluate_reconnects(
                tuple(stamp for stamp in raw.reconnects if stamp > now - 3600 * NS_PER_S),
                raw.policy,
                now,
            ),
            evaluate_resume(
                resync_pending=ports.resume_pending(now), estimator=estimate, step_detected=False
            ),
            work._breadth(tuple(provisional.values())),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        ),
        now,
    )
    connection_rows = tuple(
        ConnectionVerdict(
            connection_id=name,
            verdict=work._show(LINK_SUBJECT_PREFIX + name, v, now),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        )
        for name, v in connections.items()
    )
    global_verdict = aggregate_global(shown, connection_rows, estimate.state, now)
    rows = tuple(
        QualityPassRow(
            snapshot=item.snapshot,
            admission=item.admission,
            requirements=item.requirements,
            inputs=item.inputs,
            provisional=provisional[item.snapshot.record.symbol],
            final=aggregate_symbol(
                item.snapshot.record,
                item.admission,
                item.inputs,
                item.requirements,
                global_verdict,
                now,
            ),
        )
        for item in items
    )
    after = _NativeQualityHistory(
        tuple(
            (
                subject,
                kind,
                _NativeTrack(
                    track.effective,
                    track.last_ns,
                    track.pending_since_ns,
                    track.clearing_since_ns,
                    track.clearing_worst,
                    track.long_clear,
                    track.transitions,
                ),
            )
            for (subject, kind), track in sorted(work._hysteresis._tracks.items())  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        ),
        tuple(sorted(work._seen)),  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        work._hysteresis.backward_steps,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        ports.resume._epoch,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        ports.resume._since,  # noqa: SLF001 - fixed native capture or detached mathematical scratch
        tuple(row.snapshot.record.symbol for row in raw.symbols),
    )
    return NativeQualityPassPublication(time, rows, global_verdict), _copy_native_history(after)


def _offer_native_forget(
    publisher: VerdictPublisher,
    invocation: _ProducerInvocation,
    gone: tuple[str, ...],
    reader: Callable[[], _NativeQualityOperations],
) -> None:
    """Offer one original forget to the bound native completion, never to a current alias.

    The bound original lease validates the retained completion pointer before that same local
    pointer is called; nothing is looked up again after the validation. Any refusal leaves the
    native continuation closed exactly as the original forget did.
    """
    try:
        kind, _run, _validate, lease_of = reader()
    except NativeQualityUnavailableError:
        return
    if not _forget_descriptors_held():
        return
    operations = _FORGET_INV_OPERATIONS.__get__(invocation, _ProducerInvocation)
    if type(operations) is not _SourceOperations:
        return
    raw = _FORGET_OPERATION_DICT.__get__(operations, _SourceOperations)
    own = _FORGET_PUBLISHER_DICT.__get__(publisher, VerdictPublisher)
    if any(type(key) is not str for key in (*raw, *own)) or type(raw.get("_sink")) is not kind:
        return
    sink = raw["_sink"]
    handler = vars(kind).get("_complete_native_forget")
    candidate = (invocation, gone, handler)
    own["_native_forget_candidate"] = candidate
    try:
        lease = lease_of(sink, invocation, None, candidate)
        if lease is not None and lease[0]():
            handler(sink, invocation, gone)
    finally:
        if (
            all(type(key) is str for key in own)
            and own.get("_native_forget_candidate") is candidate
        ):
            own["_native_forget_candidate"] = None


def _forget_descriptors_held() -> bool:
    """The held C descriptors are still the defining classes' own; no donated getter runs."""
    return bool(
        vars(_ProducerInvocation).get("operations") is _FORGET_INV_OPERATIONS
        and vars(_SourceOperations).get("__dict__") is _FORGET_OPERATION_DICT
        and vars(VerdictPublisher).get("__dict__") is _FORGET_PUBLISHER_DICT
    )


# Native C descriptors held after the defining classes, before any owner or callback exists.
_FORGET_INV_OPERATIONS = vars(_ProducerInvocation)["operations"]
_FORGET_OPERATION_DICT = vars(_SourceOperations)["__dict__"]
_FORGET_PUBLISHER_DICT = vars(VerdictPublisher)["__dict__"]
