"""The state store and the listing: new symbols, changed records, removed symbols, the sorted view.

The classification of the whole captured universe (924 USD-M and 30 COIN-M symbols) is loaded
once: every symbol must land in one of the four user families, none in UNKNOWN.
"""

from tests.unit.domain.market_support import make_coin_m_record, make_record
from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.marketdata.support import (
    RecordingMarketSourceWriter,
    eth_record,
    full_universe,
    listing_of,
    make_clock,
    make_policy,
    make_world,
    receipt_at,
    small_universe,
    top_event,
)
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.state import ListingApplied, MarketStateStore, SourceClass
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import SymbolSnapshot
from trader_domain.order_book import BookState, LocalOrderBook

NOW_FAMILIES = {
    ContractFamily.CRYPTO_PERPETUAL: 703,
    ContractFamily.TRADIFI_PERPETUAL: 217,
    ContractFamily.QUARTERLY_DELIVERY: 4,
    ContractFamily.COIN_M_PERPETUAL: 20,
    ContractFamily.COIN_M_DELIVERY: 10,
    ContractFamily.UNKNOWN: 0,
}
"""LIVE 2026-10-10 08:10 UTC: USD-M 703 perpetuals, 217 TradFi, 4 quarterlies; COIN-M 20 + 10."""


def new_store() -> MarketStateStore:
    clock = make_clock()
    policy = make_policy()
    return MarketStateStore(
        clock, policy, LagMonitor(policy), source_writer=RecordingMarketSourceWriter()
    )


def test_the_first_listing_adds_every_symbol_with_an_empty_snapshot() -> None:
    store = new_store()
    usd = listing_of(make_record(), eth_record())
    applied = store.set_listing(usd)
    assert applied == ListingApplied(added=("BTCUSDT", "ETHUSDT"), removed=(), updated=())
    snapshot = store.snapshot("BTCUSDT")
    assert snapshot == SymbolSnapshot(record=make_record())
    assert snapshot is not None
    assert (snapshot.top, snapshot.mark, snapshot.session) == (None, None, None)
    assert snapshot.book_state is BookState.EMPTY
    assert store.record("BTCUSDT") == make_record()
    assert store.counters.listing_updates == 1


def test_the_same_listing_again_changes_nothing_and_keeps_the_snapshots() -> None:
    world = make_world()
    held = world.store.snapshot("BTCUSDT")
    for listing in small_universe():
        applied = world.store.set_listing(listing)
        assert applied == ListingApplied(added=(), removed=(), updated=())
    assert world.store.snapshot("BTCUSDT") is held


def test_a_changed_record_keeps_the_data_of_the_symbol() -> None:
    world = make_world()
    world.store.apply_book_top(
        top_event(),
        receipt_at(world.clock, late_ms=50),
        source_class=SourceClass.REALTIME,
        connection="fstream/public",
    )
    settling = make_record(status_raw="SETTLING")
    applied = world.store.set_listing(listing_of(settling, eth_record()))
    assert applied.updated == ("BTCUSDT",)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.record.status_raw == "SETTLING"
    assert snapshot.top is not None  # the data stays; the view will call the symbol EXCLUDED
    assert world.store.is_excluded("BTCUSDT")


def test_a_removed_symbol_loses_its_snapshot_its_verdict_and_its_book() -> None:
    world = make_world()
    book = LocalOrderBook("ETHUSDT", 100, 1)
    world.store.attach_book("ETHUSDT", book, "fstream/public")
    record = world.store.record("ETHUSDT")
    assert record is not None
    world.store.publish_verdicts(
        {"ETHUSDT": symbol_verdict(record, global_verdict=make_global())}, make_global()
    )
    applied = world.store.set_listing(listing_of(make_record()))
    assert applied.removed == ("ETHUSDT",)
    assert world.store.snapshot("ETHUSDT") is None
    assert world.store.record("ETHUSDT") is None
    assert world.store.stored_verdict("ETHUSDT") is None
    assert world.store.book_view("ETHUSDT", None) is None
    assert world.store.links("ETHUSDT") is None
    assert world.store.symbols(None) == ("BTCUSDT", "BTCUSD_PERP")


def test_a_listing_of_one_host_leaves_the_other_hosts_symbols_alone() -> None:
    world = make_world()
    assert world.store.set_listing(listing_of(make_coin_m_record())).removed == ()
    gone = world.store.set_listing(listing_of(make_record()))
    assert gone.removed == ("ETHUSDT",)
    assert world.store.record("BTCUSD_PERP") is not None


def test_the_symbols_are_sorted_filtered_by_family_and_cached_until_the_listing_changes() -> None:
    world = make_world()
    everything = world.store.symbols(None)
    assert everything == ("BTCUSDT", "BTCUSD_PERP", "ETHUSDT")
    assert world.store.symbols(None) is everything  # cached
    assert world.store.symbols(ContractFamily.CRYPTO_PERPETUAL) == ("BTCUSDT", "ETHUSDT")
    assert world.store.symbols(ContractFamily.COIN_M_PERPETUAL) == ("BTCUSD_PERP",)
    assert world.store.symbols(ContractFamily.TRADIFI_PERPETUAL) == ()
    world.store.set_listing(
        listing_of(
            make_record(),
            eth_record(),
            make_record(symbol="ADAUSDT", pair="ADAUSDT", base_asset="ADA"),
        )
    )
    assert world.store.symbols(None) == ("ADAUSDT", "BTCUSDT", "BTCUSD_PERP", "ETHUSDT")


def test_the_snapshots_come_as_a_tuple_in_listing_order() -> None:
    world = make_world()
    names = [item.record.symbol for item in world.store.snapshots()]
    assert names == ["BTCUSDT", "ETHUSDT", "BTCUSD_PERP"]
    assert isinstance(world.store.snapshots(), tuple)


def test_the_whole_captured_universe_lands_in_the_four_user_families() -> None:
    store = new_store()
    usd, coin = full_universe()
    assert store.set_listing(usd).added.__len__() == 924
    assert store.set_listing(coin).added.__len__() == 30
    counts = {family: len(store.symbols(family)) for family in ContractFamily}
    assert counts == NOW_FAMILIES
    assert len(store.symbols(None)) == 954
    trading = [item for item in store.snapshots() if item.record.is_trading]
    assert len(trading) == 819  # 789 USD-M and 30 COIN-M
    assert {item.record.venue for item in trading} == {ContractVenue.USD_M, ContractVenue.COIN_M}
