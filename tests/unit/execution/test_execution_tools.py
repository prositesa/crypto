"""P5 E14 execution tools over the real E11 path and the E10 SimExchange (no network, no key).

The venue is SimExchange (VenueCore matching: a crossing GTX is rejected -5022, an unfillable
FOK -5021, an IOC remainder EXPIRES); its call log is the oracle for "exactly one order" and
"no second send". The journal is e11_support's MemoryJournal (the DbJournal CAS model that
survives a restart like the FULL Store); every entry and every TWAP slice runs through the real
ExecEngine (its submit branches to the tools.TwapRunner port inside its admission; each later
slice is its dispatch_slice: the same stored-request helper, lock, dispatcher, E2 machine and
OMS ports). Every TWAP schedule holds the native risk ledger of its book (a MemoryRiskRepository
of the SIMULATION book with the approval's one reservation): the admission's TX1 binds slice 0's
order (the DISPATCH of the native TX1), tools.SliceReservation opens the schedule and binds
every later slice under the SAME reservation through trader.risk.slices.LedgerSlices (then the
journal reserve), NOT_SENT and REJECTED shares are released, and the END releases the unsent
remainder. The reservation item itself is the oracle for "under one reservation, never above".

Crash point (ADOPTED, E14): CP-T, the TWAP crash, a process death after slice k's bytes left
(its row SENT, the venue executed it) and before the runner recorded it. Restart is a NEW
ExecEngine and TwapRunner over the same sink and venue.

Mutation catalogue (ADOPTED definitions, E14; the original M5-91..M5-94 rows of the test
strategy are lost, as the E1/E2 errata record for theirs). Each row names its source site and
its killing tests:
- M5-91 cap not applied: (a) exec_plan._dispatch_price drops the cap term from the BUY price
  (``min(cap, upper, worst)`` becomes ``min(upper, worst)``); (b) tools.check_entry_cap skips
  its cap comparison. Killed by test_cap_keeps_limit_bound_when_market_moves_beyond_reference
  (a) and test_check_entry_cap_refuses_a_request_priced_beyond_its_cap (b).
- M5-92 TWAP crash re-sends a slice: TwapRunner.run ignores restore_twap after a restart (it
  starts the schedule again). Killed by test_twap_crash_at_cp_t_never_resends_or_reslices.
- M5-93 failover resends on the backup connection: failover_action treats a SENT row (a write
  in flight on the failed connection) as NEVER_SENT, so its reservation is released and the
  backup connection would carry a second order. Killed by
  test_failover_resolves_by_query_with_exactly_one_order.
- M5-94 GTX coerced: exec_plan._entry_tif plans a GTX entry as a taker IOC. Killed by
  test_gtx_would_take_is_a_terminal_no_fill_and_never_a_taker.
- M5-E14-CLOSE the cap applied to an emergency close: tools.cap_applies is true for a
  reduce-only order. Killed by
  test_thin_book_entry_fills_at_or_below_the_cap_while_the_emergency_close_completes.
- Review mutants (E14 fix round): R11 the stop check after the interval wait removed, killed
  by test_twap_stop_during_the_interval_wait_ends_before_the_recheck; the stop check right
  before a send removed, killed by test_twap_stop_during_the_recheck_sends_nothing_more; R19 a
  live slice order read as settled, R18 a foreign client id's snapshot accepted and R14 a fill
  above the slice quantity accepted, killed by test_query_fills_reads_only_this_terminal_slice,
  test_twap_ends_unresolved_on_a_fill_reading_no_slice_can_give and
  test_query_order_refuses_a_foreign_client_id.
The evidence of each mutant's run is in .cache/claude-85437152/r6/e14/.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from tests.unit.config.support import valid_bootstrap
from tests.unit.execution import oms_normal_inputs as oms_inputs
from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import (
    TIMING,
    AnsweringGate,
    Crash,
    CrashJournal,
    CrashWrites,
    Events,
    MemoryJournal,
    Publisher,
    RowOrders,
    SimAdmission,
    SimAdmitted,
    SimulatedCrash,
    Uncertainty,
    Vacant,
    fault,
    sim_clock,
    sim_entry,
    sim_venue,
)
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_approval
from tests.unit.sim import frame
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.config import build_settings
from trader.config.keys import PHASE_5_TOOL_KEYS, default_registry
from trader.execution import tools
from trader.execution.engine import (
    ExecEngine,
    ExecEngineError,
    ExecJournal,
    ExecStatus,
    ExecutionReport,
    SliceAdmission,
    SliceSender,
)
from trader.execution.intake import IntentIntake
from trader.execution.oms import OrderOutcomeTransition, OrderTransition
from trader.risk.clock_source import OwnedClockConfig
from trader.risk.memory_store import LifecycleApplied, MemoryRiskRepository
from trader.risk.reservations import Dispatch
from trader.risk.slices import LedgerSlices
from trader.store.repos.reservations import ledger_data, ledger_from_data
from trader.sys.service.exec_wiring import tool_config
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, ClockOffsetPolicy, ManualClock
from trader_domain.exchange_models import OrderStatus, PositionDirection, Side
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_plan import (
    DispatchPlan,
    PlanFacts,
    Refusal,
    TwapSlice,
    cap_price,
    plan_dispatch,
    slice_request,
)
from trader_domain.guard_wire import GuardCode
from trader_domain.risk_book import RiskScope
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import DepthLevel, InstrumentRiskSpec, ReservationView
from trader_domain.risk_intent import OrderKind, RiskBook, TimeInForce, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED, canonical_json, content_hash, plain_object
from trader_domain.risk_reservations import (
    OrderBinding,
    ReservationEvent,
    ReservationEventKind,
    ReservationItem,
    ReservationLedger,
    ReservationPhase,
    ReservationSpec,
    empty_ledger,
    reserve,
    schedule_view,
)
from trader_domain.risk_state import RiskState
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, StpMode, Tif, VenueOrder, VenueResult
from trader_domain.venue_ports import DispatchToken, VenueReads, VenueWrites
from trader_domain.venues import VenueId, venue_of

D = Decimal
ENTRY = D("82760.00")
HANDOFF = 1_000 * NS_PER_MS
CONFIG = tools.ToolConfig(
    twap_books=frozenset({RiskBook.SIMULATION, RiskBook.PAPER}),
    depth_fraction_trigger=D("0.10"),
    max_slices=10,
    interval_s=10,
)


# --- rig ----------------------------------------------------------------------------------
class Recorder(Publisher):
    """e11_support's recording OMS ports, keeping each committed OrderRecord and its effects."""

    def __init__(self, journal: MemoryJournal, crash: Crash) -> None:
        super().__init__(journal, crash)
        self.records: dict[DispatchKey, OrderRecord] = {}
        self.effects: dict[DispatchKey, tuple[OrderEffect, ...]] = {}

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        transition = super().acknowledge(key, order, evidence)
        self.records[key] = transition.order
        return transition

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        transition = super().outcome(key, order, evidence)
        self.records[key] = transition.order
        self.effects[key] = apply_evidence(order, evidence)[1]
        return transition


class Capture:
    """The venue's VenueWrites, keeping every request it was handed."""

    def __init__(self, inner: SimExchange) -> None:
        self.inner = inner
        self.requests: list[OrderRequest] = []

    @property
    def scope(self) -> object:
        return self.inner.scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        self.requests.append(request)
        return await self.inner.submit_order(token, request, deadline_ns=deadline_ns)


class CrashAt:
    """CP-T: the venue executes the Nth submit, then the process dies before reading it."""

    def __init__(self, inner: Capture, at: int) -> None:
        self.inner, self.at, self.count = inner, at, 0

    @property
    def scope(self) -> object:
        return self.inner.scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        result = await self.inner.submit_order(token, request, deadline_ns=deadline_ns)
        self.count += 1
        if self.count == self.at:
            raise SimulatedCrash("CP-T")
        return result


class Plans:
    """PlanInputs: the plan fixture's facts for the asked key at the rig clock's monotonic now,
    with the test's overrides."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.overrides: dict[str, Any] = {}
        self.spec: InstrumentRiskSpec = make_spec()

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        assert deadline_ns >= 0
        facts = replace(
            plan_cases.facts(approved), dispatch_key=key, now_mono_ns=self.clock.monotonic_ns()
        )
        return self.spec, replace(facts, **self.overrides)


class LatePlans(Plans):
    """PlanInputs that let the handoff deadline of the slices in ``late`` pass while their
    request is built: such a slice row is stored and bound, then never sent (O2)."""

    def __init__(self, clock: ManualClock, late: frozenset[int]) -> None:
        super().__init__(clock)
        self.late = late

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        if key.slice in self.late:
            self.clock.advance_ns(2 * HANDOFF)
        return await super().inputs(approved, key, deadline_ns=deadline_ns)


# --- the native risk ledger of the TWAP book --------------------------------------------------
class NoProbe:
    """The ledger fixture's clock owner never probes an exchange time source."""

    async def server_time_ms(self) -> int:
        raise AssertionError("the TWAP ledger fixture never probes a time source")


def reservation_ledger(approved: ApprovedOrderIntent) -> ReservationLedger:
    """The approval's book ledger with its one RESERVED reservation (the admission's)."""
    assert approved.reservation_id is not None
    assert approved.entry_price is not None
    original = ReservationView(
        reservation_id=approved.reservation_id,
        intent_id=approved.intent_id,
        book=approved.book,
        symbol=approved.symbol,
        venue=approved.venue,
        trade_ref=None,
        direction=PositionDirection.LONG if approved.side is Side.BUY else PositionDirection.SHORT,
        quantity=approved.quantity,
        entry_price=approved.entry_price,
        stop_price=approved.stop.trigger_price,
        margin_asset=approved.margin_asset,
        margin=D("1241.4"),
        valid_until_utc_ns=approved.valid_until_utc_ns,
        dispatched=False,
    )
    spec = ReservationSpec(original, RiskScope.of_venue(venue_of(approved.venue)))
    return reserve(empty_ledger(approved.book), spec).ledger


def native(ledger: ReservationLedger) -> MemoryRiskRepository:
    """The native risk repository of the ledger's book (the risk engine's own owner)."""
    state = RiskState.start(
        book=ledger.book,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(10_000),
        durable=False,
        now_ns=1_700_000_000_000_000_000,
    )
    clock = OwnedClockConfig(
        source=VenueId.BINANCE,
        policy=ClockOffsetPolicy(),
        clock=ManualClock(1_700_000_000_000_000_000),
        time_source=NoProbe(),
    )
    return MemoryRiskRepository(states=(state,), ledgers=(ledger,), clock_config=clock)


def held_item(
    repository: MemoryRiskRepository, book: RiskBook = RiskBook.SIMULATION
) -> ReservationItem:
    snapshot = repository.read(book)
    assert snapshot is not None
    (item,) = snapshot.ledger.items
    return item


def bind_entry(repository: MemoryRiskRepository, record: DispatchRecord) -> None:
    """The admission's TX1 DISPATCH: the entry's (slice 0's) order bound to its reservation,
    built as trader.sys.service.entry_publication builds it."""
    book = record.scope.book
    snapshot = repository.read(book)
    assert snapshot is not None
    assert record.client_id is not None
    original = held_item(repository, book).spec.original
    event = ReservationEvent(
        ReservationEventKind.DISPATCH,
        content_hash({"dispatch": record.body(), "reservation": original.reservation_id}),
        OrderBinding(original.book, original.key, original.trade_ref, record.client_id),
        None,
        record.request_hash,
    )
    applied = repository.apply_lifecycle(
        book, snapshot.stamp, Dispatch(original.reservation_id, event)
    )
    assert type(applied) is LifecycleApplied
    assert applied.faults == ()


class LedgerAdmission(SimAdmission):
    """e11_support's SimAdmission whose TX1 also binds the order to its reservation on the
    native ledger, as the native TX1's DISPATCH does."""

    def __init__(self, journal: CrashJournal, repository: MemoryRiskRepository) -> None:
        super().__init__(journal)
        self.repository = repository

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator[SimAdmitted]:
        async with super().admit(intent) as admitted:
            yield LedgerAdmitted(self, admitted.approved)


class LedgerAdmitted(SimAdmitted):
    def commit(self, record: DispatchRecord) -> RiskCode | None:
        owner = self.owner
        assert isinstance(owner, LedgerAdmission)
        bind_entry(owner.repository, record)
        return super().commit(record)


@dataclass
class Rows:
    """The journal reserve behind LedgerSlices.commit, recording each reserved key."""

    reserved: list[DispatchKey] = field(default_factory=list)

    def reserve(self, record: DispatchRecord) -> None:
        self.reserved.append(record.key)


class NoReservation:
    """A schedule hold that a refused or a restored run never touches."""

    def open(self) -> RiskCode | None:
        raise AssertionError("no schedule is opened here")

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        raise AssertionError(f"no slice is committed here: {record.key}")

    def release(self, record: DispatchRecord, filled: Decimal) -> RiskCode | None:
        raise AssertionError(f"no share is released here: {record.key} {filled}")

    def end(self) -> RiskCode | None:
        raise AssertionError("no schedule is ended here")


DEPTH = ((ENTRY, D("0.05")), (ENTRY * D("1.01"), D(1000)))


@dataclass
class Depth:
    """DepthReading: the opposite side's visible depth (None: not fresh)."""

    levels: tuple[DepthLevel, ...] | None = DEPTH

    async def depth(
        self, approved: ApprovedOrderIntent, spec: InstrumentRiskSpec, *, deadline_ns: int
    ) -> tuple[DepthLevel, ...] | None:
        assert type(approved) is ApprovedOrderIntent
        assert spec.key == approved.key
        assert deadline_ns >= 0
        return self.levels


class Runner(tools.TwapRunner):
    """The TwapRunner port, keeping each finished run for the assertions."""

    def __init__(self, **ports: Any) -> None:
        super().__init__(**ports)
        self.runs: list[tools.TwapRun] = []

    async def run(
        self,
        sender: SliceSender,
        approved: ApprovedOrderIntent,
        slices: tuple[TwapSlice, ...],
        *,
        first: ExecutionReport,
        handoff_ns: int,
        reservation: SliceAdmission,
    ) -> tools.TwapRun:
        result = await super().run(
            sender, approved, slices, first=first, handoff_ns=handoff_ns, reservation=reservation
        )
        self.runs.append(result)
        return result


@dataclass
class ToolRig:
    clock: ManualClock
    venue: SimExchange
    sink: MemoryJournal = field(default_factory=MemoryJournal)
    crash: Crash = field(default_factory=Crash)
    events: Events = field(default_factory=Events)
    instances: int = 0
    repository: MemoryRiskRepository | None = None

    def __post_init__(self) -> None:
        self.publisher = Recorder(self.sink, self.crash)
        self.capture = Capture(self.venue)
        self.plans = Plans(self.clock)

    def journal(self) -> CrashJournal:
        self.instances += 1
        return CrashJournal(self.sink, self.crash, self.events, self.clock, f"i{self.instances}")

    def engine(
        self,
        intent: TradeIntent,
        answer: GateAnswer,
        *,
        twap: "Twap | None" = None,
        writes: object | None = None,
        bind: bool = True,
    ) -> ExecEngine:
        journal = self.journal()
        assert answer.approval is not None
        admission = SimAdmission(journal)
        if twap is not None:
            # One native ledger per rig: a restarted engine finds the same reservation.
            if self.repository is None:
                self.repository = native(reservation_ledger(answer.approval))
            if bind:
                admission = LedgerAdmission(journal, self.repository)
        admission.override[intent.intent_id] = answer.approval
        intake = IntentIntake(AnsweringGate({intent.intent_id: answer}))
        inner = self.capture if writes is None else writes
        engine = ExecEngine(
            clock=self.clock,
            journal=cast("ExecJournal", journal),
            writes=cast(
                "VenueWrites",
                CrashWrites(
                    cast("VenueWrites", inner), self.crash, self.events, self.clock, "engine"
                ),
            ),
            rows=WRITE_TABLE,
            admission=admission,
            plans=self.plans,
            uncertainty=Uncertainty(),
            orders=RowOrders(self.sink),
            oms=self.publisher,
            outcomes=self.publisher,
            occupancy=Vacant(),
            intake=intake,
            timing=TIMING,
            boot_id="boot-sim-1",
            twap=None if twap is None else twap.runner(self, journal),
        )
        asyncio.run(intake.evaluate(intent, Vacant().owners))
        return engine

    def submits(self) -> list[str | None]:
        return [call.client_id for call in self.venue.log if call.operation == "submit_order"]

    def reservation(self) -> ReservationItem:
        """The approval's one reservation item on the rig's native ledger."""
        assert self.repository is not None
        return held_item(self.repository)


def rig(*, asks: tuple[tuple[str, str], ...] = ((str(ENTRY), "10"),)) -> ToolRig:
    clock = sim_clock()
    venue = sim_venue(clock)
    book(venue, asks=asks, sequence=2)
    return ToolRig(clock, venue)


def book(
    venue: SimExchange,
    *,
    asks: tuple[tuple[str, str], ...],
    bids: tuple[tuple[str, str], ...] = ((str(ENTRY - 10), "10"),),
    sequence: int,
) -> None:
    venue.observe(
        make_spec().key,
        frame(
            sequence=sequence, now=venue.clock.now_utc_ns(), mark=str(ENTRY), bids=bids, asks=asks
        ),
    )


def sealed(serial: int, **updates: Any) -> ApprovedOrderIntent:
    """The approval of a SIMULATION entry (e11_support.sim_entry), re-sealed after ``updates``."""
    _, approved, _ = sim_entry(serial)
    return ApprovedOrderIntent.model_validate(
        approved.model_copy(update={**updates, "approval_hash": UNSEALED}).model_dump()
    ).sealed()


def answered(serial: int, **updates: Any) -> tuple[TradeIntent, GateAnswer]:
    intent, _, answer = sim_entry(serial)
    return intent, GateAnswer(verdict=answer.verdict, approval=sealed(serial, **updates))


def submit(tool_rig: ToolRig, serial: int, **updates: Any) -> tuple[ExecutionReport, DispatchKey]:
    intent, answer = answered(serial, **updates)
    engine = tool_rig.engine(intent, answer)
    report = asyncio.run(engine.submit(intent, deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF))
    return report, DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)


# --- configuration --------------------------------------------------------------------------
def test_tool_keys_defaults_build_the_config_and_never_admit_the_live_book() -> None:
    registry = default_registry()
    names = [key.name for key in PHASE_5_TOOL_KEYS]
    assert names == [
        "exec.twap.books",
        "exec.twap.depth_fraction_trigger",
        "exec.twap.max_slices",
        "exec.twap.interval_s",
    ]
    values = {name: registry.resolve(name).default.value for name in names}
    built = tools.ToolConfig(
        twap_books=frozenset(cast("tuple[RiskBook, ...]", values["exec.twap.books"])),
        depth_fraction_trigger=cast("Decimal", values["exec.twap.depth_fraction_trigger"]),
        max_slices=cast("int", values["exec.twap.max_slices"]),
        interval_s=cast("int", values["exec.twap.interval_s"]),
    )
    assert built == CONFIG
    for name in names:
        assert registry.rule_for(name) is not None
        assert [row.name for row in registry.keys].count(name) == 1
    with pytest.raises(tools.ToolError, match="E14_TWAP_BOOK_REFUSED"):
        replace(CONFIG, twap_books=frozenset({RiskBook.LIVE}))
    with pytest.raises(tools.ToolError, match="E14_TWAP_BOOK_REFUSED"):
        replace(CONFIG, twap_books=frozenset({RiskBook.PAPER, RiskBook.BACKTEST}))
    for bad in (D(0), D("1.01"), D("NaN")):
        with pytest.raises(tools.ToolError):
            replace(CONFIG, depth_fraction_trigger=bad)
    with pytest.raises(tools.ToolError):
        replace(CONFIG, max_slices=0)
    assert tools.MARKET_AS_CAPPED_IOC is True


def test_market_entry_never_leaves_core_uncapped() -> None:
    """MARKET_AS_CAPPED_IOC: an approval with guard provenance is a priced LIMIT, and a bare
    MARKET approval has no envelope, so the plan refuses it before any request exists."""
    native = plan_cases.approval()
    with pytest.raises(ValidationError):
        ApprovedOrderIntent.model_validate(
            native.model_copy(
                update={"order_kind": OrderKind.MARKET, "approval_hash": UNSEALED}
            ).model_dump()
        )
    bare = make_approval(order_kind=OrderKind.MARKET, entry_price=None, time_in_force=None)
    facts = replace(
        plan_cases.facts(native),
        dispatch_key=DispatchKey(bare.intent_id, DispatchPurpose.PRIMARY, 0, 0),
    )
    assert plan_dispatch(bare, make_spec(), facts) == Refusal(RiskCode.CALC_FAILURE)
    planned = plan_dispatch(native, make_spec(), plan_cases.facts(native))
    assert isinstance(planned, DispatchPlan)
    assert (planned.request.order_type, planned.request.tif) == (OrderKind.LIMIT, Tif.IOC)
    assert planned.request.price is not None
    assert planned.request.price <= cap_price(Side.BUY, ENTRY, D(15), make_spec())


# --- the maximum-slippage cap ---------------------------------------------------------------
def test_cap_keeps_limit_bound_when_market_moves_beyond_reference() -> None:
    tool_rig = rig()
    reference = D(82_000)
    cap = cap_price(Side.BUY, reference, D(15), make_spec())
    assert cap == D("82123.0")
    approved = sealed(1401)
    key = DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    tool_rig.plans.overrides = {"reference_price": reference, "best_opposite": D(82_100)}
    inputs = asyncio.run(tool_rig.plans.inputs(approved, key, deadline_ns=0))
    assert inputs is not None
    _, facts = inputs
    planned = plan_dispatch(approved, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    assert planned.request.price == cap < ENTRY
    assert tools.check_entry_cap(planned.request, make_spec(), facts) is None
    # PRICE-MOVES-LIMIT-ORDERS-20261119: a changed quote does not revoke the
    # bounded LIMIT. The real venue book is above that limit, so it fills nothing.
    tool_rig.plans.overrides = {"reference_price": reference, "best_opposite": D(82_200)}
    report, _ = submit(tool_rig, 1401)
    assert (report.status, report.code) == (ExecStatus.RECORDED, None)
    assert report.order_state is OrderState.EXPIRED
    assert tool_rig.capture.requests[0].price == cap
    # TWAP still needs visible liquidity inside this limit. DEPTH is entirely
    # above it, so the real liquidity refusal remains required before any slice.
    sliced, _, _, _ = twap_submit(tool_rig, 1424)
    assert (
        sliced.status.value,
        None if sliced.code is None else sliced.code.value,
    ) == ("REFUSED", "NTC.EXCESSIVE_SLIPPAGE")
    assert len(tool_rig.capture.requests) == 1
    assert all(
        request.order_type is OrderKind.LIMIT and request.price == cap and request.tif is Tif.IOC
        for request in tool_rig.capture.requests
    )
    assert executed(tool_rig) == 0


def test_check_entry_cap_refuses_a_request_priced_beyond_its_cap() -> None:
    native = plan_cases.approval()
    facts = plan_cases.facts(native)
    planned = plan_dispatch(native, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    cap = cap_price(Side.BUY, facts.reference_price, facts.max_slippage_bps, make_spec())
    above = planned.request.model_copy(update={"price": cap + D("0.1")})
    assert tools.check_entry_cap(above, make_spec(), facts) == Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
    at_cap = planned.request.model_copy(update={"price": cap})
    assert tools.check_entry_cap(at_cap, make_spec(), replace(facts, best_opposite=cap)) is None
    assert (
        tools.check_entry_cap(at_cap, make_spec(), replace(facts, best_opposite=cap + D("0.1")))
        is None
    )
    market = planned.request.model_copy(
        update={"order_type": OrderKind.MARKET, "price": None, "tif": None}
    )
    assert tools.check_entry_cap(market, make_spec(), facts) == Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
    resting = planned.request.model_copy(update={"tif": Tif.GTX, "price": cap + D(100)})
    assert tools.check_entry_cap(resting, make_spec(), facts) is None


def close_of(entry: OrderRequest, quantity: Decimal) -> OrderRequest:
    """The emergency close of an entry's filled quantity: a reduce-only MARKET order."""
    key = DispatchKey(entry.dispatch_key.intent_id, DispatchPurpose.EMERGENCY, 0, 0)
    return OrderRequest.model_validate(
        entry.model_copy(
            update={
                "dispatch_key": key,
                "client_id": client_id(
                    key, ClientIdRole.EMG, BookLetter.SIMULATION, entry.scope.segment, 0
                ),
                "envelope": None,
                "side": Side.SELL,
                "stp": StpMode.EXPIRE_TAKER,
                "order_type": OrderKind.MARKET,
                "price": None,
                "tif": None,
                "quantity": quantity,
                "reduce_only": True,
            }
        ),
        strict=True,
    )


def test_thin_book_entry_fills_at_or_below_the_cap_while_the_emergency_close_completes() -> None:
    beyond = ENTRY * D("1.01")
    tool_rig = rig(asks=((str(ENTRY), "0.010"), (str(beyond), "10")))
    report, key = submit(tool_rig, 1402)
    assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.EXPIRED)
    (entry,) = tool_rig.capture.requests
    order = tool_rig.publisher.records[key]
    result = tools.entry_result(entry, order, cancel_due_mono_ns=None)
    assert result == tools.EntryResult(tools.EntryResultKind.PARTIAL_KEPT, D("0.010"), D("0.020"))
    cap = cap_price(Side.BUY, ENTRY, D(15), make_spec())
    snapshot = asyncio.run(
        tool_rig.venue.order_by_client_id(entry.key, entry.client_id, deadline_ns=10**30)
    ).snapshot
    assert snapshot is not None
    assert snapshot.average_price is not None
    assert snapshot.average_price <= cap
    assert snapshot.executed_quantity == D("0.010")
    # The close walks a thin bid side far beyond any entry cap and still completes.
    book(
        tool_rig.venue,
        asks=((str(ENTRY), "10"),),
        bids=((str(ENTRY - 10), "0.004"), ("80000", "10")),
        sequence=3,
    )
    close = close_of(entry, D("0.010"))
    assert tools.cap_applies(close) is False
    assert (
        tools.check_entry_cap(close, make_spec(), plan_cases.facts(plan_cases.approval())) is None
    )
    closed = asyncio.run(
        tool_rig.venue.submit_order(DispatchToken(close.dispatch_key), close, deadline_ns=10**30)
    ).snapshot
    assert closed is not None
    assert (closed.status, closed.executed_quantity) == (OrderStatus.FILLED, D("0.010"))
    assert closed.average_price is not None
    assert closed.average_price < cap_price(Side.SELL, ENTRY, D(15), make_spec())


# --- GTX, IOC and FOK ------------------------------------------------------------------------
def test_gtx_would_take_is_a_terminal_no_fill_and_never_a_taker() -> None:
    tool_rig = rig()
    # The hub saw the ask above the price (not crossing); the venue's book has moved onto it.
    tool_rig.plans.overrides = {"best_opposite": ENTRY + D("0.1")}
    report, key = submit(tool_rig, 1403, time_in_force=TimeInForce.GTX)
    assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.REJECTED)
    (sent,) = tool_rig.capture.requests
    assert sent.tif is Tif.GTX
    assert tool_rig.submits() == [sent.client_id]
    result = tools.entry_result(sent, tool_rig.publisher.records[key], cancel_due_mono_ns=None)
    assert result == tools.EntryResult(tools.EntryResultKind.NO_FILL, D(0), sent.quantity)
    # Nothing re-sends it: the same intent again is a duplicate with no venue call.
    intent, answer = answered(1403, time_in_force=TimeInForce.GTX)
    again = asyncio.run(
        tool_rig.engine(intent, answer).submit(
            intent, deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF
        )
    )
    assert again.status is ExecStatus.DUPLICATE
    assert len(tool_rig.submits()) == 1


def test_gtx_rests_with_its_ttl_and_a_crossing_gtx_is_never_sent() -> None:
    native = plan_cases.approval()
    gtx = ApprovedOrderIntent.model_validate(
        native.model_copy(
            update={"time_in_force": TimeInForce.GTX, "approval_hash": UNSEALED}
        ).model_dump()
    ).sealed()
    facts = replace(plan_cases.facts(gtx), best_opposite=ENTRY + D("0.1"))
    planned = plan_dispatch(gtx, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    assert planned.request.tif is Tif.GTX
    due = facts.now_mono_ns + facts.gtx_ttl_s * tools.NS_PER_SECOND
    assert planned.entry_cancel_due_mono_ns == due
    assert tools.ttl_due(planned, due - 1) is False
    assert tools.ttl_due(planned, due) is True
    crossing = plan_dispatch(gtx, make_spec(), replace(facts, best_opposite=ENTRY))
    assert crossing == Refusal(RiskCode.EXCESSIVE_SLIPPAGE)
    order = replace(_order(planned.request), state=OrderState.ACKED)
    resting = tools.entry_result(planned.request, order, cancel_due_mono_ns=due)
    assert resting == tools.EntryResult(tools.EntryResultKind.RESTING, D(0), D(0), due)


def _order(request: OrderRequest) -> OrderRecord:
    return oms_inputs.order(
        OrderState.SENT,
        quantity=request.quantity,
        client_id=request.client_id,
        scope=request.scope,
        key=request.key,
        family=make_spec().family,
        pre_dispatch_position=oms_inputs.position(
            request.scope, key=request.key, family=make_spec().family
        ),
    )


def test_fok_no_fill_is_terminal() -> None:
    tool_rig = rig(asks=((str(ENTRY), "0.010"), (str(ENTRY * D("1.01")), "10")))
    report, key = submit(tool_rig, 1404, time_in_force=TimeInForce.FOK)
    assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.REJECTED)
    (sent,) = tool_rig.capture.requests
    assert sent.tif is Tif.FOK
    result = tools.entry_result(sent, tool_rig.publisher.records[key], cancel_due_mono_ns=None)
    assert result == tools.EntryResult(tools.EntryResultKind.NO_FILL, D(0), sent.quantity)
    assert len(tool_rig.submits()) == 1


def test_partial_ioc_keeps_the_fill_and_releases_the_remainder_in_the_ledger() -> None:
    tool_rig = rig(asks=((str(ENTRY), "0.012"), (str(ENTRY * D("1.01")), "10")))
    report, key = submit(tool_rig, 1405)
    assert (report.status, report.order_state) == (ExecStatus.RECORDED, OrderState.EXPIRED)
    (sent,) = tool_rig.capture.requests
    order = tool_rig.publisher.records[key]
    assert order.cumulative_quantity == D("0.012")
    kinds = {effect.kind.value: effect.quantity for effect in tool_rig.publisher.effects[key]}
    assert kinds["PROTECT_FILL"] == D("0.012")
    assert kinds["RELEASE_UNFILLED"] == D("0.018")
    result = tools.entry_result(sent, order, cancel_due_mono_ns=None)
    assert result == tools.EntryResult(tools.EntryResultKind.PARTIAL_KEPT, D("0.012"), D("0.018"))
    assert tool_rig.sink.dispatch_state(key) == "OUTCOME"


@pytest.mark.parametrize(
    ("tif", "state", "filled", "kind"),
    [
        (Tif.IOC, OrderState.FILLED, D("0.030"), tools.EntryResultKind.FILLED),
        (Tif.IOC, OrderState.EXPIRED, D(0), tools.EntryResultKind.NO_FILL),
        (Tif.IOC, OrderState.ACKED, D(0), tools.EntryResultKind.UNRESOLVED),
        (Tif.FOK, OrderState.EXPIRED, D("0.010"), tools.EntryResultKind.UNRESOLVED),
        (Tif.FOK, OrderState.FILLED, D("0.030"), tools.EntryResultKind.FILLED),
        (Tif.IOC, OrderState.UNKNOWN, D(0), tools.EntryResultKind.UNRESOLVED),
        (Tif.GTX, OrderState.SENT, D(0), tools.EntryResultKind.UNRESOLVED),
    ],
)
def test_entry_result_never_reads_an_impossible_state_as_settled(
    tif: Tif, state: OrderState, filled: Decimal, kind: tools.EntryResultKind
) -> None:
    planned = plan_dispatch(
        plan_cases.approval(), make_spec(), plan_cases.facts(plan_cases.approval())
    )
    assert isinstance(planned, DispatchPlan)
    request = planned.request.model_copy(update={"tif": tif})
    order = replace(_order(request), state=state, cumulative_quantity=filled)
    result = tools.entry_result(request, order, cancel_due_mono_ns=None)
    assert result.kind is kind
    assert result.filled + result.released <= request.quantity


# --- TWAP -----------------------------------------------------------------------------------
def twap_case(
    serial: int, tool_rig: ToolRig, **updates: Any
) -> tuple[ApprovedOrderIntent, tuple[TwapSlice, ...]]:
    """The approval of ``serial`` and the schedule plan_twap gives it at the rig's now."""
    approved = sealed(serial, **updates)
    key = DispatchKey(approved.intent_id, DispatchPurpose.PRIMARY, 0, 0)
    facts = replace(
        plan_cases.facts(approved), dispatch_key=key, now_mono_ns=tool_rig.clock.monotonic_ns()
    )
    slices = tools.plan_twap(approved, make_spec(), facts, DEPTH, CONFIG)
    assert isinstance(slices, tuple)
    return approved, slices


def test_plan_twap_slices_only_inside_the_cap_and_only_in_its_books() -> None:
    tool_rig = rig()
    approved, slices = twap_case(1410, tool_rig)
    assert [item.quantity for item in slices] == [D("0.005")] * 6
    assert [item.key.slice for item in slices] == list(range(6))
    assert sum((item.quantity for item in slices), D(0)) == approved.quantity
    start = slices[0].due_mono_ns
    assert [item.due_mono_ns - start for item in slices] == [
        index * CONFIG.interval_ns for index in range(6)
    ]
    facts = plan_cases.facts(approved)
    # The approved quantity within the trigger share of the visible depth: one dispatch.
    deep = ((ENTRY, D(1)),)
    assert tools.plan_twap(approved, make_spec(), facts, deep, CONFIG) is None
    # Depth beyond the cap is never counted.
    beyond = ((ENTRY + D(1), D(1000)),)
    assert tools.plan_twap(approved, make_spec(), facts, beyond, CONFIG) == Refusal(
        RiskCode.EXCESSIVE_SLIPPAGE
    )
    # The LIVE book is never sliced, and neither is a FOK or a resting entry.
    live = sealed(1411, book=RiskBook.LIVE)
    assert tools.plan_twap(live, make_spec(), plan_cases.facts(live), DEPTH, CONFIG) is None
    fok = sealed(1412, time_in_force=TimeInForce.FOK)
    assert tools.plan_twap(fok, make_spec(), plan_cases.facts(fok), DEPTH, CONFIG) is None
    capped = replace(CONFIG, max_slices=4)
    four = tools.plan_twap(approved, make_spec(), facts, DEPTH, capped)
    assert isinstance(four, tuple)
    assert sum((item.quantity for item in four), D(0)) == D("0.020") < approved.quantity


@dataclass
class Control:
    reason: tools.TwapEnd | None = None

    def stop_reason(self) -> tools.TwapEnd | None:
        return self.reason


@dataclass
class Gate:
    """RiskGate.recheck per later slice (call 1 is slice 1); may raise a stop during call N."""

    answers: dict[int, ApprovedOrderIntent | RiskCode] = field(default_factory=dict)
    calls: int = 0
    control: Control | None = None
    stop_at: int | None = None

    async def recheck(self, approved: ApprovedOrderIntent) -> ApprovedOrderIntent | RiskCode:
        self.calls += 1
        if self.control is not None and self.calls == self.stop_at:
            self.control.reason = tools.TwapEnd.STOP_LIVE
        return self.answers.get(self.calls, approved)


@dataclass
class Cover:
    covered: list[Decimal] = field(default_factory=list)
    stop_after: int | None = None
    control: Control | None = None
    ok: bool = True

    async def cover(self, approved: ApprovedOrderIntent, filled: Decimal) -> bool:
        assert type(approved) is ApprovedOrderIntent
        self.covered.append(filled)
        if self.control is not None and len(self.covered) == self.stop_after:
            self.control.reason = tools.TwapEnd.STOP_LIVE
        return self.ok


class Clocked:
    """The interval wait on the rig clock; may raise ``reason`` during wait number ``stop_at``."""

    def __init__(
        self,
        clock: ManualClock,
        control: Control | None = None,
        stop_at: int | None = None,
        reason: tools.TwapEnd = tools.TwapEnd.STOP_LIVE,
    ) -> None:
        self.clock, self.control, self.stop_at, self.reason = clock, control, stop_at, reason
        self.calls = 0

    async def until(self, mono_ns: int) -> None:
        self.calls += 1
        now = self.clock.monotonic_ns()
        if mono_ns > now:
            self.clock.advance_ns(mono_ns - now)
        if self.control is not None and self.calls == self.stop_at:
            self.control.reason = self.reason


@dataclass
class Fills:
    """SliceFills giving a fixed reading."""

    value: Decimal | None

    async def settled_fill(self, record: Any, *, deadline_ns: int) -> Decimal | None:
        assert record.quantity is not None
        assert deadline_ns >= 0
        return self.value


class Altered:
    """VenueReads: the venue's real answer with its snapshot altered (status, cid, quantity)."""

    def __init__(self, inner: SimExchange, **update: object) -> None:
        self.inner, self.update = inner, update

    async def order_by_client_id(
        self, key: Any, client: str, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        result = await self.inner.order_by_client_id(key, client, deadline_ns=deadline_ns)
        assert result.snapshot is not None
        return VenueResult(result.outcome, result.snapshot.model_copy(update=self.update))


@dataclass
class Twap:
    """The engine's TwapRunner port with the test's ports."""

    control: Control = field(default_factory=Control)
    gate: Gate = field(default_factory=Gate)
    cover: Cover = field(default_factory=Cover)
    depth: Depth = field(default_factory=Depth)
    waiter: Clocked | None = None
    fills: Any = None
    maker: tools.MakerSliceSettlement | None = None
    built: Runner | None = None
    ledger: LedgerSlices | None = None

    def runner(self, tool_rig: ToolRig, journal: CrashJournal) -> Runner:
        assert tool_rig.repository is not None
        self.ledger = LedgerSlices(tool_rig.repository, journal)
        self.built = Runner(
            clock=tool_rig.clock,
            journal=cast("ExecJournal", journal),
            gate=self.gate,
            control=self.control,
            waiter=Clocked(tool_rig.clock) if self.waiter is None else self.waiter,
            fills=tools.QueryFills(tool_rig.venue, tool_rig.clock)
            if self.fills is None
            else self.fills,
            protection=self.cover,
            depth=self.depth,
            admission=self.ledger,
            config=CONFIG,
            maker=self.maker,
        )
        return self.built

    @property
    def runs(self) -> list[tools.TwapRun]:
        assert self.built is not None
        return self.built.runs

    @property
    def run(self) -> tools.TwapRun:
        (run,) = self.runs
        return run


def twap_submit(
    tool_rig: ToolRig, serial: int, twap: Twap | None = None, *, writes: object | None = None
) -> tuple[ExecutionReport, Twap, ApprovedOrderIntent, tuple[TwapSlice, ...]]:
    """One entry through ExecEngine.submit with the TWAP port composed."""
    twap = Twap() if twap is None else twap
    approved, slices = twap_case(serial, tool_rig)
    intent, answer = answered(serial)
    engine = tool_rig.engine(intent, answer, twap=twap, writes=writes)
    report = asyncio.run(engine.submit(intent, deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF))
    return report, twap, approved, slices


def executed(tool_rig: ToolRig) -> Decimal:
    total = D(0)
    for request in tool_rig.capture.requests:
        snapshot = asyncio.run(
            tool_rig.venue.order_by_client_id(request.key, request.client_id, deadline_ns=10**30)
        ).snapshot
        # A refused slice left no venue order (not found): it executed nothing.
        total += D(0) if snapshot is None else snapshot.executed_quantity
    return total


def test_engine_slices_a_large_entry_and_sends_a_small_one_whole() -> None:
    """The ExecEngine branches to TWAP inside its admission only when plan_twap slices."""
    whole_rig = rig()
    deep = Twap(depth=Depth(((ENTRY, D(1)),)))
    report, deep, approved, _ = twap_submit(whole_rig, 1426, deep)
    # One whole order; its FILLED answer carries fills, so E11 leaves it SENT for the OMS.
    assert report.status is ExecStatus.UNKNOWN_OUTCOME
    assert [request.quantity for request in whole_rig.capture.requests] == [approved.quantity]
    assert whole_rig.submits() == [report.client_id]
    assert executed(whole_rig) == approved.quantity
    assert deep.runs == []
    blind_rig = rig()
    blind = Twap(depth=Depth(None))
    refused, blind, _, _ = twap_submit(blind_rig, 1427, blind)
    # No fresh depth: an entry that might need slicing is never sent whole on a guess.
    assert (refused.status, refused.code) == (ExecStatus.REFUSED, RiskCode.MISSING_ORDER_BOOK)
    assert blind_rig.sink.records == {}
    assert blind_rig.submits() == []


def test_twap_sends_each_slice_once_and_protection_covers_after_each() -> None:
    tool_rig = rig()
    report, twap, approved, slices = twap_submit(tool_rig, 1413)
    run = twap.run
    assert run.end is tools.TwapEnd.COMPLETED
    assert run.sent_quantity == run.filled == approved.quantity
    assert twap.cover.covered == [D("0.005") * (index + 1) for index in range(6)]
    keys = [request.dispatch_key for request in tool_rig.capture.requests]
    assert keys == [item.key for item in slices]
    cids = tool_rig.submits()
    assert len(cids) == len(set(cids)) == 6
    assert report == ExecutionReport(approved.intent_id, ExecStatus.RECORDED, client_id=cids[-1])
    writes = [mono for kind, _, _, mono in tool_rig.events.rows if kind == "WRITE"]
    assert [b - a for a, b in pairwise(writes)] == [CONFIG.interval_ns] * 5
    assert executed(tool_rig) == approved.quantity
    assert twap.gate.calls == 5
    # Every slice order is bound under the approval's ONE reservation, each share settled by its
    # fill; the END left exactly the filled quantity retained.
    held = tool_rig.reservation()
    assert held.spec.original.reservation_id == approved.reservation_id
    assert held.binding is not None
    assert held.binding.client_order_id == cids[0]
    view = schedule_view(held)
    assert view is not None
    assert view.shares == tuple((cid, D("0.005")) for cid in cids)
    assert (view.held, view.ended) == (approved.quantity, True)
    assert held.retained_units == held.known_filled_units == Fraction(approved.quantity)
    assert held.phase is ReservationPhase.TERMINAL_PENDING_RECONCILIATION


def test_twap_stop_live_mid_schedule_cancels_the_rest() -> None:
    tool_rig = rig()
    control = Control()
    twap = Twap(control=control, cover=Cover(stop_after=2, control=control))
    report, twap, approved, _ = twap_submit(tool_rig, 1414, twap)
    run = twap.run
    assert run.end is tools.TwapEnd.STOP_LIVE
    assert run.sent_quantity == D("0.010") <= approved.quantity
    assert len(tool_rig.submits()) == 2
    assert executed(tool_rig) == D("0.010")
    assert report.status is ExecStatus.RECORDED
    # The END released the unsent remainder: only the two sent and filled shares stay held.
    held = tool_rig.reservation()
    view = schedule_view(held)
    assert view is not None
    assert (len(view.shares), view.held, view.ended) == (2, D("0.010"), True)
    assert held.retained_units == Fraction(D("0.010"))


@pytest.mark.parametrize(
    "reason", [tools.TwapEnd.GATE_CLOSED, tools.TwapEnd.KILL_TRIP, tools.TwapEnd.STOP_LIVE]
)
def test_twap_never_starts_while_a_stop_is_in_force(reason: tools.TwapEnd) -> None:
    tool_rig = rig()
    report, twap, _, _ = twap_submit(tool_rig, 1415, Twap(control=Control(reason)))
    assert report.status is ExecStatus.REFUSED
    assert report.code is not None
    assert twap.runs == []
    assert tool_rig.sink.records == {}
    assert tool_rig.submits() == []


@pytest.mark.parametrize(
    "reason", [tools.TwapEnd.GATE_CLOSED, tools.TwapEnd.KILL_TRIP, tools.TwapEnd.STOP_LIVE]
)
def test_twap_stop_during_the_interval_wait_ends_before_the_recheck(
    reason: tools.TwapEnd,
) -> None:
    """R11: the stop raised during the wait before slice 1 ends the run at once."""
    tool_rig = rig()
    control = Control()
    twap = Twap(control=control, waiter=Clocked(tool_rig.clock, control, 1, reason))
    report, twap, _, slices = twap_submit(tool_rig, 1428, twap)
    run = twap.run
    assert (run.end, run.code) == (reason, None)
    assert [key for key, _ in run.sent] == [slices[0].key]
    assert len(tool_rig.submits()) == 1
    # Ended after the wait itself, before any RiskGate recheck of slice 1.
    assert twap.gate.calls == 0
    assert report.status is ExecStatus.RECORDED


def test_twap_stop_during_the_recheck_sends_nothing_more() -> None:
    tool_rig = rig()
    control = Control()
    twap = Twap(control=control, gate=Gate(control=control, stop_at=2))
    _, twap, _, slices = twap_submit(tool_rig, 1429, twap)
    run = twap.run
    assert run.end is tools.TwapEnd.STOP_LIVE
    assert [key for key, _ in run.sent] == [item.key for item in slices[:2]]
    assert len(tool_rig.submits()) == 2
    assert twap.gate.calls == 2


def test_twap_recheck_only_shrinks_slices_and_a_refusal_ends_the_schedule() -> None:
    tool_rig = rig()
    smaller = sealed(1416, quantity=D("0.012"))
    larger = sealed(1416, quantity=D(1))
    _, twap, _, _ = twap_submit(tool_rig, 1416, Twap(gate=Gate({1: larger, 2: smaller})))
    run = twap.run
    assert run.end is tools.TwapEnd.COMPLETED
    assert [quantity for _, quantity in run.sent] == [D("0.005"), D("0.005"), D("0.002")]
    assert [request.quantity for request in tool_rig.capture.requests] == [
        D("0.005"),
        D("0.005"),
        D("0.002"),
    ]
    refused_rig = rig()
    _, refused, _, _ = twap_submit(
        refused_rig, 1417, Twap(gate=Gate({1: RiskCode.KILL_SWITCH_ACTIVE}))
    )
    assert (refused.run.end, refused.run.code) == (
        tools.TwapEnd.REFUSED,
        RiskCode.KILL_SWITCH_ACTIVE,
    )
    assert len(refused_rig.submits()) == 1


def test_twap_price_band_race_is_never_retried_and_the_next_slice_reprices() -> None:
    tool_rig = rig()
    tool_rig.venue.faults = FaultScript(
        (Fault(FaultKind.GATE_REFUSED, "submit_order", 100, GuardCode.PRICE_BAND),)
    )
    _, twap, approved, slices = twap_submit(tool_rig, 1423)
    run = twap.run
    assert run.end is tools.TwapEnd.COMPLETED
    assert [key for key, _ in run.sent] == [item.key for item in slices]
    assert run.sent_quantity == approved.quantity
    assert run.filled == D("0.025")
    refused = tool_rig.venue.log[0]
    assert (refused.dispatch_key, refused.executed) == (slices[0].key, False)
    cids = tool_rig.submits()
    assert len(cids) == len(set(cids)) == 6
    assert twap.cover.covered[0] == D("0.005")
    assert executed(tool_rig) == D("0.025")
    # The refused slice 0 left nothing: its share is released, the rest hold their fills.
    held = tool_rig.reservation()
    view = schedule_view(held)
    assert view is not None
    assert view.shares[0] == (cids[0], D("0.005"))
    assert view.held == D("0.025")
    assert held.retained_units == Fraction(D("0.025"))


def test_twap_not_sent_slice_releases_its_share_and_the_rest_continue() -> None:
    tool_rig = rig()
    tool_rig.plans = LatePlans(tool_rig.clock, frozenset({2}))
    _, twap, approved, slices = twap_submit(tool_rig, 1437)
    run = twap.run
    assert run.end is tools.TwapEnd.COMPLETED
    # Slice 2 was stored and bound under the reservation, then never sent (O2): its share is
    # released and it is not one of the run's sent slices; no slice is ever sent twice.
    assert tool_rig.sink.dispatch_state(slices[2].key) == "NOT_SENT"
    assert [key for key, _ in run.sent] == [item.key for item in slices if item.key.slice != 2]
    assert len(tool_rig.submits()) == len(set(tool_rig.submits())) == 5
    held = tool_rig.reservation()
    view = schedule_view(held)
    assert view is not None
    assert len(view.shares) == 6
    assert view.held == run.filled == D("0.025") < approved.quantity
    assert held.retained_units == Fraction(D("0.025"))


def test_twap_never_sends_slice_zero_without_its_schedule_on_the_ledger() -> None:
    tool_rig = rig()
    _, slices = twap_case(1438, tool_rig)
    intent, answer = answered(1438)
    twap = Twap()
    # The admission bound nothing on the ledger: the schedule cannot open under it.
    engine = tool_rig.engine(intent, answer, twap=twap, bind=False)
    report = asyncio.run(engine.submit(intent, deadline_ns=tool_rig.clock.monotonic_ns() + HANDOFF))
    assert (report.status, report.code) == (ExecStatus.NOT_SENT, RiskCode.CALC_FAILURE)
    assert report.order_state is OrderState.REJECTED
    assert tool_rig.sink.dispatch_state(slices[0].key) == "NOT_SENT"
    assert tool_rig.submits() == []
    assert twap.runs == []
    assert schedule_view(tool_rig.reservation()) is None


def test_twap_crash_at_cp_t_never_resends_or_reslices() -> None:
    tool_rig = rig()
    approved, slices = twap_case(1418, tool_rig)
    crashing = CrashAt(tool_rig.capture, 3)
    with pytest.raises(SimulatedCrash, match="CP-T"):
        twap_submit(tool_rig, 1418, writes=crashing)
    assert len(tool_rig.submits()) == 3
    assert tool_rig.sink.dispatch_state(slices[2].key) == "SENT"
    # The process died mid-schedule: the schedule is still open and holds the whole approval.
    before = tool_rig.reservation()
    opened = schedule_view(before)
    assert opened is not None
    assert (len(opened.shares), opened.ended) == (3, False)
    assert before.retained_units == Fraction(approved.quantity)
    # Restart: a new engine and runner over the same durable rows, ledger and venue. Its
    # restart scan ENDs the schedule (no run holds it): the unsent remainder is released and
    # slice 2 (SENT, unresolved) keeps its whole share.
    intent, answer = answered(1418)
    twap = Twap()
    restarted = tool_rig.engine(intent, answer, twap=twap)
    asyncio.run(restarted.resume())
    after = tool_rig.reservation()
    closed = schedule_view(after)
    assert closed is not None
    assert (closed.shares, closed.ended) == (opened.shares, True)
    assert after.retained_units == Fraction(D("0.015"))
    # A second restart replays the same ledger: nothing more is ended or released.
    asyncio.run(tool_rig.engine(intent, answer, twap=Twap()).resume())
    assert tool_rig.reservation() == after
    deadline = tool_rig.clock.monotonic_ns() + HANDOFF
    again = asyncio.run(restarted.submit(intent, deadline_ns=deadline))
    assert again.status is ExecStatus.DUPLICATE
    assert twap.runs == []
    stored = tools.restore_twap(cast("ExecJournal", tool_rig.sink), approved)
    assert stored is not None
    assert stored.end is tools.TwapEnd.RESTART
    assert [key for key, _ in stored.sent] == [item.key for item in slices[:3]]
    assert stored.sent_quantity == D("0.015") <= approved.quantity
    # A run handed this schedule again ends RESTART at once (M5-92): no slice is sent.
    assert twap.built is not None
    first = ExecutionReport(approved.intent_id, ExecStatus.UNKNOWN_OUTCOME)
    rerun = asyncio.run(
        twap.built.run(
            restarted,
            approved,
            slices,
            first=first,
            handoff_ns=HANDOFF,
            reservation=NoReservation(),
        )
    )
    assert (rerun.end, rerun.sent) == (tools.TwapEnd.RESTART, stored.sent)
    # The restarted engine never sends a stored key again, nor a slice it did not admit.
    duplicate = asyncio.run(
        restarted.dispatch_slice(approved, slices[2].key, D("0.005"), deadline_ns=deadline)
    )
    assert duplicate.status is ExecStatus.DUPLICATE
    fresh = tool_rig.engine(intent, answer, twap=Twap())
    with pytest.raises(ExecEngineError, match="EXEC_SLICE_NOT_ADMITTED"):
        asyncio.run(fresh.dispatch_slice(approved, slices[3].key, D("0.005"), deadline_ns=deadline))
    assert len(tool_rig.submits()) == 3
    assert executed(tool_rig) <= approved.quantity
    # A slice dispatch sets the engine's in-flight flag: its restart scan is then refused.
    with pytest.raises(ExecEngineError, match="EXEC_RESUME_AFTER_SUBMIT"):
        asyncio.run(fresh.resume())


def test_twap_ends_when_a_slice_is_unresolved_or_protection_fails() -> None:
    tool_rig = rig()
    # Slice 0's answer is lost and its query finds nothing yet: the schedule ends there.
    tool_rig.venue.faults = FaultScript(
        (
            Fault(FaultKind.DROP_RESPONSE, "submit_order", 0, None),
            Fault(FaultKind.QUERY_LAG, "order_by_client_id", 0, None),
        )
    )
    report, twap, _, slices = twap_submit(tool_rig, 1419)
    unresolved = twap.run
    assert unresolved.end is tools.TwapEnd.UNRESOLVED
    assert [key for key, _ in unresolved.sent] == [slices[0].key]
    assert len(tool_rig.submits()) == 1
    assert report == ExecutionReport(
        report.intent_id, ExecStatus.UNKNOWN_OUTCOME, client_id=tool_rig.submits()[0]
    )
    unprotected_rig = rig()
    _, unprotected, _, _ = twap_submit(unprotected_rig, 1420, Twap(cover=Cover(ok=False)))
    assert unprotected.run.end is tools.TwapEnd.UNPROTECTED
    assert len(unprotected_rig.submits()) == 1


@pytest.mark.parametrize("status", [OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED])
def test_twap_never_sends_the_next_slice_while_a_slice_order_still_works(
    status: OrderStatus,
) -> None:
    """R19: a live (non-terminal) slice order is never read as settled."""
    tool_rig = rig()
    fills = tools.QueryFills(
        cast("VenueReads", Altered(tool_rig.venue, status=status)), tool_rig.clock
    )
    _, twap, _, _ = twap_submit(tool_rig, 1431, Twap(fills=fills))
    assert twap.run.end is tools.TwapEnd.UNRESOLVED
    assert len(tool_rig.submits()) == 1
    assert twap.cover.covered == []


def test_twap_ends_unresolved_on_a_fill_reading_no_slice_can_give() -> None:
    """R18 and R14: another order's snapshot, or a fill above the slice quantity, never sizes
    protection and never lets the next slice go."""
    foreign_rig = rig()
    foreign = tools.QueryFills(
        cast("VenueReads", Altered(foreign_rig.venue, client_id="ENT-another-order")),
        foreign_rig.clock,
    )
    _, twap, _, _ = twap_submit(foreign_rig, 1432, Twap(fills=foreign))
    assert twap.run.end is tools.TwapEnd.UNRESOLVED
    assert len(foreign_rig.submits()) == 1
    assert twap.cover.covered == []
    above_rig = rig()
    _, above, _, _ = twap_submit(above_rig, 1433, Twap(fills=Fills(D("0.006"))))
    assert above.run.end is tools.TwapEnd.UNRESOLVED
    assert len(above_rig.submits()) == 1
    assert above.cover.covered == []


def test_query_fills_reads_only_this_terminal_slice() -> None:
    tool_rig = rig()
    _, _, _, slices = twap_submit(tool_rig, 1434)
    record = tool_rig.sink.records[slices[0].key]
    assert record.quantity == D("0.005")
    clock, venue = tool_rig.clock, tool_rig.venue

    def reading(**update: object) -> Decimal | None:
        reads = cast("VenueReads", Altered(venue, **update))
        fills = tools.QueryFills(reads, clock)
        return asyncio.run(fills.settled_fill(record, deadline_ns=10**30))

    assert reading() == D("0.005")
    # The same cid on an order larger than this slice row: never this slice's fill.
    assert reading(quantity=D("0.006"), executed_quantity=D("0.006")) is None
    assert reading(status=OrderStatus.NEW) is None
    assert reading(status=OrderStatus.PARTIALLY_FILLED, executed_quantity=D("0.002")) is None
    assert reading(client_id="ENT-another-order") is None


def test_query_order_refuses_a_foreign_client_id() -> None:
    tool_rig = rig()
    report, key = submit(tool_rig, 1435)
    assert report.status is ExecStatus.UNKNOWN_OUTCOME
    assert tool_rig.sink.dispatch_state(key) == "SENT"
    record = tool_rig.sink.records[key]
    own = asyncio.run(tools.query_order(tool_rig.venue, record, tool_rig.clock, deadline_ns=10**30))
    assert own is not None
    assert own.client_id == record.client_id
    foreign = cast("VenueReads", Altered(tool_rig.venue, client_id="ENT-another-order"))
    assert (
        asyncio.run(tools.query_order(foreign, record, tool_rig.clock, deadline_ns=10**30)) is None
    )


def slice_rows(serial: int) -> tuple[ApprovedOrderIntent, list[DispatchRecord]]:
    """A finished schedule's stored rows, and a fresh native ledger for them to bind to."""
    tool_rig = rig()
    _, _, approved, slices = twap_submit(tool_rig, serial)
    return approved, [tool_rig.sink.records[item.key] for item in slices]


def test_slice_reservation_binds_every_slice_under_one_reservation_never_above_it() -> None:
    approved, rows = slice_rows(1436)
    repository = native(reservation_ledger(approved))
    bind_entry(repository, rows[0])
    stored = Rows()
    port = LedgerSlices(repository, stored)
    held = tools.SliceReservation(approved=approved, first=rows[0], port=port)
    # Before the schedule is open nothing more can be bound.
    assert held.outstanding() == approved.quantity
    assert held.commit(rows[1]) is RiskCode.CALC_FAILURE
    assert held.open() is None
    assert held.open() is None  # an exact retry changes nothing
    assert held.outstanding() == D("0.005")
    assert held.commit(rows[1]) is None
    assert held.outstanding() == D("0.010")
    # Never above the approval (0.010 held + 0.025 > 0.030), never a slice index that does not
    # follow the last, never a reduce-only, other-side or empty row.
    for refused in (
        replace(rows[2], quantity=D("0.025")),
        rows[1],
        replace(rows[2], reduce_only=True),
        replace(rows[2], side=Side.SELL),
        replace(rows[2], quantity=D(0)),
    ):
        assert held.commit(refused) is RiskCode.CALC_FAILURE
    assert stored.reserved == [rows[1].key]
    # A NOT_SENT (or REJECTED) slice frees its share on the ledger: its quantity comes back.
    assert held.release(rows[1], D(0)) is None
    assert held.outstanding() == D("0.005")
    larger = replace(rows[2], quantity=D("0.025"))
    assert held.commit(larger) is None
    assert held.outstanding() == D("0.030") == approved.quantity
    assert held.commit(rows[3]) is RiskCode.CALC_FAILURE
    # The ledger itself never binds a share above the approval, whoever asks: nothing changes.
    before = repository.read(RiskBook.SIMULATION)
    assert port.commit(rows[3]) is RiskCode.CALC_FAILURE
    assert repository.read(RiskBook.SIMULATION) == before
    assert stored.reserved == [rows[1].key, rows[2].key]
    # Only this schedule's own orders are released through it.
    assert held.release(rows[4], D(0)) is RiskCode.CALC_FAILURE
    # The END releases the unsent remainder; each share keeps what it holds.
    assert held.release(larger, D("0.010")) is None
    assert held.end() is None
    assert held.end() is None  # an exact retry changes nothing
    item = held_item(repository)
    assert item.spec.original.reservation_id == approved.reservation_id
    view = schedule_view(item)
    assert view is not None
    assert view.shares == (
        (rows[0].client_id, D("0.005")),
        (rows[1].client_id, D("0.005")),
        (rows[2].client_id, D("0.025")),
    )
    assert (view.held, view.ended) == (D("0.015"), True)
    assert item.retained_units == Fraction(D("0.015"))
    # After its END nothing more is bound, by the guard or by the ledger; LIVE never is.
    assert held.outstanding() == approved.quantity
    assert held.commit(rows[4]) is RiskCode.CALC_FAILURE
    assert port.commit(rows[4]) is RiskCode.CALC_FAILURE
    assert port.end(RiskBook.LIVE, approved.intent_id) is RiskCode.CALC_FAILURE
    assert port.schedule(RiskBook.LIVE, approved.intent_id) is None
    assert port.end_open(RiskBook.LIVE) == ()
    assert stored.reserved == [rows[1].key, rows[2].key]
    # Only slice 0 of this approval opens a reservation.
    for first in (rows[1], replace(rows[0], quantity=approved.quantity + D("0.001"))):
        with pytest.raises(tools.ToolError, match="E14_SLICE_RESERVATION_REFUSED"):
            tools.SliceReservation(approved=approved, first=first, port=port)


def test_restart_replays_the_same_slice_ledger_and_ends_every_open_schedule() -> None:
    approved, rows = slice_rows(1439)
    repository = native(reservation_ledger(approved))
    bind_entry(repository, rows[0])
    port = LedgerSlices(repository, Rows())
    assert port.open(rows[0]) is None
    assert port.commit(rows[1]) is None
    assert port.release(rows[0], D("0.005")) is None
    ledger = held_item(repository)
    snapshot = repository.read(RiskBook.SIMULATION)
    assert snapshot is not None
    # The restart: a new native owner of the Store's canonical snapshot of the same ledger.
    data = canonical_json(ledger_data(snapshot.ledger))
    restored = ledger_from_data(plain_object(loads_strict(data.encode("ascii"))))
    assert restored == snapshot.ledger
    again = native(restored)
    replayed = LedgerSlices(again, Rows())
    # Every fact handed again after the restart is an exact retry: nothing changes.
    assert replayed.open(rows[0]) is None
    assert replayed.release(rows[0], D("0.005")) is None
    assert held_item(again) == ledger
    # No run of the new process holds the schedule: the restart step ends it, once.
    assert replayed.end_open(RiskBook.SIMULATION) == (approved.intent_id,)
    assert replayed.end_open(RiskBook.SIMULATION) == ()
    closed = held_item(again)
    view = schedule_view(closed)
    assert view is not None
    assert (view.held, view.ended) == (D("0.010"), True)
    assert closed.retained_units == Fraction(D("0.010"))
    # A slice after the END is never bound.
    assert replayed.commit(rows[2]) is RiskCode.CALC_FAILURE


def test_twap_runner_refuses_the_live_book_and_foreign_keys() -> None:
    tool_rig = rig()
    approved, slices = twap_case(1421, tool_rig)
    live = sealed(1422, book=RiskBook.LIVE)
    intent, answer = answered(1421)
    twap = Twap()
    engine = tool_rig.engine(intent, answer, twap=twap)
    runner = twap.built
    assert runner is not None
    assert runner.applies(live) is False
    facts = plan_cases.facts(live)
    assert asyncio.run(runner.schedule(live, make_spec(), facts, deadline_ns=0)) is None
    first = ExecutionReport(approved.intent_id, ExecStatus.NOT_SENT)
    unused = NoReservation()
    with pytest.raises(tools.ToolError, match="E14_TWAP_BOOK_REFUSED"):
        asyncio.run(
            runner.run(engine, live, slices, first=first, handoff_ns=HANDOFF, reservation=unused)
        )
    shifted = tuple(replace(item, key=replace(item.key, attempt=1)) for item in slices)
    with pytest.raises(tools.ToolError, match="E14_TWAP_SLICE_KEYS_REFUSED"):
        asyncio.run(
            runner.run(
                engine, approved, shifted, first=first, handoff_ns=HANDOFF, reservation=unused
            )
        )
    deadline = tool_rig.clock.monotonic_ns() + HANDOFF
    plain = tool_rig.engine(intent, answer)
    for sender, approval, key in (
        (engine, live, DispatchKey(live.intent_id, DispatchPurpose.PRIMARY, 0, 1)),
        # Slice 0 is only ever the admission's.
        (engine, approved, slices[0].key),
        # An engine without the TWAP port sends no slice.
        (plain, approved, slices[1].key),
    ):
        with pytest.raises(ExecEngineError, match="EXEC_SLICE_BINDING_REFUSED"):
            asyncio.run(sender.dispatch_slice(approval, key, D("0.005"), deadline_ns=deadline))
    assert tool_rig.submits() == []
    assert tool_rig.sink.records == {}


def test_slice_request_never_raises_quantity_and_keeps_the_planned_identity() -> None:
    native = plan_cases.approval()
    facts = replace(
        plan_cases.facts(native),
        dispatch_key=DispatchKey(native.intent_id, DispatchPurpose.PRIMARY, 0, 3),
    )
    planned = plan_dispatch(native, make_spec(), facts)
    assert isinstance(planned, DispatchPlan)
    piece = slice_request(planned.request, D("0.005"), make_spec(), market=False)
    assert isinstance(piece, OrderRequest)
    assert (piece.client_id, piece.price, piece.tif, piece.dispatch_key.slice) == (
        planned.request.client_id,
        planned.request.price,
        planned.request.tif,
        3,
    )
    assert slice_request(planned.request, D("0.031"), make_spec(), market=False) == Refusal(
        RiskCode.CALC_FAILURE
    )
    assert slice_request(planned.request, D("0.0005"), make_spec(), market=False) == Refusal(
        RiskCode.SIZE_BELOW_MINIMUM
    )
    reduce_only = planned.request.model_copy(update={"reduce_only": True})
    assert slice_request(reduce_only, D("0.005"), make_spec(), market=False) == Refusal(
        RiskCode.CALC_FAILURE
    )


@settings(max_examples=200, deadline=None)
@given(
    approved=st.integers(min_value=1, max_value=200),
    planned=st.lists(st.integers(min_value=1, max_value=80), min_size=1, max_size=12),
    rechecks=st.lists(st.integers(min_value=0, max_value=400), min_size=12, max_size=12),
)
def test_slice_quantities_never_sum_above_the_approval(
    approved: int, planned: list[int], rechecks: list[int]
) -> None:
    step = D("0.001")
    native = plan_cases.approval()
    slices = tuple(
        TwapSlice(DispatchKey(native.intent_id, DispatchPurpose.PRIMARY, 0, index), q * step, 0)
        for index, q in enumerate(planned)
    )
    run = tools.TwapRun(native.intent_id, approved * step, slices)
    for item, recheck in zip(slices, rechecks, strict=False):
        quantity = tools.slice_quantity(run, item, recheck * step)
        assert D(0) <= quantity <= item.quantity
        if quantity > 0:
            run = replace(run, sent=(*run.sent, (item.key, quantity)))
        assert run.sent_quantity <= approved * step
    with pytest.raises(tools.ToolError, match="E14_TWAP_ABOVE_APPROVAL"):
        replace(run, sent=(*run.sent, (slices[0].key, approved * step + step)))


# --- connection failover --------------------------------------------------------------------
def test_failover_resolves_by_query_with_exactly_one_order() -> None:
    tool_rig = rig()
    tool_rig.venue.faults = fault(FaultKind.DROP_RESPONSE)
    report, key = submit(tool_rig, 1430)
    assert report.status is ExecStatus.UNKNOWN_OUTCOME
    state = tool_rig.sink.dispatch_state(key)
    assert state == "SENT"
    assert tools.failover_action(state) is tools.FailoverAction.QUERY
    resolver = tools.FailoverResolver(
        journal=cast("ExecJournal", tool_rig.journal()), reads=tool_rig.venue, clock=tool_rig.clock
    )
    assert resolver.may_carry(key) is False
    evidence = asyncio.run(resolver.resolve(key, deadline_ns=10**30))
    assert evidence is not None
    assert evidence.result is not None
    assert evidence.result.snapshot is not None
    assert evidence.result.snapshot.status is OrderStatus.FILLED
    order = RowOrders(tool_rig.sink).order(key)
    assert order is not None
    assert apply_evidence(order, evidence)[0].state is OrderState.FILLED
    # The spare connection never carries the same client id again.
    again, _ = submit(tool_rig, 1430)
    assert again.status is ExecStatus.DUPLICATE
    assert tool_rig.submits() == [report.client_id]
    assert resolver.may_carry(replace(key, attempt=1)) is True


@pytest.mark.parametrize(
    ("state", "action"),
    [
        ("CREATED", tools.FailoverAction.NEVER_SENT),
        ("SENT", tools.FailoverAction.QUERY),
        ("NOT_SENT", tools.FailoverAction.SETTLED),
        ("OUTCOME", tools.FailoverAction.SETTLED),
    ],
)
def test_failover_action_per_row_state(state: str, action: tools.FailoverAction) -> None:
    assert tools.failover_action(state) is action
    with pytest.raises(tools.ToolError):
        tools.failover_action(None)


def test_tool_config_is_built_from_the_registered_keys_in_force() -> None:
    assert tool_config(build_settings(valid_bootstrap())) == CONFIG
    with pytest.raises(ValueError, match="registration refused"):
        tool_config(cast("Any", {"exec.twap.books": ("LIVE",)}))
