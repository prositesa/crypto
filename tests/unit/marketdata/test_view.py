"""The market view: the read side of the hub, its verdicts and what it will never say.

The view is the part Phase 4 reads. It never returns None for a verdict, never serves a verdict
older than the publisher can have meant it to be, and offers no write and no exit path (the gate
is an entry gate only).
"""

import inspect
from dataclasses import FrozenInstanceError
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.domain.market_support import make_record
from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.marketdata.support import (
    RecordingMarketSourceWriter,
    S,
    World,
    full_universe,
    listing_of,
    make_clock,
    make_policy,
    make_world,
    receipt_at,
    top_event,
)
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.state import (
    VERDICT_MAX_AGE_NS,
    MarketStateStore,
    MarketViewImpl,
    SourceClass,
)
from trader_domain.contract_family import ContractFamily, SessionGroup
from trader_domain.market_quality import (
    DataState,
    GlobalState,
    InputKind,
    NoTradeCode,
    Reason,
    evaluate_breadth,
)
from trader_domain.order_book import DepthSnapshot, LocalOrderBook

if TYPE_CHECKING:
    from trader_domain.market_ports import MarketView


def publish(world: World, symbol: str = "BTCUSDT") -> None:
    record = world.store.record(symbol)
    assert record is not None
    now = world.clock.monotonic_ns()
    verdict = symbol_verdict(record, global_verdict=make_global(now=now), now=now)
    world.store.publish_verdicts({symbol: verdict}, make_global(now=now))


def test_the_view_is_a_market_view() -> None:
    world = make_world()
    view: MarketView = world.view
    assert view.symbols(None) == world.store.symbols(None)


def test_the_view_offers_the_five_reads_of_the_port_and_nothing_else() -> None:
    public = {name for name in dir(MarketViewImpl) if not name.startswith("_")}
    assert public == {"symbol", "symbols", "book", "verdict", "global_verdict"}


def test_a_verdict_takes_no_purpose_so_no_exit_path_can_ask_for_a_different_answer() -> None:
    assert list(inspect.signature(MarketViewImpl.verdict).parameters) == ["self", "symbol"]
    assert list(inspect.signature(MarketViewImpl.global_verdict).parameters) == ["self"]


# --- snapshots, lists and books ----------------------------------------------------------------


def test_symbol_returns_the_snapshot_or_none() -> None:
    world = make_world()
    assert world.view.symbol("BTCUSDT") is world.store.snapshot("BTCUSDT")
    assert world.view.symbol("NOPE") is None


def test_symbols_are_sorted_and_filtered_by_family() -> None:
    world = make_world()
    assert world.view.symbols(None) == ("BTCUSDT", "BTCUSD_PERP", "ETHUSDT")
    assert world.view.symbols(ContractFamily.COIN_M_PERPETUAL) == ("BTCUSD_PERP",)
    assert isinstance(world.view.symbols(None), tuple)


def test_a_returned_snapshot_cannot_be_changed() -> None:
    world = make_world()
    world.store.apply_book_top(
        top_event(),
        receipt_at(world.clock, late_ms=10),
        source_class=SourceClass.REALTIME,
        connection="fstream/public",
    )
    snapshot = world.view.symbol("BTCUSDT")
    assert snapshot is not None
    with pytest.raises(FrozenInstanceError):
        snapshot.top = None  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        snapshot.book_state = None  # type: ignore[misc,assignment]
    with pytest.raises(AttributeError):
        snapshot.extra = 1  # type: ignore[attr-defined]
    assert world.view.symbol("BTCUSDT") is snapshot


def test_the_book_is_the_stores_book_view() -> None:
    world = make_world()
    assert world.view.book("BTCUSDT", None) is None
    book = LocalOrderBook("BTCUSDT", 10, 1)
    book.load_snapshot(
        DepthSnapshot(
            last_update_id=5,
            event_ms=1,
            tx_ms=1,
            bids=((Decimal(9), Decimal(1)),),
            asks=((Decimal(11), Decimal(1)),),
        )
    )
    world.store.attach_book("BTCUSDT", book, "fstream/public")
    view = world.view.book("BTCUSDT", 1)
    assert view is not None
    assert view.last_update_id == 5
    assert world.view.book("ETHUSDT", 1) is None


# --- verdicts ----------------------------------------------------------------------------------


def test_the_verdict_of_an_unknown_symbol_is_excluded_with_the_gate_closed() -> None:
    world = make_world()
    verdict = world.view.verdict("AERGOUSDT")
    assert verdict.excluded
    assert not verdict.gate_open
    assert verdict.reasons == (Reason.NOT_LISTED,)
    assert verdict.ntc_codes == ()
    assert verdict.as_of_mono_ns == world.clock.monotonic_ns()


def test_the_verdict_of_a_symbol_that_is_not_trading_is_excluded_not_a_data_fault() -> None:
    world = make_world()
    world.store.set_listing(listing_of(make_record(status_raw="SETTLING")))
    verdict = world.view.verdict("BTCUSDT")
    assert verdict.excluded
    assert not verdict.gate_open
    assert verdict.reasons == (Reason.STATUS_NOT_TRADING,)
    assert verdict.ntc_codes == ()
    assert verdict.family is ContractFamily.CRYPTO_PERPETUAL
    assert verdict.session_group is SessionGroup.NONE


def test_an_excluded_status_wins_over_a_verdict_published_before_the_status_changed() -> None:
    world = make_world()
    publish(world)
    assert world.view.verdict("BTCUSDT").gate_open
    world.store.set_listing(listing_of(make_record(status_raw="SETTLING")))
    assert world.view.verdict("BTCUSDT").excluded


def test_a_trading_symbol_without_a_published_verdict_is_unknown_with_the_gate_closed() -> None:
    world = make_world()
    verdict = world.view.verdict("BTCUSDT")
    assert not verdict.excluded
    assert verdict.provisional
    assert verdict.state is DataState.UNKNOWN
    assert not verdict.gate_open
    assert Reason.INPUT_MISSING in verdict.reasons
    assert NoTradeCode.STALE_MARKET_DATA in verdict.ntc_codes
    assert {item.kind for item in verdict.inputs} >= {
        InputKind.CONNECTION,
        InputKind.MARK,
        InputKind.BOOK_TOP,
        InputKind.PRICE,
    }


def test_a_published_verdict_is_returned_as_it_is() -> None:
    world = make_world()
    publish(world)
    published = world.store.stored_verdict("BTCUSDT")
    assert published is not None
    assert world.view.verdict("BTCUSDT") is published
    assert published.gate_open


def test_a_verdict_is_served_until_five_seconds_old_and_not_a_nanosecond_longer() -> None:
    world = make_world()
    publish(world)
    published = world.store.stored_verdict("BTCUSDT")
    world.clock.advance_ns(VERDICT_MAX_AGE_NS)
    assert world.view.verdict("BTCUSDT") is published
    world.clock.advance_ns(1)
    expired = world.view.verdict("BTCUSDT")
    assert expired is not published
    assert expired.state is DataState.UNKNOWN
    assert not expired.gate_open


def test_a_publisher_that_stopped_cannot_leave_a_symbol_looking_fresh() -> None:
    world = make_world()
    publish(world)
    world.clock.advance_ns(60 * S)
    assert not world.view.verdict("BTCUSDT").gate_open
    assert world.view.global_verdict().state is GlobalState.UNKNOWN


def test_the_verdict_max_age_is_five_seconds_and_can_be_chosen() -> None:
    assert VERDICT_MAX_AGE_NS == 5 * S
    world = make_world()
    short = MarketViewImpl(world.store, world.clock, verdict_max_age_ns=S)
    publish(world)
    world.clock.advance_ns(2 * S)
    assert not short.verdict("BTCUSDT").gate_open
    assert world.view.verdict("BTCUSDT").gate_open


@pytest.mark.parametrize("bad", [0, -1, True, 1.5])
def test_the_verdict_max_age_must_be_a_positive_int(bad: object) -> None:
    world = make_world()
    with pytest.raises(ValueError, match="verdict_max_age_ns"):
        MarketViewImpl(world.store, world.clock, verdict_max_age_ns=bad)  # type: ignore[arg-type]


def test_the_global_verdict_is_unknown_until_one_is_published() -> None:
    world = make_world()
    verdict = world.view.global_verdict()
    assert verdict.state is GlobalState.UNKNOWN
    assert not verdict.allows_entries
    publish(world)
    assert world.view.global_verdict().state is GlobalState.OK
    assert world.view.global_verdict().allows_entries


def test_a_verdict_is_immutable() -> None:
    world = make_world()
    verdict = world.view.verdict("BTCUSDT")
    with pytest.raises(FrozenInstanceError):
        verdict.gate_open = True  # type: ignore[misc]


def test_the_symbols_that_are_not_trading_are_not_scored_by_the_breadth_rule() -> None:
    clock = make_clock()
    policy = make_policy()
    store = MarketStateStore(
        clock, policy, LagMonitor(policy), source_writer=RecordingMarketSourceWriter()
    )
    for listing in full_universe():
        store.set_listing(listing)
    now = clock.monotonic_ns()
    verdicts = {
        item.record.symbol: symbol_verdict(
            item.record, global_verdict=make_global(now=now), now=now
        )
        for item in store.snapshots()
        if item.record.is_trading
    }
    store.publish_verdicts(verdicts, make_global(now=now))
    view = MarketViewImpl(store, clock)
    shown = [view.verdict(symbol) for symbol in view.symbols(None)]
    assert len(shown) == 954
    assert sum(1 for item in shown if item.excluded) == 135
    breadth = evaluate_breadth(shown, policy)
    assert breadth.state is DataState.FRESH
    assert breadth.number("scored") == 819  # the 135 that are not TRADING are not in it
    assert breadth.number("bad") == 0
