"""MV21 start sequence across venues: S0-S4 global, S5-S11 one lane per venue.

Owner document: .cache/mv-design/PLAN.md task MV21 (line 1642: "S0-S4 global; S5-S8 per venue IN
PARALLEL (a stuck venue never delays another venue's protection); S9 restores per-venue then
aggregate risk state; aggregate entries open once every CONNECTED venue has passed S8 or been
marked UNKNOWN"; Tests: "three-venue start with one venue stuck (protection on the others
within the deadline)"), rule MV-0 (lines 351-354) and section 4.6 (line 489: UNKNOWN is reads
failing, protection on); .cache/p5-design/PLAN.md 7.6, K1 and K3. The kill -9 test is
test_start_kill.py; the M21 mutations run these checks in test_mv21_mutations.py.

The deadline here is real event-loop time (``DEADLINE_S``); every order is judged on the start's
own record sequence, never on wall time.
"""

import asyncio
from collections.abc import Mapping

from tests.unit.recon.e13_support import own_resting, recon_rig
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.test_risk_aggregate import BYBIT_HOLDS_BTC
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    NS,
    OUTER_S,
    VENUES,
    World,
    bounded_run,
    label,
    make_world,
)
from trader.recon.recovery import SafeBoxState, SafeBoxStatus, StartState, StartStep
from trader.sys.venues.registry import StartLane, VenueParts
from trader.sys.venues.start import ReconStartLane, VenueStart, VenueStartReport
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

GLOBAL = ["S0", "S1", "S2", "S3", "S4"]


def _labels(world: World) -> list[str]:
    return [label(record) for record in world.records]


def _venue_steps(world: World, venue: VenueId) -> list[str]:
    return [
        record.step.value
        for record in world.records
        if record.venue is venue and isinstance(record.step, StartStep)
    ]


async def _run(start: VenueStart) -> VenueStartReport:
    try:
        report = await bounded_run(start)
        assert report is not None, "the start did not end"
        return report
    finally:
        await start.close()


def check_stuck_venue_does_not_hold_the_others() -> None:
    """Three venues, Bybit stuck in its S5 read: Binance and OKX protect (S7) and reach S9
    before Bybit's deadline marks it UNKNOWN; aggregate entries open with Bybit UNKNOWN and its
    exposure kept; when Bybit answers late its lane protects it and UNKNOWN clears by itself."""
    world = make_world(stuck=frozenset({VenueId.BYBIT}), seed={VenueId.BYBIT: BYBIT_HOLDS_BTC})
    registry = world.registry()
    start = VenueStart(registry, world.ports())

    async def scenario() -> None:
        try:
            report = await bounded_run(start)
            assert report is not None, "the start waited for the stuck venue (M21-1)"
            labels = _labels(world)
            unknown_at = labels.index("BYBIT:UNKNOWN")
            for venue in ("BINANCE", "OKX"):
                assert labels.index(f"{venue}:S7") < unknown_at, (venue, labels)
                assert labels.index(f"{venue}:S9") < unknown_at, (venue, labels)
            assert labels.index("AGGREGATE") > unknown_at
            assert world.ledgers[VenueId.BINANCE].protected()
            assert world.ledgers[VenueId.OKX].protected()
            assert world.ledgers[VenueId.BYBIT].log == []  # nothing reached the stuck venue
            progress = report.venues[VenueId.BYBIT]
            assert (progress.unknown, progress.reason) == (True, "DEADLINE")
            assert registry.unknown == {VenueId.BYBIT}
            assert world.aggregate.calls == [(True, frozenset({VenueId.BYBIT}))]
            assert report.aggregate_open
            kept = registry.account_port(VenueId.BYBIT).account(BOOK, VenueId.BYBIT)
            assert kept is not None, "the UNKNOWN venue's exposure was dropped (M21-3)"
            assert kept.positions == BYBIT_HOLDS_BTC.positions
            assert start.entry_refusal(BOOK, VenueId.BYBIT) is RiskCode.VENUE_STATE_UNKNOWN
            assert start.entry_refusal(BOOK, VenueId.BINANCE) is None
            assert start.entry_refusal(BOOK, VenueId.OKX) is None
            assert report.state is StartState.DEGRADED
            assert report.live_venues == {VenueId.BINANCE, VenueId.OKX}
            # Bybit answers late: its protection goes on and UNKNOWN clears by itself.
            world.gates[VenueId.BYBIT].set()
            async with asyncio.timeout(OUTER_S):
                await start.join()
            assert world.ledgers[VenueId.BYBIT].protected()
            assert world.ledgers[VenueId.BYBIT].entries == []
            assert not registry.is_unknown(VenueId.BYBIT)
            assert "BYBIT:LATE" in _labels(world)
            assert start.entry_refusal(BOOK, VenueId.BYBIT) is None
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()


def test_three_venues_one_stuck_the_others_protect_within_its_deadline() -> None:
    check_stuck_venue_does_not_hold_the_others()


def test_three_healthy_venues_run_every_step_and_protect_before_they_cancel() -> None:
    world = make_world()
    registry = world.registry()
    start = VenueStart(registry, world.ports())
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    labels = _labels(world)
    assert labels[:5] == GLOBAL
    assert labels[-1] == "S11"
    assert labels.count("AGGREGATE") == 1
    for venue in VENUES:
        assert _venue_steps(world, venue) == [step.value for step in StartStep][5:]
        ledger = world.ledgers[venue]
        assert [entry.split(":")[0] for entry in ledger.log] == ["STOP", "CANCEL"]
        assert report.states[(BOOK, venue)] is StartState.RUNNING
        assert report.venue_restored[(BOOK, venue)].value == "RESTORED"
        assert start.entry_refusal(BOOK, venue) is None
    assert world.aggregate.calls == [(True, frozenset())]
    assert report.state is StartState.RUNNING
    assert report.live_venues == set(VENUES)
    assert world.notices == ["RECOVERY_RUNNING"]
    monos = [record.mono_ns for record in world.records]
    assert monos == sorted(monos)
    assert [record.sequence for record in world.records] == list(range(1, len(monos) + 1))


def test_k3_skew_blocks_entries_on_its_venue_only_and_protection_goes_on() -> None:
    """At 1.2 s Binance and Bybit are skewed (500 ms alarms), OKX is not (5 s): all three are
    still read and protected (K3: reads and protective writes continue); entries are refused
    with CLOCK_SKEW on the skewed venues only."""
    world = make_world(offsets_ms=dict.fromkeys(VENUES, 1_200))
    registry = world.registry()
    start = VenueStart(registry, world.ports())
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert report.clock_skew == {VenueId.BINANCE: True, VenueId.BYBIT: True, VenueId.OKX: False}
    assert all(world.ledgers[venue].protected() for venue in VENUES)
    assert start.entry_refusal(BOOK, VenueId.BINANCE) is RiskCode.CLOCK_SKEW
    assert start.entry_refusal(BOOK, VenueId.BYBIT) is RiskCode.CLOCK_SKEW
    assert start.entry_refusal(BOOK, VenueId.OKX) is None
    assert report.live_venues == {VenueId.OKX}


def test_a_venue_without_a_usable_round_sends_nothing_and_is_unknown() -> None:
    """K1: OKX's time endpoint never answers, so no signed request of OKX may leave: it is
    UNKNOWN at once (not after the deadline) and the others start without it."""
    world = make_world(failing_time=frozenset({VenueId.OKX}))
    registry = world.registry()
    start = VenueStart(registry, world.ports(deadline_s=OUTER_S * 10))
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert report.venues[VenueId.OKX].reason == "K1:NO_USABLE_ROUND"
    assert world.ledgers[VenueId.OKX].log == []
    assert world.ledgers[VenueId.BINANCE].protected()
    assert world.ledgers[VenueId.BYBIT].protected()
    assert world.aggregate.calls == [(True, frozenset({VenueId.OKX}))]


def test_a_venue_whose_read_raises_is_unknown_without_waiting_for_the_deadline() -> None:
    world = make_world()
    world.fail_at[VenueId.OKX] = "READ"
    registry = world.registry()
    start = VenueStart(registry, world.ports(deadline_s=OUTER_S * 10))
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert report.venues[VenueId.OKX].reason == "RAISED:RuntimeError"
    assert registry.unknown == {VenueId.OKX}
    assert world.ledgers[VenueId.BINANCE].protected()
    assert world.ledgers[VenueId.BYBIT].protected()


def test_a_wall_clock_before_the_persisted_mark_stops_the_start_at_s0() -> None:
    world = make_world(mark_utc_ns=NOW_UTC_NS + 600 * NS)  # the mark is ahead of the wall
    registry = world.registry()
    start = VenueStart(registry, world.ports())
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert [(label(r), r.outcome) for r in world.records] == [("S0", "CLOCK_WALL_BEFORE_MARK")]
    assert all(world.ledgers[venue].log == [] for venue in VENUES)
    assert report.state is StartState.WAITING
    assert start.entry_refusal(BOOK, VenueId.BINANCE) is RiskCode.RECONCILIATION_PENDING


def test_a_halted_safe_box_reads_no_keyed_book_and_keeps_every_exposure() -> None:
    world = make_world(seed={VenueId.BYBIT: BYBIT_HOLDS_BTC})
    registry = world.registry()
    start = VenueStart(registry, world.ports(box=SafeBoxStatus(SafeBoxState.HALT)))
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert report.state is StartState.HALTED
    assert registry.unknown == set(VENUES)
    assert all(world.ledgers[venue].log == [] for venue in VENUES)
    kept = registry.account_port(VenueId.BYBIT).account(BOOK, VenueId.BYBIT)
    assert kept == BYBIT_HOLDS_BTC
    assert start.entry_refusal(BOOK, VenueId.OKX) is RiskCode.VENUE_STATE_UNKNOWN


def test_a_real_e13_recon_lane_protects_first_beside_two_fake_venues() -> None:
    """The existing E13 Recon and RepairExecutor (SimExchange, the SIMULATION book standing in
    for the keyed LIVE book as in test_recovery.py) behind ``ReconStartLane``, with Bybit and
    OKX fakes: RC-FT31 holds on Binance (the fill protected before the resting entry is
    cancelled, no new entry), and every venue reaches S11."""
    rig = recon_rig(protect=False, restart=True)
    resting = own_resting(rig)
    entries_before = [op for op, _ in rig.writes()].count("submit_order")
    world = make_world(clock=rig.clock, book=RiskBook.SIMULATION)

    def binance(parts: VenueParts) -> Mapping[RiskBook, StartLane]:
        assert parts.venue is VenueId.BINANCE
        lane: StartLane = ReconStartLane(rig.recon, rig.executor)
        return {RiskBook.SIMULATION: lane}

    world.lanes[VenueId.BINANCE] = binance
    registry = world.registry()
    start = VenueStart(registry, world.ports(deadline_s=OUTER_S * 10))
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    writes = rig.writes()
    ops = [op for op, _ in writes]
    assert ops.count("submit_order") == entries_before
    assert ops.index("submit_algo") < writes.index(("cancel_order", resting))
    assert report.venues[VenueId.BINANCE].protected
    assert report.states[(RiskBook.SIMULATION, VenueId.BINANCE)] is StartState.RUNNING, (
        report.reasons
    )
    assert world.ledgers[VenueId.BYBIT].protected()
    assert world.ledgers[VenueId.OKX].protected()
    assert report.aggregate_restored[RiskBook.SIMULATION].value == "RESTORED"
    assert start.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is None
