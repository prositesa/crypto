"""Shared E11 rigs: the real ExecEngine over SimExchange, journal sinks and crash points.

No LIVE authority, network or exchange truth. The venue is the E10 SimExchange (the same
VenueWrites port and the FakeBinance fault statuses), its request log is the oracle. The risk
admission is synthetic (TX1 is the journal reserve of the engine's own record); the native
RiskEngine/OMS composition on the real Store is test_engine's and test_crash_points'. As in
the service, the intake answers every intent before its submit (SimRig.submit): the engine
only rechecks that answer and refuses an unanswered intent.

Crash points (P5 E11; RC 9.1 names CP-1 to CP-6, this E11 split is the ADOPTED in-process
form of the journal states, recorded in the E11 catalogue):
- CP-1: TX1 committed (row CREATED), before the TX2 claim;
- CP-2a: TX2 committed (row SENT), before any byte leaves;
- CP-2b: the request reached the venue (executed there), its response unread;
- CP-3: the response read, before the OMS/outcome commit;
- CP-C: the OMS/outcome commit done, before the report returns.
A SimulatedCrash is a BaseException, so no ``except Exception`` of the engine path swallows
it. Restart = a NEW ExecEngine instance over the SAME durable sink; the old instance (its locks
and coroutines) is gone. Its boot id is the KERNEL boot id (P5 plan, the signing gate's write
path, step 2): a supervisor restart of core keeps it, only a host reboot changes it
(SimRig.engine(reboot=True)). The real SIGKILL form is E19's.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from functools import cache
from typing import NoReturn, Protocol, cast

from tests.unit.execution import oms_normal_inputs as oms_inputs
from tests.unit.execution import test_plan as plan_cases
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_intent, make_verdict
from tests.unit.sim import NOW, frame, profile
from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader.execution.engine import ExecEngine, ExecJournal, ExecTiming, ExecutionReport, Occupancy
from trader.execution.intake import IntakeResult, IntentIntake, OccupiedInstruments
from trader.execution.oms import OrderOutcomeTransition, OrderTransition
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_plan import PlanFacts
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentOrigin, RiskBook, TimeInForce, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult, VenueScope
from trader_domain.venue_ports import DispatchToken, VenueWrites
from trader_domain.venue_profile import VenueProfile
from trader_domain.venue_write_binding import WriteRow

D = Decimal
TIMING = ExecTiming(
    recv_window_write_ms=3000,
    acceptance_margin_ms=1000,
    gate_write_timeout_ms=6000,
    max_clock_uncertainty_ms=500,
)
START_MONO = 11_000_000_000
"""After the synthetic SENT time (10 s) of the original OMS order fixtures."""
HANDOFF_NS = 1_000 * NS_PER_MS
"""Each submit's handoff deadline is the monotonic now plus this."""


class SimulatedCrash(BaseException):
    """An in-process process death at a named crash point."""


class CrashPoint(StrEnum):
    CP1 = "CP-1"
    CP2A = "CP-2a"
    CP2B = "CP-2b"
    CP3 = "CP-3"
    CPC = "CP-C"


@dataclass
class Crash:
    point: CrashPoint | None = None
    fired: list[CrashPoint] = field(default_factory=list)

    def hit(self, point: CrashPoint) -> None:
        if self.point is point:
            self.point = None
            self.fired.append(point)
            raise SimulatedCrash(point.value)


class MemoryJournal:
    """In-memory model of the DbJournal dispatch CAS (the P-file 2 in-memory sink).

    It survives a restart like the FULL Store does: TX1 inserts CREATED, the TX2 claim moves
    CREATED to SENT exactly once, the outcome publisher settles NOT_SENT/OUTCOME.
    """

    def __init__(self) -> None:
        self.records: dict[DispatchKey, DispatchRecord] = {}
        self.states: dict[DispatchKey, str] = {}

    def reserve(self, record: DispatchRecord) -> None:
        checked = DispatchRecord.from_body(record.body())
        if checked.key in self.records or any(
            item.client_id == checked.client_id for item in self.records.values()
        ):
            raise JournalConflictError("MEMORY_UNIQUE_CONFLICT")
        self.records[checked.key] = checked
        self.states[checked.key] = "CREATED"

    def claim_sent(self, record: DispatchRecord) -> bool:
        checked = DispatchRecord.from_body(record.body())
        if self.records.get(checked.key) != checked:
            raise JournalConflictError("MEMORY_DISPATCH_ORIGINAL_CHANGED")
        if self.states[checked.key] != "CREATED":
            return False
        self.states[checked.key] = "SENT"
        return True

    def dispatch_state(self, key: DispatchKey) -> str | None:
        return self.states.get(key)

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(self.records)

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        return self.records.get(key)

    def settle(self, key: DispatchKey, state: str) -> None:
        self.states[key] = state


class SinkLike(Protocol):
    """The journal methods the rigs use (DbJournal or MemoryJournal)."""

    def reserve(self, record: DispatchRecord) -> None: ...
    def claim_sent(self, record: DispatchRecord) -> bool: ...
    def dispatch_state(self, key: DispatchKey) -> str | None: ...
    def load_keys(self) -> tuple[DispatchKey, ...]: ...
    def record(self, key: DispatchKey) -> DispatchRecord | None: ...


@dataclass
class Events:
    """Ordered TX1/TX2/WRITE events with the engine instance and monotonic time (DP-3, DP-8,
    DP-9); the instance is ``<kernel boot>#<serial>`` (SimRig.instance)."""

    rows: list[tuple[str, DispatchKey, str, int]] = field(default_factory=list)

    def add(self, kind: str, key: DispatchKey, instance: str, mono: int) -> None:
        self.rows.append((kind, key, instance, mono))

    def of(self, key: DispatchKey) -> list[str]:
        return [kind for kind, item, _, _ in self.rows if item == key]


class CrashJournal:
    """A journal facade that records TX1/TX2 and crashes at CP-1/CP-2a."""

    def __init__(
        self, inner: SinkLike, crash: Crash, events: Events, clock: ManualClock, instance: str
    ) -> None:
        self.inner, self.crash, self.events, self.clock, self.instance = (
            inner,
            crash,
            events,
            clock,
            instance,
        )

    def reserve(self, record: DispatchRecord) -> None:
        self.inner.reserve(record)
        self.events.add("TX1", record.key, self.instance, self.clock.monotonic_ns())

    def claim_sent(self, record: DispatchRecord) -> bool:
        self.crash.hit(CrashPoint.CP1)
        claimed = self.inner.claim_sent(record)
        if claimed:
            self.events.add("TX2", record.key, self.instance, self.clock.monotonic_ns())
            self.crash.hit(CrashPoint.CP2A)
        return claimed

    def dispatch_state(self, key: DispatchKey) -> str | None:
        return self.inner.dispatch_state(key)

    def load_keys(self) -> tuple[DispatchKey, ...]:
        return tuple(self.inner.load_keys())

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        return self.inner.record(key)


class CrashWrites:
    """VenueWrites facade: records each write (time, instance) and crashes at CP-2b."""

    def __init__(
        self, inner: VenueWrites, crash: Crash, events: Events, clock: ManualClock, instance: str
    ) -> None:
        self.inner, self.crash, self.events, self.clock, self.instance = (
            inner,
            crash,
            events,
            clock,
            instance,
        )

    @property
    def scope(self) -> VenueScope:
        return self.inner.scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        self.events.add("WRITE", request.dispatch_key, self.instance, self.clock.monotonic_ns())
        result = await self.inner.submit_order(token, request, deadline_ns=deadline_ns)
        self.crash.hit(CrashPoint.CP2B)
        return result


class RowOrders:
    """The engine's current OrderRecord of a key, from the durable row state and record."""

    def __init__(self, journal: SinkLike) -> None:
        self.journal = journal

    def order(self, key: DispatchKey) -> OrderRecord | None:
        record = self.journal.record(key)
        state = self.journal.dispatch_state(key)
        if record is None or state not in {"CREATED", "SENT"}:
            return None
        assert record.client_id is not None
        assert record.quantity is not None
        return oms_inputs.order(
            OrderState.CREATED if state == "CREATED" else OrderState.SENT,
            quantity=record.quantity,
            client_id=record.client_id,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            pre_dispatch_position=oms_inputs.position(
                record.scope, key=record.instrument, family=record.family
            ),
        )


class Publisher:
    """Recording OMS ports over the original E2 machine; settles a MemoryJournal row state.

    It also records every O2 (never-sent) publication with the row state seen at that moment
    (DP-5: O2 only on a CREATED row that no byte left), and crashes at CP-3/CP-C.
    """

    def __init__(self, journal: SinkLike, crash: Crash) -> None:
        self.journal = journal
        self.crash = crash
        self.acknowledged: list[DispatchKey] = []
        self.outcomes: list[tuple[DispatchKey, OrderState | None]] = []
        self.o2_states: list[tuple[DispatchKey, str | None]] = []

    def _settle(self, key: DispatchKey, state: str) -> None:
        if isinstance(self.journal, MemoryJournal):
            self.journal.settle(key, state)

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        self.crash.hit(CrashPoint.CP3)
        updated, _ = apply_evidence(order, evidence)
        self.acknowledged.append(key)
        self.crash.hit(CrashPoint.CPC)
        return cast("OrderTransition", _Transition(updated))

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        never_sent = type(evidence) is LocalEvidence and evidence.action is LocalAction.NOT_SENT
        if never_sent:
            self.o2_states.append((key, self.journal.dispatch_state(key)))
        else:
            self.crash.hit(CrashPoint.CP3)
        updated, _ = apply_evidence(order, evidence)
        self.outcomes.append((key, updated.state))
        if never_sent:
            self._settle(key, "NOT_SENT")
        elif updated.state is not OrderState.UNKNOWN:
            # As the OMS closes a dispatch row: an UNKNOWN order keeps it SENT (oms.py).
            self._settle(key, "OUTCOME")
        if not never_sent:
            self.crash.hit(CrashPoint.CPC)
        return cast("OrderOutcomeTransition", _Transition(updated))


@dataclass(frozen=True, slots=True)
class _Transition:
    order: OrderRecord


class Vacant:
    """Ownership facts with no owner (or the given owners)."""

    def __init__(self, owners: OccupiedInstruments | None = None) -> None:
        self.owners = OccupiedInstruments({}) if owners is None else owners

    def occupied(self, intent: TradeIntent) -> OccupiedInstruments:
        assert type(intent) is TradeIntent
        return self.owners


class AnsweringGate:
    """A RiskGate spy: evaluate answers a known entry's own sealed approval (sim_entry or
    ``answers``), recheck answers the prior (nothing moved since the intake answered)."""

    def __init__(self, answers: dict[str, GateAnswer] | None = None) -> None:
        self.answers = {} if answers is None else answers
        self.evaluated: list[str] = []
        self.rechecked: list[str] = []

    async def evaluate(self, intent: TradeIntent) -> GateAnswer:
        self.evaluated.append(intent.intent_id)
        answer = self.answers.get(intent.intent_id) or _ANSWERS.get(intent.intent_id)
        if answer is None:
            raise AssertionError("no fixture answer for this intent")
        return answer

    async def recheck(self, intent: TradeIntent, prior: GateAnswer) -> GateAnswer:
        self.rechecked.append(intent.intent_id)
        return prior

    async def dry_run(self, _intent: TradeIntent) -> NoReturn:
        raise AssertionError("no dry run")

    async def feasibility(self, _intent: TradeIntent) -> NoReturn:
        raise AssertionError("no feasibility")


_APPROVALS: dict[str, ApprovedOrderIntent] = {}
_ANSWERS: dict[str, GateAnswer] = {}


@cache
def sim_entry(
    serial: int, *, resting: bool = False
) -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """A SIMULATION-book MANUAL entry (one per serial, a distinct trigger reference, so a
    distinct ti_ id), its sealed approval and its GateAnswer."""
    # A distinct DATA scenario must not overwrite the cached IOC approval's ti_.
    trigger_ref = f"sim-entry-{serial}-resting" if resting else f"sim-entry-{serial}"
    original = make_intent(book=RiskBook.SIMULATION.value, trigger_ref=trigger_ref)
    intent = TradeIntent.model_validate(
        {
            **original.model_dump(mode="json"),
            "origin": IntentOrigin.MANUAL.value,
            "decision_id": None,
            "authority_ref": None,
            "authority_kind": None,
            "authority_valid_until_utc_ns": None,
            "authority_scope": None,
        }
    )
    verdict = make_verdict(intent_id=intent.intent_id, book=intent.book, venue=intent.venue)
    template = plan_cases.approval()
    if resting:
        template = ApprovedOrderIntent.model_validate(
            template.model_copy(
                update={"time_in_force": TimeInForce.GTC, "approval_hash": UNSEALED}
            ).model_dump()
        ).sealed()
    approved = ApprovedOrderIntent.model_validate(
        template.model_copy(
            update={
                "intent_id": intent.intent_id,
                "book": intent.book,
                "verdict_hash": verdict.verdict_hash,
                "approval_hash": UNSEALED,
            }
        ).model_dump()
    ).sealed()
    assert approved.provenance is not None
    assert approved.provenance.origin is intent.origin
    _APPROVALS[intent.intent_id] = approved
    answer = _ANSWERS[intent.intent_id] = GateAnswer(verdict=verdict, approval=approved)
    return intent, approved, answer


class SimAdmission:
    """Synthetic risk owner: TX1 is the journal reserve of the engine's record."""

    def __init__(self, journal: CrashJournal | SinkLike) -> None:
        self.journal = journal
        self.refusal: RiskCode | None = None
        self.override: dict[str, ApprovedOrderIntent] = {}
        self.admits: list[str] = []

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator["SimAdmitted"]:
        self.admits.append(intent.intent_id)
        approved = None
        if self.refusal is None:
            approved = self.override.get(intent.intent_id) or _APPROVALS[intent.intent_id]
        yield SimAdmitted(self, approved)


@dataclass
class SimAdmitted:
    owner: SimAdmission
    approved: ApprovedOrderIntent | None

    @property
    def approval(self) -> ApprovedOrderIntent | None:
        return self.approved

    @property
    def refusal(self) -> RiskCode | None:
        return self.owner.refusal

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        self.owner.journal.reserve(record)
        return None


@cache
def _spec() -> InstrumentRiskSpec:
    return make_spec()


@cache
def _profile() -> VenueProfile:
    return profile()


@cache
def _entry_price() -> Decimal:
    entry = plan_cases.approval().entry_price
    assert entry is not None
    return entry


_FACTS: dict[str, PlanFacts] = {}


class SimPlans:
    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        assert deadline_ns >= 0
        hashed = approved.approval_hash
        facts = _FACTS.get(hashed)
        if facts is None:
            facts = _FACTS[hashed] = plan_cases.facts(approved)
        assert facts.dispatch_key == key
        return _spec(), facts


class Uncertainty:
    def __init__(self, value: int | None = 100 * NS_PER_MS) -> None:
        self.value = value

    def uncertainty_ns(self) -> int | None:
        return self.value


def sim_venue(clock: ManualClock, *, liquid: bool = True) -> SimExchange:
    """A SimExchange on the plan fixture's instrument; liquid asks fill the IOC entry."""
    p = _profile()
    settings = SimSettings(
        scope=p.capabilities.scope,
        profiles=(p,),
        capital=(
            SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10),
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        closed_client_id_reusable=False,
    )
    venue = SimExchange(settings, clock, FaultScript(()))
    observe(venue, liquid=liquid)
    return venue


def observe(venue: SimExchange, *, liquid: bool, sequence: int = 1) -> None:
    """Liquid: asks at the entry price fill the IOC buy; dry: asks above its limit expire it."""
    entry = _entry_price()
    ask = entry if liquid else entry * D("1.05")
    venue.observe(
        _profile().key,
        frame(
            sequence=sequence,
            now=venue.clock.now_utc_ns(),
            mark=str(entry),
            bids=((str(entry - D(10)), "10"),),
            asks=((str(ask), "10"),),
        ),
    )


def fault(kind: FaultKind) -> FaultScript:
    return FaultScript((Fault(kind, "submit_order", 0, None),))


@dataclass
class SimRig:
    clock: ManualClock
    venue: SimExchange
    sink: SinkLike
    rows: tuple[WriteRow, ...]
    events: Events = field(default_factory=Events)
    crash: Crash = field(default_factory=Crash)
    uncertainty: Uncertainty = field(default_factory=Uncertainty)
    occupancy: Occupancy = field(default_factory=Vacant)
    intake: IntentIntake = field(default_factory=lambda: IntentIntake(AnsweringGate()))
    boots: int = 0
    instances: int = 0
    admission: SimAdmission | None = None
    publisher: Publisher | None = None

    def boot_id(self) -> str:
        """The current KERNEL boot id (the row's tx2_boot_id)."""
        return f"boot-sim-{self.boots}"

    def instance(self) -> str:
        """The current engine instance: its kernel boot and its process serial."""
        return f"{self.boot_id()}#{self.instances}"

    def engine(self, *, reboot: bool = False) -> ExecEngine:
        """A NEW engine instance over the same sink and venue (a restart of core). The kernel
        boot id stays, as after a supervisor restart, unless ``reboot`` (a host reboot)."""
        self.instances += 1
        if reboot or self.boots == 0:
            self.boots += 1
        boot = self.boot_id()
        journal = CrashJournal(self.sink, self.crash, self.events, self.clock, self.instance())
        self.admission = SimAdmission(journal)
        self.publisher = Publisher(self.sink, self.crash)
        return ExecEngine(
            clock=self.clock,
            journal=cast("ExecJournal", journal),
            writes=cast(
                "VenueWrites",
                CrashWrites(self.venue, self.crash, self.events, self.clock, self.instance()),
            ),
            rows=self.rows,
            admission=self.admission,
            plans=SimPlans(),
            uncertainty=self.uncertainty,
            orders=RowOrders(self.sink),
            oms=self.publisher,
            outcomes=self.publisher,
            occupancy=self.occupancy,
            intake=self.intake,
            timing=TIMING,
            boot_id=boot,
        )

    def deadline(self) -> int:
        return self.clock.monotonic_ns() + HANDOFF_NS

    def answer(
        self, intent: TradeIntent, occupancy: OccupiedInstruments | None = None
    ) -> IntakeResult:
        """The service step before a submit: the intake answers the intent (an exact repeat
        replays its answer), over the current ownership facts unless ``occupancy`` is given."""
        facts = self.occupancy.occupied(intent) if occupancy is None else occupancy
        return asyncio.run(self.intake.evaluate(intent, facts))

    def submit(self, engine: ExecEngine, intent: TradeIntent) -> ExecutionReport:
        """The intake answers, then the engine runs the intent with the rig's deadline."""
        self.answer(intent)
        return asyncio.run(engine.submit(intent, deadline_ns=self.deadline()))


def sim_clock() -> ManualClock:
    return ManualClock(NOW, START_MONO)
