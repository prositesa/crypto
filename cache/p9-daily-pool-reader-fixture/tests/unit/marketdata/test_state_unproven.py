"""Unproven data: a dead link, an invalidation, the books that go with them, and the counters.

``mark_connection_down`` and ``invalidate_all`` remove what a link delivered (or everything), so
that a symbol is never served from before the outage; the books are detached and show DESYNC; the
published verdicts of the affected symbols are dropped, which makes the next verdict UNKNOWN.
"""

from decimal import Decimal
from typing import Any

import pytest

from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.marketdata.support import (
    S,
    World,
    make_world,
    mark_event,
    receipt_at,
    tick,
    top_event,
)
from tests.unit.marketdata.test_state_marks import session_events
from trader.marketdata.state import ApplyResult, Invalidation, SourceClass
from trader_domain.market_models import DataSource
from trader_domain.order_book import BookState, DepthSnapshot, LocalOrderBook

PUBLIC = "fstream/public"
MARKET = "fstream/market"
COIN_PUBLIC = "dstream/public"


def put_top(
    world: World, symbol: str, update_id: int, connection: str | None = PUBLIC, **kwargs: Any
) -> ApplyResult:
    return world.store.apply_book_top(
        top_event(symbol, update_id=update_id, **kwargs),
        receipt_at(world.clock, late_ms=50),
        source_class=SourceClass.REALTIME,
        connection=connection,
    )


def put_mark(world: World, symbol: str, connection: str = MARKET, **kwargs: Any) -> None:
    world.store.apply_mark(
        mark_event(tick(symbol, **kwargs)),
        receipt_at(world.clock, late_ms=50),
        connection=connection,
    )


def seeded_book(symbol: str = "BTCUSDT", last_update_id: int = 100) -> LocalOrderBook:
    book = LocalOrderBook(symbol, 100, 1)
    outcome = book.load_snapshot(
        DepthSnapshot(
            last_update_id=last_update_id,
            event_ms=1,
            tx_ms=1,
            bids=((Decimal(99), Decimal(2)), (Decimal(98), Decimal(3))),
            asks=((Decimal(101), Decimal(2)), (Decimal(102), Decimal(3))),
        )
    )
    assert outcome.value == "SEEDED"
    return book


def publish_all(world: World) -> None:
    verdicts = {}
    for snapshot in world.store.snapshots():
        verdicts[snapshot.record.symbol] = symbol_verdict(
            snapshot.record, global_verdict=make_global()
        )
    world.store.publish_verdicts(verdicts, make_global())


# --- a link goes down --------------------------------------------------------------------------


def test_what_a_dead_link_delivered_is_removed_and_what_other_links_delivered_stays() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 100, PUBLIC)
    put_top(world, "BTCUSD_PERP", 7, COIN_PUBLIC, venue_tag=2)
    put_mark(world, "BTCUSDT")
    other = world.store.snapshot("BTCUSD_PERP")
    affected = world.store.mark_connection_down(PUBLIC)
    assert affected == ("BTCUSDT",)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert (snapshot.top, snapshot.top_received_mono_ns, snapshot.top_throttled) == (
        None,
        None,
        False,
    )
    assert snapshot.mark is not None  # it came over the market link
    assert world.store.snapshot("BTCUSD_PERP") is other
    assert world.store.counters.connection_downs == 1


def test_the_mark_price_of_a_dead_market_link_is_removed() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 100)
    put_mark(world, "BTCUSDT")
    put_mark(world, "ETHUSDT")
    assert world.store.mark_connection_down(MARKET) == ("BTCUSDT", "ETHUSDT")
    for symbol in ("BTCUSDT", "ETHUSDT"):
        snapshot = world.store.snapshot(symbol)
        assert snapshot is not None
        assert (snapshot.mark, snapshot.mark_received_mono_ns) == (None, None)
    held = world.store.snapshot("BTCUSDT")
    assert held is not None
    assert held.top is not None


def test_a_top_that_came_from_rest_survives_the_loss_of_every_link() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 100, None, source=DataSource.REST, venue_tag=None)
    world.store.mark_connection_down(PUBLIC)
    world.store.mark_connection_down(MARKET)
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None


def test_a_link_that_delivered_nothing_affects_nobody() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 100)
    assert world.store.mark_connection_down("dstream/market") == ()
    assert world.store.counters.connection_downs == 1


@pytest.mark.parametrize("bad", ["", "x" * 49, None, 5])
def test_the_dead_link_must_be_named(bad: Any) -> None:
    with pytest.raises(ValueError, match="connection"):
        make_world().store.mark_connection_down(bad)


def test_the_id_guards_start_again_after_the_link_is_lost() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 1_000_000)
    put_mark(world, "BTCUSDT", event_ms=2_000_000_000_000)
    assert put_top(world, "BTCUSDT", 5) is ApplyResult.REGRESSION
    world.store.mark_connection_down(PUBLIC)
    world.store.mark_connection_down(MARKET)
    assert put_top(world, "BTCUSDT", 5) is ApplyResult.APPLIED  # a new link, a new id space
    put_mark(world, "BTCUSDT")
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.mark is not None


def test_the_published_verdicts_of_the_affected_symbols_are_dropped() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 100)
    publish_all(world)
    assert world.store.stored_verdict("BTCUSDT") is not None
    world.store.mark_connection_down(PUBLIC)
    assert world.store.stored_verdict("BTCUSDT") is None
    assert world.store.stored_verdict("ETHUSDT") is not None  # not on that link
    assert world.store.stored_global_verdict() is not None


def test_the_next_verdict_of_a_symbol_whose_link_died_is_unknown_and_the_gate_is_closed() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 100)
    publish_all(world)
    assert world.view.verdict("BTCUSDT").gate_open
    world.store.mark_connection_down(PUBLIC)
    after = world.view.verdict("BTCUSDT")
    assert after.state.value == "UNKNOWN"
    assert not after.gate_open
    assert world.view.verdict("ETHUSDT").gate_open  # untouched


def test_the_books_fed_by_a_dead_link_are_detached_and_show_desync() -> None:
    world = make_world()
    world.store.attach_book("BTCUSDT", seeded_book("BTCUSDT"), PUBLIC)
    world.store.attach_book("ETHUSDT", seeded_book("ETHUSDT"), "other/public")
    affected = world.store.mark_connection_down(PUBLIC)
    assert affected == ("BTCUSDT",)
    dead = world.store.snapshot("BTCUSDT")
    assert dead is not None
    assert (dead.book_state, dead.book_last_update_id) == (BookState.DESYNC, None)
    assert world.store.book_view("BTCUSDT", None) is None
    alive = world.store.snapshot("ETHUSDT")
    assert alive is not None
    assert (alive.book_state, alive.book_last_update_id) == (BookState.SEEDED, 100)
    assert world.store.book_view("ETHUSDT", None) is not None


def test_a_book_of_a_new_generation_survives_the_loss_of_the_old_link() -> None:
    world = make_world()
    world.store.attach_book("BTCUSDT", seeded_book(), "fstream/public#1")
    replaced = world.store.attach_book(
        "BTCUSDT", seeded_book(last_update_id=150), "fstream/public#2"
    )
    assert replaced is not None
    assert world.store.mark_connection_down("fstream/public#1") == ()
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.book_last_update_id == 150
    assert world.store.mark_connection_down("fstream/public#2") == ("BTCUSDT",)


# --- everything is distrusted ------------------------------------------------------------------


def test_invalidate_all_removes_every_top_mark_and_book_and_every_verdict() -> None:
    world = make_world()
    for number, symbol in enumerate(("BTCUSDT", "ETHUSDT")):
        put_top(world, symbol, 100 + number)
        put_mark(world, symbol)
    world.store.attach_book("BTCUSDT", seeded_book(), PUBLIC)
    publish_all(world)
    count = world.store.invalidate_all("resume from sleep")
    assert count == 3
    for snapshot in world.store.snapshots():
        assert (snapshot.top, snapshot.mark) == (None, None)
        assert (snapshot.top_received_mono_ns, snapshot.mark_received_mono_ns) == (None, None)
    btc = world.store.snapshot("BTCUSDT")
    assert btc is not None
    assert (btc.book_state, btc.book_last_update_id) == (BookState.DESYNC, None)
    assert world.store.book_view("BTCUSDT", None) is None
    assert world.store.stored_verdict("BTCUSDT") is None
    assert world.store.stored_global_verdict() is None
    assert world.view.global_verdict().state.value == "UNKNOWN"
    assert not world.view.verdict("ETHUSDT").gate_open


def epoch_of(world: World) -> int:
    return world.store.epoch


def last_of(world: World) -> Invalidation | None:
    return world.store.last_invalidation


def test_invalidate_all_counts_and_records_the_reason_and_the_epoch() -> None:
    world = make_world()
    assert epoch_of(world) == 0
    assert last_of(world) is None
    world.clock.advance_ns(5 * S)
    world.store.invalidate_all("clock step +3600 s")
    world.store.invalidate_all("second one")
    assert epoch_of(world) == 2
    last = last_of(world)
    assert last is not None
    assert (last.reason, last.epoch, last.symbols) == ("second one", 2, 3)
    assert last.at_mono_ns == world.clock.monotonic_ns()
    assert world.store.counters.invalidations == 2


@pytest.mark.parametrize("bad", ["", "   ", "\n\n"])
def test_an_invalidation_must_name_its_reason(bad: str) -> None:
    world = make_world()
    with pytest.raises(ValueError, match="reason"):
        world.store.invalidate_all(bad)
    assert epoch_of(world) == 0


def test_the_reason_of_an_invalidation_is_printable_and_short() -> None:
    world = make_world()
    world.store.invalidate_all("bad\x00reason\n" + "x" * 500)
    last = world.store.last_invalidation
    assert last is not None
    assert last.reason.isprintable()
    assert len(last.reason) <= 80


def test_a_fresh_element_reconfirms_a_symbol_after_an_invalidation() -> None:
    world = make_world()
    put_top(world, "BTCUSDT", 1_000_000)
    world.store.invalidate_all("resume")
    assert put_top(world, "BTCUSDT", 5) is ApplyResult.APPLIED  # the id guard starts again
    snapshot = world.store.snapshot("BTCUSDT")
    assert snapshot is not None
    assert snapshot.top is not None
    other = world.store.snapshot("ETHUSDT")
    assert other is not None
    assert other.top is None  # not reconfirmed: still unproven


def test_an_invalidation_restarts_the_wait_for_the_first_row_of_every_symbol() -> None:
    world = make_world()
    before = world.store.tracked_since_mono_ns("BTCUSDT")
    world.clock.advance_ns(40 * S)
    world.store.invalidate_all("resume")
    after = world.store.tracked_since_mono_ns("BTCUSDT")
    assert before is not None
    assert after == before + 40 * S
    assert world.store.tracked_since_mono_ns("NOPE") is None


def test_the_sessions_survive_an_invalidation() -> None:
    world = make_world()
    equity = session_events()[0]
    world.store.apply_session(equity, receipt_at(world.clock))
    world.store.invalidate_all("resume")
    assert world.store.counters.sessions_applied == 1


# --- counters of the ingest path ---------------------------------------------------------------


def test_malformed_frames_and_unknown_events_are_counted_with_up_to_three_samples() -> None:
    world = make_world()
    for number in range(5):
        world.store.note_malformed("not json", f"frame {number}")
    world.store.note_unknown_event()
    world.store.note_unknown_event()
    counters = world.store.counters
    assert (counters.malformed_frames, counters.unknown_events) == (5, 2)
    assert counters.malformed_samples == (
        "not json: frame 0",
        "not json: frame 1",
        "not json: frame 2",
    )


def test_resyncs_are_counted_per_symbol_and_the_overflow_ones_also_apart() -> None:
    world = make_world()
    world.store.note_resync("BTCUSDT")
    world.store.note_resync("BTCUSDT")
    world.store.note_overflow_resync("ETHUSDT")
    world.store.note_resync("NOPE")  # an unknown symbol is ignored
    assert dict(world.store.resyncs()) == {"BTCUSDT": 2, "ETHUSDT": 1}
    assert world.store.counters.overflow_resyncs == 1
    with pytest.raises(TypeError):
        world.store.resyncs()["BTCUSDT"] = 0  # type: ignore[index]


def test_the_counters_returned_are_a_copy() -> None:
    world = make_world()
    copy = world.store.counters
    copy.ghost_rows = 99
    assert world.store.counters.ghost_rows == 0


def test_publish_verdicts_refuses_a_verdict_filed_under_another_symbol() -> None:
    world = make_world()
    record = world.store.record("BTCUSDT")
    assert record is not None
    verdict = symbol_verdict(record, global_verdict=make_global())
    with pytest.raises(ValueError, match="own symbol"):
        world.store.publish_verdicts({"ETHUSDT": verdict}, make_global())


def test_the_publish_replaces_the_verdicts_as_a_whole() -> None:
    world = make_world()
    publish_all(world)
    assert world.store.stored_verdict("BTCUSDT") is not None
    record = world.store.record("ETHUSDT")
    assert record is not None
    world.store.publish_verdicts(
        {"ETHUSDT": symbol_verdict(record, global_verdict=make_global())}, make_global()
    )
    assert world.store.stored_verdict("BTCUSDT") is None
    assert world.store.stored_verdict("ETHUSDT") is not None
