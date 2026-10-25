"""The join record of a book reaches the displays through ``BookHealth.join`` (Phase 3, task T17).

``market book`` prints how a book was joined to its snapshot. The record is made by the local
order book (``LocalOrderBook.last_join``) and the synchroniser reports it in the health row of the
book it shows. The seven captured sequences give the rule of each case; a rebuilt book reports the
join of the book now serving, not the one it replaced.
"""

import pytest

from tests.unit.domain.order_book_support import CASE_NAMES, load_case
from tests.unit.marketdata.bookkit import ok
from tests.unit.marketdata.support import S
from tests.unit.marketdata.test_book_sync_replay import deliver, replay, world_for
from trader.marketdata.book_sync import QUIET_SEED_NS, BookHealth, SyncReason
from trader_domain.order_book import BookState, JoinRule, SyncOutcome

RULES = {
    "btcusdt_straddle": JoinRule.STRADDLE,
    "btcusdt_261225_equal_end": JoinRule.STRADDLE,
    "xauusdt_chain": JoinRule.STRADDLE,
    "nvdausdt_equal_end": JoinRule.STRADDLE,
    "naverusdt_single_id": JoinRule.STRADDLE,
    "btcusd_perp_coinm": JoinRule.STRADDLE,
    "lgelectronicsusdt_prev_id": JoinRule.SUCCESSOR,
}


def health_of(name: str) -> BookHealth:
    case = load_case(name)
    world = world_for(case)
    replay(world, case)
    (row,) = [item for item in world.sync.health(world.now) if item.symbol == case.symbol]
    return row


@pytest.mark.parametrize("name", CASE_NAMES)
def test_the_health_row_of_a_synchronised_book_carries_the_rule_that_joined_it(name: str) -> None:
    case = load_case(name)
    row = health_of(name)
    assert row.state is BookState.SYNCED
    assert row.join is not None
    assert row.join.rule is RULES[name]
    assert row.join.snapshot_id == case.snapshot_id
    assert row.join.outcome is SyncOutcome.SYNCED


def test_a_book_that_waits_for_its_first_event_reports_a_join_without_a_rule() -> None:
    case = load_case("lgelectronicsusdt_prev_id")
    world = world_for(case)
    world.sync.link_live("fstream/public", 1)
    world.advance(QUIET_SEED_NS / S)
    (request,) = world.poll()
    world.sync.snapshot_arrived(request, ok(case.snapshot))
    (row,) = world.sync.health(world.now)
    assert row.state is BookState.SEEDED
    assert row.join is not None
    assert row.join.rule is None
    assert row.join.outcome is SyncOutcome.SEEDED
    assert row.join.first_id is None
    deliver(world, case, 0)
    (row,) = world.sync.health(world.now)
    assert row.state is BookState.SYNCED
    assert row.join is not None
    assert row.join.rule is JoinRule.SUCCESSOR
    assert row.join.first_id == case.deltas[0].first_id


def test_a_book_without_a_snapshot_has_no_join() -> None:
    case = load_case("btcusdt_straddle")
    world = world_for(case)
    world.sync.link_live("fstream/public", 1)
    deliver(world, case, 0)
    (row,) = world.sync.health(world.now)
    assert row.join is None
    assert row.state in {BookState.EMPTY, BookState.BUFFERING}


def test_a_book_that_was_rebuilt_reports_the_join_of_the_book_now_serving() -> None:
    case = load_case("btcusdt_straddle")
    world = world_for(case)
    replay(world, case)
    (before,) = world.sync.health(world.now)
    assert before.join is not None
    assert world.sync.demand_resync(case.symbol, SyncReason.REQUESTED)
    (during,) = world.sync.health(world.now)
    assert during.state is BookState.DESYNC
    assert during.join == before.join  # the withdrawn book keeps its record for the diagnosis
