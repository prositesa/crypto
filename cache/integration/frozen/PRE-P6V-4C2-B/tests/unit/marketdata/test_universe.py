"""The universe tracker: baseline, changes, watch set, rollover refresh, admission, references.

The listing comes from the CAPTURED ``exchangeInfo`` rows of both hosts (2026-10-10 08:10 UTC,
tests/unit/domain/data): the 35 full USD-M rows and all 30 COIN-M rows for the reference symbols,
the whole classification (924 + 30) for the sizes. Nothing here reads a clock: every call is given
the moment.
"""

import ast
import re
from typing import TYPE_CHECKING, Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import (
    FETCHED_UTC_NS,
    captured_listing,
    captured_record,
    make_coin_m_record,
    make_record,
)
from tests.unit.marketdata.support import MS, NOW, S, full_universe, listing_of, make_settings
from trader.marketdata.universe import (
    LISTING_MAX_AGE_FACTOR,
    MAX_CHANGE_LOG,
    ROLLOVER_REFRESH_S,
    ROLLOVER_WINDOW_MS,
    ReferenceRole,
    UniverseChange,
    UniverseChangeKind,
    UniverseTracker,
    reference_symbols,
)
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.market_models import Listing
from trader_domain.market_quality import Admission

if TYPE_CHECKING:
    from trader_domain.market_ports import ListingSource

UNIVERSE_SOURCE: Final = PROJECT_ROOT / "src" / "trader" / "marketdata" / "universe.py"
QUARTER_SYMBOL: Final = "BTCUSDT_261225"
SYMBOL_SHAPE: Final = re.compile(r"^[A-Z0-9]{2,}(USDT|USDC|USD1|USD)(_[A-Z0-9]+)?$")
"""What a Binance Futures symbol looks like (base, quote, an optional ``_PERP`` or date suffix)."""
DELIVERY_MS: Final = 1_798_185_600_000
"""2026-12-25 08:00 UTC: the delivery date of the captured CURRENT_QUARTER contracts."""


def tracker(*, max_watched: int = 25, **settings: Any) -> UniverseTracker:
    return UniverseTracker(make_settings(**settings), max_watched=max_watched)


def usd(*extra: Any, drop: tuple[str, ...] = ()) -> Listing:
    """A small USD-M listing: BTCUSDT, ETHUSDT and the given extra records."""
    records = [
        make_record(),
        make_record(symbol="ETHUSDT", pair="ETHUSDT", base_asset="ETH"),
        *extra,
    ]
    return listing_of(*[record for record in records if record.symbol not in drop])


def altcoin(symbol: str = "SOLUSDT", **overrides: Any) -> Any:
    return make_record(symbol=symbol, pair=symbol, base_asset=symbol[:-4], **overrides)


def quarterly(symbol: str = QUARTER_SYMBOL, **overrides: Any) -> Any:
    fields: dict[str, Any] = {
        "symbol": symbol,
        "pair": "BTCUSDT",
        "contract_type_raw": "CURRENT_QUARTER",
        "delivery_ms": DELIVERY_MS,
    }
    fields.update(overrides)
    return make_record(**fields)


# --- the baseline and the ListingSource port ----------------------------------------------------


def test_the_first_reading_of_a_host_is_the_baseline_and_reports_no_change() -> None:
    universe = tracker()
    first = universe.update(usd(), NOW)
    assert first.initial is True
    assert (first.changes, first.unwatched, first.venue) == ((), (), ContractVenue.USD_M)
    assert universe.recent_changes() == ()
    assert universe.update(usd(), NOW + S).initial is False


def test_a_whole_captured_universe_as_a_baseline_is_not_954_added_events() -> None:
    first_listing, second_listing = full_universe()
    assert (len(first_listing.records), len(second_listing.records)) == (924, 30)
    universe = tracker()
    assert universe.update(first_listing, NOW).changes == ()
    assert universe.update(second_listing, NOW).changes == ()
    assert universe.record("BTCUSDT") is not None
    assert universe.record("BTCUSD_PERP") is not None
    assert sum(universe.change_counts().values()) == 0


def test_the_tracker_is_a_listing_source() -> None:
    universe = tracker()
    source: ListingSource = universe
    assert source.listing(ContractVenue.USD_M) is None
    assert source.record("BTCUSDT") is None
    assert source.fetched_mono_ns(ContractVenue.USD_M) is None
    listing = usd()
    universe.update(listing, NOW)
    assert source.listing(ContractVenue.USD_M) is listing
    assert source.listing(ContractVenue.COIN_M) is None
    record = source.record("BTCUSDT")
    assert record is not None
    assert record.symbol == "BTCUSDT"
    assert source.fetched_mono_ns(ContractVenue.USD_M) == NOW


def test_the_two_hosts_are_tracked_apart() -> None:
    universe = tracker()
    universe.update(usd(), NOW)
    universe.update(listing_of(make_coin_m_record()), NOW + 5 * S)
    assert universe.fetched_mono_ns(ContractVenue.USD_M) == NOW
    assert universe.fetched_mono_ns(ContractVenue.COIN_M) == NOW + 5 * S
    # a new USD-M reading without ETHUSDT must not touch the COIN-M symbol
    result = universe.update(usd(drop=("ETHUSDT",)), NOW + 10 * S)
    assert [(item.kind, item.symbol) for item in result.changes] == [
        (UniverseChangeKind.REMOVED, "ETHUSDT")
    ]
    assert universe.record("BTCUSD_PERP") is not None


# --- changes -----------------------------------------------------------------------------------


def test_new_removed_status_and_relabel_changes_are_found_with_the_raw_texts() -> None:
    universe = tracker()
    universe.update(usd(altcoin("SOLUSDT"), quarterly(), altcoin("XRPUSDT")), NOW)
    after = usd(
        altcoin("XRPUSDT", status_raw="SETTLING"),
        quarterly(contract_type_raw="NEXT_QUARTER"),
        altcoin("ADAUSDT"),
    )
    result = universe.update(after, NOW + 300 * S)
    found = {(item.kind, item.symbol, item.old, item.new) for item in result.changes}
    assert found == {
        (UniverseChangeKind.ADDED, "ADAUSDT", None, "TRADING"),
        (UniverseChangeKind.REMOVED, "SOLUSDT", "TRADING", None),
        (UniverseChangeKind.STATUS_CHANGED, "XRPUSDT", "TRADING", "SETTLING"),
        (UniverseChangeKind.RELABELED, QUARTER_SYMBOL, "CURRENT_QUARTER", "NEXT_QUARTER"),
    }
    assert all(item.at_mono_ns == NOW + 300 * S for item in result.changes)
    assert all(item.venue is ContractVenue.USD_M for item in result.changes)


def test_a_symbol_can_change_status_and_type_at_once() -> None:
    universe = tracker()
    universe.update(usd(quarterly()), NOW)
    both = quarterly(status_raw="PRE_DELIVERING", contract_type_raw="NEXT_QUARTER")
    result = universe.update(usd(both), NOW + S)
    assert {item.kind for item in result.changes} == {
        UniverseChangeKind.STATUS_CHANGED,
        UniverseChangeKind.RELABELED,
    }


def test_an_identical_reading_changes_nothing() -> None:
    universe = tracker()
    universe.update(usd(), NOW)
    assert universe.update(usd(), NOW + S).changes == ()


def test_changes_come_in_a_stable_order_and_are_logged_and_counted() -> None:
    universe = tracker()
    universe.update(usd(), NOW)
    result = universe.update(usd(altcoin("ZZZUSDT"), altcoin("AAAUSDT"), drop=("ETHUSDT",)), NOW)
    assert [item.symbol for item in result.changes] == ["AAAUSDT", "ZZZUSDT", "ETHUSDT"]
    assert universe.recent_changes() == result.changes
    counts = universe.change_counts()
    assert counts[UniverseChangeKind.ADDED] == 2
    assert counts[UniverseChangeKind.REMOVED] == 1
    assert counts[UniverseChangeKind.STATUS_CHANGED] == 0


def test_the_change_log_is_bounded_but_the_counts_are_not() -> None:
    universe = tracker(max_watched=1)
    universe.update(usd(), NOW)
    extra = [altcoin(f"A{number:03d}USDT") for number in range(MAX_CHANGE_LOG + 50)]
    universe.update(usd(*extra), NOW + S)
    assert len(universe.recent_changes()) == MAX_CHANGE_LOG
    assert universe.change_counts()[UniverseChangeKind.ADDED] == MAX_CHANGE_LOG + 50


def test_the_change_log_keeps_the_newest_two_hundred_of_two_hundred_and_fifty() -> None:
    """Review B-19 (T10-42): every queue has a maximum (G13); the maximum itself is pinned."""
    assert MAX_CHANGE_LOG == 200
    universe = tracker(max_watched=1)
    universe.update(usd(), NOW)
    names = [f"A{number:03d}USDT" for number in range(250)]
    universe.update(usd(*[altcoin(name) for name in names]), NOW + S)
    kept = [item.symbol for item in universe.recent_changes()]
    assert len(kept) == 200
    assert kept == names[50:]  # the oldest fifty were dropped, the order is kept
    assert universe.change_counts()[UniverseChangeKind.ADDED] == 250


def test_the_counts_cannot_be_changed_through_the_returned_mapping() -> None:
    universe = tracker()
    counts = universe.change_counts()
    with pytest.raises(TypeError):
        counts[UniverseChangeKind.ADDED] = 5  # type: ignore[index]
    assert universe.change_counts()[UniverseChangeKind.ADDED] == 0


def test_a_change_is_immutable() -> None:
    change = UniverseChange(
        kind=UniverseChangeKind.ADDED,
        venue=ContractVenue.USD_M,
        symbol="X",
        old=None,
        new="TRADING",
        at_mono_ns=1,
        was_watched=False,
    )
    with pytest.raises(AttributeError):
        change.symbol = "Y"  # type: ignore[misc]


# --- the watch set -----------------------------------------------------------------------------


def test_watch_adds_listed_trading_symbols_in_order_and_says_what_it_refused() -> None:
    universe = tracker(max_watched=3)
    universe.update(usd(altcoin("OLDUSDT", status_raw="SETTLING")), NOW)
    result = universe.watch(["BTCUSDT", "NOPEUSDT", "OLDUSDT", "ETHUSDT", "BTCUSDT"])
    assert result.added == ("BTCUSDT", "ETHUSDT")
    assert result.unknown == ("NOPEUSDT",)
    assert result.not_trading == ("OLDUSDT",)
    assert result.already == ()
    assert result.over_limit == ()
    assert universe.watched == ("BTCUSDT", "ETHUSDT")
    again = universe.watch(["ETHUSDT"])
    assert (again.added, again.already) == ((), ("ETHUSDT",))


def test_the_watch_set_never_exceeds_its_limit() -> None:
    universe = tracker(max_watched=2)
    universe.update(usd(altcoin("SOLUSDT"), altcoin("XRPUSDT")), NOW)
    result = universe.watch(["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"])
    assert result.added == ("BTCUSDT", "ETHUSDT")
    assert result.over_limit == ("SOLUSDT", "XRPUSDT")
    assert len(universe.watched) == universe.max_watched == 2
    assert universe.unwatch(["BTCUSDT", "BTCUSDT", "XRPUSDT"]) == ("BTCUSDT",)
    assert universe.watch(["SOLUSDT"]).added == ("SOLUSDT",)


def test_nothing_can_be_watched_before_a_listing_is_read() -> None:
    universe = tracker()
    result = universe.watch(["BTCUSDT"])
    assert result.unknown == ("BTCUSDT",)
    assert universe.watched == ()


@pytest.mark.parametrize("bad", [0, -1, True, 2.5])
def test_the_limit_must_be_a_positive_int(bad: Any) -> None:
    with pytest.raises(ValueError, match="max_watched"):
        UniverseTracker(make_settings(), max_watched=bad)


def test_a_removal_of_a_watched_symbol_unwatches_it_and_records_the_event() -> None:
    universe = tracker()
    universe.update(usd(altcoin("SOLUSDT")), NOW)
    universe.watch(["BTCUSDT", "SOLUSDT"])
    result = universe.update(usd(drop=("SOLUSDT",)), NOW + 300 * S)
    assert result.unwatched == ("SOLUSDT",)
    assert universe.watched == ("BTCUSDT",)
    (removed,) = [item for item in result.changes if item.kind is UniverseChangeKind.REMOVED]
    assert (removed.symbol, removed.was_watched) == ("SOLUSDT", True)
    assert universe.recent_changes()[-1] == removed


def test_the_removal_of_a_symbol_that_was_not_watched_unwatches_nobody() -> None:
    universe = tracker()
    universe.update(usd(altcoin("SOLUSDT")), NOW)
    universe.watch(["BTCUSDT"])
    result = universe.update(usd(drop=("SOLUSDT",)), NOW + S)
    assert result.unwatched == ()
    (removed,) = result.changes
    assert removed.was_watched is False
    assert universe.watched == ("BTCUSDT",)


def test_a_watched_symbol_that_stops_trading_stays_watched_and_the_change_is_recorded() -> None:
    universe = tracker()
    universe.update(usd(altcoin("SOLUSDT")), NOW)
    universe.watch(["SOLUSDT"])
    result = universe.update(usd(altcoin("SOLUSDT", status_raw="SETTLING")), NOW + S)
    assert result.unwatched == ()
    assert universe.watched == ("SOLUSDT",)
    assert result.changes[0].kind is UniverseChangeKind.STATUS_CHANGED
    assert result.changes[0].was_watched is True


# --- the refresh interval and the rollover -----------------------------------------------------


def at(moment_ms: int) -> int:
    return moment_ms * MS


def test_the_listing_is_read_at_the_configured_interval_outside_a_rollover() -> None:
    universe = tracker()
    universe.update(usd(quarterly()), NOW)
    now_utc = FETCHED_UTC_NS  # 2026-10-10, months before the delivery
    assert universe.refresh_interval_s(now_utc) == 300
    assert not universe.rollover_active(now_utc)
    assert universe.refresh_due(ContractVenue.USD_M, NOW + 299 * S, now_utc) is False
    assert universe.refresh_due(ContractVenue.USD_M, NOW + 300 * S, now_utc) is True
    assert universe.refresh_due(ContractVenue.COIN_M, NOW, now_utc) is True  # never read


def test_the_rollover_window_is_ten_minutes_each_side_of_a_quarterly_delivery_date() -> None:
    assert ROLLOVER_WINDOW_MS == 10 * 60 * 1000
    universe = tracker()
    universe.update(usd(quarterly()), NOW)
    for offset_ms, active in (
        (-ROLLOVER_WINDOW_MS - 1, False),
        (-ROLLOVER_WINDOW_MS, True),
        (0, True),
        (ROLLOVER_WINDOW_MS, True),
        (ROLLOVER_WINDOW_MS + 1, False),
    ):
        assert universe.rollover_active(at(DELIVERY_MS + offset_ms)) is active, offset_ms


def test_during_a_rollover_the_listing_is_read_every_sixty_seconds() -> None:
    universe = tracker()
    universe.update(usd(quarterly()), NOW)
    now_utc = at(DELIVERY_MS - 5 * 60 * 1000)
    assert universe.refresh_interval_s(now_utc) == ROLLOVER_REFRESH_S == 60
    assert universe.refresh_due(ContractVenue.USD_M, NOW + 59 * S, now_utc) is False
    assert universe.refresh_due(ContractVenue.USD_M, NOW + 60 * S, now_utc) is True


def test_a_base_interval_shorter_than_the_rollover_interval_is_never_slowed_down() -> None:
    universe = tracker(exchange_info_refresh_s=30)
    universe.update(usd(quarterly()), NOW)
    assert universe.refresh_interval_s(at(DELIVERY_MS)) == 30


def test_the_delivery_date_is_remembered_after_the_contract_leaves_the_listing() -> None:
    universe = tracker()
    universe.update(usd(quarterly()), NOW)
    # the exchange removes the contract at delivery; the relabel of the next one follows
    later = Listing(
        venue=ContractVenue.USD_M,
        records=usd().records,
        fetched_utc_ns=at(DELIVERY_MS + 5 * 60 * 1000),
    )
    universe.update(later, NOW + 300 * S)
    assert universe.rollover_active(at(DELIVERY_MS + 9 * 60 * 1000)) is True
    much_later = Listing(
        venue=ContractVenue.USD_M,
        records=usd().records,
        fetched_utc_ns=at(DELIVERY_MS + 30 * 60 * 1000),
    )
    universe.update(much_later, NOW + 600 * S)
    assert universe.rollover_active(at(DELIVERY_MS + 31 * 60 * 1000)) is False


def test_a_perpetual_with_a_near_settlement_date_is_not_a_rollover() -> None:
    universe = tracker()
    settling = altcoin("OLDUSDT", status_raw="SETTLING", delivery_ms=DELIVERY_MS)
    universe.update(usd(settling), NOW)
    assert universe.rollover_active(at(DELIVERY_MS)) is False  # only quarterlies roll over


def test_the_coin_m_quarterlies_count_for_the_rollover_too() -> None:
    universe = tracker()
    coin_quarter = make_coin_m_record(
        symbol="BTCUSD_261225",
        pair="BTCUSD",
        contract_type_raw="CURRENT_QUARTER",
        delivery_ms=DELIVERY_MS,
    )
    universe.update(listing_of(coin_quarter), NOW)
    assert universe.rollover_active(at(DELIVERY_MS)) is True


def test_the_captured_quarterlies_have_the_delivery_date_the_tests_use() -> None:
    assert captured_record("fapi", QUARTER_SYMBOL).delivery_ms == DELIVERY_MS


# --- how old is too old ------------------------------------------------------------------------


def test_a_listing_older_than_three_refreshes_admits_nothing() -> None:
    universe = tracker()
    record = make_record()
    universe.update(usd(), NOW)
    limit = LISTING_MAX_AGE_FACTOR * 300 * S
    assert universe.listing_max_age_ns == limit == 900 * S
    assert universe.admission(record, NOW) is Admission.SCORED
    assert universe.admission(record, NOW + limit) is Admission.SCORED
    assert universe.admission(record, NOW + limit + 1) is Admission.LISTING_UNKNOWN


def test_without_a_listing_nothing_is_admitted() -> None:
    universe = tracker()
    assert universe.listing_age_ns(ContractVenue.USD_M, NOW) is None
    assert universe.admission(make_record(), NOW) is Admission.LISTING_UNKNOWN


def test_a_status_other_than_trading_is_excluded_not_unknown() -> None:
    universe = tracker()
    settling = altcoin("OLDUSDT", status_raw="SETTLING")
    universe.update(usd(settling), NOW)
    assert universe.admission(settling, NOW) is Admission.EXCLUDED


def test_each_host_is_admitted_by_the_age_of_its_own_listing() -> None:
    universe = tracker()
    coin = make_coin_m_record()
    universe.update(usd(), NOW + 800 * S)
    universe.update(listing_of(coin), NOW)
    assert universe.admission(make_record(), NOW + 1000 * S) is Admission.SCORED
    assert universe.admission(coin, NOW + 1000 * S) is Admission.LISTING_UNKNOWN
    assert universe.listing_age_ns(ContractVenue.COIN_M, NOW + 1000 * S) == 1000 * S


def test_the_admission_limit_follows_the_configured_refresh() -> None:
    universe = tracker(exchange_info_refresh_s=120)
    assert universe.listing_max_age_ns == 360 * S


# --- reference symbols, by role ----------------------------------------------------------------


def captured() -> tuple[Listing, Listing]:
    return captured_listing("fapi"), captured_listing("dapi")


def test_the_reference_symbols_are_found_in_the_captured_listing() -> None:
    found = reference_symbols(captured())
    assert found.get(ReferenceRole.BTC_PERPETUAL) == "BTCUSDT"
    assert found.get(ReferenceRole.ETH_PERPETUAL) == "ETHUSDT"
    assert found.get(ReferenceRole.GOLD_TRADIFI) == "XAUUSDT"
    assert found.get(ReferenceRole.BTC_CURRENT_QUARTER) == QUARTER_SYMBOL
    assert found.get(ReferenceRole.COIN_M_BTC_PERPETUAL) == "BTCUSD_PERP"
    assert found.get(ReferenceRole.BTC_USDC_PERPETUAL) == "BTCUSDC"
    assert found.missing == ()
    assert found.ambiguous == ()
    assert found.symbols == (
        "BTCUSDT",
        "ETHUSDT",
        "XAUUSDT",
        QUARTER_SYMBOL,
        "BTCUSD_PERP",
        "BTCUSDC",
    )


def test_the_whole_captured_universe_gives_the_same_references() -> None:
    first_listing, second_listing = full_universe()
    found = reference_symbols([first_listing, second_listing])
    assert found.symbols == reference_symbols(captured()).symbols
    assert found.missing == ()


def test_the_tracker_resolves_the_references_of_the_listings_it_has_read() -> None:
    universe = tracker()
    assert universe.reference_symbols().symbols == ()
    assert len(universe.reference_symbols().missing) == len(ReferenceRole)
    for listing in captured():
        universe.update(listing, NOW)
    assert universe.reference_symbols().get(ReferenceRole.GOLD_TRADIFI) == "XAUUSDT"


def test_the_quarterly_is_the_current_quarter_contract_not_the_next_one() -> None:
    found = reference_symbols(captured())
    assert found.get(ReferenceRole.BTC_CURRENT_QUARTER) == "BTCUSDT_261225"
    assert "BTCUSDT_270326" not in found.symbols


def test_a_role_is_filled_by_what_a_symbol_is_and_not_by_how_it_is_spelled() -> None:
    renamed = listing_of(
        make_record(symbol="XBTUSDT", pair="XBTUSDT"),
        make_record(symbol="XETHUSDT", pair="XETHUSDT", base_asset="ETH"),
        make_record(
            symbol="GOLDUSDT",
            pair="GOLDUSDT",
            base_asset="XAU",
            contract_type_raw="TRADIFI_PERPETUAL",
            underlying_raw="COMMODITY",
        ),
        make_record(
            symbol="XBTUSDT_270925",
            pair="XBTUSDT",
            contract_type_raw="CURRENT_QUARTER",
            delivery_ms=DELIVERY_MS,
        ),
    )
    coin = listing_of(make_coin_m_record(symbol="XBTUSD_PERP", pair="XBTUSD"))
    found = reference_symbols([renamed, coin])
    assert found.get(ReferenceRole.BTC_PERPETUAL) == "XBTUSDT"
    assert found.get(ReferenceRole.ETH_PERPETUAL) == "XETHUSDT"
    assert found.get(ReferenceRole.GOLD_TRADIFI) == "GOLDUSDT"
    assert found.get(ReferenceRole.BTC_CURRENT_QUARTER) == "XBTUSDT_270925"
    assert found.get(ReferenceRole.COIN_M_BTC_PERPETUAL) == "XBTUSD_PERP"
    assert found.get(ReferenceRole.BTC_USDC_PERPETUAL) is None
    assert found.missing == (ReferenceRole.BTC_USDC_PERPETUAL,)


def test_the_source_of_the_tracker_names_no_symbol() -> None:
    tree = ast.parse(UNIVERSE_SOURCE.read_text(encoding="utf-8"))
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
    ]
    assert literals
    symbol_shaped = [text for text in literals if SYMBOL_SHAPE.match(text)]
    assert symbol_shaped == []


def test_a_role_that_matches_two_symbols_is_ambiguous_and_nothing_is_chosen() -> None:
    twin = listing_of(
        make_record(),
        make_record(symbol="BTCUSDT2", pair="BTCUSDT2"),
        make_record(symbol="ETHUSDT", pair="ETHUSDT", base_asset="ETH"),
    )
    found = reference_symbols([twin])
    assert found.get(ReferenceRole.BTC_PERPETUAL) is None
    assert ReferenceRole.BTC_PERPETUAL in found.ambiguous
    assert ReferenceRole.BTC_PERPETUAL not in found.missing
    assert "BTCUSDT" not in found.symbols
    assert "BTCUSDT2" not in found.symbols
    assert found.get(ReferenceRole.ETH_PERPETUAL) == "ETHUSDT"


def test_a_symbol_that_is_not_trading_fills_no_role() -> None:
    settling = listing_of(make_record(status_raw="SETTLING"))
    found = reference_symbols([settling])
    assert found.get(ReferenceRole.BTC_PERPETUAL) is None
    assert ReferenceRole.BTC_PERPETUAL in found.missing


def test_the_next_quarter_becomes_the_reference_when_it_is_relabelled() -> None:
    universe = tracker()
    next_quarter = quarterly(
        symbol="BTCUSDT_270326", contract_type_raw="NEXT_QUARTER", delivery_ms=DELIVERY_MS + 1
    )
    universe.update(usd(quarterly(), next_quarter), NOW)
    assert universe.reference_symbols().get(ReferenceRole.BTC_CURRENT_QUARTER) == QUARTER_SYMBOL
    relabelled = quarterly(
        symbol="BTCUSDT_270326", contract_type_raw="CURRENT_QUARTER", delivery_ms=DELIVERY_MS + 1
    )
    result = universe.update(usd(relabelled), NOW + 300 * S)
    kinds = {(item.kind, item.symbol) for item in result.changes}
    assert (UniverseChangeKind.REMOVED, QUARTER_SYMBOL) in kinds
    assert (UniverseChangeKind.RELABELED, "BTCUSDT_270326") in kinds
    assert universe.reference_symbols().get(ReferenceRole.BTC_CURRENT_QUARTER) == "BTCUSDT_270326"


def test_the_family_of_each_reference_is_the_one_the_role_names() -> None:
    first_listing, second_listing = full_universe()
    universe = tracker()
    universe.update(first_listing, NOW)
    universe.update(second_listing, NOW)
    expected = {
        ReferenceRole.BTC_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ReferenceRole.ETH_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
        ReferenceRole.GOLD_TRADIFI: ContractFamily.TRADIFI_PERPETUAL,
        ReferenceRole.BTC_CURRENT_QUARTER: ContractFamily.QUARTERLY_DELIVERY,
        ReferenceRole.COIN_M_BTC_PERPETUAL: ContractFamily.COIN_M_PERPETUAL,
        ReferenceRole.BTC_USDC_PERPETUAL: ContractFamily.CRYPTO_PERPETUAL,
    }
    found = universe.reference_symbols()
    for role, family in expected.items():
        symbol = found.get(role)
        assert symbol is not None
        record = universe.record(symbol)
        assert record is not None
        assert record.family is family
        assert record.is_trading


def test_the_refresh_interval_follows_the_clock_through_a_rollover() -> None:
    """A manual clock walks through the delivery: 300 s outside the window, 60 s inside it."""
    clock = ManualClock(at(DELIVERY_MS - 30 * 60 * 1000), NOW)
    universe = tracker()
    universe.update(usd(quarterly()), clock.monotonic_ns())
    seen = []
    for _ in range(14):  # 30 minutes before to 40 minutes after, in steps of 5 minutes
        seen.append(
            (clock.now_utc_ns() // MS - DELIVERY_MS) // 60_000  # minutes from the delivery date
            if universe.refresh_interval_s(clock.now_utc_ns()) == ROLLOVER_REFRESH_S
            else None
        )
        clock.advance_ns(5 * 60 * S)
        if clock.now_utc_ns() // MS > DELIVERY_MS:
            listing = Listing(
                venue=ContractVenue.USD_M, records=usd().records, fetched_utc_ns=clock.now_utc_ns()
            )
            universe.update(listing, clock.monotonic_ns())
    assert [minute for minute in seen if minute is not None] == [-10, -5, 0, 5, 10]
    assert universe.refresh_interval_s(clock.now_utc_ns()) == 300
