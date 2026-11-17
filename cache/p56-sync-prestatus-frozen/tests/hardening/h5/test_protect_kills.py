"""P5 H5 area 'protect': real tests of protective behaviour the designated in-tree tests miss.

Each test below is named in the killing list of one row of rows/protect.json, where the
designated in-tree test did not reach the behaviour (an in-memory mutant survived it, or the
designated test is a static read of the file on disk). They run the real code: the E12 rig (a
filled SimExchange entry, the real ExecEngine system path and the ProtectionDesk), the real
SettingsWriter, Guard, LiveGate and emergency mode. None reads a mutant's text; each states the
contract it holds, with the PLAN line or review finding it comes from. One exception: row
E16R-L3 is EQUIVALENT under its type (independent review RV-H5-A-12b3d1caf), so its test below
names no row's kill; it stays as a check of the gate's fail-closed reading of an off-type value.
"""

import asyncio
import importlib
import sys
from dataclasses import replace
from decimal import Decimal
from typing import Final, cast

import pytest

from tests.safebox.guard import support as guard_support
from tests.unit.control.support import CEILING_SHA, EARLY_PHASES, PhaseSource, authority
from tests.unit.control.test_emergency_mode import DEADLINE, RUN, Lock, _account, _ports
from tests.unit.execution.e12_support import TRADE_ID, E12Rig, SuspendingReads, filled_rig
from tests.unit.execution.test_settings_writes import flat_rig, prepare, target
from trader.adapters.sim.exchange import SimExchange
from trader.execution.guard import EntryTarget, Guard, GuardJob, GuardJobKind
from trader.execution.protection import CloseRole, ProtectionStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.sys.control.emergency_mode import EXIT_STATE, EmergencyCommand, run_emergency_mode
from trader.sys.control.live_gate import DispatchContext, LiveCondition, LiveGate, OperatingView
from trader_domain.canonical_json import loads_strict
from trader_domain.exchange_models import AlgoStatus, OrderStatus, Side
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, IntentOrigin, RiskBook
from trader_domain.risk_records import EventKind, KillSwitchEngaged
from trader_domain.venue_models import VenueAlgo, VenueConfig, VenueOrder, VenueResult
from trader_domain.venues import InstrumentKey, VenueId
from trader_safebox.guard.view import parse_equity, parse_positions
from trader_safebox.wire import Venue

D = Decimal
CLOSES: Final = (
    DispatchPurpose.EMERGENCY,
    DispatchPurpose.KILL_FLATTEN,
    DispatchPurpose.LIQ_REDUCE,
)
FOREIGN_CID: Final = "web_FOREIGN_0001"


def _protect(rig: E12Rig) -> ProtectionStatus:
    return asyncio.run(rig.desk.protect(rig.binding, rig.fills))


def _deadline(rig: E12Rig) -> int:
    return rig.clock.monotonic_ns() + 10**9


def _stop_params(rig: E12Rig) -> list[dict[str, object]]:
    """The stored canonical gate params of every PROTECT_STOP row, in journal order."""
    rows: list[dict[str, object]] = []
    for key, record in rig.sink.journal.records.items():
        if key.purpose is DispatchPurpose.PROTECT_STOP:
            body = loads_strict(record.canonical_request)
            assert type(body) is dict
            params = body["params"]
            assert type(params) is dict
            rows.append(params)
    return rows


def _working_stops(rig: E12Rig) -> list[Decimal | None]:
    core = rig.venue.cores[rig.binding.trade.key]
    return [row.request.quantity for row in core.algos.values() if row.status is AlgoStatus.NEW]


# --- E12 protection (PLAN.md:1533; EXECUTION 9) ------------------------------------------------
class _ForeignOrderReads(SuspendingReads):
    """The venue's reads; once ``row`` is set, another client's resting order on the same
    symbol is listed beside ours (one-way mode shares the symbol with foreign orders)."""

    def __init__(self, venue: SimExchange) -> None:
        super().__init__(venue)
        self.row: VenueOrder | None = None

    async def working_orders(
        self, key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueOrder, ...]]:
        result = await self.venue.working_orders(key, deadline_ns=deadline_ns)
        if self.row is None or result.snapshot is None:
            return result
        return VenueResult(result.outcome, (*result.snapshot, self.row))


def test_flat_cleanup_never_cancels_a_foreign_working_order() -> None:
    """M5-40 (P5 E12 Must not; C-23): at flat only our own leftovers are canceled, by their own
    client ids; another client's working order on the symbol is never touched."""
    rig = filled_rig()
    reads = _ForeignOrderReads(rig.venue)
    rig.with_reads(reads)
    assert _protect(rig) is ProtectionStatus.VERIFIED
    trade = rig.binding.trade
    entry = asyncio.run(
        rig.venue.order_by_client_id(trade.key, trade.entry_client_id, deadline_ns=_deadline(rig))
    ).snapshot
    assert entry is not None
    reads.row = entry.model_copy(
        update={
            "order_id": "990000001",
            "client_id": FOREIGN_CID,
            "status": OrderStatus.NEW,
            "executed_quantity": D(0),
            "average_price": None,
            "ownership": Ownership.FOREIGN,
        }
    )
    assert asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY)) is ProtectionStatus.FLAT
    assert [call.operation for call in rig.venue.log if call.client_id == FOREIGN_CID] == []
    requests = [str(record.canonical_request) for record in rig.sink.journal.records.values()]
    assert not any(FOREIGN_CID in request for request in requests)
    assert rig.executed("cancel_algo")  # our own leftover stop still goes


def test_a_4137_whole_position_refusal_is_followed_by_the_quantity_cover() -> None:
    """M5-66 (C-22): the venue refuses the whole-position stop with -4137; the refusal is kept
    and the cover is re-placed at once as a reduce-only QUANTITY stop, never whole again."""
    rig = filled_rig(facade=True)
    assert rig.facade is not None
    rig.facade.answers["submit_algo"] = (400, -4137)
    assert _protect(rig) is ProtectionStatus.VERIFIED
    stops = _stop_params(rig)
    assert [stop.get("closePosition") for stop in stops] == ["true", None]
    assert stops[-1].get("reduceOnly") == "true"
    assert D(str(stops[-1].get("quantity"))) == D("0.030")
    assert rig.desk.cover(TRADE_ID).whole_refused is True
    assert _working_stops(rig) == [D("0.030")]


def test_a_close_is_never_sent_against_a_position_of_the_other_side() -> None:
    """E12 review P03 (EXECUTION 9.2): the trade says short while the venue holds a long: a
    close would add to the position, so none is sent; the trade is UNKNOWN for reconciliation."""
    rig = filled_rig()
    assert _protect(rig) is ProtectionStatus.VERIFIED
    held = rig.position().signed_quantity
    assert held > 0
    cover = rig.desk.cover(TRADE_ID)
    cover.trade = replace(cover.trade, entry_side=Side.SELL)
    status = asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.EMERGENCY))
    assert status is ProtectionStatus.UNKNOWN
    assert "PROTECTION_CLOSE_SIDE_MISMATCH" in cover.incidents
    assert rig.rows(*CLOSES) == []
    assert [c for c in rig.calls("submit_order") if c and c.startswith("emg")] == []
    assert rig.position().signed_quantity == held


def test_liq_reduce_floors_an_off_step_fraction_to_the_step() -> None:
    """E12 review P04 (H5-07): protect.liq.reduce_fraction of the position is rounded DOWN to
    the instrument's step: 0.35 of 0.030 is 0.0105, sent as 0.010 (step 0.001)."""
    rig = filled_rig()
    assert _protect(rig) is ProtectionStatus.VERIFIED
    before = rig.position().signed_quantity
    assert before == D("0.030")
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.LIQ_REDUCE, fraction=D("0.35")))
    assert [record.quantity for record in rig.rows(DispatchPurpose.LIQ_REDUCE)] == [D("0.010")]
    assert rig.position().signed_quantity == before - D("0.010")


def test_a_reducing_fill_never_joins_the_entry_fills_of_a_replaced_stop() -> None:
    """E12 review P11 (RC-FT08): the trade's own LIQ_REDUCE fill reaches the desk; when the
    stop later vanishes it is re-placed from the ENTRY fills, and the healthy trade is never
    closed (an opposite-side fill is no entry fill the plan may size a stop from)."""
    rig = filled_rig()
    assert _protect(rig) is ProtectionStatus.VERIFIED
    asyncio.run(rig.desk.emergency(TRADE_ID, CloseRole.LIQ_REDUCE, fraction=D("0.5")))
    assert rig.position().signed_quantity == D("0.015")
    key = rig.binding.trade.key
    listed = asyncio.run(
        rig.venue.fills_since(key, 0, until_ms=None, deadline_ns=_deadline(rig))
    ).snapshot
    assert listed is not None
    reducing = tuple(f for f in listed if f.client_id is not None and f.client_id[:3] == "lqr")
    assert reducing
    asyncio.run(rig.desk.on_fills(TRADE_ID, reducing))
    cover = rig.desk.cover(TRADE_ID)
    assert cover.trade.open_quantity == D("0.015")
    core = rig.venue.cores[key]
    working = [identity for identity, row in core.algos.items() if row.status is AlgoStatus.NEW]
    assert len(working) == 1
    core.cancel_conditional(working[0])
    assert asyncio.run(rig.desk.verify(TRADE_ID)) is ProtectionStatus.VERIFIED
    assert rig.rows(DispatchPurpose.EMERGENCY) == []
    assert rig.position().signed_quantity == D("0.015")
    assert len(rig.executed("submit_algo")) == 2


# --- E12 Guard jobs ------------------------------------------------------------------------------
def _kill(book: RiskBook) -> KillSwitchEngaged:
    return KillSwitchEngaged(
        event_kind=EventKind.KILL_SWITCH_ENGAGED,
        book=book,
        trip_id="trip-e12-h5",
        reason_codes=(RiskCode.KILL_SWITCH_ACTIVE,),
        flatten=False,
        source="GUARD",
    )


def _guard(rig: E12Rig) -> Guard:
    return Guard(clock=rig.clock, desk=rig.desk, writer=rig.engine, keys=rig.keys)


def test_kill_command_cancels_resting_entries_of_the_tripped_book_only() -> None:
    """E12 review G01: a KillSwitchEngaged of one book cancels that book's resting entries;
    an entry of another book in the same listing is left alone."""
    rig = filled_rig()
    guard = _guard(rig)
    trade = rig.binding.trade
    simulation = EntryTarget(
        intent_id=rig.binding.intent_id,
        scope=trade.scope,
        key=trade.key,
        family=trade.family,
        client_id=trade.entry_client_id,
    )
    paper = replace(simulation, scope=trade.scope.model_copy(update={"book": RiskBook.PAPER}))
    jobs = guard.kill_command(_kill(RiskBook.SIMULATION), (simulation, paper))
    assert [(job.kind, job.entry) for job in jobs] == [(GuardJobKind.ENTRY_GATE_CANCEL, simulation)]
    assert [job.entry for job in guard.pending()] == [simulation]


def test_due_jobs_run_by_protective_priority_not_by_due_time() -> None:
    """E12 review G03 (run_due: the most protective first): an OUTAGE_POLICY job due earlier
    still runs after the PROTECT job that is due now."""
    rig = filled_rig()
    guard = _guard(rig)
    now = rig.clock.monotonic_ns()
    guard.enqueue(GuardJob(kind=GuardJobKind.OUTAGE_POLICY, trade_id=TRADE_ID, due_mono_ns=now - 1))
    guard.enqueue(
        GuardJob(kind=GuardJobKind.PROTECT, binding=rig.binding, fills=rig.fills, due_mono_ns=now)
    )
    results = asyncio.run(guard.run_due())
    assert [result.job.kind for result in results] == [
        GuardJobKind.PROTECT,
        GuardJobKind.OUTAGE_POLICY,
    ]
    assert [result.status for result in results] == [ProtectionStatus.VERIFIED] * 2
    assert guard.incidents == []


# --- E12 settings writes -------------------------------------------------------------------------
def test_a_working_own_algo_order_blocks_a_settings_write_on_a_flat_symbol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E12 review S01 (P5 E12 settings: flat with BOTH order stores empty): a working algo
    order of ours alone makes the entry NOT_SENT; nothing is written or audited."""
    protected = filled_rig()
    assert _protect(protected) is ProtectionStatus.VERIFIED
    listed = asyncio.run(
        protected.venue.working_algos(protected.binding.trade.key, deadline_ns=_deadline(protected))
    ).snapshot
    assert listed is not None
    own = tuple(
        row for row in listed if row.ownership is Ownership.OWN and row.status is AlgoStatus.NEW
    )
    assert len(own) == 1
    rig = flat_rig()
    venue = rig.sim.venue

    async def working_algos(
        key: InstrumentKey, *, deadline_ns: int
    ) -> VenueResult[tuple[VenueAlgo, ...]]:
        result = await venue.working_algos(key, deadline_ns=deadline_ns)
        assert result.snapshot is not None
        return VenueResult(result.outcome, (*result.snapshot, *own))

    monkeypatch.setattr(rig.reads, "working_algos", working_algos, raising=False)
    outcome = prepare(rig, target(5))
    assert (outcome.verdict, outcome.code) == (SettingsVerdict.NOT_SENT, RiskCode.POSITION_CONFLICT)
    assert rig.calls("set_leverage") == []
    assert rig.calls("set_margin_type") == []
    assert rig.audit.rows == []


def test_the_bracket_cap_binds_when_it_is_the_lowest() -> None:
    """E12 review S02 (P5 E12: leverage at most min(target, family cap, bracket))."""
    rig = flat_rig()
    outcome = prepare(rig, target(9, family_cap=20, bracket_cap=7))
    assert (outcome.verdict, outcome.leverage) == (SettingsVerdict.READY, 7)
    assert rig.leverage() == 7
    assert [call[1] for call in rig.check.calls] == [7]


def test_multi_assets_mode_refuses_the_entry_and_nothing_is_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """E12 review S03 (P5 E12: the asset mode is never written; single-asset is required)."""
    rig = flat_rig()
    venue = rig.sim.venue

    async def asset_mode(*, deadline_ns: int) -> VenueResult[VenueConfig]:
        result = await venue.asset_mode(deadline_ns=deadline_ns)
        assert result.snapshot is not None
        changed = result.snapshot.model_copy(update={"multi_assets_margin": True})
        return VenueResult(result.outcome, changed)

    monkeypatch.setattr(rig.reads, "asset_mode", asset_mode, raising=False)
    outcome = prepare(rig, target(5))
    assert (outcome.verdict, outcome.code) == (
        SettingsVerdict.NOT_SENT,
        RiskCode.ACCOUNT_MODE_UNSUPPORTED,
    )
    assert [call for call in rig.sim.venue.log if call.operation.startswith("set_")] == []


# --- E12 static boundary, at run time (M5-81) ----------------------------------------------------
def _ours(name: str) -> bool:
    return any(name == root or name.startswith(root + ".") for root in ("trader", "trader_domain"))


def test_importing_the_guard_loads_no_trader_risk_module() -> None:
    """M5-81 (AR-P-05-GUARD: the Guard imports nothing of trader.risk, directly or indirectly):
    the Guard is imported afresh, with every trader module unloaded, and no trader.risk module
    is loaded by it. Every unloaded module is restored afterwards."""
    saved = {name: module for name, module in sys.modules.items() if _ours(name)}
    for name in saved:
        del sys.modules[name]
    try:
        importlib.import_module("trader.execution.guard")
        loaded = sorted(
            name for name in sys.modules if name == "trader.risk" or name.startswith("trader.risk.")
        )
    finally:
        for name in [name for name in sys.modules if _ours(name)]:
            del sys.modules[name]
        sys.modules.update(saved)
    assert loaded == []


# --- E16 (PLAN.md:1643-1662) ---------------------------------------------------------------------
def test_an_unknown_withdrawal_permission_fails_the_live_gate() -> None:
    """E16 review L3 (4.2 (5)): a withdrawal permission that is not known to be OFF counts as
    detected: the LIVE increase is refused with WITHDRAWAL_PERMISSION_DETECTED.

    Not kill credit for row E16R-L3 (EQUIVALENT): the field is typed bool and no production code
    builds an OperatingView with another value; this test hands in None, outside that type, so
    it only pins the gate's fail-closed reading of an off-type value."""
    gate = LiveGate(authority=authority(), phases=PhaseSource(EARLY_PHASES), live_requires=19)
    context = DispatchContext(
        book=RiskBook.LIVE,
        effect=IntentEffect.RISK_INCREASING,
        venue=VenueId.BINANCE,
        origin=IntentOrigin.AI,
        paired_device_request=False,
    )
    unknown = OperatingView(
        guard_live_on=True,
        guard_ceiling_set_sha256=CEILING_SHA,
        consent_ceiling_set_sha256=CEILING_SHA,
        ceiling_view_sha256=CEILING_SHA,
        withdrawal_permission_detected=cast("bool", None),
        entry_gate_code=None,
    )
    verdict = asyncio.run(gate.check(context, unknown, deadline_ns=DEADLINE))
    assert not verdict.licensed
    assert LiveCondition.NO_WITHDRAWAL_PERMISSION in verdict.failed
    assert verdict.code is RiskCode.WITHDRAWAL_PERMISSION_DETECTED
    off = replace(unknown, withdrawal_permission_detected=False)
    control = asyncio.run(gate.check(context, off, deadline_ns=DEADLINE))
    assert LiveCondition.NO_WITHDRAWAL_PERMISSION not in control.failed


_DB_EVENTS: Final[list[str]] = []
_WATCHING: Final = [False]
_HOOKED: Final = [False]


def _db_audit(event: str, args: tuple[object, ...]) -> None:
    """Records a database open while ``_WATCHING`` (an audit hook cannot be removed)."""
    if not _WATCHING[0]:
        return
    if event == "sqlite3.connect" or (event == "open" and args and ".db" in str(args[0])):
        _DB_EVENTS.append(event)


def test_emergency_mode_opens_no_database_while_it_runs() -> None:
    """E16 'the emergency mode opening core.db' (PLAN.md:1658): CLOSE_ALL runs under core's
    lock to HALTED and no database is opened (no sqlite3.connect, no .db file) on the way."""
    if not _HOOKED[0]:
        sys.addaudithook(_db_audit)
        _HOOKED[0] = True
    ports, _reporter = _ports(_account(), lock=Lock())
    _DB_EVENTS.clear()
    _WATCHING[0] = True
    try:
        report = asyncio.run(
            run_emergency_mode(EmergencyCommand.CLOSE_ALL, ports, run=RUN, deadline_ns=DEADLINE)
        )
    finally:
        _WATCHING[0] = False
    assert report.exit_state == EXIT_STATE
    assert _DB_EVENTS == []


# --- remaining OTHER row: the safe-box guard view (SI6 review M19) -------------------------------
def test_positions_reads_alone_never_complete_a_restore_round() -> None:
    """SI6 review M19 (si-design SI6 G3: a full round is one equity AND one positions read, and
    UNRESTORED clears at the second full round at least 10 s after the first): positions reads
    alone, 10 s apart, never complete a round; the equity read that completes one clears it.
    (The in-tree twin reads equity alone; a lone tests/safebox node takes that suite's own
    pytest.ini, so the H5 runner cannot judge it: this node runs under the project config.)"""
    rig = guard_support.rig(unrestored=True)
    item = rig.runtime.venues[Venue.BINANCE]
    fake = rig.fakes[Venue.BINANCE]
    item.equity_read(parse_equity(Venue.BINANCE, fake.equity_body()), rig.clock.now_ns)
    item.positions_read(parse_positions(Venue.BINANCE, fake.positions_body()), rig.clock.now_ns)
    assert item.unrestored
    for _ in range(3):
        rig.clock.advance(10)
        item.positions_read(parse_positions(Venue.BINANCE, fake.positions_body()), rig.clock.now_ns)
        assert item.unrestored
    item.equity_read(parse_equity(Venue.BINANCE, fake.equity_body()), rig.clock.now_ns)
    assert not item.unrestored
