"""The verdict publisher (Phase 3, task T13): one pass of the data-quality model over the hub.

The pure evaluators are tested in ``tests/unit/domain``. These tests prove the WIRING: that the
facts the hub holds reach the right evaluator, that the inputs are shown through the hysteresis,
that the global inputs and the breadth rule come into the symbol verdicts, that a symbol which is
not TRADING is never scored, that a watched symbol needs its book, that a candle source makes the
bars critical, and that nothing which has never been proven is called healthy. The universe is six
captured contracts: BTCUSDT, ETHUSDT, XAUUSDT (TradFi, commodity), TSLAUSDT (TradFi, equity),
BTCUSD_PERP (COIN-M) and OMGUSDT (SETTLING, never scored).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

import pytest

from tests.unit.domain.market_support import captured_listing
from tests.unit.marketdata.hubrig import ASK_QTY, BID_QTY, ask_of, bid_of, mark_of
from tests.unit.marketdata.support import (
    RecordingMarketSourceWriter,
    estimate,
    make_clock,
    make_policy,
    make_settings,
)
from trader.marketdata.loopmon import LagMonitor, LoopLagMonitor
from trader.marketdata.publisher import (
    PUBLISH_PERIOD_NS,
    UNIVERSE_MARK_LINK,
    UNIVERSE_TOP_LINK,
    CandleFactsSource,
    PassResult,
    PublisherParts,
    ResumeTracker,
    VerdictPublisher,
    local_update_id,
    mark_is_from_rest,
    worst_input,
)
from trader.marketdata.state import MarketStateStore, Receipt, SourceClass
from trader.marketdata.universe import UniverseTracker
from trader_domain.candles import Timeframe, last_closed_open_ms
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, OffsetEstimate
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import (
    BookTop,
    DataSource,
    Listing,
    MarkPriceTick,
    SessionState,
    SessionType,
    SymbolSnapshot,
)
from trader_domain.market_ports import BookTopEvent, MarkPriceEvents, SessionEvent
from trader_domain.market_quality import (
    REST_RTT_SAMPLES,
    BarLookup,
    BookFacts,
    ConnectionFacts,
    DataState,
    GlobalState,
    InputKind,
    InputVerdict,
    LinkPhase,
    NoTradeCode,
    Reason,
    RestProof,
    RestRttWindow,
    SeriesFacts,
    SymbolVerdict,
    status_of,
)
from trader_domain.order_book import BookState

S = NS_PER_S
MS = NS_PER_MS
BTC = "BTCUSDT"
ETH = "ETHUSDT"
GOLD = "XAUUSDT"
TESLA = "TSLAUSDT"
COIN = "BTCUSD_PERP"
SETTLING = "OMGUSDT"
TRADING = (BTC, ETH, GOLD, TESLA, COIN)
PUBLIC = UNIVERSE_TOP_LINK
MARKET = UNIVERSE_MARK_LINK
FOREIGN_LINK = "dstream/public"
SILENCE_CAP_S = 180
"""``data.silence_cap_s``: a symbol with one observed change may be silent this long."""


@dataclass
class FakeLinks:
    """The connections as the pass reads them."""

    facts: dict[str, ConnectionFacts] = field(default_factory=dict)
    reconnects: tuple[int, ...] = ()

    def link_facts(self) -> Mapping[str, ConnectionFacts]:
        return dict(self.facts)

    def reconnect_times(self) -> tuple[int, ...]:
        return self.reconnects


@dataclass
class FakeBooks:
    """The books as the pass reads them."""

    facts_by_symbol: dict[str, BookFacts] = field(default_factory=dict)
    links: dict[str, str] = field(default_factory=dict)

    def facts(self, symbol: str, now_mono_ns: int) -> BookFacts | None:
        del now_mono_ns
        return self.facts_by_symbol.get(symbol)

    def link_of(self, symbol: str) -> str | None:
        return self.links.get(symbol)


@dataclass
class FakeCandles:
    """A candle source that has series for some symbols."""

    series: dict[str, Sequence[SeriesFacts]] = field(default_factory=dict)

    def series_facts(self, symbol: str) -> Sequence[SeriesFacts] | None:
        return self.series.get(symbol)


class IdleWaiter:
    async def wait_until(self, deadline_mono_ns: int) -> None:
        del deadline_mono_ns


@dataclass
class World:
    clock: ManualClock
    store: MarketStateStore
    tracker: UniverseTracker
    lag: LagMonitor
    loop_lag: LoopLagMonitor
    rtt: RestRttWindow
    links: FakeLinks
    books: FakeBooks
    proofs: dict[str, tuple[RestProof, ...]]
    watched: list[str]
    state: dict[str, object]
    publisher: VerdictPublisher

    @property
    def now(self) -> int:
        return self.clock.monotonic_ns()

    def advance(self, seconds: float) -> None:
        self.clock.advance_ns(round(seconds * S))

    def receipt(self) -> Receipt:
        return Receipt(mono_ns=self.now, utc_ns=self.clock.now_utc_ns())

    def record(self, symbol: str) -> ContractRecord:
        record = self.store.record(symbol)
        assert record is not None
        return record

    # -- facts --------------------------------------------------------------------------------

    def top(
        self,
        symbol: str,
        update_id: int = 100,
        *,
        connection: str = PUBLIC,
        shift_ticks: int = 0,
        crossed: bool = False,
    ) -> None:
        """A stream book top of ``symbol`` (the standard one, shifted, or crossed)."""
        record = self.record(symbol)
        shift = record.tick_size * shift_ticks
        bid = bid_of(record) + shift
        ask = ask_of(record) + shift
        if crossed:
            bid = ask + record.tick_size
        now_ms = self.clock.now_utc_ns() // MS
        top = BookTop(
            symbol=symbol,
            bid=bid,
            bid_qty=BID_QTY,
            ask=ask,
            ask_qty=ASK_QTY,
            update_id=update_id,
            event_ms=now_ms,
            tx_ms=now_ms,
            source=DataSource.STREAM,
            venue_tag=1 if record.venue is ContractVenue.USD_M else 2,
        )
        self.store.apply_book_top(
            BookTopEvent(stream=f"{symbol.lower()}@bookTicker", top=top),
            self.receipt(),
            source_class=SourceClass.REALTIME,
            connection=connection,
        )

    def mark(
        self, symbol: str, *, connection: str = MARKET, source: DataSource = DataSource.STREAM
    ) -> None:
        """A mark price of ``symbol`` (from the stream or, with ``source``, from REST)."""
        record = self.record(symbol)
        now_ms = self.clock.now_utc_ns() // MS
        from_rest = source is DataSource.REST
        tick = MarkPriceTick(
            symbol=symbol,
            mark=mark_of(record),
            index=mark_of(record),
            next_funding_ms=now_ms + 3_600_000,
            event_ms=now_ms,
            source=source,
            venue_tag=None if from_rest else (1 if record.venue is ContractVenue.USD_M else 2),
        )
        self.store.apply_mark(
            MarkPriceEvents(stream="!markPrice@arr@1s", ticks=(tick,), is_array=True),
            self.receipt(),
            connection=None if from_rest else connection,
        )

    def session(self, symbol: str, session_type: SessionType, *, ends_in_s: float = 3600) -> None:
        """The session of the market group of ``symbol``."""
        now_ms = self.clock.now_utc_ns() // MS
        state = SessionState(
            group=self.record(symbol).session_group,
            session_type=session_type,
            start_ms=now_ms - 3_600_000,
            end_ms=now_ms + round(ends_in_s * 1000),
            event_ms=now_ms,
        )
        self.store.apply_session(SessionEvent(stream="tradingSession", state=state), self.receipt())

    def live(self, *names: str, phase: LinkPhase = LinkPhase.LIVE) -> None:
        """The links named (default: the two universe links) are in ``phase`` with a canary now."""
        for name in names or (PUBLIC, MARKET):
            self.links.facts[name] = ConnectionFacts(
                phase=phase,
                ever_live=True,
                last_frame_mono_ns=self.now if phase is LinkPhase.LIVE else None,
                acked_mono_ns=self.now,
            )

    def proof(self, symbol: str, update_id: int, *, age_s: float = 5, matches: bool = True) -> None:
        """A REST proof of ``symbol`` taken ``age_s`` seconds ago."""
        self.proofs[symbol] = (
            RestProof(
                verified_at_mono_ns=self.now - round(age_s * S),
                rest_update_id=update_id,
                top_matches=matches,
            ),
        )

    def global_samples(self, count: int = 10) -> None:
        """Lag samples, REST round trips and loop delays that are fine."""
        for index in range(count):
            self.lag.observe(
                self.now + index, self.clock.now_utc_ns(), self.clock.now_utc_ns() // MS
            )
            self.loop_lag.record(self.now, self.now)
        for host in ("fapi", "dapi"):
            self.rtt.add(host, self.now, 300.0)

    def healthy(self, *symbols: str) -> None:
        """Links live; marks and tops fresh for ``symbols`` (default: every TRADING symbol)."""
        self.live()
        for symbol in symbols or TRADING:
            self.mark(symbol)
            self.top(symbol, 100)
        self.global_samples()

    def run(self, seconds: int, *, marks: Sequence[str] = TRADING) -> PassResult:
        """``seconds`` seconds, one pass each; the links, ``marks`` and the samples stay fresh."""
        result: PassResult | None = None
        for _ in range(seconds):
            self.advance(1)
            self.live()
            for symbol in marks:
                self.mark(symbol)
            self.global_samples(1)
            result = self.publisher.run_pass()
        assert result is not None
        return result

    def pass_(self) -> PassResult:
        return self.publisher.run_pass()

    def verdict(self, symbol: str) -> SymbolVerdict:
        return self.pass_().verdicts[symbol]


def subset(listing: Listing, symbols: Sequence[str]) -> Listing:
    return Listing(
        venue=listing.venue,
        records=tuple(r for r in listing.records if r.symbol in symbols),
        fetched_utc_ns=listing.fetched_utc_ns,
    )


def make_world(
    *,
    candles: CandleFactsSource | None = None,
    usable_clock: bool = True,
    ask: Callable[[ContractVenue, int], bool] | None = None,
) -> World:
    clock = make_clock()
    policy = make_policy()
    settings = make_settings()
    lag = LagMonitor(policy)
    if usable_clock:
        lag.set_estimate(estimate())
    store = MarketStateStore(clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    tracker = UniverseTracker(settings, max_watched=25)
    names = (*TRADING, SETTLING)
    for label in ("fapi", "dapi"):
        listing = subset(captured_listing(label), names)
        store.set_listing(listing)
        tracker.update(listing, clock.monotonic_ns())
    loop_lag = LoopLagMonitor(clock, IdleWaiter(), window_ns=policy.lag_window_s * S)
    rtt = RestRttWindow()
    links, books = FakeLinks(), FakeBooks()
    proofs: dict[str, tuple[RestProof, ...]] = {}
    watched: list[str] = []
    state: dict[str, object] = {"estimate": estimate() if usable_clock else None, "resume": False}

    def current_estimate() -> OffsetEstimate | None:
        value = state["estimate"]
        assert value is None or isinstance(value, OffsetEstimate)
        return value

    publisher = VerdictPublisher(
        PublisherParts(
            clock=clock,
            policy=policy,
            book_policy=settings.book_policy(),
            store=store,
            tracker=tracker,
            lag=lag,
            loop_lag=loop_lag,
            rtt=rtt,
            books=books,
            links=links,
            proofs=lambda symbol: proofs.get(symbol, ()),
            estimate=current_estimate,
            resume=lambda _now: bool(state["resume"]),
            watched=lambda: tuple(watched),
            candles=lambda: candles,
            **({} if ask is None else {"ask_proof": ask}),
        )
    )
    return World(
        clock, store, tracker, lag, loop_lag, rtt, links, books, proofs, watched, state, publisher
    )


def by_kind(verdict: SymbolVerdict) -> dict[InputKind, InputVerdict]:
    return {item.kind: item for item in verdict.inputs}


def global_input(result: PassResult, kind: InputKind) -> InputVerdict:
    return next(item for item in result.global_verdict.inputs if item.kind is kind)


# --- small functions ---------------------------------------------------------------------------


def test_the_publish_period_is_one_second() -> None:
    assert PUBLISH_PERIOD_NS == S


def test_the_local_update_id_is_the_newest_id_of_the_top_and_the_book() -> None:
    world = make_world()
    world.top(BTC, 500)
    snapshot = world.store.snapshot(BTC)
    assert snapshot is not None
    assert local_update_id(snapshot) == 500
    assert local_update_id(replace(snapshot, book_last_update_id=900)) == 900
    assert local_update_id(replace(snapshot, book_last_update_id=300)) == 500


def test_without_a_top_there_is_no_local_id_even_with_a_book() -> None:
    world = make_world()
    bare = SymbolSnapshot(record=world.record(BTC))
    assert local_update_id(bare) is None
    assert local_update_id(replace(bare, book_last_update_id=7)) is None


def test_a_mark_is_from_rest_only_when_its_source_says_so() -> None:
    world = make_world()
    world.mark(BTC)
    world.mark(ETH, source=DataSource.REST)
    stream, rest = world.store.snapshot(BTC), world.store.snapshot(ETH)
    assert stream is not None
    assert rest is not None
    assert not mark_is_from_rest(stream.mark)
    assert not mark_is_from_rest(None)
    assert mark_is_from_rest(rest.mark)


def test_the_worst_input_is_the_highest_rank_and_the_first_of_equals() -> None:
    def verdict(kind: InputKind, state: DataState) -> InputVerdict:
        return InputVerdict(
            kind=kind,
            state=state,
            status=status_of(state),
            reasons=() if state is DataState.FRESH else (Reason.BOOK_DESYNC,),
        )

    fresh = verdict(InputKind.MARK, DataState.FRESH)
    stale = verdict(InputKind.BOOK_TOP, DataState.STALE)
    gap = verdict(InputKind.PRICE, DataState.GAP)
    other_stale = verdict(InputKind.BOOK, DataState.STALE)
    assert worst_input([fresh, stale, gap]) is gap
    assert worst_input([fresh, stale, other_stale]) is stale


# --- a healthy world ---------------------------------------------------------------------------


def test_a_healthy_world_is_fresh_and_its_gate_is_open() -> None:
    world = make_world()
    world.healthy()
    result = world.pass_()
    assert result.global_verdict.state is GlobalState.OK
    for symbol in TRADING:
        verdict = result.verdicts[symbol]
        assert verdict.state is DataState.FRESH
        assert verdict.gate_open
        assert verdict.ntc_codes == ()
        assert not verdict.provisional
        assert set(by_kind(verdict)) == {
            InputKind.CONNECTION,
            InputKind.MARK,
            InputKind.BOOK_TOP,
            InputKind.PRICE,
        }


def test_the_verdicts_are_stored_for_the_view() -> None:
    world = make_world()
    world.healthy()
    result = world.pass_()
    assert world.store.stored_verdict(BTC) is result.verdicts[BTC]
    assert world.store.stored_global_verdict() is result.global_verdict
    assert world.publisher.passes == 1
    assert result.as_of_mono_ns == world.now


def test_a_symbol_that_is_not_trading_is_neither_scored_nor_stored() -> None:
    world = make_world()
    world.healthy()
    result = world.pass_()
    assert SETTLING not in result.verdicts
    assert world.store.stored_verdict(SETTLING) is None
    assert result.excluded == 1
    assert result.scored == len(TRADING)
    assert result.listing_unknown == 0
    remembered = len(world.publisher.hysteresis)
    world.publisher.hysteresis.forget(SETTLING)
    assert len(world.publisher.hysteresis) == remembered  # nothing was kept about it


def test_a_symbol_that_is_not_trading_does_not_enter_the_breadth_share() -> None:
    world = make_world()
    world.healthy()
    result = world.pass_()
    breadth = global_input(result, InputKind.BREADTH)
    assert breadth.state is DataState.FRESH
    assert breadth.number("scored") == len(TRADING)  # six listed, five scored


# --- nothing is proven yet ---------------------------------------------------------------------


def test_a_world_that_has_received_nothing_is_unknown_and_not_a_feed_fault() -> None:
    world = make_world()
    result = world.pass_()
    for symbol in TRADING:
        verdict = result.verdicts[symbol]
        assert verdict.state is DataState.UNKNOWN
        assert not verdict.gate_open
    breadth = global_input(result, InputKind.BREADTH)
    assert breadth.state is DataState.UNKNOWN
    assert breadth.reasons == (Reason.BREADTH_NO_SYMBOLS,)
    assert result.global_verdict.state is GlobalState.UNKNOWN
    assert not result.global_verdict.allows_entries


def test_the_first_good_data_is_shown_at_once_after_a_start_that_was_unknown() -> None:
    world = make_world()
    world.pass_()  # nothing yet: UNKNOWN
    world.advance(1)
    world.healthy()
    result = world.pass_()
    for symbol in TRADING:
        assert result.verdicts[symbol].state is DataState.FRESH  # not held for clear_hold_s
        assert result.verdicts[symbol].gate_open
    assert result.global_verdict.state is GlobalState.OK


def test_when_most_symbols_are_stale_the_feed_is_at_fault_and_every_gate_is_closed() -> None:
    world = make_world()
    world.healthy(BTC, ETH)  # two of five symbols have data; three are UNKNOWN
    result = world.pass_()
    breadth = global_input(result, InputKind.BREADTH)
    assert breadth.state is DataState.STALE
    assert breadth.reasons == (Reason.BREADTH_FEED_FAULT,)
    assert result.global_verdict.state is GlobalState.NO_TRADE
    fresh = result.verdicts[BTC]
    assert fresh.own_state is DataState.FRESH  # its own data is fine ...
    assert not fresh.gate_open  # ... and the gate is closed anyway
    assert NoTradeCode.STALE_MARKET_DATA in fresh.ntc_codes


# --- the hysteresis ----------------------------------------------------------------------------


def test_a_worse_state_is_shown_at_once_and_a_better_one_only_after_the_clear_hold() -> None:
    world = make_world()
    world.healthy()
    assert world.pass_().verdicts[BTC].state is DataState.FRESH
    # the mark price of BTCUSDT stops: after data.max_age_ms.mark it is STALE, at once
    world.run(6, marks=[ETH, GOLD, TESLA, COIN])
    stale = world.pass_().verdicts[BTC]
    assert by_kind(stale)[InputKind.MARK].state is DataState.STALE
    assert stale.state.rank >= DataState.STALE.rank
    assert not stale.gate_open
    # the mark returns: the shown state clears only after 30 s of continuous good
    clear_hold = make_policy().clear_hold_s
    world.mark(BTC)
    world.run(clear_hold - 2)
    assert by_kind(world.pass_().verdicts[BTC])[InputKind.MARK].state is DataState.STALE
    world.run(4)
    assert by_kind(world.pass_().verdicts[BTC])[InputKind.MARK].state is DataState.FRESH


# --- the connections ---------------------------------------------------------------------------


def test_a_link_that_does_not_exist_makes_its_symbols_unknown_never_fresh() -> None:
    world = make_world()
    world.healthy()
    del world.links.facts[MARKET]  # the link of the mark prices is not there
    verdict = world.verdict(BTC)
    connection = by_kind(verdict)[InputKind.CONNECTION]
    assert connection.state is DataState.UNKNOWN
    assert connection.reasons == (Reason.LINK_NOT_LIVE,)
    assert not verdict.gate_open


def test_a_dead_link_makes_the_symbols_that_ride_it_disconnected() -> None:
    world = make_world()
    world.healthy()
    world.live(MARKET, phase=LinkPhase.RECONNECTING)
    verdict = world.verdict(BTC)
    assert by_kind(verdict)[InputKind.CONNECTION].state is DataState.DISCONNECTED
    assert by_kind(verdict)[InputKind.MARK].state is DataState.DISCONNECTED
    assert verdict.state is DataState.DISCONNECTED
    assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes


def test_a_symbol_depends_on_the_link_that_delivered_its_top() -> None:
    world = make_world()
    world.healthy()
    world.top(BTC, 200, connection=FOREIGN_LINK)  # BTCUSDT's top now rides another link
    world.live(FOREIGN_LINK, phase=LinkPhase.RECONNECTING)
    verdicts = world.pass_().verdicts
    assert by_kind(verdicts[BTC])[InputKind.CONNECTION].state is DataState.DISCONNECTED
    assert by_kind(verdicts[BTC])[InputKind.BOOK_TOP].state is DataState.DISCONNECTED
    assert verdicts[ETH].state is DataState.FRESH  # the others ride the universe links


def test_a_watched_symbol_also_depends_on_the_link_of_its_depth_stream() -> None:
    world = make_world()
    world.healthy()
    world.watched.append(BTC)
    world.books.links[BTC] = FOREIGN_LINK
    world.books.facts_by_symbol[BTC] = BookFacts(
        state=BookState.SYNCED,
        last_verified_mono_ns=world.now,
        top_mismatch_streak=0,
        resyncs_in_window=0,
    )
    world.live(FOREIGN_LINK, phase=LinkPhase.RECONNECTING)
    verdicts = world.pass_().verdicts
    assert by_kind(verdicts[BTC])[InputKind.CONNECTION].state is DataState.DISCONNECTED
    assert verdicts[ETH].state is DataState.FRESH


def test_the_global_verdict_lists_the_links_the_supervisor_reports() -> None:
    world = make_world()
    world.healthy()
    world.live(FOREIGN_LINK)
    result = world.pass_()
    assert [item.connection_id for item in result.global_verdict.connections] == sorted(
        [PUBLIC, MARKET, FOREIGN_LINK]
    )
    assert all(item.verdict.state is DataState.FRESH for item in result.global_verdict.connections)


# --- the mark price ----------------------------------------------------------------------------


def test_a_mark_from_the_rest_fallback_is_lagging_and_the_gate_stays_open() -> None:
    world = make_world()
    world.healthy()
    world.advance(2)
    world.live()
    world.mark(BTC, source=DataSource.REST)
    world.top(BTC, 101)
    verdict = world.verdict(BTC)
    mark = by_kind(verdict)[InputKind.MARK]
    assert mark.state is DataState.LAGGING
    assert mark.reasons == (Reason.MARK_FROM_REST,)
    assert verdict.state is DataState.LAGGING
    assert verdict.gate_open
    assert (
        by_kind(verdict)[InputKind.BOOK_TOP].state is DataState.FRESH
    )  # a REST mark is a heartbeat


def test_a_missing_mark_is_stale_and_the_book_top_cannot_be_called_idle() -> None:
    world = make_world()
    world.healthy()
    world.advance(SILENCE_CAP_S + 20)
    world.live()
    for symbol in (ETH, GOLD, TESLA, COIN):
        world.mark(symbol)  # BTCUSDT's mark price is missing
    world.proof(BTC, 100, age_s=3)  # a REST proof that would turn the silence into QUIET
    verdict = world.verdict(BTC)
    kinds = by_kind(verdict)
    assert kinds[InputKind.MARK].state is DataState.STALE
    assert kinds[InputKind.MARK].reasons == (Reason.HEARTBEAT_MISSING,)
    assert kinds[InputKind.BOOK_TOP].state is DataState.STALE
    assert kinds[InputKind.BOOK_TOP].reasons == (Reason.HEARTBEAT_MISSING,)


def test_a_session_that_is_closed_never_turns_a_stale_symbol_into_a_quiet_one() -> None:
    world = make_world()
    world.healthy()
    world.advance(SILENCE_CAP_S + 20)
    world.live()
    for symbol in (BTC, ETH, GOLD, COIN):
        world.mark(symbol)  # TSLAUSDT has no mark price: no heartbeat
    world.session(TESLA, SessionType.NO_TRADING)
    world.proof(TESLA, 100, age_s=3)
    top = by_kind(world.verdict(TESLA))[InputKind.BOOK_TOP]
    assert top.state is DataState.STALE
    assert top.reasons == (Reason.HEARTBEAT_MISSING,)


# --- quiet symbols and the proofs --------------------------------------------------------------


def silent_world(ask: Callable[[ContractVenue, int], bool] | None = None) -> World:
    """A healthy world in which nothing has changed for longer than the silence limit."""
    world = make_world(ask=ask)
    world.healthy()
    world.pass_()
    world.advance(SILENCE_CAP_S + 20)
    world.live()
    for symbol in TRADING:
        world.mark(symbol)
        world.proof(symbol, 100)  # every symbol is proven quiet: the feed as a whole is fine
    world.global_samples()
    return world


def top_input(world: World, symbol: str) -> InputVerdict:
    return by_kind(world.verdict(symbol))[InputKind.BOOK_TOP]


def test_a_silence_covered_by_a_rest_proof_is_quiet_and_the_gate_stays_open() -> None:
    world = silent_world()
    world.proof(ETH, 100)  # REST says the id is still 100: nothing happened
    verdict = world.verdict(ETH)
    top = by_kind(verdict)[InputKind.BOOK_TOP]
    assert top.state is DataState.QUIET
    assert top.reasons == (Reason.CONFIRMED_UNCHANGED,)
    assert verdict.state is DataState.QUIET
    assert verdict.gate_open


def test_a_quiet_symbol_of_a_closed_market_says_so() -> None:
    world = silent_world()
    world.session(TESLA, SessionType.NO_TRADING)
    world.proof(TESLA, 100)
    top = top_input(world, TESLA)
    assert top.state is DataState.QUIET
    assert top.reasons == (Reason.SESSION_CLOSED,)


def test_a_session_that_has_ended_no_longer_annotates() -> None:
    world = silent_world()
    world.session(TESLA, SessionType.NO_TRADING, ends_in_s=-1)  # ended a second ago
    world.proof(TESLA, 100)
    top = top_input(world, TESLA)
    assert top.state is DataState.QUIET
    assert top.reasons == (Reason.CONFIRMED_UNCHANGED,)


def test_a_silence_without_a_proof_is_stale_never_quiet() -> None:
    world = silent_world()
    del world.proofs[ETH]
    verdict = world.verdict(ETH)
    top = by_kind(verdict)[InputKind.BOOK_TOP]
    assert top.state is DataState.STALE
    assert top.reasons == (Reason.UNVERIFIED_SILENCE,)
    assert not verdict.gate_open
    assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes


@pytest.mark.parametrize(
    ("age_s", "state"),
    [
        (5, DataState.QUIET),
        (make_policy().verify_max_age_s, DataState.QUIET),  # exactly the limit still counts
        (make_policy().verify_max_age_s + 1, DataState.STALE),
    ],
)
def test_a_proof_covers_a_silence_only_while_it_is_young_enough(
    age_s: int, state: DataState
) -> None:
    world = silent_world()
    world.proof(ETH, 100, age_s=age_s)
    assert top_input(world, ETH).state is state


@pytest.mark.parametrize(
    ("age_s", "rest_id", "state"),
    [
        (0.5, 100, DataState.QUIET),  # level with the local state: no grace to wait for (H1-01)
        (1.9, 100, DataState.QUIET),
        (0.5, 500, DataState.STALE),  # ahead, inside data.verify_grace_ms: not evidence yet
        (1.9, 500, DataState.STALE),
        (2.0, 500, DataState.GAP),
    ],
)
def test_a_proof_ahead_is_evidence_only_after_its_grace_one_level_at_once(
    age_s: float, rest_id: int, state: DataState
) -> None:
    assert make_policy().verify_grace_ms == 2000
    world = silent_world()
    world.proof(ETH, rest_id, age_s=age_s)
    assert top_input(world, ETH).state is state


@dataclass
class EarlyProofs:
    """A fake of the reconciler's ``ask_proof``: records the asks, answers ``answer``."""

    answer: bool = True
    asked: list[tuple[ContractVenue, int]] = field(default_factory=list)

    def __call__(self, venue: ContractVenue, now_mono_ns: int) -> bool:
        self.asked.append((venue, now_mono_ns))
        return self.answer


def test_a_silent_real_time_top_without_a_proof_asks_for_one_and_is_fresh_while_it_comes() -> None:
    """Hardening finding H4-F1 (decision D10): the silence triggers a proof, not a verdict."""
    early = EarlyProofs()
    world = silent_world(early)
    del world.proofs[ETH]
    top = top_input(world, ETH)
    assert (top.state, top.reasons) == (DataState.FRESH, ())
    assert top.number("proof_pending") == 1
    assert (ContractVenue.USD_M, world.now) in early.asked
    assert all(venue is not ContractVenue.COIN_M for venue, _ in early.asked)  # all proven there


def test_a_silent_top_whose_proof_cannot_come_is_stale() -> None:
    early = EarlyProofs(answer=False)
    world = silent_world(early)
    del world.proofs[ETH]
    top = top_input(world, ETH)
    assert (top.state, top.reasons) == (DataState.STALE, (Reason.UNVERIFIED_SILENCE,))
    assert early.asked


def test_a_covered_silence_and_a_throttled_top_ask_for_no_early_proof() -> None:
    early = EarlyProofs()
    world = silent_world(early)
    assert top_input(world, ETH).state is DataState.QUIET
    assert early.asked == []
    del world.proofs[ETH]
    record = world.record(ETH)
    now_ms = world.clock.now_utc_ns() // MS
    world.store.apply_book_top(
        BookTopEvent(
            stream="!bookTicker",
            top=BookTop(
                symbol=ETH,
                bid=bid_of(record),
                bid_qty=BID_QTY,
                ask=ask_of(record),
                ask_qty=ASK_QTY,
                update_id=101,  # a change: the same id would not replace the top
                event_ms=now_ms,
                tx_ms=now_ms,
                source=DataSource.STREAM,
                venue_tag=1,
            ),
        ),
        world.receipt(),
        source_class=SourceClass.THROTTLED,
        connection=PUBLIC,
    )
    world.advance(SILENCE_CAP_S + 20)
    world.live()
    for symbol in TRADING:
        world.mark(symbol)
        world.proof(symbol, 100)  # every other silent top is covered again: only ETH could ask
    world.proofs.pop(ETH, None)
    snapshot = world.store.snapshot(ETH)
    assert snapshot is not None
    assert snapshot.top_throttled
    assert top_input(world, ETH).state is DataState.STALE  # the regular proof must cover it
    assert early.asked == []


def test_a_proof_taken_before_the_silence_began_does_not_cover_it() -> None:
    world = silent_world()
    world.proof(
        ETH, 100, age_s=SILENCE_CAP_S + 19
    )  # older than the last change of the top: ETH only
    world.live()
    assert top_input(world, ETH).state is DataState.STALE


def test_a_rest_row_ahead_of_the_local_state_is_a_gap() -> None:
    world = silent_world()
    world.proof(ETH, 500)  # the exchange is at id 500, the hub at 100
    verdict = world.verdict(ETH)
    top = by_kind(verdict)[InputKind.BOOK_TOP]
    assert top.state is DataState.GAP
    assert top.reasons == (Reason.REST_AHEAD,)
    assert not verdict.gate_open


def test_a_rest_row_with_the_same_id_and_another_top_is_a_desync() -> None:
    world = silent_world()
    world.proof(ETH, 100, matches=False)
    top = top_input(world, ETH)
    assert top.state is DataState.DESYNC
    assert top.reasons == (Reason.TOP_MISMATCH,)


# --- prices ------------------------------------------------------------------------------------


def test_a_crossed_top_is_crossed_and_closes_the_gate_with_the_book_code() -> None:
    world = make_world()
    world.healthy()
    world.advance(1)
    world.live()
    world.top(BTC, 101, crossed=True)
    verdict = world.verdict(BTC)
    price = by_kind(verdict)[InputKind.PRICE]
    assert price.state is DataState.CROSSED
    assert not verdict.gate_open
    assert NoTradeCode.MISSING_ORDER_BOOK in verdict.ntc_codes


def test_a_price_far_from_the_mark_is_invalid_after_its_hold() -> None:
    world = make_world()
    world.healthy()
    world.advance(1)
    world.live()
    world.top(BTC, 101, shift_ticks=50_000)  # far outside the percent band and the deviation
    result = world.pass_()
    price = by_kind(result.verdicts[BTC])[InputKind.PRICE]
    assert price.state is DataState.LAGGING  # shown as LAGGING while the hold runs
    assert Reason.HOLD_PENDING in price.reasons


# --- the order book of a watched symbol --------------------------------------------------------


def test_a_watched_symbol_without_book_facts_is_unknown_while_its_book_is_rebuilt() -> None:
    world = make_world()
    world.healthy()
    world.watched.append(BTC)  # no facts: the book is being rebuilt
    verdict = world.verdict(BTC)
    book = by_kind(verdict)[InputKind.BOOK]
    assert book.state is DataState.UNKNOWN
    assert book.reasons == (Reason.BOOK_SYNCING,)
    assert verdict.state is DataState.UNKNOWN
    assert not verdict.gate_open
    assert NoTradeCode.MISSING_ORDER_BOOK in verdict.ntc_codes


def test_a_watched_symbol_with_a_verified_book_is_fresh_and_a_desynced_one_is_not() -> None:
    world = make_world()
    world.healthy()
    world.watched.append(BTC)
    world.books.facts_by_symbol[BTC] = BookFacts(
        state=BookState.SYNCED,
        last_verified_mono_ns=world.now,
        top_mismatch_streak=0,
        resyncs_in_window=0,
    )
    good = world.verdict(BTC)
    assert by_kind(good)[InputKind.BOOK].state is DataState.FRESH
    assert good.state is DataState.FRESH
    world.books.facts_by_symbol[BTC] = replace(
        world.books.facts_by_symbol[BTC], state=BookState.DESYNC
    )
    bad = world.verdict(BTC)
    assert by_kind(bad)[InputKind.BOOK].state is DataState.DESYNC
    assert bad.state is DataState.DESYNC
    assert NoTradeCode.MISSING_ORDER_BOOK in bad.ntc_codes
    assert not bad.gate_open


def test_a_book_that_is_not_verified_for_long_is_unknown() -> None:
    world = make_world()
    world.healthy()
    world.watched.append(BTC)
    world.books.facts_by_symbol[BTC] = BookFacts(
        state=BookState.SYNCED,
        last_verified_mono_ns=world.now - (make_settings().book_verify_max_age_s + 1) * S,
        top_mismatch_streak=0,
        resyncs_in_window=0,
    )
    book = by_kind(world.verdict(BTC))[InputKind.BOOK]
    assert book.state is DataState.UNKNOWN
    assert book.reasons == (Reason.BOOK_UNVERIFIED,)


def test_a_symbol_that_is_not_watched_has_no_book_input_even_if_facts_exist() -> None:
    world = make_world()
    world.healthy()
    world.books.facts_by_symbol[ETH] = BookFacts(
        state=BookState.DESYNC,
        last_verified_mono_ns=None,
        top_mismatch_streak=0,
        resyncs_in_window=0,
    )
    verdict = world.verdict(ETH)
    assert InputKind.BOOK not in by_kind(verdict)
    assert verdict.state is DataState.FRESH


# --- candles -----------------------------------------------------------------------------------


def series(world: World, *, latest: bool = True) -> list[SeriesFacts]:
    now_ms = world.clock.now_utc_ns() // MS
    return [
        SeriesFacts(
            timeframe=frame,
            latest_closed_open_ms=last_closed_open_ms(now_ms, frame, 0) if latest else None,
            lookup=BarLookup.NOT_ASKED,
            hole_since_mono_ns=None,
            rest_mismatch=False,
        )
        for frame in (Timeframe.M15, Timeframe.H1, Timeframe.H4)
    ]


def test_without_a_candle_source_the_bars_are_not_critical() -> None:
    world = make_world()
    world.healthy()
    verdict = world.verdict(BTC)
    assert InputKind.CANDLES not in by_kind(verdict)
    assert verdict.state is DataState.FRESH


def test_a_candle_source_makes_the_bars_of_its_symbols_critical_and_only_theirs() -> None:
    candles = FakeCandles()
    world = make_world(candles=candles)
    world.healthy()
    candles.series[BTC] = series(world)
    verdicts = world.pass_().verdicts
    assert by_kind(verdicts[BTC])[InputKind.CANDLES].state is DataState.FRESH
    assert verdicts[BTC].state is DataState.FRESH
    assert InputKind.CANDLES not in by_kind(verdicts[ETH])  # no series, no requirement


def test_a_symbol_whose_bars_are_missing_is_unknown_and_its_gate_is_closed() -> None:
    candles = FakeCandles()
    world = make_world(candles=candles)
    world.healthy()
    candles.series[BTC] = series(world, latest=False)
    verdict = world.verdict(BTC)
    bars = by_kind(verdict)[InputKind.CANDLES]
    assert bars.state is DataState.UNKNOWN
    assert Reason.CANDLES_MISSING in bars.reasons
    assert not verdict.gate_open


def test_bars_cannot_be_judged_without_a_usable_clock() -> None:
    candles = FakeCandles()
    world = make_world(candles=candles, usable_clock=False)
    world.healthy()
    candles.series[BTC] = series(world)
    bars = by_kind(world.verdict(BTC))[InputKind.CANDLES]
    assert bars.state is DataState.UNKNOWN
    assert Reason.CLOCK_UNUSABLE in bars.reasons


# --- the exchange clock and the gate as a change ------------------------------------------------

BAR_GRACE_MS = 8000
"""``data.max_age_ms.bar_close``: a closed bar is due this long after its close."""
QUARTER_MS = 900_000
EXCHANGE_BEHIND_MS = -60_000
"""The test exchange clock runs a minute behind the host clock (the live offset is -147 ms)."""


def next_due_ms(after_ms: int) -> int:
    """The first moment after ``after_ms`` at which a 15m bar becomes due."""
    first = (after_ms - BAR_GRACE_MS - (QUARTER_MS - 1)) // QUARTER_MS + 1
    return first * QUARTER_MS + (QUARTER_MS - 1) + BAR_GRACE_MS


def series_at(exchange_ms: int) -> list[SeriesFacts]:
    """Frames that hold exactly the bars that are due at ``exchange_ms`` (up to date there)."""
    return [
        SeriesFacts(
            timeframe=frame,
            latest_closed_open_ms=last_closed_open_ms(exchange_ms, frame, BAR_GRACE_MS),
            lookup=BarLookup.NOT_ASKED,
            hole_since_mono_ns=None,
            rest_mismatch=False,
        )
        for frame in (Timeframe.M15, Timeframe.H1, Timeframe.H4)
    ]


def test_the_exchange_time_is_the_host_time_plus_the_offset_and_decides_which_bars_are_due() -> (
    None
):
    """Review B-11 (T13-06): a wrong sign shifts the due time by twice the offset.

    The exchange clock is a minute behind. Ten seconds before a 15m bar becomes due on the exchange
    clock, the host clock is already 50 seconds past that moment: the bars held are the ones due
    on the exchange clock, so the series is up to date. With the offset subtracted instead of
    added, the host-side time would be 110 seconds past the moment and the bar would look overdue.
    """
    candles = FakeCandles()
    world = make_world(candles=candles)
    world.state["estimate"] = estimate(offset_ms=EXCHANGE_BEHIND_MS)
    due = next_due_ms(world.clock.now_utc_ns() // MS)
    world.clock.advance_ns((due + 50_000 - world.clock.now_utc_ns() // MS) * MS)
    world.healthy()
    host_ms = world.clock.now_utc_ns() // MS
    assert host_ms == due + 50_000
    candles.series[BTC] = series_at(host_ms + EXCHANGE_BEHIND_MS)
    bars = by_kind(world.verdict(BTC))[InputKind.CANDLES]
    assert (bars.state, bars.reasons) == (DataState.FRESH, ())


def test_the_session_edge_is_judged_on_the_exchange_clock() -> None:
    """Review B-11 (T13-06): the session of the exchange that ended 30 s ago by the host clock is
    still running for another 30 s on the exchange clock, which is a minute behind."""
    world = silent_world()
    world.state["estimate"] = estimate(offset_ms=EXCHANGE_BEHIND_MS)
    world.session(TESLA, SessionType.NO_TRADING, ends_in_s=-30)
    world.proof(TESLA, 100)
    top = top_input(world, TESLA)
    assert top.state is DataState.QUIET
    assert top.reasons == (Reason.SESSION_CLOSED,)


def test_a_gate_that_closes_with_an_unchanged_state_is_still_a_change_for_the_subscribers() -> None:
    """Review B-12 (T13-10): a reconnect storm closes every gate and moves no symbol state."""
    world = make_world()
    world.healthy()
    first = world.pass_()
    assert all(first.verdicts[symbol].gate_open for symbol in TRADING)
    assert set(first.changed) == set(TRADING)  # the first pass reports every symbol as new
    assert world.pass_().changed == ()  # nothing moved
    storm = make_policy().reconnect_storm_n
    world.links.reconnects = tuple(world.now - index * S for index in range(storm))
    second = world.pass_()
    assert all(not second.verdicts[symbol].gate_open for symbol in TRADING)
    assert all(second.verdicts[symbol].state is first.verdicts[symbol].state for symbol in TRADING)
    assert set(second.changed) == set(TRADING)
    assert second.global_changed
    assert world.pass_().changed == ()  # and the next pass is quiet again


# --- the listing -------------------------------------------------------------------------------


def test_a_listing_that_is_too_old_admits_nothing() -> None:
    world = make_world()
    world.healthy()
    limit = 3 * make_settings().exchange_info_refresh_s
    world.advance(limit + 1)  # nobody read the listing again
    world.live()
    for symbol in TRADING:
        world.mark(symbol)
        world.top(symbol, 200)
    result = world.pass_()
    assert result.listing_unknown == len(TRADING) + 1  # the settling contract is not excused either
    assert result.scored == 0
    assert result.excluded == 0
    for symbol in TRADING:
        verdict = result.verdicts[symbol]
        assert verdict.state is DataState.UNKNOWN
        assert Reason.LISTING_STALE in verdict.reasons
        assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes
        assert not verdict.gate_open


# --- the global inputs -------------------------------------------------------------------------


def test_an_unusable_clock_makes_the_latency_unknown_and_closes_every_gate() -> None:
    world = make_world(usable_clock=False)
    world.healthy()
    result = world.pass_()
    latency = global_input(result, InputKind.LATENCY)
    assert latency.state is DataState.UNKNOWN
    assert result.global_verdict.state is GlobalState.UNKNOWN
    assert result.global_verdict.ntc_codes == (NoTradeCode.STALE_MARKET_DATA,)  # nothing measured
    for symbol in TRADING:
        assert not result.verdicts[symbol].gate_open
        assert result.verdicts[symbol].state is DataState.UNKNOWN  # the floor of an unknown feed


def test_a_slow_stream_degrades_every_symbol_but_keeps_the_gates_open() -> None:
    world = make_world()
    world.healthy()
    world.advance(1)
    world.live()
    now_ms = world.clock.now_utc_ns() // MS
    for index in range(20):  # elements 2 s late: above the 1.5 s warning, below the 3 s limit
        world.lag.observe(world.now + index, world.clock.now_utc_ns(), now_ms - 2_000)
    for symbol in TRADING:
        world.mark(symbol)
        world.top(symbol, 200)
    result = world.pass_()
    assert global_input(result, InputKind.LATENCY).state is DataState.LAGGING
    assert result.global_verdict.state is GlobalState.DEGRADED
    for symbol in TRADING:
        assert result.verdicts[symbol].state is DataState.LAGGING
        assert result.verdicts[symbol].gate_open


def test_a_reconnect_storm_closes_the_feed_and_a_burst_only_warns() -> None:
    world = make_world()
    world.healthy()
    policy = make_policy()
    now = world.now
    world.links.reconnects = tuple(now - index * S for index in range(policy.reconnect_warn_n))
    burst = world.pass_()
    assert global_input(burst, InputKind.RECONNECTS).state is DataState.LAGGING
    assert burst.global_verdict.state is GlobalState.DEGRADED
    assert burst.verdicts[BTC].gate_open
    world.links.reconnects = tuple(now - index * S for index in range(policy.reconnect_storm_n))
    storm = world.pass_()
    assert global_input(storm, InputKind.RECONNECTS).state is DataState.STALE
    assert storm.global_verdict.state is GlobalState.NO_TRADE
    assert not storm.verdicts[BTC].gate_open


def test_reconnects_outside_the_window_do_not_count() -> None:
    world = make_world()
    world.healthy()
    policy = make_policy()
    old = world.now - (policy.reconnect_storm_window_s + 1) * S
    world.links.reconnects = tuple(old - index for index in range(policy.reconnect_storm_n))
    result = world.pass_()
    assert global_input(result, InputKind.RECONNECTS).state is DataState.FRESH


@pytest.mark.parametrize(
    ("rtt_ms", "state", "global_state"),
    [
        (300.0, DataState.FRESH, GlobalState.OK),
        (1500.0, DataState.LAGGING, GlobalState.DEGRADED),
        (5000.0, DataState.STALE, GlobalState.NO_TRADE),
    ],
)
def test_the_rest_round_trip_is_judged_per_host(
    rtt_ms: float, state: DataState, global_state: GlobalState
) -> None:
    world = make_world()
    world.healthy()
    for _ in range(REST_RTT_SAMPLES):  # the window keeps the last eight of a host
        world.rtt.add("fapi", world.now, rtt_ms)
        world.rtt.add("dapi", world.now, 300.0)
    result = world.pass_()
    assert global_input(result, InputKind.REST_RTT).state is state
    assert result.global_verdict.state is global_state


def test_a_rest_path_that_went_quiet_is_unknown_by_the_age_of_its_samples() -> None:
    world = make_world()
    world.healthy()
    world.advance(make_policy().verify_max_age_s + 1)
    world.live()
    for symbol in TRADING:
        world.mark(symbol)
        world.top(symbol, 200)
    rtt = global_input(world.pass_(), InputKind.REST_RTT)
    assert rtt.state is DataState.UNKNOWN
    assert rtt.reasons == (Reason.REST_RTT_UNMEASURED,)


def test_a_blocked_event_loop_is_a_global_fault() -> None:
    world = make_world()
    world.healthy()
    policy = make_policy()
    for _ in range(10):
        world.loop_lag.record(world.now, world.now + (policy.loop_lag_fail_ms + 1) * MS)
    result = world.pass_()
    assert global_input(result, InputKind.LOOP_LAG).state is DataState.STALE
    assert result.global_verdict.state is GlobalState.NO_TRADE
    assert NoTradeCode.ABNORMAL_LATENCY in result.global_verdict.ntc_codes


def test_a_pending_resume_makes_every_symbol_unknown_until_it_is_repaired() -> None:
    world = make_world()
    world.healthy()
    world.state["resume"] = True
    result = world.pass_()
    resume = global_input(result, InputKind.RESUME)
    assert resume.state is DataState.UNKNOWN
    assert Reason.RESYNC_PENDING in resume.reasons
    assert result.global_verdict.state is GlobalState.UNKNOWN
    for symbol in TRADING:
        assert result.verdicts[symbol].state is DataState.UNKNOWN
        assert not result.verdicts[symbol].gate_open


# --- changes -----------------------------------------------------------------------------------


def test_the_changes_of_a_pass_are_the_symbols_whose_state_or_gate_differ() -> None:
    world = make_world()
    world.healthy()
    first = world.pass_()
    assert set(first.changed) == set(TRADING)
    assert first.global_changed
    second = world.pass_()
    assert second.changed == ()
    assert not second.global_changed
    world.advance(8)  # BTCUSDT's mark price has not come: STALE
    world.live()
    for symbol in (ETH, GOLD, TESLA, COIN):
        world.mark(symbol)
        world.top(symbol, 200)
    third = world.pass_()
    assert BTC in third.changed
    assert ETH not in third.changed


def test_forgetting_a_symbol_lists_it_as_changed_again() -> None:
    world = make_world()
    world.healthy()
    world.pass_()
    world.publisher.forget([BTC])
    assert world.pass_().changed == (BTC,)


def test_the_global_inputs_are_remembered_under_one_subject() -> None:
    world = make_world()
    world.healthy()
    world.pass_()
    assert world.publisher.hysteresis.transitions("global", InputKind.BREADTH) == 1


# --- the resume tracker ------------------------------------------------------------------------


def never(_since: int) -> bool:
    return False


def test_the_resume_tracker_is_not_pending_until_the_epoch_changes() -> None:
    tracker = ResumeTracker()
    before = tracker.pending
    answer = tracker.update(0, 100, never)
    assert (before, answer, tracker.pending) == (False, False, False)


def test_a_new_epoch_is_pending_until_the_repair_is_complete_since_that_moment() -> None:
    tracker = ResumeTracker()
    seen: list[int] = []

    def repaired(since: int) -> bool:
        seen.append(since)
        return len(seen) >= 3

    answers = [tracker.update(1, moment, repaired) for moment in (500, 600, 700)]
    assert answers == [True, True, False]
    assert seen == [500, 500, 500]  # always asked about the moment the epoch changed
    assert tracker.update(1, 800, never) is False  # no new epoch: nothing pending
    assert tracker.pending is False


def test_a_second_invalidation_restarts_the_repair() -> None:
    tracker = ResumeTracker()
    assert tracker.update(1, 500, never)
    seen: list[int] = []

    def asked(since: int) -> bool:
        seen.append(since)
        return False

    assert tracker.update(2, 900, asked)
    assert seen == [900]


def test_a_repair_that_is_complete_at_once_is_not_pending() -> None:
    tracker = ResumeTracker()
    assert not tracker.update(3, 100, lambda _since: True)
    assert not tracker.pending
