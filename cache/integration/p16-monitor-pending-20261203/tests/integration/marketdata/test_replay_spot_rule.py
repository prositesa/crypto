"""The Futures synchronisation rule on every recorded case, and the Spot rule that would fail them
(Phase 3, task T18, plan test d).

The documented Binance procedure for a local book (drop ``u <= L``, the first event must satisfy ``U
<= L + 1 <= u``, every next event ``U == previous u + 1``) is the one of Spot. The design found it
WRONG for Futures (decision D2): the update id is one global counter that is not contiguous inside a
stream, and a snapshot id often equals the final id of an event or falls between two events. The
captures prove it. Here every recorded synchronisation is played into the whole hub, which joins
them all by the Futures rule (``U <= L <= u``, or ``pu == L`` for the quiet symbol that no event
covers), and the Spot procedure, written out as a reference, is run on the same sequences.

The recorded cases: the seven captured cases of ``tests/unit/domain/data`` (played as ``cases.py``
says) and the joins that the weekend and the ``usdm`` replays make by themselves (NVDAUSDT,
NAVERUSDT, BTCUSD_PERP, BTCUSDT).
"""

from dataclasses import dataclass
from functools import cache
from itertools import pairwise

import pytest

from tests.integration.marketdata.cases import (
    CaseReplay,
    case_names,
    case_venue,
    hub_book_state,
    play_case,
    spot_rule_syncs,
)
from tests.integration.marketdata.recording import DEPTH_SUFFIX, load_recording
from tests.integration.marketdata.test_replay_no_flap import shipped
from tests.unit.domain.order_book_support import load_case
from trader.marketdata.book_sync import BookHealth
from trader_domain.contract_family import ContractVenue
from trader_domain.order_book import BookState, JoinRule

EXPECTED_RULE = {"lgelectronicsusdt_prev_id": JoinRule.SUCCESSOR}
"""Every case is joined by ``U <= L <= u`` but the quiet symbol of the capture of 08:24, whose first
event is the direct successor of the snapshot (``pu == L``)."""


@cache
def played(name: str) -> CaseReplay:
    return play_case(name)


def book_health(replayed: CaseReplay) -> BookHealth:
    return next(b for b in replayed.result.diagnostics.books if b.symbol == replayed.symbol)


@pytest.mark.parametrize("name", case_names())
def test_the_hub_synchronises_the_recorded_case(name: str) -> None:
    replayed = played(name)
    case = replayed.case
    assert hub_book_state(replayed) is BookState.SYNCED
    assert replayed.result.books[case.symbol].last_update_id == case.deltas[-1].last_id
    diagnostics = replayed.result.diagnostics
    assert diagnostics.sync.desyncs == {}
    assert diagnostics.sync.snapshots_requested == 1
    assert diagnostics.sync.snapshots_stale == 0
    assert diagnostics.sync.builds_started == diagnostics.sync.builds_completed == 1
    rest = replayed.result.rest
    assert rest.captured_served == [(case.symbol, rest.recording.snapshots[0].response_ms)]


@pytest.mark.parametrize("name", case_names())
def test_the_hub_joins_the_case_by_the_futures_rule(name: str) -> None:
    replayed = played(name)
    join = book_health(replayed).join
    assert join is not None
    assert join.snapshot_id == replayed.case.snapshot_id
    assert join.rule is EXPECTED_RULE.get(name, JoinRule.STRADDLE)


def test_the_events_that_arrived_before_the_snapshot_stayed_buffered() -> None:
    """In 5 of 8 snapshots of the capture the joining event came before the answer (decision D2)."""
    for name in case_names():
        replayed = played(name)
        join = book_health(replayed).join
        assert join is not None
        assert (
            join.buffered >= min(replayed.case.snapshot_after, 1)
            or replayed.case.snapshot_after == 0
        )
        assert join.outcome.value in ("SYNCED", "SEEDED")


def test_a_quiet_symbol_is_seeded_by_its_snapshot_and_joined_by_the_first_event_after_it() -> None:
    replayed = played("lgelectronicsusdt_prev_id")
    assert replayed.case.snapshot_after == 0
    join = book_health(replayed).join
    assert join is not None
    assert join.buffered == 0  # no event arrived before the snapshot: the book was SEEDED
    assert join.outcome.value == "SYNCED"  # and the first event after it joined it
    assert join.rule is JoinRule.SUCCESSOR
    assert join.prev_id == replayed.case.snapshot_id
    assert join.first_id is not None
    assert join.first_id > replayed.case.snapshot_id


def test_the_book_of_a_minute_of_events_equals_the_later_snapshot_of_the_exchange() -> None:
    replayed = played("xauusdt_chain")
    later = replayed.case.next_snapshot
    assert later is not None
    held = replayed.result.books["XAUUSDT"]
    assert held.last_update_id == later.last_update_id
    assert held.bids[: len(later.bids)] == later.bids
    assert held.asks[: len(later.asks)] == later.asks


# --- the Spot rule on the same sequences ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Join:
    """One recorded synchronisation: where it came from, the snapshot id, the events."""

    name: str
    snapshot_id: int
    events: tuple[dict[str, int], ...]
    start_rule_finds_event: bool


def case_joins() -> list[Join]:
    joins: list[Join] = []
    for name in case_names():
        case = load_case(name)
        events = tuple(case.raw_events)
        joins.append(Join(name, case.snapshot_id, events, _start(case.snapshot_id, events)))
    return joins


def _start(snapshot_id: int, events: tuple[dict[str, int], ...]) -> bool:
    past = [e for e in events if e["u"] > snapshot_id]
    return bool(past) and past[0]["U"] <= snapshot_id + 1 <= past[0]["u"]


def recording_joins() -> list[Join]:
    joins: list[Join] = []
    for name in ("weekend", "usdm"):
        recording = load_recording(name)
        for snapshot in recording.snapshots:
            events = tuple(
                f.data
                for f in sorted(
                    (
                        f
                        for f in recording.frames
                        if f.stream == snapshot.symbol.lower() + DEPTH_SUFFIX
                    ),
                    key=lambda f: f.data["u"],
                )
            )
            snapshot_id = snapshot.body["lastUpdateId"]
            joins.append(
                Join(f"{name}:{snapshot.symbol}", snapshot_id, events, _start(snapshot_id, events))
            )
    return joins


def test_the_spot_procedure_fails_every_recorded_case_that_the_hub_synchronises() -> None:
    joins = case_joins()
    assert len(joins) == 7
    for join in joins:
        outcome = spot_rule_syncs(join.snapshot_id, join.events)
        assert not outcome.synced, join.name


def test_the_spot_start_rule_alone_finds_no_start_in_four_of_the_seven_cases() -> None:
    """The first-event rule ``U <= L + 1 <= u``: where the snapshot id equals the final id of an
    event (``u == L``), or no event covers it, the Spot rule never starts."""
    found = {join.name: join.start_rule_finds_event for join in case_joins()}
    assert found == {
        "btcusdt_straddle": True,
        "btcusdt_261225_equal_end": False,
        "xauusdt_chain": True,
        "nvdausdt_equal_end": False,
        "naverusdt_single_id": False,
        "btcusd_perp_coinm": True,
        "lgelectronicsusdt_prev_id": False,
    }


def test_the_chain_rule_u_equals_previous_u_plus_one_fails_all_of_them() -> None:
    """An implementation that requires ``U == previous u + 1`` loses the chain at once: it held in
    one event of about two thousand on the wire (LIVE 2026-10-10)."""
    checked = 0
    for join in case_joins() + recording_joins():
        chain = [e for e in join.events if e["u"] > join.snapshot_id]
        if len(chain) < 3:  # a quiet symbol has no chain to break in the short window
            continue
        breaks = sum(1 for a, b in pairwise(chain) if b["U"] != a["u"] + 1)
        assert breaks >= len(chain) - 2, join.name  # all but a few: the counter is not contiguous
        checked += 1
    assert checked >= 10


def test_the_recorded_syncs_of_the_replays_are_joined_by_the_hub_and_failed_by_spot() -> None:
    weekend = shipped()
    joined = {b.symbol: b for b in weekend.diagnostics.books}
    assert set(joined) == {"BTCUSD_PERP", "NVDAUSDT", "NAVERUSDT"}
    for symbol, health in joined.items():
        assert health.join is not None, symbol
        assert health.state is BookState.SYNCED, symbol
        assert health.join.rule is JoinRule.STRADDLE
    spots = recording_joins()
    assert {join.name for join in spots} == {
        "weekend:NVDAUSDT",
        "weekend:NAVERUSDT",
        "weekend:BTCUSD_PERP",
        "usdm:BTCUSDT",
        "usdm:NVDAUSDT",
        "usdm:NAVERUSDT",
        "usdm:BTCUSD_PERP",
    }
    assert all(not spot_rule_syncs(j.snapshot_id, j.events).synced for j in spots)


def test_across_all_recorded_syncs_spot_fails_every_one_and_its_start_rule_most_of_them() -> None:
    every = case_joins() + [j for j in recording_joins() if j.name.startswith("weekend")]
    assert len(every) == 10
    failing_start = [j.name for j in every if not j.start_rule_finds_event]
    assert len(failing_start) >= 5  # the plan counted 5 of 8 snapshots of one capture
    assert all(not spot_rule_syncs(j.snapshot_id, j.events).synced for j in every)
    assert case_venue(load_case("btcusd_perp_coinm")) is ContractVenue.COIN_M
