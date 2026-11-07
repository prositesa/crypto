"""MV21 start sequence across venues: S0, S1 and S3 global, every venue's own lane after them.

Owner document: .cache/mv-design/PLAN.md task MV21 (line 1642: "S0-S4 global; S5-S8 per venue IN
PARALLEL (a stuck venue never delays another venue's protection); S9 restores per-venue then
aggregate risk state; aggregate entries open once every CONNECTED venue has passed S8 or been
marked UNKNOWN"; Tests, line 1648: "three-venue start with one venue stuck (protection on the
others within the deadline)", four venues since .cache/kr-design/PLAN.md line 2180), rule MV-0
(lines 351-354) and section 4.6 (line 489: UNKNOWN is reads failing, protection on);
.cache/p5-design/PLAN.md 7.6 (lines 891-912; S9, line 911: "A durable book stays UNRESTORED until
this step"), K1 (line 818) and K3. A venue is stuck at its S5 read (``stuck``) or hung at its time
endpoint and stream (``hung``, the usual way a venue is down). The kill -9 test is
test_start_kill.py; the M21 mutations run these checks in test_mv21_mutations.py.

The deadline here is real event-loop time (``DEADLINE_S``); every order is judged on the start's
own record sequence, and the "within the deadline" bound on the loop's own time, never on wall
time.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import MISSING, fields, replace
from typing import Final

import pytest

from tests.unit.recon.e13_support import own_resting, recon_rig
from tests.unit.risk.input_support import NOW_UTC_NS
from tests.unit.risk.test_risk_aggregate import BYBIT_HOLDS_BTC
from tests.unit.sys.venues.mv21_support import (
    BOOK,
    DEADLINE_S,
    NS,
    OUTER_S,
    VENUES,
    AggregateRestore,
    World,
    bounded_run,
    label,
    make_world,
)
from trader.recon.recovery import SafeBoxState, SafeBoxStatus, StartState, StartStep
from trader.sys.venues.registry import StartLane, VenueParts
from trader.sys.venues.start import (
    ReconStartLane,
    StartMark,
    VenueStart,
    VenueStartPorts,
    VenueStartReport,
    VenueStepRecord,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_state import StateStatus
from trader_domain.venues import VenueId

GLOBAL: Final = ["S0", "S1", "S3"]
LANE: Final = ["S0", "S2", "S4", "S5", "S6", "S7", "S8", "S9", "S10", "S11"]
NOT_BYBIT: Final = tuple(venue for venue in VENUES if venue is not VenueId.BYBIT)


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
    """Four venues, Bybit stuck in its S5 read: the others protect (S7) and reach S9 before
    Bybit's deadline marks it UNKNOWN; aggregate entries open with Bybit UNKNOWN and its exposure
    kept; when Bybit answers late its lane protects it and UNKNOWN clears by itself, while the
    start's LIVE verdict stays as it was (a late venue is re-judged by MV22, fail closed)."""
    world = make_world(stuck=frozenset({VenueId.BYBIT}), seed={VenueId.BYBIT: BYBIT_HOLDS_BTC})
    registry = world.registry()
    start = VenueStart(registry, world.ports())

    async def scenario() -> None:
        try:
            report = await bounded_run(start)
            assert report is not None, "the start waited for the stuck venue (M21-1)"
            labels = _labels(world)
            unknown_at = labels.index("BYBIT:UNKNOWN")
            for venue in NOT_BYBIT:
                assert labels.index(f"{venue.value}:S7") < unknown_at, (venue, labels)
                assert labels.index(f"{venue.value}:S9") < unknown_at, (venue, labels)
                assert world.ledgers[venue].protected(), venue
            assert labels.index("AGGREGATE") > unknown_at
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
            for venue in NOT_BYBIT:
                assert start.entry_refusal(BOOK, venue) is None, venue
            assert report.state is StartState.DEGRADED
            assert report.live_venues == set(NOT_BYBIT)
            # Bybit answers late: its protection goes on and UNKNOWN clears by itself.
            world.gates[VenueId.BYBIT].set()
            async with asyncio.timeout(OUTER_S):
                await start.join()
            assert world.ledgers[VenueId.BYBIT].protected()
            assert world.ledgers[VenueId.BYBIT].entries == []
            assert not registry.is_unknown(VenueId.BYBIT)
            assert "BYBIT:LATE" in _labels(world)
            assert start.entry_refusal(BOOK, VenueId.BYBIT) is None
            # The start's verdict is not re-settled: the late venue is not resumed LIVE here.
            assert report.live_venues == set(NOT_BYBIT)
            assert report.state is StartState.DEGRADED
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()


def test_four_venues_one_stuck_the_others_protect_within_its_deadline() -> None:
    check_stuck_venue_does_not_hold_the_others()


def check_hung_venue_does_not_delay_the_others() -> None:
    """Bybit's time endpoint and private stream never answer: every other venue protects (S7)
    within the venue deadline of the start and before Bybit is marked UNKNOWN; nothing reaches
    Bybit, not even its stream login, and its exposure is kept. Mutation M21-B (one global barrier
    on the venues' rounds) holds every venue for the step deadline."""
    world = make_world(hung=frozenset({VenueId.BYBIT}), seed={VenueId.BYBIT: BYBIT_HOLDS_BTC})
    registry = world.registry()
    at: dict[str, float] = {}

    async def scenario() -> None:
        loop = asyncio.get_running_loop()

        def stamp(record: VenueStepRecord) -> None:
            at.setdefault(label(record), loop.time())

        start = VenueStart(registry, world.ports(on_step=stamp))
        began = loop.time()
        try:
            report = await bounded_run(start)
            assert report is not None, "the start waited for the hung venue"
            labels = _labels(world)
            unknown_at = labels.index("BYBIT:UNKNOWN")
            for venue in NOT_BYBIT:
                assert labels.index(f"{venue.value}:S7") < unknown_at, (venue, labels)
                assert at[f"{venue.value}:S7"] - began < DEADLINE_S, (venue, at, began)
                assert world.ledgers[venue].protected(), venue
            assert world.streams[VenueId.BYBIT].opened == 0
            assert world.ledgers[VenueId.BYBIT].log == []
            assert report.venues[VenueId.BYBIT].unknown
            kept = registry.account_port(VenueId.BYBIT).account(BOOK, VenueId.BYBIT)
            assert kept == BYBIT_HOLDS_BTC
            assert start.entry_refusal(BOOK, VenueId.BYBIT) is RiskCode.VENUE_STATE_UNKNOWN
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()


def test_a_venue_whose_time_endpoint_and_stream_hang_never_delays_the_others() -> None:
    check_hung_venue_does_not_delay_the_others()


def test_four_healthy_venues_run_every_step_and_protect_before_they_cancel() -> None:
    world = make_world()
    registry = world.registry()
    start = VenueStart(registry, world.ports())
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    labels = _labels(world)
    assert labels[:3] == GLOBAL
    assert labels[-1] == "S11"
    assert labels.count("AGGREGATE") == 1
    for venue in VENUES:
        assert _venue_steps(world, venue) == LANE
        ledger = world.ledgers[venue]
        assert [entry.split(":")[0] for entry in ledger.log] == ["STOP", "CANCEL"]
        assert world.streams[venue].opened == 1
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
    """At 1.2 s Binance and Bybit are skewed (500 ms alarms), OKX (5 s) and Kraken (2 s) are
    not: all four are still read and protected (K3: reads and protective writes continue);
    entries are refused with CLOCK_SKEW on the skewed venues only."""
    world = make_world(offsets_ms=dict.fromkeys(VENUES, 1_200))
    registry = world.registry()
    start = VenueStart(registry, world.ports())
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert report.clock_skew == {
        VenueId.BINANCE: True,
        VenueId.BYBIT: True,
        VenueId.OKX: False,
        VenueId.KRAKEN: False,
    }
    assert all(world.ledgers[venue].protected() for venue in VENUES)
    assert start.entry_refusal(BOOK, VenueId.BINANCE) is RiskCode.CLOCK_SKEW
    assert start.entry_refusal(BOOK, VenueId.BYBIT) is RiskCode.CLOCK_SKEW
    assert start.entry_refusal(BOOK, VenueId.OKX) is None
    assert start.entry_refusal(BOOK, VenueId.KRAKEN) is None
    assert report.live_venues == {VenueId.OKX, VenueId.KRAKEN}


def check_venue_without_a_usable_round_sends_nothing() -> None:
    """K1 (P5 PLAN line 818): OKX's time endpoint never answers, so no signed request of OKX may
    leave, its private-stream login included: it is UNKNOWN at its own S0 (not after the
    deadline) and the others start without it. Mutation M21-K1 opens its stream anyway."""
    world = make_world(failing_time=frozenset({VenueId.OKX}))
    registry = world.registry()
    start = VenueStart(registry, world.ports(deadline_s=OUTER_S * 10))
    try:
        report = asyncio.run(_run(start))
    finally:
        registry.close()
    assert report.venues[VenueId.OKX].reason == "K1:NO_USABLE_ROUND"
    assert world.streams[VenueId.OKX].opened == 0, "a stream login of a venue that fails K1"
    assert world.ledgers[VenueId.OKX].log == []
    okx = [
        (label(record), record.outcome) for record in world.records if record.venue is VenueId.OKX
    ]
    assert okx == [("OKX:S0", "CLOCK_NO_USABLE_ROUND"), ("OKX:UNKNOWN", "K1:NO_USABLE_ROUND")]
    for venue in VENUES:
        if venue is not VenueId.OKX:
            assert world.ledgers[venue].protected(), venue
    assert world.aggregate.calls == [(True, frozenset({VenueId.OKX}))]
    assert start.entry_refusal(BOOK, VenueId.OKX) is RiskCode.VENUE_STATE_UNKNOWN


def test_a_venue_without_a_usable_round_sends_nothing_and_is_unknown() -> None:
    check_venue_without_a_usable_round_sends_nothing()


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
    for venue in VENUES:
        if venue is not VenueId.OKX:
            assert world.ledgers[venue].protected(), venue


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
    assert all(world.streams[venue].opened == 0 for venue in VENUES)
    assert all(world.sources[venue].calls == 0 for venue in VENUES)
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
    assert all(world.streams[venue].opened == 0 for venue in VENUES)
    kept = registry.account_port(VenueId.BYBIT).account(BOOK, VenueId.BYBIT)
    assert kept == BYBIT_HOLDS_BTC
    assert start.entry_refusal(BOOK, VenueId.OKX) is RiskCode.VENUE_STATE_UNKNOWN


def test_a_durable_scope_without_its_restore_is_refused() -> None:
    """P5 7.6 S9: a durable book stays UNRESTORED until its restore ran, so the restores have no
    default (as E13 ``RecoveryPorts``) and a durable lane or book without its own is refused."""
    required = {
        item.name
        for item in fields(VenueStartPorts)
        if item.default is MISSING and item.default_factory is MISSING
    }
    assert {"durable_books", "venue_restores", "aggregate_restores"} <= required
    world = make_world()
    registry = world.registry()
    try:
        ports = world.ports()
        no_okx = {
            key: got for key, got in ports.venue_restores.items() if key[1] is not VenueId.OKX
        }
        refused = (
            replace(ports, venue_restores=no_okx),
            replace(ports, aggregate_restores={}),
            replace(ports, durable_books=frozenset({BOOK, RiskBook.PAPER})),
        )
        for wrong in refused:
            with pytest.raises(ValueError, match="VENUE_START_RESTORE_MISSING"):
                VenueStart(registry, wrong)
        # Nothing durable: nothing to restore, nothing refused.
        VenueStart(
            registry,
            replace(ports, durable_books=frozenset(), venue_restores={}, aggregate_restores={}),
        )
    finally:
        registry.close()


def test_retry_restore_never_restores_a_restored_scope_again() -> None:
    """``retry_restore``: a RESTORED aggregate is never restored again (a restore commits a
    transition over the live RiskState), an UNRESTORED one is retried; a venue scope is retried
    only on a venue that is not UNKNOWN (Bybit stuck at its read, Kraken's read raised)."""
    world = make_world(stuck=frozenset({VenueId.BYBIT}))
    world.fail_at[VenueId.KRAKEN] = "READ"
    restores = world.venue_restores
    restores[VenueId.OKX].force = StateStatus.UNRESTORED
    paper = AggregateRestore(force=StateStatus.UNRESTORED)
    registry = world.registry()
    ports = replace(
        world.ports(),
        durable_books=frozenset({BOOK, RiskBook.PAPER}),
        aggregate_restores={BOOK: world.aggregate, RiskBook.PAPER: paper},
    )
    start = VenueStart(registry, ports)

    def calls() -> tuple[int, ...]:
        return (
            len(world.aggregate.calls),
            len(paper.calls),
            *(len(restores[venue].calls) for venue in VENUES),
        )

    async def scenario() -> None:
        try:
            report = await bounded_run(start)
            assert report is not None
            assert registry.unknown == {VenueId.BYBIT, VenueId.KRAKEN}
            assert report.aggregate_restored == {
                BOOK: StateStatus.RESTORED,
                RiskBook.PAPER: StateStatus.UNRESTORED,
            }
            assert report.venue_restored[(BOOK, VenueId.OKX)] is StateStatus.UNRESTORED
            assert start.entry_refusal(BOOK, VenueId.OKX) is RiskCode.STATE_NOT_RESTORED
            live, paper_calls, binance, bybit, okx, kraken = calls()
            assert (live, paper_calls, bybit, kraken) == (1, 1, 0, 0)
            restores[VenueId.OKX].force = None  # OKX's state is restorable now
            paper.force = StateStatus.RESTORED
            await start.retry_restore()
            assert calls() == (1, 2, binance, 0, okx + 1, 0)
            assert report.aggregate_restored[RiskBook.PAPER] is StateStatus.RESTORED
            assert report.venue_restored[(BOOK, VenueId.OKX)] is StateStatus.RESTORED
            assert start.entry_refusal(BOOK, VenueId.OKX) is None
            await start.retry_restore()  # every scope RESTORED: nothing is restored again
            assert calls() == (1, 2, binance, 0, okx + 1, 0)
            aggregate = [
                record.outcome.split(";")[0]
                for record in world.records
                if record.step is StartMark.AGGREGATE
            ]
            assert aggregate == ["OPEN", "RETRY"]
        finally:
            await start.close()

    try:
        asyncio.run(scenario())
    finally:
        registry.close()


def test_a_real_e13_recon_lane_protects_first_beside_three_fake_venues() -> None:
    """The existing E13 Recon and RepairExecutor (SimExchange, the SIMULATION book standing in
    for the keyed LIVE book as in test_recovery.py) behind ``ReconStartLane``, with Bybit, OKX
    and Kraken fakes: RC-FT31 holds on Binance (the fill protected before the resting entry is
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
    for venue in VENUES:
        if venue is not VenueId.BINANCE:
            assert world.ledgers[venue].protected(), venue
    assert report.aggregate_restored[RiskBook.SIMULATION].value == "RESTORED"
    assert start.entry_refusal(RiskBook.SIMULATION, VenueId.BINANCE) is None
