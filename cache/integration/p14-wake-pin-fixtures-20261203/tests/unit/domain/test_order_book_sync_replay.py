"""Replay of captured Binance Futures depth sequences through the local order book (task T4).

The cases in tests/unit/domain/data are real public captures of 2026-10-10 (see its README): a REST
snapshot, the depth events around it, and where in the arrival order the snapshot response came.
They prove what the plan's decision D2 says: the Spot form of the first-event rule is wrong for
Futures,
the joining event is ``U <= L <= u`` or (for a quiet symbol) ``pu == L``, events that arrive before
the snapshot response must stay buffered, and the chain ``pu == previous u`` is the only continuity
rule. An independent, deliberately naive model (``oracle``) rebuilds the expected book from the raw
JSON, so the replay is judged against something other than the code under test.
"""

import dataclasses
import functools
import json
from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise
from typing import Final

import pytest

from tests.unit.domain.order_book_support import (
    CASE_NAMES,
    DATA_DIR,
    README,
    TEST_SYMBOL,
    Case,
    known_levels,
    load_case,
    make_delta,
    state_of,
)
from trader_domain.order_book import (
    ApplyOutcome,
    BookSide,
    BookState,
    DepthDelta,
    Level,
    LocalOrderBook,
    SyncOutcome,
    depth_within,
)

MIN_LEVELS: Final = 10
BUFFER: Final = 1_000
MAX_FIXTURE_BYTES: Final = 320_000
MAX_CONSECUTIVE_SHARE: Final = 0.05

# How the covering event of each case relates to the snapshot id L, worked out from the raw JSON
# (the test below recomputes it, so the table cannot drift from the data).
JOIN_KIND: Final = {
    "btcusdt_straddle": "straddle",  # U < L < u
    "btcusdt_261225_equal_end": "equal_end",  # U < L == u
    "xauusdt_chain": "straddle",
    "nvdausdt_equal_end": "equal_end",
    "naverusdt_single_id": "single_id",  # U == u == L
    "btcusd_perp_coinm": "straddle",
    "lgelectronicsusdt_prev_id": "prev_id",  # no event covers L; pu == L
}
# The Spot rule drops u <= L and wants the first remaining event to satisfy U <= L + 1 <= u.
SPOT_FINDS_START: Final = {
    "btcusdt_straddle": True,
    "btcusdt_261225_equal_end": False,
    "xauusdt_chain": True,
    "nvdausdt_equal_end": False,
    "naverusdt_single_id": False,
    "btcusd_perp_coinm": True,
    "lgelectronicsusdt_prev_id": False,
}


@functools.cache
def case_of(name: str) -> Case:
    return load_case(name)


def new_replay_book(case: Case) -> LocalOrderBook:
    return LocalOrderBook(case.symbol, BUFFER, MIN_LEVELS)


def first_covering_index(case: Case) -> int:
    """Index of the first event with ``u >= L`` (the one that joins the snapshot)."""
    snapshot_id = case.snapshot_id
    return next(i for i, delta in enumerate(case.deltas) if delta.last_id >= snapshot_id)


def replay(
    case: Case, deltas: Sequence[DepthDelta], snapshot_after: int
) -> tuple[LocalOrderBook, SyncOutcome, list[ApplyOutcome]]:
    """Buffer ``deltas[:snapshot_after]``, load the snapshot, apply the rest. Arrival order."""
    book = new_replay_book(case)
    for delta in deltas[:snapshot_after]:
        book.buffer(delta)
    sync = book.load_snapshot(case.snapshot)
    outcomes = [book.apply(delta) for delta in deltas[snapshot_after:]]
    return book, sync, outcomes


def oracle(case: Case, deltas: Sequence[DepthDelta]) -> tuple[list[Level], list[Level]]:
    """What the book must hold: the snapshot plus every event with ``u >= L``, applied by hand.

    Absolute quantities, 0 removes, and a level beyond the snapshot's range is ignored (the side
    reaches as far as its worst snapshot price when it holds as many levels as the limit asked for).
    """
    limit = case.requested_limit

    def side(
        snapshot_levels: tuple[Level, ...], updates: list[Level], best_high: bool
    ) -> list[Level]:
        book = dict(snapshot_levels)
        frontier = snapshot_levels[-1][0] if len(snapshot_levels) >= limit else None
        for price, quantity in updates:
            if frontier is not None and (price < frontier if best_high else price > frontier):
                continue
            if quantity == 0:
                book.pop(price, None)
            else:
                book[price] = quantity
        return sorted(book.items(), reverse=best_high)

    bid_updates: list[Level] = []
    ask_updates: list[Level] = []
    for delta in deltas:
        if delta.last_id >= case.snapshot_id:
            bid_updates.extend(delta.bids)
            ask_updates.extend(delta.asks)
    return (
        side(case.snapshot.bids, bid_updates, best_high=True),
        side(case.snapshot.asks, ask_updates, best_high=False),
    )


def view_levels(book: LocalOrderBook) -> tuple[list[Level], list[Level]]:
    view = book.view(None)
    assert view is not None
    return list(view.bids), list(view.asks)


# --- the fixtures themselves ---------------------------------------------------------------------


def test_every_case_file_is_listed_in_the_readme_and_the_set_is_small() -> None:
    files = sorted(path.name for path in DATA_DIR.glob("ob_*.json"))
    assert files == sorted(f"ob_{name}.json" for name in CASE_NAMES)
    readme = README.read_text(encoding="utf-8")
    for name in files:
        assert name in readme, name
    for word in ("CAPTURED", "not SYNTHETIC", "UTC", ".cache/design"):
        assert word in readme, word
    total = sum((DATA_DIR / name).stat().st_size for name in files)
    assert total < MAX_FIXTURE_BYTES


@pytest.mark.parametrize("name", CASE_NAMES)
def test_a_case_file_holds_the_documented_keys_and_exchange_strings(name: str) -> None:
    raw = json.loads((DATA_DIR / f"ob_{name}.json").read_text(encoding="utf-8"))
    assert {"case", "symbol", "stream", "requested_limit", "source", "snapshot", "events"} <= set(
        raw
    )
    assert raw["case"] == name
    assert any(area in raw["source"] for area in ("ws-streams", "live-shapes", "dq-rules"))
    for key in ("lastUpdateId", "E", "T", "bids", "asks"):
        assert key in raw["snapshot"]
    # Prices and quantities are the exchange's decimal strings, never JSON numbers.
    for price, quantity in raw["snapshot"]["bids"] + raw["snapshot"]["asks"]:
        assert isinstance(price, str)
        assert isinstance(quantity, str)
    for event in raw["events"]:
        assert event["e"] == "depthUpdate"
        for price, quantity in event["b"] + event["a"]:
            assert isinstance(price, str)
            assert isinstance(quantity, str)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_captured_chain_is_continuous_and_never_contiguous(name: str) -> None:
    """``pu`` equals the previous ``u`` for every event; ``U`` is previous ``u`` + 1 for none."""
    events = case_of(name).raw_events
    assert all(later["pu"] == earlier["u"] for earlier, later in pairwise(events))
    assert all(event["U"] <= event["u"] for event in events)
    consecutive = sum(1 for earlier, later in pairwise(events) if later["U"] == earlier["u"] + 1)
    assert consecutive <= MAX_CONSECUTIVE_SHARE * len(events)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_each_case_joins_in_the_way_the_readme_says(name: str) -> None:
    case = case_of(name)
    snapshot_id = case.snapshot_id
    cover = case.raw_events[first_covering_index(case)]
    if cover["U"] < snapshot_id < cover["u"]:
        kind = "straddle"
    elif cover["U"] == snapshot_id == cover["u"]:
        kind = "single_id"
    elif cover["U"] < snapshot_id == cover["u"]:
        kind = "equal_end"
    elif cover["pu"] == snapshot_id and cover["U"] > snapshot_id:
        kind = "prev_id"
    else:
        kind = "other"
    assert kind == JOIN_KIND[name]
    if kind == "prev_id":
        assert not any(e["U"] <= snapshot_id <= e["u"] for e in case.raw_events)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_spot_rule_fails_the_fixtures_that_the_futures_rule_syncs(name: str) -> None:
    """The Spot rule needs ``U <= L + 1 <= u`` on the first event past ``u <= L``: it never starts
    from four of the seven captures. The book syncs every one of them."""
    case = case_of(name)
    snapshot_id = case.snapshot_id
    first_past = next(e for e in case.raw_events if e["u"] > snapshot_id)
    spot_starts = first_past["U"] <= snapshot_id + 1 <= first_past["u"]
    assert spot_starts is SPOT_FINDS_START[name]
    _, sync, _ = replay(case, case.deltas, case.snapshot_after)
    assert sync in {SyncOutcome.SYNCED, SyncOutcome.SEEDED}


def test_the_spot_rule_fails_at_least_four_captures() -> None:
    assert sum(1 for finds in SPOT_FINDS_START.values() if not finds) == 4


def spot_rule_replay(case: Case) -> tuple[str, int]:
    """The documented Spot procedure over a capture: where it first fails, as (reason, event index).

    Drop events with ``u <= L``; the first processed event needs ``U <= L + 1 <= u``; then every
    event needs ``U == previous u + 1``. Index 0 is the first event kept after the drop.
    """
    snapshot_id = case.snapshot_id
    kept = [event for event in case.raw_events if event["u"] > snapshot_id]
    first = kept[0]
    if not first["U"] <= snapshot_id + 1 <= first["u"]:
        return "no starting event", 0
    previous_last = first["u"]
    for index, event in enumerate(kept[1:], start=1):
        if event["U"] != previous_last + 1:
            return "broken chain", index
        previous_last = event["u"]
    return "synced", -1


@pytest.mark.parametrize("name", CASE_NAMES)
def test_a_full_spot_procedure_fails_every_capture_where_ours_syncs(name: str) -> None:
    """Even where the Spot start rule happens to hold, ``U == previous u + 1`` breaks at once."""
    reason, index = spot_rule_replay(case_of(name))
    assert reason in {"no starting event", "broken chain"}
    assert (reason, index) == (
        ("broken chain", 1) if SPOT_FINDS_START[name] else ("no starting event", 0)
    )
    case = case_of(name)
    _, sync, outcomes = replay(case, case.deltas, case.snapshot_after)
    assert sync in {SyncOutcome.SYNCED, SyncOutcome.SEEDED}
    assert ApplyOutcome.GAP not in outcomes


# --- arrival-order replay -----------------------------------------------------------------------


@pytest.mark.parametrize("name", CASE_NAMES)
def test_replay_in_arrival_order_syncs_and_matches_the_oracle(name: str) -> None:
    case = case_of(name)
    book, sync, outcomes = replay(case, case.deltas, case.snapshot_after)
    joined_before_response = first_covering_index(case) < case.snapshot_after
    assert sync is (SyncOutcome.SYNCED if joined_before_response else SyncOutcome.SEEDED)
    assert state_of(book) is BookState.SYNCED
    assert set(outcomes) <= {ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD}
    counters = book.counters
    older = sum(1 for delta in case.deltas if delta.last_id < case.snapshot_id)
    assert counters.events_dropped_old + counters.events_ignored_old == older
    assert counters.events_applied == len(case.deltas) - older
    assert (counters.gaps, counters.crossed, counters.thin, counters.invalid_events) == (0, 0, 0, 0)
    assert book.last_update_id == case.deltas[-1].last_id
    assert view_levels(book) == oracle(case, case.deltas)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_joining_event_that_arrived_before_the_snapshot_is_not_lost(name: str) -> None:
    """Buffer everything up to and including the joining event, then load the snapshot."""
    case = case_of(name)
    covering = first_covering_index(case)
    book, sync, _ = replay(case, case.deltas, covering + 1)
    assert sync is SyncOutcome.SYNCED
    assert book.counters.events_applied == len(case.deltas) - covering
    assert view_levels(book) == oracle(case, case.deltas)


def _sample_positions(count: int) -> list[int]:
    spread = {0, 1, 2, 3, count // 3, count // 2, count - 2, count - 1, count}
    return sorted(position for position in spread if 0 <= position <= count)


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_final_book_does_not_depend_on_when_the_snapshot_arrives(name: str) -> None:
    case = case_of(name)
    expected = oracle(case, case.deltas)
    covering = first_covering_index(case)
    positions = sorted({*_sample_positions(len(case.deltas)), covering, covering + 1})
    for position in positions:
        book, sync, outcomes = replay(case, case.deltas, position)
        assert sync in {SyncOutcome.SYNCED, SyncOutcome.SEEDED}, position
        assert state_of(book) is BookState.SYNCED, position
        assert set(outcomes) <= {ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD}, position
        assert view_levels(book) == expected, position


def test_the_xauusdt_book_equals_the_next_snapshot_after_a_minute() -> None:
    """285 events after the first snapshot, the top 100 levels equal a snapshot taken at u == L."""
    case = case_of("xauusdt_chain")
    assert case.next_snapshot is not None
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    view = book.view(100)
    assert view is not None
    assert book.last_update_id == case.next_snapshot.last_update_id
    assert view.bids == case.next_snapshot.bids
    assert view.asks == case.next_snapshot.asks


def test_a_replay_that_starts_from_a_snapshot_older_than_the_buffer_needs_a_new_one() -> None:
    """Snapshot a with only late events buffered is stale; snapshot b then joins the last one."""
    case = case_of("xauusdt_chain")
    assert case.next_snapshot is not None
    late = case.deltas[150:]
    book = new_replay_book(case)
    for delta in late:
        book.buffer(delta)
    assert book.load_snapshot(case.snapshot) is SyncOutcome.NEEDS_NEW_SNAPSHOT
    assert state_of(book) is BookState.STALE_SNAPSHOT
    assert book.buffered_events == len(late)
    assert book.load_snapshot(case.next_snapshot) is SyncOutcome.SYNCED
    assert book.last_update_id == case.next_snapshot.last_update_id
    view = book.view(100)
    assert view is not None
    assert (view.bids, view.asks) == (case.next_snapshot.bids, case.next_snapshot.asks)


# --- quiet books, the frontier and the known depth --------------------------------------------


def test_the_quiet_symbol_syncs_through_pu_without_any_covering_range() -> None:
    case = case_of("lgelectronicsusdt_prev_id")
    assert case.snapshot_after == 0
    book = new_replay_book(case)
    assert book.load_snapshot(case.snapshot) is SyncOutcome.SEEDED
    assert book.apply(case.deltas[0]) is ApplyOutcome.APPLIED
    assert state_of(book) is BookState.SYNCED
    # The first event also touched a bid beyond the 100-level snapshot: ignored, not inserted.
    assert book.counters.levels_beyond_frontier >= 1


def test_the_snapshot_that_is_older_than_the_first_event_of_a_quiet_symbol_is_not_joined() -> None:
    """Move the snapshot id one step back: ``pu == L`` no longer holds, the book must refuse."""
    case = case_of("lgelectronicsusdt_prev_id")
    older = dataclasses.replace(case.snapshot, last_update_id=case.snapshot_id - 1)
    book = new_replay_book(case)
    book.buffer(case.deltas[0])
    assert book.load_snapshot(older) is SyncOutcome.NEEDS_NEW_SNAPSHOT


def test_a_btcusdt_snapshot_knows_only_about_sixteen_bps_so_wide_bands_are_censored() -> None:
    """The plan quotes 15.8 and 14.7 bps for its snapshot; this capture reaches 16.4 and 14.5."""
    case = case_of("btcusdt_straddle")
    book = new_replay_book(case)
    assert book.load_snapshot(case.snapshot) is SyncOutcome.SEEDED
    view = book.view()
    assert view is not None
    assert (view.complete_bid, view.complete_ask) == (False, False)
    assert view.known_depth_bps_bid == pytest.approx(16.42, abs=0.01)
    assert view.known_depth_bps_ask == pytest.approx(14.53, abs=0.01)
    assert depth_within(view, BookSide.BID, 5).complete
    assert depth_within(view, BookSide.ASK, 5).complete
    assert depth_within(view, BookSide.BID, 15).complete
    assert not depth_within(view, BookSide.ASK, 15).complete  # the ask range ends at 14.5 bps
    for side in (BookSide.BID, BookSide.ASK):
        assert not depth_within(view, side, 25).complete
    band = depth_within(view, BookSide.BID, 5)
    assert band.quantity == Decimal("117.411")
    assert band.notional == Decimal("9716560.34820")


def test_a_snapshot_with_fewer_levels_than_the_limit_is_known_entirely() -> None:
    case = case_of("naverusdt_single_id")
    assert len(case.snapshot.bids) < case.requested_limit
    assert len(case.snapshot.asks) < case.requested_limit
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    view = book.view()
    assert view is not None
    assert (view.complete_bid, view.complete_ask) == (True, True)
    assert (view.known_depth_bps_bid, view.known_depth_bps_ask) == (None, None)
    assert depth_within(view, BookSide.BID, 10_000).complete
    assert book.counters.levels_beyond_frontier == 0


def test_removing_levels_the_book_never_held_is_normal_on_a_deep_symbol() -> None:
    case = case_of("btcusdt_straddle")
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    counters = book.counters
    assert counters.unknown_level_removals > 0
    assert counters.levels_beyond_frontier > 0
    assert state_of(book) is BookState.SYNCED


def test_the_coin_m_book_holds_whole_contracts() -> None:
    case = case_of("btcusd_perp_coinm")
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    levels = view_levels(book)
    assert all(quantity == quantity.to_integral_value() for side in levels for _, quantity in side)


# --- faults injected into a captured chain -----------------------------------------------------


def _join_index(case: Case) -> int:
    return first_covering_index(case)


@pytest.mark.parametrize(
    "name", ["btcusdt_straddle", "btcusd_perp_coinm", "xauusdt_chain", "nvdausdt_equal_end"]
)
def test_a_hole_inside_the_buffer_is_a_gap_when_the_snapshot_finally_arrives(name: str) -> None:
    """Every event arrived before the snapshot response, but one of them was lost on the way."""
    case = case_of(name)
    join = _join_index(case)
    lost = join + 2
    assert lost < len(case.deltas) - 1
    stream = [delta for index, delta in enumerate(case.deltas) if index != lost]
    book = new_replay_book(case)
    for delta in stream:
        assert book.buffer(delta) is BookState.BUFFERING
    assert book.load_snapshot(case.snapshot) is SyncOutcome.GAP
    assert state_of(book) is BookState.DESYNC
    assert book.counters.gaps == 1
    assert book.buffered_events == 0
    assert book.top() is None


@pytest.mark.parametrize(
    "name", ["btcusdt_straddle", "btcusd_perp_coinm", "xauusdt_chain", "nvdausdt_equal_end"]
)
def test_a_dropped_event_is_reported_as_a_gap_at_the_next_event(name: str) -> None:
    case = case_of(name)
    join = _join_index(case)
    last = len(case.deltas) - 1
    for dropped in sorted({join + 1, (join + last) // 2, last - 1}):
        if not join < dropped < last:
            continue
        stream = [delta for index, delta in enumerate(case.deltas) if index != dropped]
        book = new_replay_book(case)
        assert book.load_snapshot(case.snapshot) is SyncOutcome.SEEDED
        outcomes = [book.apply(delta) for delta in stream]
        gap_at = outcomes.index(ApplyOutcome.GAP)
        assert gap_at == dropped  # the event after the hole is at the position of the dropped one
        assert set(outcomes[:gap_at]) <= {ApplyOutcome.APPLIED, ApplyOutcome.IGNORED_OLD}
        assert set(outcomes[gap_at + 1 :]) <= {ApplyOutcome.NOT_SYNCED}
        assert state_of(book) is BookState.DESYNC
        assert book.counters.gaps == 1


@pytest.mark.parametrize(
    "name", ["btcusdt_straddle", "btcusd_perp_coinm", "xauusdt_chain", "nvdausdt_equal_end"]
)
def test_a_duplicated_event_changes_nothing(name: str) -> None:
    case = case_of(name)
    join = _join_index(case)
    clean, _, _ = replay(case, case.deltas, case.snapshot_after)
    for duplicated in sorted({join + 1, (join + len(case.deltas)) // 2, len(case.deltas) - 1}):
        if duplicated <= join:
            continue
        stream = list(case.deltas)
        stream.insert(duplicated + 1, stream[duplicated])
        book = new_replay_book(case)
        book.load_snapshot(case.snapshot)
        outcomes = [book.apply(delta) for delta in stream]
        assert outcomes[duplicated + 1] is ApplyOutcome.IGNORED_OLD
        assert ApplyOutcome.GAP not in outcomes
        assert state_of(book) is BookState.SYNCED
        assert known_levels(book) == known_levels(clean)
        assert book.last_update_id == clean.last_update_id


@pytest.mark.parametrize("name", ["btcusdt_straddle", "xauusdt_chain", "btcusd_perp_coinm"])
def test_two_events_in_the_wrong_order_are_reported(name: str) -> None:
    case = case_of(name)
    join = _join_index(case)
    swap = join + 2
    stream = list(case.deltas)
    stream[swap], stream[swap + 1] = stream[swap + 1], stream[swap]
    book = new_replay_book(case)
    book.load_snapshot(case.snapshot)
    outcomes = [book.apply(delta) for delta in stream]
    assert outcomes[swap] is ApplyOutcome.GAP  # the later event arrived first
    assert state_of(book) is BookState.DESYNC


def test_a_crossed_event_on_a_captured_book_is_reported() -> None:
    case = case_of("xauusdt_chain")
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    top = book.top()
    assert top is not None
    last = case.deltas[-1]
    crossing = DepthDelta(
        symbol=case.symbol,
        first_id=last.last_id + 10,
        last_id=last.last_id + 20,
        prev_id=last.last_id,
        event_ms=last.event_ms + 100,
        tx_ms=last.tx_ms + 100,
        bids=((top.ask + Decimal(1), Decimal(1)),),
        asks=(),
    )
    assert book.apply(crossing) is ApplyOutcome.CROSSED
    assert state_of(book) is BookState.DESYNC
    assert book.view() is None


def test_a_negative_quantity_on_a_captured_book_leaves_it_untouched() -> None:
    case = case_of("btcusd_perp_coinm")
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    before = known_levels(book)
    last = case.deltas[-1]
    bad = make_delta(last.last_id + 10, last.last_id + 20, last.last_id, symbol=case.symbol)
    object.__setattr__(bad, "asks", ((Decimal(100000), Decimal(-1)),))
    assert book.apply(bad) is ApplyOutcome.INVALID
    assert known_levels(book) == before
    assert book.last_update_id == last.last_id


def test_the_test_book_uses_a_symbol_other_than_the_captures() -> None:
    """Guard for the helper above: an event for the wrong symbol never reaches a captured book."""
    case = case_of("xauusdt_chain")
    book, _, _ = replay(case, case.deltas, case.snapshot_after)
    foreign = make_delta(
        case.deltas[-1].last_id + 10, case.deltas[-1].last_id + 20, case.deltas[-1].last_id
    )
    assert foreign.symbol == TEST_SYMBOL
    assert book.apply(foreign) is ApplyOutcome.INVALID


def test_every_case_ends_with_depth_on_both_sides_and_an_uncrossed_touch() -> None:
    for name in CASE_NAMES:
        case = case_of(name)
        book, _, _ = replay(case, case.deltas, case.snapshot_after)
        bids, asks = view_levels(book)
        assert bids
        assert asks
        assert bids[0][0] < asks[0][0]
