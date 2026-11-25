"""P5 E16 RC-FT22, FT23, FT24, FT25, FT26, FT29 and EX-T02, T16, T18 on SimExchange.

The 7.7 procedures, the control desk and emergency mode run against a deterministic SimExchange
(the SIMULATION book: SimExchange serves only virtual books; the procedures run the same code
on that book as on LIVE). Every step goes out as its exact venue_models request through
SimExchange's write path, so a cancel names our client id in the order's own store, a close is
a reduce-only MARKET, and nothing is ever a bulk cancel. Nothing here reaches a network, a
database or a key; the software live lock is never opened.
"""

import asyncio
from dataclasses import dataclass
from decimal import Decimal

import pytest

from tests.unit.control.sim_support import (
    BTC,
    DEADLINE,
    ETH,
    CrashError,
    CrashingJournal,
    SimVenue,
    entry,
    place,
    stop,
    two_symbol_sim,
)
from tests.unit.control.support import (
    EARLY_PHASES,
    FakeStepJournal,
    FakeStopper,
    PhaseSource,
    RecordingAudit,
    RecordingFallback,
    RecordingTrips,
    authority,
    clock,
    consent,
    package,
)
from tests.unit.control.test_actions import EntryGate, SafeBox
from tests.unit.control.test_emergency_mode import Config, Gate, Lock, Reporter
from tests.unit.sim import frame
from trader.adapters.sim.exchange import SimExchange, SimWriteStatus
from trader.adapters.sim.scripts import Fault, FaultKind
from trader.execution.emergency import (
    EmergencyProcedures,
    LiveStopper,
    ProcedureStatus,
    RunRef,
    StepJournal,
    StepKind,
    StepOutcome,
)
from trader.execution.emergency_config import EmergencySnapshot
from trader.sys.control.actions import AuthorityStopper, ControlDesk
from trader.sys.control.authority import AuthorityState, ControlAction
from trader.sys.control.emergency_mode import (
    MODE_ACTION,
    EmergencyCommand,
    EmergencyModePorts,
    ModeResult,
    run_emergency_mode,
)
from trader.sys.control.live_gate import DispatchContext, LiveCondition, LiveGate, OperatingView
from trader_domain.exec_ids import BookLetter
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook
from trader_domain.risk_state import TripKind
from trader_domain.venue_models import OrderRequest
from trader_domain.venues import VenueId

D = Decimal
RUN = RunRef(run_id="sim-run", actor="HUMAN")
LISTING = ["read:openOrders", "read:openAlgoOrders", "read:positions"]


@dataclass
class Book:
    """The account every case starts from: BTC long 2 protected, ETH long 1 unprotected, and a
    resting ENT entry on ETH (all ours, SIMULATION book)."""

    exchange: SimExchange
    resting: OrderRequest
    btc_stop: str
    setup_writes: int


def book(*, faults: tuple[Fault, ...] = ()) -> Book:
    ex = two_symbol_sim(faults=faults)
    resting = entry(ex, ETH, 3, "1", price="90")
    guard = stop(ex, BTC, 4, "96")
    asyncio.run(place(ex, entry(ex, BTC, 1, "2"), entry(ex, ETH, 2, "1"), resting, guard))
    return Book(exchange=ex, resting=resting, btc_stop=guard.client_id, setup_writes=len(ex.log))


def procedures(
    venue: SimVenue,
    journal: StepJournal | None = None,
    stopper: LiveStopper | None = None,
    *,
    attempts: int = 2,
) -> EmergencyProcedures:
    return EmergencyProcedures(
        reads=venue,
        actions=venue,
        journal=journal if journal is not None else FakeStepJournal(),
        stopper=stopper if stopper is not None else FakeStopper(),
        flat_reads=2,
        max_close_attempts=attempts,
        book=BookLetter.SIMULATION,
    )


def live(audit: RecordingAudit, fallback: RecordingFallback) -> AuthorityState:
    state = authority(audit, fallback)
    built = package()
    state.go_live(consent=consent(built), package=built, actor="HUMAN")
    return state


def procedure_writes(start: Book, venue: SimVenue) -> list[tuple[str, str | None, bool]]:
    return venue.writes()[start.setup_writes :]


def mode_ports(
    venue: SimVenue,
    *,
    lock: Lock | None = None,
    config: Config | None = None,
    marker: RecordingFallback | None = None,
) -> tuple[EmergencyModePorts, Reporter]:
    reporter = Reporter()

    def factory(_config: EmergencySnapshot) -> EmergencyProcedures:
        return procedures(venue)

    ports = EmergencyModePorts(
        lock=lock if lock is not None else Lock(),
        config=config if config is not None else Config(),
        gate=Gate(),
        procedures=factory,
        reporter=reporter,
        marker=marker if marker is not None else RecordingFallback(),
        clock=clock(),
    )
    return ports, reporter


def test_the_sim_account_is_what_every_case_starts_from() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    assert asyncio.run(venue.position(BTC)) == D(2)
    assert asyncio.run(venue.position(ETH)) == D(1)
    orders, algos = asyncio.run(venue.working())
    assert orders == {start.resting.client_id}
    assert algos == {start.btc_stop}
    listing = asyncio.run(venue.listing(deadline_ns=DEADLINE))
    verdicts = {row.symbol: row.protection_verified for row in listing.positions}
    assert verdicts == {"BTCUSDT": True, "ETHUSDT": False}


# ----- RC-FT22: the human's Emergency Stop -------------------------------------------------------


def test_rc_ft22_emergency_stop_on_sim() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    audit, fallback, trips = RecordingAudit(), RecordingFallback(), RecordingTrips()
    state = live(audit, fallback)
    report = asyncio.run(
        procedures(venue, stopper=AuthorityStopper(state, trips, clock())).emergency_stop(
            RUN, deadline_ns=DEADLINE
        )
    )
    # e1: live_authorized false (the lva_ voided) and the USER_STOP trip
    assert state.live_authorized is False
    assert [row[0] for row in trips.engaged] == [TripKind.USER_STOP]
    assert ControlAction.LVA_VOID.value in audit.actions()
    # e2: both stores are listed before any cancel
    assert venue.trace[:3] == LISTING
    # e3: our entry cancelled by its client id in the order store; nothing else cancelled
    assert venue.trace[3] == f"cancel:ORDER:{start.resting.client_id}"
    writes = procedure_writes(start, venue)
    assert [op for op, _cid, _executed in writes] == ["cancel_order", "submit_order"]
    orders, algos = asyncio.run(venue.working())
    assert orders == set()
    # e4: verified protection is kept, and its position
    assert algos == {start.btc_stop}
    assert asyncio.run(venue.position(BTC)) == D(2)
    # e5: a reduce-only MARKET close of the unprotected position; no stop level invented
    assert [(symbol, quantity) for symbol, quantity, _cid in venue.closes] == [("ETHUSDT", D(1))]
    assert venue.closes[0][2].startswith("emgS")
    assert asyncio.run(venue.position(ETH)) == D(0)
    assert "submit_algo" not in [op for op, _cid, _executed in writes]
    assert report.status is ProcedureStatus.COMPLETE
    assert report.kept_protected == ((BTC.segment, "BTCUSDT"),)


# ----- RC-FT23 and EX-T02: Close All with core.db full ------------------------------------------


@pytest.mark.parametrize("stop_removed", [False, True])
def test_rc_ft23_ex_t02_close_all_with_core_db_full_on_sim(stop_removed: bool) -> None:
    start = book()
    venue = SimVenue(start.exchange)
    if stop_removed:  # EX-T02: the protection failed (the stop is gone at the venue)
        asyncio.run(_cancel_stop_directly(start))
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = live(audit, fallback)
    audit.down = True  # core.db full
    desk = ControlDesk(
        authority=state, entry_gate=EntryGate(), safebox=SafeBox(), procedures=procedures(venue)
    )
    receipt = asyncio.run(desk.close_out(RUN, deadline_ns=DEADLINE))
    # e1 (INV-20): the audit failure voided the lva_, so the gate refuses every LIVE increase
    gate = LiveGate(authority=state, phases=PhaseSource(EARLY_PHASES), live_requires=19)
    verdict = asyncio.run(gate.check(_increase(), _view(), deadline_ns=DEADLINE))
    assert not verdict.licensed
    assert LiveCondition.AUTHORIZED in verdict.failed
    # e2: the safety exit is recorded in the EmergencyJournal fallback (request and result)
    assert [row[0] for row in fallback.rows] == [ControlAction.EMERGENCY_CLOSE_ALL.value] * 2
    assert audit.rows[-1][0] == ControlAction.GO_LIVE.value  # nothing more reached core.db
    # e3: entries by id, one reduce-only MARKET per symbol largest notional first (kfl), two
    # flat reads, then leftover protection cancelled by id
    closes = [line for line in venue.trace if line.startswith("close:")]
    assert closes == ["close:kfl:BTCUSDT", "close:kfl:ETHUSDT"]
    assert venue.trace.index(f"cancel:ORDER:{start.resting.client_id}") < venue.trace.index(
        closes[0]
    )
    after = venue.trace[venue.trace.index(closes[-1]) + 1 :]
    if stop_removed:
        assert after == LISTING * 2
    else:
        assert after == [*LISTING, *LISTING, f"cancel:ALGO:{start.btc_stop}"]
    assert receipt.report is not None
    assert receipt.report.flat is True
    assert receipt.report.status is ProcedureStatus.COMPLETE
    assert asyncio.run(venue.position(BTC)) == asyncio.run(venue.position(ETH)) == D(0)
    assert asyncio.run(venue.working()) == (set(), set())


async def _cancel_stop_directly(start: Book) -> None:
    """The venue silently removed the stop (ALGO_FAULT SILENT_REMOVE analogue)."""
    core = start.exchange.cores[BTC]
    identity = next(iter(core.algos))
    core.cancel_conditional(identity)


def _increase() -> DispatchContext:
    return DispatchContext(
        book=RiskBook.LIVE,
        effect=IntentEffect.RISK_INCREASING,
        venue=VenueId.BINANCE,
        origin=IntentOrigin.AI,
        paired_device_request=False,
    )


def _view() -> OperatingView:
    from tests.unit.control.support import CEILING_SHA  # noqa: PLC0415 - one constant

    return OperatingView(
        guard_live_on=True,
        guard_ceiling_set_sha256=CEILING_SHA,
        consent_ceiling_set_sha256=CEILING_SHA,
        ceiling_view_sha256=CEILING_SHA,
        withdrawal_permission_detected=False,
        entry_gate_code=None,
    )


# ----- RC-FT24, RC-FT26, RC-FT29: emergency mode on the exchange listing only ---------------------


def test_rc_ft24_rc_ft29_emergency_close_all_ends_flat_and_halted_on_sim() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    marker = RecordingFallback()
    ports, _reporter = mode_ports(venue, marker=marker)
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.DONE
    assert report.exit_state == "HALTED"
    assert report.procedure is not None
    assert report.procedure.flat is True
    # RC-FT29.e2/e3: listed from the exchange; closed largest notional first; leftover
    # protection cancelled only after recon.flat_reads (2) flat reads
    assert venue.trace[:3] == LISTING
    closes = [line for line in venue.trace if line.startswith("close:")]
    assert closes == ["close:kfl:BTCUSDT", "close:kfl:ETHUSDT"]
    assert venue.trace[venue.trace.index(closes[-1]) + 1 :] == [
        *LISTING,
        *LISTING,
        f"cancel:ALGO:{start.btc_stop}",
    ]
    # RC-FT29.e4: the EmergencyJournal holds the mode's note; nothing else was needed
    assert [row[0] for row in marker.rows] == [MODE_ACTION]
    assert asyncio.run(venue.position(BTC)) == asyncio.run(venue.position(ETH)) == D(0)
    assert asyncio.run(venue.working()) == (set(), set())


def test_rc_ft24_while_core_holds_the_flock_nothing_reaches_the_exchange() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    ports, _reporter = mode_ports(venue, lock=Lock(held_by_core=True))
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.REFUSED_CORE_RUNNING
    assert procedure_writes(start, venue) == []
    assert venue.listings == 0


def test_rc_ft26_rc_ft29_v4_emergency_stop_protective_actions_only_on_sim() -> None:
    """HALTED start from EC and the exchange listing; the STOP procedure places no stop."""
    start = book()
    venue = SimVenue(start.exchange)
    config = CountingConfig()
    ports, _reporter = mode_ports(venue, config=config)
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.STOP, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.DONE
    assert config.loads == 1  # the emergency configuration only
    writes = procedure_writes(start, venue)
    operations = [op for op, _cid, _executed in writes]
    assert operations == ["cancel_order", "submit_order"]  # no submit_algo: no stop invented
    submitted = [cid for op, cid, _executed in writes if op == "submit_order"]
    assert all(cid is not None and cid.startswith("emgS") for cid in submitted)  # no entry
    assert asyncio.run(venue.working()) == (set(), {start.btc_stop})  # protection kept
    assert asyncio.run(venue.position(BTC)) == D(2)
    assert asyncio.run(venue.position(ETH)) == D(0)
    assert report.exit_state == "HALTED"


def test_rc_ft29_v6_both_ec_slots_torn_sends_nothing() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    ports, reporter = mode_ports(venue, config=Config(fail=True))
    report = asyncio.run(
        run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
    )
    assert report.result is ModeResult.CONFIG_UNREADABLE
    assert procedure_writes(start, venue) == []
    assert venue.listings == 0
    assert reporter.rows[-1][0] == ModeResult.CONFIG_UNREADABLE.value


class CountingConfig(Config):
    loads: int = 0

    def load(self) -> EmergencySnapshot:
        self.loads += 1
        return super().load()


# ----- RC-FT25: a crash in the middle of Close All -----------------------------------------------


def test_rc_ft25_a_crash_after_the_send_resumes_from_a_fresh_listing_without_over_close() -> None:
    start = book()
    journal = CrashingJournal(crash_at=("after_send", StepKind.REDUCE_CLOSE.value))
    first = SimVenue(start.exchange)
    with pytest.raises(CrashError):
        asyncio.run(procedures(first, journal).close_out(RUN, deadline_ns=DEADLINE))
    crashed_symbol, crashed_quantity, crashed_cid = first.closes[0]
    assert (crashed_symbol, crashed_quantity) == ("BTCUSDT", D(2))
    assert start.exchange.write_status(crashed_cid) is SimWriteStatus.SENT
    # the restart: a new process, the same journal and run, a fresh listing
    second = SimVenue(start.exchange)
    report = asyncio.run(procedures(second, journal).close_out(RUN, deadline_ns=DEADLINE))
    assert second.trace[:3] == LISTING
    # e2: per symbol the reduce-only quantity sent never exceeds the position at its listing
    sent = [*first.closes, *second.closes]
    assert sum(q for s, q, _c in sent if s == "BTCUSDT") == D(2)
    assert sum(q for s, q, _c in sent if s == "ETHUSDT") == D(1)
    # e3: the crashed close is never sent again under any id
    assert [cid for _op, cid, _executed in second.writes() if cid == crashed_cid] == [crashed_cid]
    assert all(symbol != "BTCUSDT" for symbol, _q, _c in second.closes)
    assert report.flat is True
    assert asyncio.run(second.working()) == (set(), set())


def test_rc_ft25_a_crash_before_the_send_is_unknown_and_never_resent() -> None:
    start = book()
    journal = CrashingJournal(crash_at=("before_send", StepKind.REDUCE_CLOSE.value))
    with pytest.raises(CrashError):
        asyncio.run(
            procedures(SimVenue(start.exchange), journal).close_out(RUN, deadline_ns=DEADLINE)
        )
    restarted = SimVenue(start.exchange)
    report = asyncio.run(procedures(restarted, journal).close_out(RUN, deadline_ns=DEADLINE))
    unknown = [step for step, outcome in report.steps if outcome is StepOutcome.UNKNOWN]
    assert [step.symbol for step in unknown] == ["BTCUSDT"]
    assert all(symbol != "BTCUSDT" for symbol, _q, _c in restarted.closes)
    assert report.status is ProcedureStatus.UNRESOLVED
    # protection stays while the BTC close is unresolved (resolved by query, never resent)
    assert asyncio.run(restarted.position(BTC)) == D(2)
    assert start.btc_stop in asyncio.run(restarted.working())[1]
    closes = [cid for op, cid, _x in procedure_writes(start, restarted) if op == "submit_order"]
    assert len(closes) == 1  # only the ETH close ever reached the venue


# ----- EX-T16: STOP LIVE with core.db locked -----------------------------------------------------


@dataclass
class SimEntryGate:
    """The Guard's ENTRY_GATE_CANCEL job on the venue: our entries cancelled by id."""

    procedures: EmergencyProcedures
    runs: int = 0

    async def entry_gate_cancel(self, book: RiskBook, *, deadline_ns: int) -> None:
        assert book is RiskBook.LIVE
        self.runs += 1
        run = RunRef(run_id=f"entry-gate-{self.runs}", actor="SYSTEM")
        await self.procedures.cancel_entries(run, deadline_ns=deadline_ns)


def test_ex_t16_stop_live_with_core_db_locked_cancels_entries_and_keeps_protection() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    audit, fallback = RecordingAudit(), RecordingFallback()
    state = live(audit, fallback)
    audit.down = True  # core.db locked
    gate = SimEntryGate(procedures(venue))
    desk = ControlDesk(
        authority=state, entry_gate=gate, safebox=SafeBox(down=True), procedures=procedures(venue)
    )
    receipt = asyncio.run(desk.stop_live(actor="HUMAN", deadline_ns=DEADLINE))
    assert state.live_authorized is False
    assert receipt.entry_gate_cancelled is True
    # e1: the entry cancel leaves (purpose CANCEL_ENTRY) and the rows go to the fallback
    assert [op for op, _cid, _x in procedure_writes(start, venue)] == ["cancel_order"]
    assert [row[0] for row in fallback.rows] == [
        ControlAction.LVA_VOID.value,
        ControlAction.STOP_LIVE.value,
    ]
    # e3: the protected position is untouched; STOP LIVE closes nothing
    assert asyncio.run(venue.working()) == (set(), {start.btc_stop})
    assert asyncio.run(venue.position(BTC)) == D(2)
    assert asyncio.run(venue.position(ETH)) == D(1)


# ----- EX-T18: a working resting entry under STOP LIVE, an unknown cancel, a partial fill -------


def test_ex_t18_e_stop_live_cancels_the_resting_entry_and_nothing_fills_afterwards() -> None:
    start = book()
    venue = SimVenue(start.exchange)
    state = live(RecordingAudit(), RecordingFallback())
    desk = ControlDesk(
        authority=state,
        entry_gate=SimEntryGate(procedures(venue)),
        safebox=SafeBox(),
        procedures=procedures(venue),
    )
    asyncio.run(desk.stop_live(actor="HUMAN", deadline_ns=DEADLINE))
    # the market trades through the old entry price: the cancelled entry never fills
    start.exchange.observe(
        ETH, frame(sequence=2, mark="86", bids=(("84", "100"),), asks=(("85", "100"),))
    )
    assert asyncio.run(venue.position(ETH)) == D(1)
    assert asyncio.run(venue.working())[0] == set()


def test_ex_t18_f_an_unknown_cancel_is_resolved_by_query_and_never_resent() -> None:
    unknown = Fault(FaultKind.WRITE_UNKNOWN, "cancel_order", 0, None)
    start = book(faults=(unknown,))
    venue = SimVenue(start.exchange)
    journal = FakeStepJournal()
    first = asyncio.run(procedures(venue, journal).cancel_entries(RUN, deadline_ns=DEADLINE))
    assert [outcome for _step, outcome in first.steps] == [StepOutcome.UNKNOWN]
    assert first.status is ProcedureStatus.UNRESOLVED
    again = asyncio.run(procedures(venue, journal).cancel_entries(RUN, deadline_ns=DEADLINE))
    cancels = [cid for op, cid, _x in procedure_writes(start, venue) if op == "cancel_order"]
    assert cancels == [start.resting.client_id]  # sent once, never resent
    assert again.steps == ()  # the fresh listing shows it is gone: nothing to do
    query = asyncio.run(
        start.exchange.order_by_client_id(ETH, start.resting.client_id, deadline_ns=DEADLINE)
    )
    assert query.snapshot is not None
    assert query.snapshot.status.value == "CANCELED"


def test_ex_t18_g_after_a_partial_fill_only_the_remainder_is_cancelled() -> None:
    ex = two_symbol_sim()
    ex.observe(ETH, frame(sequence=2, asks=(("101", "0.4"), ("120", "100"))))
    partial = entry(ex, ETH, 5, "1", price="101")
    asyncio.run(place(ex, partial))
    venue = SimVenue(ex)
    assert asyncio.run(venue.position(ETH)) == D("0.4")
    report = asyncio.run(procedures(venue).cancel_entries(RUN, deadline_ns=DEADLINE))
    assert [outcome for _step, outcome in report.steps] == [StepOutcome.DONE]
    assert asyncio.run(venue.working())[0] == set()
    assert asyncio.run(venue.position(ETH)) == D("0.4")  # the filled part is kept
    query = asyncio.run(ex.order_by_client_id(ETH, partial.client_id, deadline_ns=DEADLINE))
    assert query.snapshot is not None
    assert (query.snapshot.status.value, query.snapshot.executed_quantity) == (
        "CANCELED",
        D("0.4"),
    )


def test_a_foreign_or_paper_order_on_the_same_account_is_never_listed_for_cancel() -> None:
    """The book filter: a SIMULATION run never touches an order of another book letter."""
    start = book()
    venue = SimVenue(start.exchange)
    listing = asyncio.run(venue.listing(deadline_ns=DEADLINE))
    assert {row.role[1] for row in listing.orders if row.role is not None} == {
        BookLetter.SIMULATION
    }
    live_book = EmergencyProcedures(
        reads=venue,
        actions=venue,
        journal=FakeStepJournal(),
        stopper=FakeStopper(),
        flat_reads=2,
        max_close_attempts=1,
    )
    report = asyncio.run(live_book.cancel_entries(RUN, deadline_ns=DEADLINE))
    assert report.steps == ()  # a LIVE run never cancels another book's order
    assert procedure_writes(start, venue) == []
