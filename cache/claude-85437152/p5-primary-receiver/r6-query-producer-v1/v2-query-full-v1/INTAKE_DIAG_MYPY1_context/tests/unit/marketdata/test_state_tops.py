"""The state store and book tops: what is stored, what is refused, and what is counted.

Every refusal has a counter and a result, so a filter that stops working is a failing test and not a
quiet change in the data. The captured ``!bookTicker`` window (150 rows, USD-M and COIN-M) goes
through the real decoder into a store of the whole captured universe.
"""

from decimal import Decimal
from typing import Any

import pytest

from tests.unit.binance_market.support import load_runs
from tests.unit.marketdata.support import (
    EVENT_MS,
    MS,
    RecordingMarketSourceWriter,
    S,
    World,
    full_universe,
    make_clock,
    make_policy,
    make_world,
    receipt_at,
    small_universe,
    top_event,
)
from trader.adapters.binance.parse_stream import BinanceStreamDecoder
from trader.marketdata.loopmon import LagMonitor
from trader.marketdata.state import (
    COIN_M_VENUE_TAG,
    USD_M_VENUE_TAG,
    ApplyResult,
    MarketStateStore,
    Receipt,
    SourceClass,
)
from trader_domain.market_models import DataSource
from trader_domain.market_ports import BookTopEvent

CONNECTION = "fstream/public"


def apply(
    world: World,
    event: BookTopEvent,
    *,
    late_ms: int | None = 100,
    source_class: SourceClass = SourceClass.REALTIME,
    connection: str | None = CONNECTION,
) -> ApplyResult:
    receipt = receipt_at(world.clock, late_ms=late_ms)
    return world.store.apply_book_top(
        event, receipt, source_class=source_class, connection=connection
    )


def test_the_venue_tags_are_the_ones_the_exchange_sends() -> None:
    assert (USD_M_VENUE_TAG, COIN_M_VENUE_TAG) == (1, 2)


# --- a top is stored ---------------------------------------------------------------------------


def test_a_book_top_is_stored_with_the_moment_it_was_received() -> None:
    world = make_world()
    event = top_event(update_id=100)
    result = apply(world, event)
    snapshot = world.store.snapshot("BTCUSDT")
    assert result is ApplyResult.APPLIED
    assert snapshot is not None
    assert snapshot.top == event.top
    assert snapshot.top_received_mono_ns == world.clock.monotonic_ns()
    assert snapshot.top_throttled is False
    assert snapshot.mark is None
    counters = world.store.counters
    assert (counters.tops_applied, counters.ghost_rows) == (1, 0)


def test_the_stored_moment_is_the_receipt_and_not_the_moment_the_store_was_called() -> None:
    world = make_world()
    receipt = receipt_at(world.clock, late_ms=100)
    world.clock.advance_ns(7 * S)  # the frame waited in a queue
    result = world.store.apply_book_top(
        top_event(), receipt, source_class=SourceClass.REALTIME, connection=CONNECTION
    )
    snapshot = world.store.snapshot("BTCUSDT")
    assert result is ApplyResult.APPLIED
    assert snapshot is not None
    assert snapshot.top_received_mono_ns == receipt.mono_ns
    assert snapshot.top_received_mono_ns != world.clock.monotonic_ns()


def test_a_newer_top_replaces_the_snapshot_as_a_whole_and_the_old_one_is_unchanged() -> None:
    world = make_world()
    apply(world, top_event(update_id=100))
    before = world.store.snapshot("BTCUSDT")
    world.clock.advance_ns(S)
    assert apply(world, top_event(update_id=101, bid="82785.00", ask="82785.10")) is (
        ApplyResult.APPLIED
    )
    after = world.store.snapshot("BTCUSDT")
    assert before is not None
    assert after is not None
    assert after is not before
    assert before.top is not None
    assert before.top.update_id == 100
    assert after.top is not None
    assert after.top.update_id == 101
    assert after.top_received_mono_ns == world.clock.monotonic_ns()


def test_the_source_class_follows_the_stream_that_delivered_the_top() -> None:
    world = make_world()
    apply(world, top_event(update_id=100), source_class=SourceClass.THROTTLED)
    first = world.store.snapshot("BTCUSDT")
    assert first is not None
    assert first.top_throttled is True
    apply(world, top_event(update_id=101), source_class=SourceClass.REALTIME)
    second = world.store.snapshot("BTCUSDT")
    assert second is not None
    assert second.top_throttled is False


def test_the_connection_that_delivered_the_top_is_remembered() -> None:
    world = make_world()
    apply(world, top_event(), connection="fstream/public")
    links = world.store.links("BTCUSDT")
    assert links is not None
    assert (links.top, links.mark, links.book) == ("fstream/public", None, None)
    assert world.store.links("NOPE") is None


@pytest.mark.parametrize("bad", ["", "x" * 49, "line\nbreak", 5])
def test_a_connection_name_must_be_short_and_printable(bad: Any) -> None:
    world = make_world()
    with pytest.raises(ValueError, match="connection"):
        apply(world, top_event(), connection=bad)


def test_every_change_of_a_top_counts_for_the_activity_rate() -> None:
    world = make_world()
    assert world.store.activity_rate("BTCUSDT", world.clock.monotonic_ns()) == 0.0
    for number in range(10):
        apply(world, top_event(update_id=100 + number))
        world.clock.advance_ns(100 * MS)
    rate = world.store.activity_rate("BTCUSDT", world.clock.monotonic_ns())
    assert rate > 0.0
    assert world.store.activity_rate("ETHUSDT", world.clock.monotonic_ns()) == 0.0
    assert world.store.activity_rate("NOPE", world.clock.monotonic_ns()) == 0.0


# --- ids that do not advance -------------------------------------------------------------------


def test_a_duplicate_top_is_not_stored_and_does_not_count_as_a_change() -> None:
    world = make_world()
    apply(world, top_event(update_id=100))
    stored = world.store.snapshot("BTCUSDT")
    rate = world.store.activity_rate("BTCUSDT", world.clock.monotonic_ns())
    world.clock.advance_ns(3 * S)
    assert apply(world, top_event(update_id=100)) is ApplyResult.DUPLICATE
    assert world.store.snapshot("BTCUSDT") is stored  # untouched: silence is measured from a change
    assert world.store.counters.duplicate_tops == 1
    assert world.store.counters.tops_applied == 1
    assert world.store.activity_rate("BTCUSDT", world.clock.monotonic_ns() - 3 * S) == rate


def test_a_top_with_a_lower_update_id_is_a_regression_and_is_not_stored() -> None:
    world = make_world()
    apply(world, top_event(update_id=100))
    stored = world.store.snapshot("BTCUSDT")
    assert apply(world, top_event(update_id=99, bid="1.00", ask="2.00")) is ApplyResult.REGRESSION
    assert world.store.snapshot("BTCUSDT") is stored
    assert world.store.counters.id_regressions == 1


def test_the_id_guard_is_kept_per_symbol() -> None:
    world = make_world()
    apply(world, top_event("BTCUSDT", update_id=1_000))
    assert apply(world, top_event("ETHUSDT", update_id=5)) is ApplyResult.APPLIED


# --- ghosts and the other host family ----------------------------------------------------------


def test_a_row_of_a_symbol_that_is_not_listed_is_a_ghost_and_creates_no_state() -> None:
    world = make_world()
    assert apply(world, top_event("AERGOUSDT")) is ApplyResult.GHOST
    assert world.store.snapshot("AERGOUSDT") is None
    counters = world.store.counters
    assert (counters.ghost_rows, counters.ghost_samples) == (1, ("AERGOUSDT",))
    assert counters.tops_applied == 0


def test_a_store_without_a_listing_treats_every_row_as_a_ghost() -> None:
    world = make_world(load_small=False)
    assert apply(world, top_event()) is ApplyResult.GHOST
    assert world.store.symbols(None) == ()


def test_only_the_first_ten_ghost_names_are_kept() -> None:
    world = make_world()
    for number in range(25):
        apply(world, top_event(f"GHOST{number}USDT"))
    counters = world.store.counters
    assert counters.ghost_rows == 25
    assert counters.ghost_samples == tuple(f"GHOST{number}USDT" for number in range(10))


def test_a_row_whose_st_names_the_other_host_family_is_refused() -> None:
    world = make_world()
    assert apply(world, top_event("BTCUSDT", venue_tag=COIN_M_VENUE_TAG)) is (
        ApplyResult.VENUE_MISMATCH
    )
    coin = top_event(
        "BTCUSD_PERP", venue_tag=USD_M_VENUE_TAG, bid="82784.3", ask="82784.4", update_id=7
    )
    assert apply(world, coin) is ApplyResult.VENUE_MISMATCH
    assert world.store.counters.st_mismatches == 2
    assert world.store.counters.mismatch_samples == ("BTCUSDT st=2", "BTCUSD_PERP st=1")
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is None


def test_the_right_st_and_a_missing_st_are_accepted() -> None:
    world = make_world()
    coin = top_event("BTCUSD_PERP", venue_tag=COIN_M_VENUE_TAG, update_id=7)
    assert apply(world, coin) is ApplyResult.APPLIED
    assert apply(world, top_event("ETHUSDT", venue_tag=None)) is ApplyResult.APPLIED
    assert world.store.counters.st_mismatches == 0


# --- age ---------------------------------------------------------------------------------------


def test_an_element_older_than_the_message_age_limit_is_dropped_but_its_lag_is_sampled() -> None:
    world = make_world()
    limit_ms = world.policy.max_msg_age_ms
    assert limit_ms == 10_000
    assert apply(world, top_event(update_id=1), late_ms=limit_ms) is ApplyResult.APPLIED
    assert apply(world, top_event(update_id=2), late_ms=limit_ms + 1) is ApplyResult.OVERAGE
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.update_id == 1
    assert world.store.counters.overage_dropped == 1
    stats = world.lag.stats(world.clock.monotonic_ns())
    assert stats.n == 2  # the late element is the evidence of abnormal latency: it is sampled


def test_an_old_element_is_dropped_the_same_way_for_every_symbol() -> None:
    world = make_world()
    assert apply(world, top_event("ETHUSDT"), late_ms=60_000) is ApplyResult.OVERAGE
    snapshot = world.store.snapshot("ETHUSDT")
    assert snapshot is not None
    assert snapshot.top is None


def test_without_a_usable_clock_the_age_cannot_be_checked_and_the_element_is_counted() -> None:
    clock = make_clock()
    policy = make_policy()
    lag = LagMonitor(policy)  # no estimate yet
    store = MarketStateStore(clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    for listing in small_universe():
        store.set_listing(listing)
    receipt = receipt_at(clock, late_ms=60_000)
    result = store.apply_book_top(
        top_event(), receipt, source_class=SourceClass.REALTIME, connection=CONNECTION
    )
    assert result is ApplyResult.APPLIED
    counters = store.counters
    assert (counters.age_unchecked, counters.overage_dropped) == (1, 0)
    assert lag.unmeasured == 1
    assert lag.stats(clock.monotonic_ns()).n == 0


def test_a_rest_row_is_never_age_checked_and_never_sampled() -> None:
    world = make_world()
    rest = top_event(
        update_id=9, source=DataSource.REST, venue_tag=None, event_ms=EVENT_MS - 3_600_000
    )
    assert apply(world, rest, late_ms=0, connection=None) is ApplyResult.APPLIED
    assert world.lag.stats(world.clock.monotonic_ns()).n == 0
    links = world.store.links("BTCUSDT")
    assert links is not None
    assert links.top is None
    assert world.store.counters.overage_dropped == 0


# --- prices that the rules must see ------------------------------------------------------------


def test_a_top_with_a_zero_price_of_a_listed_symbol_is_counted_and_stored_for_the_rules() -> None:
    world = make_world()
    zero = top_event(update_id=50, bid="0", bid_qty=Decimal(0))
    assert apply(world, zero) is ApplyResult.APPLIED
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.bid == 0
    assert world.store.counters.nonpositive_quotes == 1


def test_a_crossed_top_is_stored_so_that_the_price_rule_can_name_it() -> None:
    world = make_world()
    assert apply(world, top_event(bid="100.5", ask="100.4")) is ApplyResult.APPLIED
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None
    assert snapshot.top.is_crossed
    assert world.store.counters.nonpositive_quotes == 0


def test_a_normal_top_is_not_counted_as_nonpositive() -> None:
    world = make_world()
    apply(world, top_event())
    assert world.store.counters.nonpositive_quotes == 0


# --- the captured !bookTicker window -----------------------------------------------------------


def test_the_captured_all_book_ticker_window_is_stored_as_throttled_tops() -> None:
    clock = make_clock()
    policy = make_policy()
    lag = LagMonitor(policy)
    store = MarketStateStore(clock, policy, lag, source_writer=RecordingMarketSourceWriter())
    for listing in full_universe():
        store.set_listing(listing)
    decoder = BinanceStreamDecoder()
    results = []
    for text in load_runs()["all_book_ticker_window"]:
        event = decoder.decode(text)
        assert isinstance(event, BookTopEvent)
        results.append(
            store.apply_book_top(
                event,
                receipt_at(clock),
                source_class=SourceClass.THROTTLED,
                connection="fstream/public",
            )
        )
    assert results.count(ApplyResult.APPLIED) == 150
    held = [item for item in store.snapshots() if item.top is not None]
    assert len(held) == 150
    assert all(item.top_throttled for item in held)
    counters = store.counters
    assert (counters.ghost_rows, counters.st_mismatches, counters.duplicate_tops) == (0, 0, 0)
    chinese = [item.record.symbol for item in held if not item.record.symbol.isascii()]
    assert chinese  # the Chinese-named symbols are state like any other


@pytest.mark.parametrize(("mono", "utc"), [(-1, 0), (0, -1), (True, 0), (0, 1.5), (2**63, 0)])
def test_a_receipt_must_hold_two_non_negative_ints(mono: Any, utc: Any) -> None:
    with pytest.raises(ValueError, match="non-negative int"):
        Receipt(mono_ns=mono, utc_ns=utc)


def test_a_receipt_is_immutable() -> None:
    receipt = Receipt(mono_ns=1, utc_ns=2)
    with pytest.raises(AttributeError):
        receipt.mono_ns = 5  # type: ignore[misc]
