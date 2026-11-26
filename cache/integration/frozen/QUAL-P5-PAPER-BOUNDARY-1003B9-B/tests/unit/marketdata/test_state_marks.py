"""The state store and mark prices, sessions and klines: filters, counters, the captured arrays.

The two ``!markPrice@arr@1s`` frames of one second (745 and 217 rows, 962 in all: 924 listed USD-M
symbols, 30 COIN-M symbols and the 8 ghost symbols) go through the real decoder into a store of the
whole captured universe.
"""

from tests.unit.binance_market.support import family, load_mark_arrays
from tests.unit.domain.market_support import kline_bar, make_record
from tests.unit.marketdata.support import (
    EVENT_MS,
    MS,
    RecordingMarketSourceWriter,
    World,
    full_universe,
    listing_of,
    make_clock,
    make_policy,
    make_world,
    mark_event,
    receipt_at,
    tick,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.state import ApplyResult, MarkApply, MarketStateStore, Receipt
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_models import DataSource, SessionType
from trader_domain.market_ports import KlineEvent, MarkPriceEvents, SessionEvent
from trader_domain.stream_seam import StreamFrame

CONNECTION = "fstream/market"
GHOSTS = frozenset(
    {
        "AERGOUSDT",
        "BDXNUSDT",
        "BNBBTC",
        "BTCSTUSDT",
        "EOSUSDT",
        "FRONTUSDT",
        "MATICUSDT",
        "SXPUSDT",
    }
)
"""The ghost symbols of the mark array (LIVE 2026-10-10): not in the listing, sent every second."""


def apply(
    world: World,
    event: MarkPriceEvents,
    *,
    late_ms: int | None = 100,
    connection: str | None = None,
) -> MarkApply:
    receipt = receipt_at(world.clock, late_ms=late_ms)
    return world.store.apply_mark(event, receipt, connection=connection or CONNECTION)


# --- a frame of marks --------------------------------------------------------------------------


def test_a_mark_price_is_stored_with_the_moment_it_was_received() -> None:
    world = make_world()
    result = apply(world, mark_event(tick("BTCUSDT"), tick("ETHUSDT")))
    assert result == MarkApply(applied=2, ghosts=0, venue_mismatches=0, overage=0, regressions=0)
    snapshot = world.store.snapshot("ETHUSDT")
    assert snapshot is not None
    assert snapshot.mark is not None
    assert snapshot.mark.symbol == "ETHUSDT"
    assert snapshot.mark_received_mono_ns == world.clock.monotonic_ns()
    assert snapshot.top is None
    links = world.store.links("ETHUSDT")
    assert links is not None
    assert links.mark == CONNECTION
    assert world.store.counters.marks_applied == 2


def test_a_single_object_frame_works_like_an_array_of_one() -> None:
    world = make_world()
    result = apply(world, mark_event(tick("BTCUSDT"), array=False))
    assert result.applied == 1


def test_ghosts_and_the_other_host_family_are_refused_element_by_element() -> None:
    world = make_world()
    frame = mark_event(
        tick("BTCUSDT"),
        tick("AERGOUSDT"),
        tick("ETHUSDT", venue_tag=2),
        tick("BTCUSD_PERP", venue_tag=2),
        tick("EOSUSDT"),
    )
    result = apply(world, frame)
    assert result == MarkApply(applied=2, ghosts=2, venue_mismatches=1, overage=0, regressions=0)
    counters = world.store.counters
    assert (counters.ghost_rows, counters.st_mismatches) == (2, 1)
    assert counters.ghost_samples == ("AERGOUSDT", "EOSUSDT")
    ethusdt = world.store.snapshot("ETHUSDT")
    assert ethusdt is not None
    assert ethusdt.mark is None  # its row named the other family: not stored


def test_an_older_mark_price_is_a_regression_and_an_equal_one_is_accepted() -> None:
    world = make_world()
    apply(world, mark_event(tick("BTCUSDT", event_ms=EVENT_MS)))
    stored = world.store.snapshot("BTCUSDT")
    older = apply(world, mark_event(tick("BTCUSDT", event_ms=EVENT_MS - 1_000)))
    assert older.regressions == 1
    assert older.applied == 0
    assert world.store.snapshot("BTCUSDT") is stored
    assert world.store.counters.mark_regressions == 1
    equal = apply(world, mark_event(tick("BTCUSDT", event_ms=EVENT_MS)))
    assert equal.applied == 1  # a second source of the same heartbeat still proves the stream lives


def test_the_lag_of_a_frame_is_sampled_once_whatever_its_size() -> None:
    world = make_world()
    ticks = [tick("BTCUSDT"), tick("ETHUSDT"), tick("AERGOUSDT")]
    apply(world, mark_event(*ticks))
    assert world.lag.stats(world.clock.monotonic_ns()).n == 1


def test_a_frame_that_is_too_old_is_dropped_whole_but_sampled_once() -> None:
    world = make_world()
    late = world.policy.max_msg_age_ms + 1
    result = apply(world, mark_event(tick("BTCUSDT"), tick("ETHUSDT")), late_ms=late)
    assert result == MarkApply(applied=0, ghosts=0, venue_mismatches=0, overage=2, regressions=0)
    assert world.store.counters.overage_dropped == 2
    stats = world.lag.stats(world.clock.monotonic_ns())
    assert (stats.n, stats.p50) == (1, float(late))
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.mark is None


def test_a_rest_fallback_mark_is_never_age_checked_or_sampled() -> None:
    world = make_world()
    rest = tick("BTCUSDT", event_ms=EVENT_MS - 60_000, source=DataSource.REST, venue_tag=None)
    result = apply(world, mark_event(rest, array=False), late_ms=0)
    assert result.applied == 1
    assert world.lag.stats(world.clock.monotonic_ns()).n == 0


def test_the_elements_the_decoder_could_not_read_are_counted_with_up_to_three_samples() -> None:
    world = make_world()
    frame = mark_event(
        tick("BTCUSDT"), rejected=5, samples=("one bad row", "two bad rows", "three bad rows")
    )
    apply(world, frame)
    counters = world.store.counters
    assert counters.mark_rows_rejected == 5
    assert counters.malformed_samples == ("one bad row", "two bad rows", "three bad rows")


def test_an_empty_frame_changes_nothing() -> None:
    world = make_world()
    result = apply(world, mark_event(array=True))
    assert result == MarkApply(applied=0, ghosts=0, venue_mismatches=0, overage=0, regressions=0)
    assert world.lag.stats(world.clock.monotonic_ns()).n == 0


def test_a_status_other_than_trading_still_stores_its_mark_price() -> None:
    world = make_world()
    world.store.set_listing(
        listing_of(
            make_record(),
            make_record(symbol="OLDUSDT", pair="OLDUSDT", base_asset="OLD", status_raw="SETTLING"),
        )
    )
    assert world.store.is_excluded("OLDUSDT")
    assert not world.store.is_excluded("BTCUSDT")
    result = apply(world, mark_event(tick("OLDUSDT")))
    assert result.applied == 1
    snapshot = world.store.snapshot("OLDUSDT")
    assert snapshot is not None
    assert snapshot.mark is not None


def test_an_unknown_symbol_counts_as_excluded() -> None:
    assert make_world().store.is_excluded("NOPE")


# --- the captured arrays -----------------------------------------------------------------------


def captured_store() -> tuple[MarketStateStore, LagMonitor]:
    clock = make_clock()
    policy = make_policy()
    lag = LagMonitor(policy)
    store = MarketStateStore(clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    for listing in full_universe():
        store.set_listing(listing)
    return store, lag


def test_the_captured_arrays_store_954_symbols_and_drop_the_8_ghosts() -> None:
    store, _ = captured_store()
    decoder = BinanceStreamDecoder()
    clock = make_clock()
    totals = []
    for text in load_mark_arrays().values():
        event = decoder.decode(text)
        assert isinstance(event, MarkPriceEvents)
        receipt = Receipt(mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns())
        totals.append(store.apply_mark(event, receipt, connection="fstream/market"))
    assert sum(item.applied for item in totals) == 954
    assert sum(item.ghosts for item in totals) == 8
    assert sum(item.venue_mismatches for item in totals) == 0
    counters = store.counters
    assert counters.ghost_rows == 8
    assert set(counters.ghost_samples) == GHOSTS  # eight is below the ten that are kept
    held = [item for item in store.snapshots() if item.mark is not None]
    assert len(held) == 954
    assert not any(item.record.symbol in GHOSTS for item in store.snapshots())


def test_the_captured_arrays_give_the_30_coin_m_symbols_their_marks_through_st_2() -> None:
    store, _ = captured_store()
    decoder = BinanceStreamDecoder()
    clock = make_clock()
    for text in load_mark_arrays().values():
        event = decoder.decode(text)
        assert isinstance(event, MarkPriceEvents)
        store.apply_mark(
            event,
            Receipt(mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns()),
            connection="fstream/market",
        )
    coin = [
        item
        for item in store.snapshots()
        if item.record.family in (ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY)
    ]
    assert len(coin) == 30
    assert all(item.mark is not None and item.mark.venue_tag == 2 for item in coin)


def test_135_symbols_that_are_not_trading_have_marks_and_are_excluded() -> None:
    store, _ = captured_store()
    decoder = BinanceStreamDecoder()
    clock = make_clock()
    for text in load_mark_arrays().values():
        event = decoder.decode(text)
        assert isinstance(event, MarkPriceEvents)
        store.apply_mark(
            event,
            Receipt(mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns()),
            connection="fstream/market",
        )
    excluded = [item for item in store.snapshots() if not item.record.is_trading]
    assert len(excluded) == 135  # 134 SETTLING and 1 PENDING_TRADING
    assert all(item.mark is not None for item in excluded)
    assert all(store.is_excluded(item.record.symbol) for item in excluded)


def test_a_replayed_array_is_accepted_again_but_an_older_one_is_not() -> None:
    store, _ = captured_store()
    decoder = BinanceStreamDecoder()
    clock = make_clock()
    receipt = Receipt(mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns())
    first = decoder.decode(load_mark_arrays()["mark_array_217_rows"])
    assert isinstance(first, MarkPriceEvents)
    assert store.apply_mark(first, receipt, connection="fstream/market").applied == 217
    assert store.apply_mark(first, receipt, connection="fstream/market").applied == 217
    older = MarkPriceEvents(
        stream=first.stream,
        ticks=tuple(
            type(item)(
                symbol=item.symbol,
                mark=item.mark,
                index=item.index,
                next_funding_ms=item.next_funding_ms,
                event_ms=item.event_ms - 5 * 1000,
                source=item.source,
                venue_tag=item.venue_tag,
            )
            for item in first.ticks
        ),
        is_array=True,
    )
    assert store.apply_mark(older, receipt, connection="fstream/market").regressions == 217


# --- sessions ----------------------------------------------------------------------------------


def session_events() -> list[SessionEvent]:
    decoder = BinanceStreamDecoder()
    events = [decoder.decode(sample.text) for sample in family("trading_session")]
    assert all(isinstance(event, SessionEvent) for event in events)
    return [event for event in events if isinstance(event, SessionEvent)]


def test_a_session_goes_to_every_symbol_of_its_market_group_and_to_no_other() -> None:
    store, _ = captured_store()
    clock = make_clock()
    receipt = Receipt(mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns())
    equity = next(event for event in session_events() if event.state.group is SessionGroup.EQUITY)
    carriers = store.apply_session(equity, receipt)
    assert carriers == 179  # the EQUITY TradFi symbols of the listing
    for snapshot in store.snapshots():
        if snapshot.record.session_group is SessionGroup.EQUITY:
            assert snapshot.session == equity.state
            assert snapshot.session_received_mono_ns == receipt.mono_ns
        else:
            assert snapshot.session is None
    assert store.counters.sessions_applied == 1


def test_all_six_groups_are_closed_in_the_capture() -> None:
    store, _ = captured_store()
    clock = make_clock()
    receipt = Receipt(mono_ns=clock.monotonic_ns(), utc_ns=clock.now_utc_ns())
    events = session_events()
    assert len(events) == 6
    for event in events:
        store.apply_session(event, receipt)
    annotated = [item for item in store.snapshots() if item.session is not None]
    assert len(annotated) == 179 + 8 + 8 + 15 + 2 + 1  # EQUITY, COMMODITY, KR, HK, CN, FX
    assert all(
        item.session is not None and item.session.session_type is SessionType.NO_TRADING
        for item in annotated
    )
    # coins, indexes and pre-IPO symbols have no schedule key and carry no session
    assert all(
        item.session is None
        for item in store.snapshots()
        if item.record.session_group is SessionGroup.NONE
    )


def test_a_symbol_listed_later_gets_the_session_that_its_group_already_has() -> None:
    world = make_world()
    equity = next(event for event in session_events() if event.state.group is SessionGroup.EQUITY)
    world.store.apply_session(equity, receipt_at(world.clock))
    world.store.set_listing(
        listing_of(
            make_record(),
            make_record(
                symbol="TSLAUSDT",
                pair="TSLAUSDT",
                base_asset="TSLA",
                contract_type_raw="TRADIFI_PERPETUAL",
                underlying_raw="EQUITY",
            ),
        )
    )
    snapshot = world.store.snapshot("TSLAUSDT")
    assert snapshot is not None
    assert snapshot.session == equity.state
    other = world.store.snapshot("BTCUSDT")
    assert other is not None
    assert other.session is None


# --- klines ------------------------------------------------------------------------------------


def kline(symbol: str = "BTCUSDT") -> KlineEvent:
    return KlineEvent(
        stream=f"{symbol.lower()}@kline_1m",
        symbol=symbol,
        interval="1m",
        bar=kline_bar(),
        closed=True,
        event_ms=EVENT_MS,
    )


def test_a_kline_of_a_listed_symbol_goes_to_the_handler() -> None:
    world = make_world()
    seen: list[tuple[KlineEvent, Receipt]] = []
    world.store.set_kline_handler(lambda event, receipt: seen.append((event, receipt)))
    receipt = receipt_at(world.clock)
    assert world.store.apply_kline(kline(), receipt) is ApplyResult.APPLIED
    assert len(seen) == 1
    assert seen[0][1] is receipt
    assert world.store.counters.klines_seen == 1


def test_a_kline_without_a_handler_is_counted_as_unhandled() -> None:
    world = make_world()
    assert world.store.apply_kline(kline(), receipt_at(world.clock)) is ApplyResult.APPLIED
    counters = world.store.counters
    assert (counters.klines_seen, counters.klines_unhandled) == (1, 1)


def test_a_kline_of_a_symbol_that_is_not_listed_is_a_ghost_and_never_reaches_the_handler() -> None:
    world = make_world()
    seen: list[KlineEvent] = []
    world.store.set_kline_handler(lambda event, _receipt: seen.append(event))
    assert world.store.apply_kline(kline("AERGOUSDT"), receipt_at(world.clock)) is (
        ApplyResult.GHOST
    )
    assert seen == []
    counters = world.store.counters
    assert (counters.ghost_rows, counters.ghost_samples) == (1, ("AERGOUSDT",))


def test_the_handler_can_be_removed() -> None:
    world = make_world()
    seen: list[KlineEvent] = []
    world.store.set_kline_handler(lambda event, _receipt: seen.append(event))
    world.store.set_kline_handler(None)
    world.store.apply_kline(kline(), receipt_at(world.clock))
    assert seen == []


def test_the_receipt_of_a_frame_can_be_built_from_the_seam_frame() -> None:
    frame = StreamFrame(
        text="{}", received_mono_ns=5 * MS, received_utc_ns=7 * MS, sequence=1, size_bytes=2
    )
    assert Receipt.from_frame(frame) == Receipt(mono_ns=5 * MS, utc_ns=7 * MS)
