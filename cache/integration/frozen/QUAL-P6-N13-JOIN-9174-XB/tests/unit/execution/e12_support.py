"""Shared E12 rig: a filled SimExchange entry, the real ExecEngine system path and the desk.

No LIVE authority, network or exchange truth. The entry is filled through the E11 path (the
real ExecEngine over SimExchange, SimRig); every protective, closing, cancel and setting write
then goes through the SAME engine's system path (ExecEngine.submit_system) into the same
SimExchange, whose request log is the oracle (no duplicate stop, no second close). The system
ledger is the in-memory model of DbJournal.reserve (TX1) and the never-sent settlement (O2).
"""

import asyncio
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Final, Literal, cast

from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import (
    TIMING,
    CrashJournal,
    CrashPoint,
    MemoryJournal,
    Publisher,
    RowOrders,
    SimAdmission,
    SimPlans,
    SimRig,
    SimulatedCrash,
    observe,
    sim_clock,
    sim_entry,
)
from tests.unit.risk.input_support import make_spec
from tests.unit.sim import frame, profile
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution.engine import ExecEngine, ExecJournal, ExecStatus
from trader.execution.protection import (
    LoosenPolicy,
    ProtectionDesk,
    ProtectionKeys,
    TakeProfitKind,
    TradeBinding,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import Side
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.exec_machine import TradeRecord, TradeState
from trader_domain.exec_plan import DispatchPlan, plan_dispatch
from trader_domain.guard_wire import GateEffect, GateOutcome, GateOutcomeKind, SentAnswer
from trader_domain.outcomes import ClassifiedWriteOutcome, classify_write_outcome
from trader_domain.venue_models import VenueFill, VenuePosition, VenueResult, VenueScope

if TYPE_CHECKING:
    from trader_domain.venue_ports import VenueReads, VenueWrites

D = Decimal
KEYS = ProtectionKeys(
    verify_deadline_ms=5000,
    trigger_stall_ms=3000,
    backstop_enabled=True,
    breach_hold_s=5,
    replace_max_gap_ms=2000,
    loosen_policy=LoosenPolicy.REFUSE,
    tp_kind=TakeProfitKind.REDUCE_ONLY_LIMIT,
    liq_reduce_fraction=D("0.5"),
    coinm_algo_poll_s=10,
    settle_window_ms=5000,
    handoff_ms=1000,
)
TRADE_ID = "trd_e12_sim_0001"
COLLATERAL = D(600)
"""Isolated collateral for two entry legs' initial margin (2 x 0.030 x 82760 / 10), so the
position has a real liquidation price below the stop (the plan refuses a stop without one)."""


def e12_venue(
    clock: ManualClock,
    *,
    closed_client_id_reusable: bool = False,
    liquid: bool = True,
    latency_ns: int = 0,
) -> SimExchange:
    """The E11 SimExchange instrument with a realistic isolated margin; liquid asks fill the
    IOC entry."""
    p = profile(latency_ns=latency_ns)
    settings = SimSettings(
        scope=p.capabilities.scope,
        profiles=(p,),
        capital=(
            SimCapital(key=p.key, wallet=D(100000), isolated_collateral=COLLATERAL, leverage=10),
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        closed_client_id_reusable=closed_client_id_reusable,
    )
    venue = SimExchange(settings, clock, FaultScript(()))
    observe(venue, liquid=liquid)
    return venue


class SystemSink:
    """The system ledger over the MemoryJournal: TX1 inserts CREATED (one row per key, one
    row per own placement client id), O2 settles a CREATED row NOT_SENT."""

    def __init__(self, journal: MemoryJournal) -> None:
        self.journal = journal
        self.never: list[DispatchKey] = []

    def reserve(self, record: DispatchRecord) -> None:
        checked = DispatchRecord.from_body(record.body())
        journal = self.journal
        if checked.key in journal.records or (
            checked.client_id is not None
            and any(item.client_id == checked.client_id for item in journal.records.values())
        ):
            raise JournalConflictError("MEMORY_UNIQUE_CONFLICT")
        journal.records[checked.key] = checked
        journal.states[checked.key] = "CREATED"

    def never_sent(self, key: DispatchKey) -> None:
        assert self.journal.states[key] == "CREATED"
        self.journal.settle(key, "NOT_SENT")
        self.never.append(key)


@dataclass
class E12Rig:
    """A filled entry and the composition of its protection."""

    sim: SimRig
    engine: ExecEngine
    sink: SystemSink
    binding: TradeBinding
    fills: tuple[VenueFill, ...]
    desk: ProtectionDesk
    keys: ProtectionKeys = field(default=KEYS)
    sequence: int = 1
    facade: "VenueFacade | None" = None

    def restart(self) -> None:
        """A NEW engine instance and a NEW desk over the same durable sink and venue (a
        restart of core); the old instance and its in-memory protection state are gone."""
        self.engine = system_engine(self.sim, self.sink, self.facade)
        self.desk = ProtectionDesk(
            clock=self.clock, writer=self.engine, reads=self.sim.venue, keys=self.keys
        )

    @property
    def venue(self) -> SimExchange:
        return self.sim.venue

    @property
    def clock(self) -> ManualClock:
        return self.sim.clock

    def calls(self, operation: str) -> list[str | None]:
        return [call.client_id for call in self.venue.log if call.operation == operation]

    def executed(self, operation: str) -> list[str | None]:
        return [
            call.client_id
            for call in self.venue.log
            if call.operation == operation and call.executed
        ]

    def position(self) -> VenuePosition:
        result = asyncio.run(
            self.venue.positions(
                self.binding.trade.key, deadline_ns=self.clock.monotonic_ns() + NS_PER_MS
            )
        )
        assert result.snapshot is not None
        return result.snapshot[0]

    def advance_ms(self, milliseconds: int) -> None:
        self.venue.advance_to(self.clock.now_utc_ns() + milliseconds * NS_PER_MS)

    def mark(self, price: str) -> None:
        """A new frame with this mark (and a book around it), as the venue would see it."""
        value = D(price)
        self.sequence += 1
        self.venue.observe(
            self.binding.trade.key,
            frame(
                sequence=self.sequence,
                now=self.clock.now_utc_ns(),
                mark=price,
                bids=((str(value - D(1)), "10"),),
                asks=((str(value + D(1)), "10"),),
            ),
        )

    def faults(self, *rows: tuple[FaultKind, str]) -> None:
        self.venue.faults = FaultScript(tuple(Fault(kind, op, 0, None) for kind, op in rows))

    def rows(self, *purposes: DispatchPurpose) -> list[DispatchRecord]:
        """The journaled system rows of these purposes, in insertion order."""
        return [
            record for key, record in self.sink.journal.records.items() if key.purpose in purposes
        ]

    def with_reads(self, reads: object) -> None:
        """A NEW desk whose reads go through ``reads`` (a wrapper over the venue)."""
        self.desk = ProtectionDesk(
            clock=self.clock,
            writer=self.engine,
            reads=cast("VenueReads", reads),
            keys=self.keys,
        )


class SuspendingReads:
    """The venue's reads, each suspending once first as real I/O does, so two callers on the
    event loop can interleave between a read and the write it decides."""

    def __init__(self, venue: SimExchange) -> None:
        self.venue = venue

    def __getattr__(self, name: str) -> object:
        attribute = getattr(self.venue, name)
        if not callable(attribute) or name not in _READ_VERBS:
            return attribute

        async def suspended(*args: object, **kwargs: object) -> object:
            await asyncio.sleep(0)
            return await attribute(*args, **kwargs)

        return suspended


class LaggingAlgoReads(SuspendingReads):
    """openAlgoOrders lags ``lag`` times: it shows only the row ``keep`` (the old stop), so a
    newer own stop is missing from the store read (a lagging store) while its query by client
    id shows it."""

    def __init__(self, venue: SimExchange) -> None:
        super().__init__(venue)
        self.lag = 0
        self.keep: str | None = None

    async def working_algos(self, key: object, *, deadline_ns: int) -> object:
        result = await self.venue.working_algos(key, deadline_ns=deadline_ns)  # type: ignore[arg-type]
        if self.lag <= 0 or self.keep is None or result.snapshot is None:
            return result
        self.lag -= 1
        kept = tuple(row for row in result.snapshot if row.client_id == self.keep)
        return VenueResult(result.outcome, kept)


_READ_VERBS: Final = frozenset(
    {
        "order_by_client_id",
        "algo_by_client_id",
        "working_orders",
        "working_algos",
        "positions",
    }
)


class VenueFacade:
    """The SimExchange behind a facade: every verb delegates, unless a test scripts one native
    answer (``answers``: operation -> (HTTP status, Binance code)) or a crash after the venue
    executed a write (``crash_after``: the in-process death between the send and the reply)."""

    def __init__(self, venue: SimExchange) -> None:
        self.venue = venue
        self.answers: dict[str, tuple[int, int]] = {}
        self.crash_after: str | None = None
        self.noop: set[str] = set()

    @property
    def scope(self) -> VenueScope:
        return self.venue.scope

    def __getattr__(self, name: str) -> object:
        return getattr(self.venue, name)

    def _answer(self, status: int, code: int | None) -> ClassifiedWriteOutcome:
        native: dict[str, object] = {} if code is None else {"code": code, "msg": "scripted"}
        body = canonical_bytes(native).decode("ascii")
        sent = SentAnswer(status=status, rate_headers={}, body=body, sign_ts=1)
        return classify_write_outcome(
            segment=self.venue.scope.segment,
            gate_outcome=GateOutcome(
                request_id="facade-1",
                outcome=GateOutcomeKind.SENT,
                sent=sent,
                refusal=None,
                not_ready=None,
                fault_phase=None,
            ),
        )

    async def _call(self, name: str, token: object, request: object, deadline_ns: int) -> object:
        scripted = self.answers.pop(name, None)
        if scripted is not None:
            return VenueResult(self._answer(*scripted), None)
        if name in self.noop:
            return VenueResult(self._answer(200, None), None)
        method = getattr(self.venue, name)
        result = await method(token, request, deadline_ns=deadline_ns)
        if self.crash_after == name:
            self.crash_after = None
            raise SimulatedCrash(f"after {name}")
        return result

    async def submit_order(self, token: object, request: object, *, deadline_ns: int) -> object:
        return await self._call("submit_order", token, request, deadline_ns)

    async def submit_algo(self, token: object, request: object, *, deadline_ns: int) -> object:
        return await self._call("submit_algo", token, request, deadline_ns)

    async def cancel_order(self, token: object, request: object, *, deadline_ns: int) -> object:
        return await self._call("cancel_order", token, request, deadline_ns)

    async def cancel_algo(self, token: object, request: object, *, deadline_ns: int) -> object:
        return await self._call("cancel_algo", token, request, deadline_ns)

    async def set_leverage(self, token: object, request: object, *, deadline_ns: int) -> object:
        return await self._call("set_leverage", token, request, deadline_ns)

    async def set_margin_type(self, token: object, request: object, *, deadline_ns: int) -> object:
        return await self._call("set_margin_type", token, request, deadline_ns)


def system_engine(rig: SimRig, sink: SystemSink, writes: VenueFacade | None = None) -> ExecEngine:
    """The SimRig composition of an ExecEngine instance plus its system ledger; the writes
    port is the SimExchange (all seven native verbs), or a facade over it."""
    rig.instances += 1
    if rig.boots == 0:
        rig.boots += 1
    journal = CrashJournal(rig.sink, rig.crash, rig.events, rig.clock, rig.instance())
    rig.admission = SimAdmission(journal)
    rig.publisher = Publisher(rig.sink, rig.crash)
    return ExecEngine(
        clock=rig.clock,
        journal=cast("ExecJournal", journal),
        writes=cast("VenueWrites", rig.venue if writes is None else writes),
        rows=rig.rows,
        admission=rig.admission,
        plans=SimPlans(),
        uncertainty=rig.uncertainty,
        orders=RowOrders(rig.sink),
        oms=rig.publisher,
        outcomes=rig.publisher,
        occupancy=rig.occupancy,
        intake=rig.intake,
        timing=TIMING,
        boot_id=rig.boot_id(),
        system=sink,
    )


def filled_rig(  # noqa: PLR0915 -- Keep filled/resting/flat seeds on the same original fixture.
    *,
    serial: int = 0,
    keys: ProtectionKeys = KEYS,
    facade: bool = False,
    closed_client_id_reusable: bool = False,
    entry_seed: Literal["filled", "resting", "flat"] = "filled",
    latency_ns: int = 0,
) -> E12Rig:
    """An entry filled on SimExchange through the E11 path, its trade and its protection."""
    clock = sim_clock()
    if entry_seed == "resting":
        # GTC becomes GTD in the real planner. Use that scenario's actual
        # planning wall clock before the venue is created, rather than expiring
        # its 2026 GTD immediately against the unrelated 2027 SIM frame.
        _, resting_approval, _ = sim_entry(serial, resting=True)
        resting_facts = plan_cases.facts(resting_approval)
        clock.step_utc_ns(resting_facts.now_utc_ns - clock.now_utc_ns())
    journal = MemoryJournal()
    assert entry_seed in {"filled", "resting", "flat"}
    venue = e12_venue(
        clock,
        closed_client_id_reusable=closed_client_id_reusable,
        liquid=entry_seed != "resting",
        latency_ns=latency_ns,
    )
    sim = SimRig(clock, venue, journal, WRITE_TABLE)
    sink = SystemSink(journal)
    writes = VenueFacade(sim.venue) if facade else None
    engine = system_engine(sim, sink, writes)
    intent, approved, _ = sim_entry(serial, resting=entry_seed == "resting")
    entry_cid: str | None = None
    if entry_seed == "resting":
        # The measured normal submit completed its cancellation lifecycle. Die
        # at the existing CP3 after the actual POST, before its reply is adopted.
        sim.crash.point = CrashPoint.CP3
        try:
            sim.submit(engine, intent)
        except SimulatedCrash:
            assert sim.crash.fired == [CrashPoint.CP3]
        else:
            raise AssertionError("RESTING_PRIMARY_CP3_NOT_REACHED")
        retained = journal.record(DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0))
        assert retained is not None
        assert journal.dispatch_state(retained.key) == "SENT"
        entry_cid = retained.client_id
    elif entry_seed == "filled":
        report = sim.submit(engine, intent)
        # A fill is settled by fills/reconciliation, not the REST answer (E11).
        assert report.status in {ExecStatus.RECORDED, ExecStatus.UNKNOWN_OUTCOME}, report
        assert report.client_id is not None
        entry_cid = report.client_id
        if latency_ns:
            sim.venue.advance_to(clock.now_utc_ns() + latency_ns)
    planned = plan_dispatch(approved, make_spec(), plan_cases.facts(approved))
    assert isinstance(planned, DispatchPlan)
    if entry_seed == "flat":
        entry_cid = planned.request.client_id
    assert entry_cid is not None
    envelope = planned.request.envelope
    assert envelope is not None
    instrument = planned.request.key
    fills_result = asyncio.run(
        sim.venue.fills_since(
            instrument,
            0,
            until_ms=None,
            deadline_ns=clock.monotonic_ns() + NS_PER_MS,
        )
    )
    assert fills_result.snapshot is not None
    fills = tuple(fill for fill in fills_result.snapshot if fill.client_id == entry_cid)
    if entry_seed == "filled":
        assert fills
    else:
        assert not fills
    quantity = sum((fill.quantity for fill in fills), D(0))
    held = asyncio.run(sim.venue.positions(instrument, deadline_ns=clock.monotonic_ns() + 1))
    assert held.snapshot is not None
    if entry_seed == "filled":
        assert held.snapshot[0].liquidation_price is not None
        assert held.snapshot[0].liquidation_price < approved.stop.trigger_price
    else:
        assert held.snapshot[0].signed_quantity == 0
    now = clock.monotonic_ns()
    assert approved.entry_price is not None
    profile_caps = sim.venue.capabilities(instrument)
    trade = TradeRecord(
        trade_id=TRADE_ID,
        scope=profile_caps.scope,
        key=instrument,
        family=approved.family,
        state=TradeState.OPENING,
        entry_client_id=entry_cid,
        entry_client_ids=(entry_cid,),
        entry_side=Side.BUY,
        reference_price=fills[0].price if fills else approved.entry_price,
        stop=approved.stop,
        filled_quantity=quantity,
        fill_ids=tuple((fill.order_id, fill.trade_id) for fill in fills),
        first_fill_mono_ns=now if fills else None,
        protection_deadline_mono_ns=now + keys.verify_deadline_ms * NS_PER_MS if fills else 0,
        protection_verified_mono_ns=None,
        last_reconcile_mono_ns=None,
        closing_client_id=None,
        closing_order_id=None,
        entry_to_stop_window_ns=None,
        slippage_bps=None,
        verification_latency_ns=None,
    )
    binding = TradeBinding(
        trade=trade,
        intent_id=intent.intent_id,
        spec=make_spec(),
        capabilities=profile_caps,
        envelope=replace(envelope, effect=GateEffect.RISK_REDUCING),
    )
    desk = ProtectionDesk(clock=clock, writer=engine, reads=sim.venue, keys=keys)
    return E12Rig(sim, engine, sink, binding, fills, desk, keys, facade=writes)
