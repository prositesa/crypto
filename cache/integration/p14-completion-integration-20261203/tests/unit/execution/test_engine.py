"""E11 ExecEngine over the actual Store journal and the REAL keyless trade face; fake gate only.

No LIVE authority, network or exchange truth: the gate is a synthetic spy, the risk admission
is a synthetic owner that commits TX1 through the actual DbJournal.reserve, and the OMS ports
are recording spies over the original E2 machine. As in the service, the intake answered the
intent before its submit (a RiskGate spy answering the fixture's own approval); the engine only
rechecks that answer. The face rebuilds every frame with the same
domain builder the engine used for the stored row (PR20 review M1), so a send happens only when
the rebuilt frame hashes equal to the stored gate_request_sha256.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from typing import cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import PIN, GateData, RegistryData
from tests.unit.execution import oms_normal_inputs as oms_inputs
from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.e11_support import AnsweringGate, Vacant
from tests.unit.execution.test_journal_model import make_record
from tests.unit.execution.test_native_tx1 import publication
from tests.unit.execution.test_reservations_handoff import HandoffRig, handoff_rig
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_intent, make_verdict
from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.execution.dispatch import DispatchStage, send_window
from trader.execution.engine import (
    ExecEngine,
    ExecEngineError,
    ExecStatus,
    ExecTiming,
    Occupancy,
    OrderRecords,
    acceptance_bounds,
    request_id,
    stored_horizon_ns,
)
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.oms import OMS, OrderOutcomeTransition, OrderTransition
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.risk.prepared import EntryCommitted, PreparedEntry
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow, OrderRow
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.production_ports import DispatchContextError, StoreDispatchContexts
from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_plan import DispatchPlan, PlanFacts, plan_dispatch
from trader_domain.guard_wire import GateOrigin, WriteRequest, decode, encode
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_ports import GateAnswer
from trader_domain.risk_records import UNSEALED
from trader_domain.risk_reservations import ReservationPhase
from trader_domain.risk_verdict import ApprovedOrderIntent
from trader_domain.venue_models import OrderRequest, VenueOrder, VenueResult, VenueScope
from trader_domain.venue_ports import DispatchToken, VenueWrites
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId, venue_of

TIMING = ExecTiming(
    recv_window_write_ms=3000,
    acceptance_margin_ms=1000,
    gate_write_timeout_ms=6000,
    max_clock_uncertainty_ms=500,
)
BOUNDS = acceptance_bounds(TIMING)
BOOT = "boot-e11-engine"
START_MONO = 11_000_000_000
"""After the synthetic SENT time (10 s) of the original OMS order fixtures."""
DEADLINE = 12_000_000_000
"""The caller's last monotonic handoff time."""


def native() -> tuple[TradeIntent, ApprovedOrderIntent, GateAnswer]:
    """A LIVE-book MANUAL entry, its sealed approval and the RiskGate answer that carries it
    (the face serves the LIVE book only)."""
    original = make_intent(book=RiskBook.LIVE.value)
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
    # The E2 plan fixture's approval (MANUAL provenance), bound to this LIVE intent and its
    # verdict.
    verdict = make_verdict(intent_id=intent.intent_id, book=intent.book, venue=intent.venue)
    template = plan_cases.approval()
    approved = ApprovedOrderIntent.model_validate(
        template.model_copy(
            update={
                "intent_id": intent.intent_id,
                "book": RiskBook.LIVE,
                "verdict_hash": verdict.verdict_hash,
                "approval_hash": UNSEALED,
            }
        ).model_dump()
    ).sealed()
    assert approved.book is RiskBook.LIVE
    assert approved.provenance is not None
    assert approved.provenance.origin is intent.origin
    return intent, approved, GateAnswer(verdict=verdict, approval=approved)


def scope_of(approved: ApprovedOrderIntent) -> VenueScope:
    return VenueScope(book=approved.book, venue_id=venue_of(approved.venue), segment=approved.venue)


class Admission:
    """Synthetic risk owner: TX1 is the actual DbJournal reserve of the engine's record."""

    def __init__(
        self,
        journal: DbJournal,
        approved: ApprovedOrderIntent | None,
        *,
        refusal: RiskCode | None = None,
    ) -> None:
        self.journal = journal
        self.approved = approved
        self.refusal_code = refusal
        self.admits = 0
        self.committed: list[DispatchRecord] = []

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator["Admitted"]:
        assert type(intent) is TradeIntent
        self.admits += 1
        await asyncio.sleep(0)
        yield Admitted(self)


@dataclass
class Admitted:
    owner: Admission

    @property
    def approval(self) -> ApprovedOrderIntent | None:
        return self.owner.approved

    @property
    def refusal(self) -> RiskCode | None:
        return self.owner.refusal_code

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        self.owner.journal.reserve(record)
        self.owner.committed.append(record)
        return None


class Plans:
    def __init__(self) -> None:
        self.calls = 0

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        assert deadline_ns == DEADLINE
        self.calls += 1
        facts = plan_cases.facts(approved)
        assert facts.dispatch_key == key
        return make_spec(), facts


class Uncertainty:
    def __init__(self, value: int | None = 100 * NS_PER_MS) -> None:
        self.value = value

    def uncertainty_ns(self) -> int | None:
        return self.value


class Orders:
    """The current native OrderRecord of a key, built from the stored dispatch facts."""

    def __init__(self, journal: DbJournal, state: OrderState | None) -> None:
        self.journal = journal
        self.state = state

    def order(self, key: DispatchKey) -> OrderRecord | None:
        if self.state is None:
            return None
        row = self.journal.owner.call(
            lambda writer: load_row(writer, DispatchRow, (key_text(key),), self.journal.clock)
        )
        assert row is not None
        record = DispatchRecord.from_body(loads_strict(row.record_json.encode("ascii")))
        assert record.client_id is not None
        assert record.quantity is not None
        return oms_inputs.order(
            self.state,
            quantity=record.quantity,
            client_id=record.client_id,
            scope=record.scope,
            key=record.instrument,
            family=record.family,
        )


class Publisher:
    """Recording OMS ports over the original E2 machine; no Store or financial write."""

    def __init__(self) -> None:
        self.acknowledged: list[OrderEvidence] = []
        self.outcomes: list[OrderEvidence | LocalEvidence] = []

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        assert type(key) is DispatchKey
        self.acknowledged.append(evidence)
        updated, _ = apply_evidence(order, evidence)
        return cast("OrderTransition", SimpleNamespace(order=updated))

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        assert type(key) is DispatchKey
        self.outcomes.append(evidence)
        updated, _ = apply_evidence(order, evidence)
        return cast("OrderOutcomeTransition", SimpleNamespace(order=updated))


class AnsweringWrites:
    """A synthetic VenueWrites that answers one fixed classified outcome (and snapshot)."""

    def __init__(
        self,
        scope: VenueScope,
        outcome: OutcomeClass,
        snapshot: Callable[[OrderRequest], VenueOrder] | None = None,
    ) -> None:
        self._scope = scope
        self.outcome = outcome
        self.snapshot = snapshot
        self.calls: list[OrderRequest] = []

    @property
    def scope(self) -> VenueScope:
        return self._scope

    async def submit_order(
        self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
    ) -> VenueResult[VenueOrder]:
        assert token.key == request.dispatch_key
        assert deadline_ns > 0
        self.calls.append(request)
        return VenueResult(
            ClassifiedWriteOutcome(
                self.outcome, "synthetic:engine_answer", segment=self._scope.segment
            ),
            None if self.snapshot is None else self.snapshot(request),
        )


@dataclass
class Rig:
    runtime: ExecutionStoreRuntime
    clock: ManualClock
    intent: TradeIntent
    approved: ApprovedOrderIntent
    admission: Admission
    plans: Plans
    uncertainty: Uncertainty
    publisher: Publisher
    gate: GateData
    face: BinanceTradeFace
    intake: IntentIntake

    def engine(
        self,
        *,
        writes: VenueWrites | None = None,
        journal: object | None = None,
        order_state: OrderState | None = None,
        occupancy: Occupancy | None = None,
        intake: IntentIntake | None = None,
        orders: OrderRecords | None = None,
    ) -> ExecEngine:
        return ExecEngine(
            clock=self.clock,
            journal=cast("DbJournal", self.runtime.journal if journal is None else journal),
            writes=self.face if writes is None else writes,
            rows=WRITE_TABLE,
            admission=self.admission,
            plans=self.plans,
            uncertainty=self.uncertainty,
            orders=Orders(self.runtime.journal, order_state) if orders is None else orders,
            oms=self.publisher,
            outcomes=self.publisher,
            occupancy=Vacant() if occupancy is None else occupancy,
            intake=self.intake if intake is None else intake,
            timing=TIMING,
            boot_id=BOOT,
        )

    def stored(self) -> DispatchRow | None:
        key = DispatchKey(self.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        return self.runtime.journal.owner.call(
            lambda writer: load_row(writer, DispatchRow, (key_text(key),), self.clock)
        )


@contextmanager
def engine_rig(tmp_path: Path) -> Iterator[Rig]:
    clock = ManualClock(0, START_MONO)
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        intent, approved, answer = native()
        # The service step before the submit: the intake answered this intent.
        intake = IntentIntake(AnsweringGate({intent.intent_id: answer}))
        assert asyncio.run(intake.evaluate(intent, OccupiedInstruments({}))).answer == answer
        scope = scope_of(approved)
        gate = GateData()
        row = row_for(scope.segment, WriteOperation.ORDER_NEW)
        face = compose_trade_face(
            scope,
            clock,
            gate=gate,
            registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
            contexts=StoreDispatchContexts(runtime.journal, boot_id=BOOT, bounds=BOUNDS),
            governor=RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
            ),
        )
        yield Rig(
            runtime,
            clock,
            intent,
            approved,
            Admission(runtime.journal, approved),
            Plans(),
            Uncertainty(),
            Publisher(),
            gate,
            face,
            intake,
        )
    finally:
        runtime.close()


def test_one_bounds_value_makes_the_send_cutoff_exactly_the_handoff_deadline() -> None:
    assert BOUNDS.clock_uncertainty_ns == 500 * NS_PER_MS
    assert BOUNDS.acceptance_margin_ns == 1000 * NS_PER_MS
    assert BOUNDS.gate_timeout_ns == 6000 * NS_PER_MS
    horizon = stored_horizon_ns(DEADLINE, TIMING, BOUNDS)
    # horizon = deadline + gate timeout + recvWindow + uncertainty cap + acceptance margin
    assert horizon == DEADLINE + (6000 + 3000 + 500 + 1000) * NS_PER_MS
    record = replace(
        plan_record(), recv_window_ms=TIMING.recv_window_write_ms, horizon_local_ns=horizon
    )
    assert send_window(record, BOUNDS) == (DEADLINE, DEADLINE + 6000 * NS_PER_MS)


def plan_record() -> DispatchRecord:
    return make_record()


@pytest.mark.parametrize(
    "values",
    [(0, 1000, 6000, 500), (3000, -1, 6000, 500), (3000, 1000, 0, 500), (3000, 1000, 6000, True)],
)
def test_timing_values_are_explicit_native_integers(values: tuple[int, int, int, int]) -> None:
    with pytest.raises(ExecEngineError, match="EXEC_TIMING_REFUSED"):
        ExecTiming(*values)


def test_whole_chain_stores_the_face_frame_and_the_real_face_sends_it_once(
    tmp_path: Path,
) -> None:
    """Stored dispatch row -> TX2 SENT -> StoreDispatchContexts -> REAL face -> gate."""
    with engine_rig(tmp_path) as current:
        report = asyncio.run(current.engine().submit(current.intent, deadline_ns=DEADLINE))
        row = current.stored()
        assert row is not None
        assert row.state == "SENT"
        record = current.admission.committed[0]
        assert row.canonical_request == record.canonical_request.decode("ascii")
        assert record.request_hash == record.gate_request_sha256
        assert record.horizon_local_ns == stored_horizon_ns(DEADLINE, TIMING, BOUNDS)
        assert record.tx2_boot_id == BOOT
        assert len(current.gate.calls) == 1
        # The frame-write deadline is the stored send cutoff (the caller's handoff deadline);
        # only the reply wait runs to the last signing time (cutoff + gate timeout).
        assert current.gate.deadlines == [(DEADLINE, DEADLINE + 6000 * NS_PER_MS)]
        sent = current.gate.calls[0]
        # The face rebuilt exactly the stored frame: same bytes, same SHA-256.
        assert encode(sent) == record.canonical_request
        assert frame_sha256(sent) == record.gate_request_sha256
        assert sent.request_id == request_id(record.key)
        assert sent.params["newClientOrderId"] == record.client_id
        assert sent.envelope is not None
        # The stored frame is the one domain builder's frame of the same native request.
        planned = plan_dispatch(current.approved, make_spec(), plan_cases.facts(current.approved))
        assert isinstance(planned, DispatchPlan)
        rebuilt = build_write_request(
            WriteOperation.ORDER_NEW,
            planned.request,
            endpoint_id=row_for(record.scope.segment, WriteOperation.ORDER_NEW).endpoint_id,
            request_id=request_id(record.key),
            client_id=planned.request.client_id,
            envelope=sent.envelope,
        )
        assert encode(rebuilt) == record.canonical_request
        # The gate answer is no verified state: no OrderRecord, nothing settled here.
        assert report.status is ExecStatus.UNKNOWN_OUTCOME
        assert report.client_id == record.client_id
        assert report.order_state is None


def test_twenty_identical_intents_give_one_dispatch(tmp_path: Path) -> None:
    """The BUY BUY BUY BUY test: 20 concurrent identical intents, one admission, one send."""
    with engine_rig(tmp_path) as current:
        engine = current.engine()

        async def run() -> list[ExecStatus]:
            reports = await asyncio.gather(
                *(engine.submit(current.intent, deadline_ns=DEADLINE) for _ in range(20))
            )
            return [report.status for report in reports]

        statuses = asyncio.run(run())
        assert statuses.count(ExecStatus.UNKNOWN_OUTCOME) == 1
        assert statuses.count(ExecStatus.DUPLICATE) == 19
        assert len(current.gate.calls) == 1
        assert current.admission.admits == 1
        assert len(current.admission.committed) == 1
        assert current.plans.calls == 1
        row = current.stored()
        assert row is not None
        assert (row.state, row.revision) == ("SENT", 2)
        # A later identical intent is still a duplicate: the durable row, not memory, decides.
        again = asyncio.run(current.engine().submit(current.intent, deadline_ns=DEADLINE))
        assert again.status is ExecStatus.DUPLICATE
        assert again.code is RiskCode.DUPLICATE_INTENT
        assert len(current.gate.calls) == 1


def test_handoff_at_the_deadline_is_never_sent_and_publishes_o2(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:
        current.clock.advance_ns(DEADLINE - START_MONO)
        report = asyncio.run(
            current.engine(order_state=OrderState.CREATED).submit(
                current.intent, deadline_ns=DEADLINE
            )
        )
        assert report.status is ExecStatus.NOT_SENT
        assert report.order_state is OrderState.REJECTED
        assert current.gate.calls == []
        assert len(current.publisher.outcomes) == 1
        evidence = current.publisher.outcomes[0]
        assert type(evidence) is LocalEvidence
        assert evidence.action is LocalAction.NOT_SENT
        row = current.stored()
        assert row is not None
        assert row.state == "CREATED"  # the synthetic publisher writes no Store row


def test_refusal_before_tx2_publishes_o2_only_on_the_created_row(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:
        native_scope = scope_of(current.approved)
        foreign = VenueScope(
            book=RiskBook.PAPER, venue_id=native_scope.venue_id, segment=native_scope.segment
        )
        writes = AnsweringWrites(foreign, OutcomeClass.ACCEPTED)
        report = asyncio.run(
            current.engine(
                writes=cast("VenueWrites", writes), order_state=OrderState.CREATED
            ).submit(current.intent, deadline_ns=DEADLINE)
        )
        assert report.status is ExecStatus.NOT_SENT
        assert writes.calls == []
        assert [type(item) for item in current.publisher.outcomes] == [LocalEvidence]
        row = current.stored()
        assert row is not None
        assert row.state == "CREATED"


def test_claim_that_crosses_the_cutoff_leaves_sent_for_recon_without_o2(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:
        journal = current.runtime.journal
        clock = current.clock

        class SlowClaim:
            def claim_sent(self, record: DispatchRecord) -> bool:
                result = journal.claim_sent(record)
                clock.advance_ns(DEADLINE - START_MONO)
                return result

            def dispatch_state(self, key: DispatchKey) -> str | None:
                return journal.dispatch_state(key)

        report = asyncio.run(
            current.engine(journal=SlowClaim(), order_state=OrderState.SENT).submit(
                current.intent, deadline_ns=DEADLINE
            )
        )
        assert report.status is ExecStatus.UNKNOWN_OUTCOME
        assert report.client_id is not None
        assert current.gate.calls == []
        assert current.publisher.outcomes == []
        row = current.stored()
        assert row is not None
        assert row.state == "SENT"


def test_rest_rejection_is_committed_through_the_outcome_publisher(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:
        writes = AnsweringWrites(scope_of(current.approved), OutcomeClass.REJECTED)
        report = asyncio.run(
            current.engine(writes=cast("VenueWrites", writes), order_state=OrderState.SENT).submit(
                current.intent, deadline_ns=DEADLINE
            )
        )
        assert len(writes.calls) == 1
        assert report.status is ExecStatus.RECORDED
        assert report.order_state is OrderState.REJECTED
        assert [type(item) for item in current.publisher.outcomes] == [OrderEvidence]
        assert current.publisher.acknowledged == []


def test_indeterminate_answer_stays_unknown_with_the_cid(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:
        writes = AnsweringWrites(scope_of(current.approved), OutcomeClass.INDETERMINATE)
        report = asyncio.run(
            current.engine(writes=cast("VenueWrites", writes), order_state=OrderState.SENT).submit(
                current.intent, deadline_ns=DEADLINE
            )
        )
        assert report.status is ExecStatus.UNKNOWN_OUTCOME
        assert report.order_state is None
        assert report.client_id == current.admission.committed[0].client_id


@pytest.mark.parametrize("fault", ["risk", "untrusted_clock", "uncertainty_cap"])
def test_refusals_before_tx1_store_and_send_nothing(tmp_path: Path, fault: str) -> None:
    with engine_rig(tmp_path) as current:
        if fault == "risk":
            current.admission.approved = None
            current.admission.refusal_code = RiskCode.LIMIT_LEVERAGE
            expected = RiskCode.LIMIT_LEVERAGE
        elif fault == "untrusted_clock":
            current.uncertainty.value = None
            expected = RiskCode.CLOCK_SKEW
        else:
            current.uncertainty.value = BOUNDS.clock_uncertainty_ns + 1
            expected = RiskCode.CLOCK_SKEW
        report = asyncio.run(current.engine().submit(current.intent, deadline_ns=DEADLINE))
        assert report.status is ExecStatus.REFUSED
        assert report.code is expected
        assert current.stored() is None
        assert current.gate.calls == []
        assert current.admission.committed == []


def test_engine_never_takes_a_non_entry_or_foreign_approval(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:
        engine = current.engine()
        with pytest.raises(ExecEngineError, match="EXEC_ENTRY_INTENT_REQUIRED"):
            asyncio.run(engine.submit(cast("TradeIntent", object()), deadline_ns=DEADLINE))
        other = plan_cases.approval().model_copy(update={"intent_id": "ti_" + "0" * 26})
        current.admission.approved = other
        with pytest.raises(ExecEngineError, match="EXEC_APPROVAL_BINDING_REFUSED"):
            asyncio.run(engine.submit(current.intent, deadline_ns=DEADLINE))
        assert current.stored() is None
        assert current.gate.calls == []


def test_context_reader_and_dispatcher_share_one_send_cutoff(tmp_path: Path) -> None:
    """The face's durable context ends at the dispatcher's send cutoff and carries it as the
    frame-write deadline; a context read at the cutoff is refused."""
    with engine_rig(tmp_path) as current:
        report = asyncio.run(current.engine().submit(current.intent, deadline_ns=DEADLINE))
        assert report.status is ExecStatus.UNKNOWN_OUTCOME
        record = current.admission.committed[0]
        cutoff, latest_sign = send_window(record, BOUNDS)
        assert cutoff == DEADLINE
        source = StoreDispatchContexts(current.runtime.journal, boot_id=BOOT, bounds=BOUNDS)
        current.clock.advance_ns(cutoff - 1 - START_MONO)
        served = asyncio.run(source.context(record.key, deadline_ns=latest_sign))
        assert served is not None
        assert served.send_by_ns == cutoff
        current.clock.advance_ns(1)
        with pytest.raises(DispatchContextError, match="DISPATCH_CONTEXT_STALE_TX2"):
            asyncio.run(source.context(record.key, deadline_ns=latest_sign))
        assert decode(WriteRequest, record.canonical_request).request_id == request_id(record.key)
        assert DispatchStage.CLAIMED_NOT_SENT.value == "CLAIMED_NOT_SENT"


@pytest.mark.parametrize("late", [False, True])
def test_preflight_that_reaches_the_cutoff_never_hands_the_frame_to_the_gate(
    tmp_path: Path, *, late: bool
) -> None:
    """The dispatcher hands off before the cutoff; the face's slow registry read then reaches
    it. The durable context is refused there, so the gate never receives the frame, although
    the reply deadline (cutoff + gate timeout) is still 6 s away. One nanosecond earlier the
    frame leaves with the cutoff as its write deadline."""
    with engine_rig(tmp_path) as current:
        clock = current.clock
        reached = DEADLINE if late else DEADLINE - 1

        class SlowRegistry(RegistryData):
            async def row(self, endpoint_id: str, *, deadline_ns: int) -> RegistryBinding | None:
                binding = await super().row(endpoint_id, deadline_ns=deadline_ns)
                clock.advance_ns(reached - clock.monotonic_ns())
                return binding

        scope = scope_of(current.approved)
        row = row_for(scope.segment, WriteOperation.ORDER_NEW)
        face = compose_trade_face(
            scope,
            clock,
            gate=current.gate,
            registry=RegistryInput(SlowRegistry(RegistryBinding(row, PIN)), PIN),
            contexts=StoreDispatchContexts(current.runtime.journal, boot_id=BOOT, bounds=BOUNDS),
            governor=RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, clock, WeightBudget
            ),
        )
        report = asyncio.run(
            current.engine(writes=face).submit(current.intent, deadline_ns=DEADLINE)
        )
        stored = current.stored()
        assert stored is not None
        assert stored.state == "SENT"
        assert report.status is ExecStatus.UNKNOWN_OUTCOME
        if late:
            assert current.gate.calls == []
        else:
            assert current.gate.deadlines == [(DEADLINE, DEADLINE + 6000 * NS_PER_MS)]


def snapshot_of(orders: Orders, status: OrderStatus) -> Callable[[OrderRequest], VenueOrder]:
    """The venue snapshot of the stored order, as the gate's REST answer would carry it."""

    def build(request: OrderRequest) -> VenueOrder:
        own = orders.order(request.dispatch_key)
        assert own is not None
        return oms_inputs.snapshot(own, status)

    return build


def test_rest_ack_with_a_new_snapshot_is_committed_by_the_oms_not_the_outcome_publisher(
    tmp_path: Path,
) -> None:
    with engine_rig(tmp_path) as current:
        orders = Orders(current.runtime.journal, OrderState.SENT)
        writes = AnsweringWrites(
            scope_of(current.approved), OutcomeClass.ACCEPTED, snapshot_of(orders, OrderStatus.NEW)
        )
        report = asyncio.run(
            current.engine(writes=cast("VenueWrites", writes), order_state=OrderState.SENT).submit(
                current.intent, deadline_ns=DEADLINE
            )
        )
        assert len(writes.calls) == 1
        assert report.status is ExecStatus.RECORDED
        assert report.order_state is OrderState.ACKED
        assert report.client_id == current.admission.committed[0].client_id
        assert current.publisher.outcomes == []
        assert len(current.publisher.acknowledged) == 1
        evidence = current.publisher.acknowledged[0]
        assert evidence.source is EvidenceSource.REST
        assert evidence.result is not None
        assert evidence.result.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert type(evidence.result.snapshot) is VenueOrder
        assert evidence.client_id == report.client_id


def test_ack_that_carries_e2_effects_is_never_acknowledged_and_stays_unknown(
    tmp_path: Path,
) -> None:
    """ACKED with obligations (here ADOPT/TWO_STABLE_READS of an UNKNOWN order) is no plain
    acknowledgement: neither the OMS nor the outcome publisher runs; reconciliation settles it."""
    with engine_rig(tmp_path) as current:
        orders = Orders(current.runtime.journal, OrderState.UNKNOWN)
        writes = AnsweringWrites(
            scope_of(current.approved), OutcomeClass.ACCEPTED, snapshot_of(orders, OrderStatus.NEW)
        )
        report = asyncio.run(
            current.engine(
                writes=cast("VenueWrites", writes), order_state=OrderState.UNKNOWN
            ).submit(current.intent, deadline_ns=DEADLINE)
        )
        assert len(writes.calls) == 1
        assert report.status is ExecStatus.UNKNOWN_OUTCOME
        assert report.order_state is None
        assert current.publisher.acknowledged == []
        assert current.publisher.outcomes == []


def test_whole_chain_answer_of_the_real_face_reaches_the_outcome_publisher(
    tmp_path: Path,
) -> None:
    """The REAL face's classified answer (the gate's categorical refusal: nothing was signed)
    reaches outcome handling, and the E2 machine settles it REJECTED through the publisher."""
    with engine_rig(tmp_path) as current:
        report = asyncio.run(
            current.engine(order_state=OrderState.SENT).submit(current.intent, deadline_ns=DEADLINE)
        )
        assert len(current.gate.calls) == 1
        assert report.status is ExecStatus.RECORDED
        assert report.order_state is OrderState.REJECTED
        assert current.publisher.acknowledged == []
        assert len(current.publisher.outcomes) == 1
        evidence = current.publisher.outcomes[0]
        assert type(evidence) is OrderEvidence
        assert evidence.source is EvidenceSource.REST
        assert evidence.result is not None
        assert evidence.result.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert evidence.result.snapshot is None


class NativeAdmission:
    """The actual RiskEngine's prepared entry; TX1 is the actual NativeEntryPublication."""

    def __init__(self, risk: HandoffRig) -> None:
        self.risk = risk
        self.entry = publication(risk)
        self.committed: list[DispatchRecord] = []

    @asynccontextmanager
    async def admit(self, intent: TradeIntent) -> AsyncIterator["NativeAdmitted"]:
        async with self.risk.engine.prepare_entry(intent) as prepared:
            yield NativeAdmitted(self, prepared)


@dataclass
class NativeAdmitted:
    owner: NativeAdmission
    prepared: PreparedEntry

    @property
    def approval(self) -> ApprovedOrderIntent | None:
        return self.prepared.answer.approval

    @property
    def refusal(self) -> RiskCode | None:
        return None

    def commit(self, record: DispatchRecord) -> RiskCode | None:
        result = self.owner.entry.commit(self.prepared, record)
        assert isinstance(result, EntryCommitted)
        self.owner.committed.append(record)
        return None


class NativePlans:
    """The world's own instrument spec and the E2 plan fixture's market facts."""

    def __init__(self, risk: HandoffRig) -> None:
        self.risk = risk

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        assert deadline_ns >= START_MONO
        spec = next(item for item in self.risk.world.inputs.instruments if item.key == approved.key)
        facts = plan_cases.facts(approved)
        assert facts.dispatch_key == key
        return spec, facts


def native_engine(
    risk: HandoffRig, writes: AnsweringWrites, orders: Orders, intent: TradeIntent
) -> tuple[ExecEngine, NativeAdmission]:
    """The ExecEngine over the actual risk TX1, OMS and native publication of ONE Store; the
    real RiskEngine answered ``intent`` through the intake first, as the service does."""
    journal = risk.runtime.journal
    intake = IntentIntake(risk.engine)
    answered = asyncio.run(intake.evaluate(intent, OccupiedInstruments({})))
    assert answered.answer is not None
    assert answered.answer.approval is not None
    oms = OMS(journal)
    admission = NativeAdmission(risk)
    engine = ExecEngine(
        clock=journal.clock,
        journal=journal,
        writes=cast("VenueWrites", writes),
        rows=WRITE_TABLE,
        admission=admission,
        plans=NativePlans(risk),
        uncertainty=Uncertainty(),
        orders=orders,
        oms=oms,
        outcomes=NativeOmsPublication(oms, risk.durable),
        occupancy=Vacant(),
        intake=intake,
        timing=TIMING,
        boot_id=BOOT,
    )
    return engine, admission


NATIVE_CASES: dict[str, tuple[ExecStatus, OrderState, str, str, bool, str]] = {
    # case: report status, committed order state, order row, dispatch row, released, outbox
    "ack": (ExecStatus.RECORDED, OrderState.ACKED, "ACKED", "SENT", False, "ORDER_SUBMITTED"),
    "rejected": (
        ExecStatus.RECORDED,
        OrderState.REJECTED,
        "REJECTED",
        "OUTCOME",
        True,
        "ORDER_REJECTED",
    ),
    "never_sent": (
        ExecStatus.NOT_SENT,
        OrderState.REJECTED,
        "REJECTED",
        "NOT_SENT",
        True,
        "ORDER_REJECTED",
    ),
}


@pytest.mark.parametrize("case", sorted(NATIVE_CASES))
def test_engine_commits_through_the_real_oms_and_native_publication_on_one_store(
    tmp_path: Path, case: str
) -> None:
    """Real RiskEngine TX1 -> ExecEngine -> real OMS.acknowledge / NativeOmsPublication.outcome
    on the SAME Store: the ACK commit keeps the reservation; a REST rejection and the never-sent
    O2 release it, each through the actual financial publication (P5 E11 item 2)."""
    status, state, order_row, dispatch_row, released, kind = NATIVE_CASES[case]
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        clock = cast("ManualClock", journal.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)  # monotonic only: the world's exchange time is unchanged
        intent = risk.world.intents[0]
        orders = Orders(journal, OrderState.CREATED if case == "never_sent" else OrderState.SENT)
        writes = AnsweringWrites(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED if case == "ack" else OutcomeClass.REJECTED,
            snapshot_of(orders, OrderStatus.NEW) if case == "ack" else None,
        )
        engine, admission = native_engine(risk, writes, orders, intent)
        deadline = START_MONO if case == "never_sent" else DEADLINE
        report = asyncio.run(engine.submit(intent, deadline_ns=deadline))
        record = admission.committed[0]
        cid = record.client_id
        assert cid is not None
        assert record.quantity is not None
        stored = journal.owner.call(lambda writer: load_row(writer, OrderRow, (cid,), clock))
        dispatched = journal.owner.call(
            lambda writer: load_row(writer, DispatchRow, (key_text(record.key),), clock)
        )
        financial = risk.durable.repository.read(RiskBook.LIVE)
        assert stored is not None
        assert dispatched is not None
        assert financial is not None
        item = financial.ledger.items[0]
        assert len(writes.calls) == (0 if case == "never_sent" else 1)
        assert (report.status, report.order_state, report.client_id) == (status, state, cid)
        assert (stored.state, dispatched.state) == (order_row, dispatch_row)
        assert (item.phase is ReservationPhase.RELEASED) is released
        assert item.retained_units == (0 if released else Fraction(record.quantity))
        assert risk.runtime.outbox.read(after=0, limit=500)[-1].kind == kind
        if case == "never_sent":
            assert dispatched.sent_utc_ns is None


@pytest.mark.parametrize("case", ["ack", "rejected", "never_sent"])
def test_actual_engine_async_settlement_keeps_timer_live_and_commits_before_reporting(  # noqa: PLR0915 -- One complete native dispatch/settlement/cleanup witness.
    tmp_path: Path, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415 -- Scoped new composition fixture.
    from trader.sys.service.entry_admission import NativeEntryAdmission  # noqa: PLC0415
    from trader.sys.service.oms_runtime import AsyncOmsRuntime  # noqa: PLC0415

    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    status, state, order_row, dispatch_row, released, kind = NATIVE_CASES[case]
    entered, release = Event(), Event()
    waiting: list[asyncio.Future[None]] = []
    with handoff_rig(directory, requested_leverage=1) as risk:
        journal = risk.runtime.journal
        clock = cast("ManualClock", journal.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        orders = Orders(journal, OrderState.CREATED if case == "never_sent" else OrderState.SENT)

        def block(_writer: object) -> None:
            entered.set()
            assert release.wait(3)

        class HeldAnswer(AnsweringWrites):
            async def submit_order(
                self, token: DispatchToken, request: OrderRequest, *, deadline_ns: int
            ) -> VenueResult[VenueOrder]:
                answer = await super().submit_order(token, request, deadline_ns=deadline_ns)
                waiting.append(
                    asyncio.get_running_loop().run_in_executor(None, journal.owner.call, block)
                )
                assert await asyncio.to_thread(entered.wait, 3)
                return answer

        writes = HeldAnswer(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED if case == "ack" else OutcomeClass.REJECTED,
            snapshot_of(orders, OrderStatus.NEW) if case == "ack" else None,
        )
        engine, _old_fixture_admission = native_engine(risk, writes, orders, intent)
        engine._admission = NativeEntryAdmission(risk.runtime, risk.engine, publication(risk))
        observed_leases: list[bool] = []

        async def run() -> None:
            owner = AsyncOmsRuntime(config, risk.runtime, risk.durable)
            submitting: asyncio.Task[object] | None = None
            closing: asyncio.Task[None] | None = None
            try:
                await owner.start()
                native = owner.native_composition()
                engine._oms, engine._outcomes = native._oms, native._publication
                read_order = owner._read_order

                def observe(key: DispatchKey) -> OrderRecord | None:
                    observed_leases.append(bool(risk.durable.repository._entry_leases))
                    return read_order(key)

                monkeypatch.setattr(owner, "_read_order", observe)
                # Old-source causal composition uses its original public sync Engine route;
                # no missing new API is an expected failure. Every result oracle is identical.
                if getattr(engine, "bind_async_settlement", None) is not None:
                    owner.bind_engine(engine)
                deadline = START_MONO if case == "never_sent" else DEADLINE
                task = asyncio.create_task(engine.submit(intent, deadline_ns=deadline))
                submitting = cast("asyncio.Task[object]", task)
                if case != "never_sent":
                    assert await asyncio.to_thread(entered.wait, 3)
                    assert not task.done()
                    progress = []
                    for tick in range(5):
                        await asyncio.sleep(0)
                        progress.append(tick)
                    assert progress == list(range(5))
                    assert not task.done()
                    closing = asyncio.create_task(owner.reap())
                    await asyncio.sleep(0)
                    assert not closing.done()
                    before_reap = owner.physical_reaped
                    assert not before_reap
                    assert not risk.runtime._closed
                    release.set()
                report = await task
                if closing is not None:
                    await closing
                assert (report.status, report.order_state) == (status, state)
                assert observed_leases
                assert not any(observed_leases)
            finally:
                release.set()
                if submitting is not None:
                    await asyncio.gather(submitting, return_exceptions=True)
                await asyncio.gather(*waiting)
                await owner.reap()
                assert owner.physical_reaped

        asyncio.run(run())
        key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        record = journal.record(key)
        assert record is not None
        assert record.client_id is not None
        stored = journal.owner.call(
            lambda writer: load_row(writer, OrderRow, (record.client_id,), clock)
        )
        dispatched = journal.owner.call(
            lambda writer: load_row(writer, DispatchRow, (key_text(key),), clock)
        )
        financial = risk.durable.repository.read(RiskBook.LIVE)
        assert stored is not None
        assert dispatched is not None
        assert financial is not None
        assert (stored.state, dispatched.state) == (order_row, dispatch_row)
        assert (financial.ledger.items[0].phase is ReservationPhase.RELEASED) is released
        assert risk.runtime.outbox.read(after=0, limit=500)[-1].kind == kind
        assert len(writes.calls) == (0 if case == "never_sent" else 1)


def test_native_machine_submit_retains_actual_read_and_financial_work_until_physical_reap(  # noqa: PLR0915 -- One whole public-Engine native callback/cleanup witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415 -- New actual composition fixture only.
    from tests.unit.service.test_order_records import compose_records, snapshot  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415

    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    entered, release = Event(), Event()
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:
            async with compose_records(config, risk) as current:
                original = current.records._machine._read_owned

                def hold_after_native_read(token: object, key: DispatchKey) -> OrderRecord:
                    returned = original(token, key)
                    entered.set()
                    assert release.wait(3)
                    return returned

                with monkeypatch.context() as fault:
                    fault.setattr(current.records._machine, "_read_owned", hold_after_native_read)
                    task = asyncio.create_task(
                        current.engine.submit(risk.world.intents[0], deadline_ns=DEADLINE)
                    )
                    closing: asyncio.Task[None] | None = None
                    try:
                        assert await asyncio.to_thread(entered.wait, 3)
                        before = await asyncio.to_thread(snapshot, current)
                        assert before.stage == "CLAIMED"
                        assert before.claim_mono_ns == START_MONO
                        assert before.signed_ts_ms is None
                        assert not task.done()
                        progress = []
                        for tick in range(5):
                            await asyncio.sleep(  # guard-ok: 5 turns; worker held
                                0
                            )
                            progress.append(tick)
                        assert progress == list(range(5))
                        assert not task.done()
                        assert not risk.durable.repository._entry_leases
                        closing = asyncio.create_task(current.owner.reap())
                        await asyncio.sleep(0)
                        assert not closing.done()
                        before_reap = current.owner.physical_reaped
                        assert not before_reap
                        assert not risk.runtime._closed
                        release.set()
                        report = await task
                        assert report.status is ExecStatus.RECORDED
                        assert report.order_state is OrderState.REJECTED
                        await closing
                        assert current.owner.physical_reaped
                        assert not risk.runtime._closed
                        after = await asyncio.to_thread(snapshot, current)
                        assert after.stage == "SETTLED"
                        assert after.signed_ts_ms is None
                        assert after.current_json != before.current_json
                        financial = risk.durable.repository.read(RiskBook.LIVE)
                        assert financial is not None
                        assert financial.ledger.items[0].phase is ReservationPhase.RELEASED
                    finally:
                        release.set()
                        await asyncio.gather(task, return_exceptions=True)
                        if closing is not None:
                            await closing

        asyncio.run(run())


@pytest.mark.parametrize("late", [False, True])
def test_native_claim_full_history_stays_off_loop_and_late_commit_never_hands_off(  # noqa: PLR0915 -- Whole actual callback/timeout/reap witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, late: bool
) -> None:
    from tests.unit.service.test_app import settings_at  # noqa: PLC0415
    from tests.unit.service.test_order_records import compose_records  # noqa: PLC0415
    from tests.unit.store.test_order_machine import native_machine_risk  # noqa: PLC0415
    from trader.store.connection import WriterConnection  # noqa: PLC0415
    from trader.store.repos.models import OrderMachineRow  # noqa: PLC0415

    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    entered, release = Event(), Event()
    with native_machine_risk(
        directory,
        requested_leverage=1,
        journal_timeout_ms=500 if late else FUNCTIONAL_JOURNAL_WAIT_MS,
    ) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:  # noqa: PLR0915 -- Keep actual ownership/cleanup barriers in one scope.
            async with compose_records(config, risk) as current:
                original = current.records._machine._stored_history

                def hold_verified_history(
                    writer: WriterConnection, key: DispatchKey
                ) -> tuple[OrderMachineRow, OrderRecord, OrderRecord]:
                    result = original(writer, key)
                    if current.owner._claims.uncollected:
                        entered.set()
                        assert release.wait(3)
                    return result

                with monkeypatch.context() as fault:
                    fault.setattr(
                        current.records._machine, "_stored_history", hold_verified_history
                    )
                    task = asyncio.create_task(
                        current.engine.submit(risk.world.intents[0], deadline_ns=DEADLINE)
                    )
                    closing: asyncio.Task[None] | None = None
                    try:
                        assert await asyncio.to_thread(entered.wait, 3)
                        progress = []
                        for tick in range(5):
                            await asyncio.sleep(  # guard-ok: 5 turns; worker held
                                0
                            )
                            progress.append(tick)
                        assert progress == list(range(5))
                        assert not task.done()
                        assert current.owner._claims.pending
                        assert not risk.runtime._closed
                        if late:
                            report = await task
                            assert report.status is ExecStatus.UNKNOWN_OUTCOME
                            assert current.owner._claims.pending
                            assert current.records._data._reply is None
                            closing = asyncio.create_task(current.owner.reap())
                            await asyncio.sleep(0)
                            assert not closing.done()
                            assert not risk.runtime._closed
                        release.set()
                        if not late:
                            report = await task
                            assert report.status is ExecStatus.RECORDED
                            assert report.order_state is OrderState.REJECTED
                        if closing is not None:
                            await closing
                        row = await asyncio.to_thread(
                            risk.runtime.journal.owner.call,
                            lambda writer: load_row(
                                writer, OrderMachineRow, (key_text(current.key),), clock
                            ),
                        )
                        assert row is not None
                        assert row.claim_mono_ns == START_MONO
                        assert row.signed_ts_ms is None
                        assert row.stage == ("CLAIMED" if late else "SETTLED")
                        if late:
                            assert current.records._data._reply is None
                            assert current.owner.physical_reaped
                            assert not risk.runtime._closed
                    finally:
                        release.set()
                        await asyncio.gather(task, return_exceptions=True)
                        if closing is not None:
                            await closing

        asyncio.run(run())


@pytest.mark.parametrize("fault", ["none", "changed", "raises"])
def test_final_plan_observer_sees_actual_shaped_request_and_never_commits(
    tmp_path: Path, fault: str
) -> None:
    """Observation DATA only; the original Engine still owns every admission/write door."""
    with engine_rig(tmp_path) as current:
        captured: list[tuple[InstrumentRiskSpec, PlanFacts]] = []
        observed: list[tuple[ExecEngine, OrderRequest, DispatchRecord]] = []
        failure = RuntimeError("DECLARED_PLAN_OBSERVER_FAILURE")

        class ObservedPlans(Plans):
            async def inputs(
                self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
            ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
                result = await super().inputs(approved, key, deadline_ns=deadline_ns)
                assert result is not None
                captured.append(result)
                return result

            def retain_dispatch(
                self,
                engine: ExecEngine,
                approved: ApprovedOrderIntent,
                spec: InstrumentRiskSpec,
                facts: PlanFacts,
                request: OrderRequest,
                record: DispatchRecord,
            ) -> None:
                assert approved is current.approved
                assert spec is captured[0][0]
                assert facts is captured[0][1]
                assert engine._plans is self
                wire = decode(WriteRequest, record.canonical_request)
                assert record.request_hash == frame_sha256(wire)
                assert wire.envelope == request.envelope
                assert wire.client_id == request.client_id == record.client_id
                assert record.quantity == request.quantity
                observed.append((engine, request, record))
                if fault == "raises":
                    raise failure

        plans = ObservedPlans()
        current.plans = plans
        engine = current.engine()
        key = DispatchKey(current.intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)

        async def shape(
            request: OrderRequest,
            spec: InstrumentRiskSpec,
            facts: PlanFacts,
        ) -> tuple[OrderRequest, tuple[()]]:
            assert spec is captured[0][0]
            assert facts is captured[0][1]
            await asyncio.sleep(0)
            if fault == "changed":
                engine._plans = Plans()
            return request, ()

        async def run() -> None:
            if fault == "changed":
                with pytest.raises(ExecEngineError, match="PLAN_OWNER_CHANGED"):
                    await engine._stored(GateOrigin.MANUAL, current.approved, key, DEADLINE, shape)
                assert observed == []
            elif fault == "raises":
                with pytest.raises(RuntimeError) as caught:
                    await engine._stored(GateOrigin.MANUAL, current.approved, key, DEADLINE, shape)
                assert caught.value is failure
                assert len(observed) == 1
            else:
                result = await engine._stored(
                    GateOrigin.MANUAL, current.approved, key, DEADLINE, shape
                )
                assert not isinstance(result, RiskCode)
                assert observed == [(engine, result.request, result.record)]
                assert observed[0][1] is result.request
                assert observed[0][2] is result.record

        asyncio.run(run())
        assert current.stored() is None
        assert current.admission.committed == []
        assert current.gate.calls == []


def test_scoped_recovery_filter_precedes_original_primary_outcome_and_release(
    tmp_path: Path,
) -> None:
    """DATA scope port over the real journal; no native actor/financial authority proof."""
    from trader.execution.engine import AdmittedEntry  # noqa: PLC0415

    class ForeignLane(Orders):
        def __init__(self, journal: DbJournal) -> None:
            super().__init__(journal, OrderState.CREATED)
            self.seen: list[tuple[ExecEngine, DispatchRecord]] = []
            self.lifetime: list[str] = []

        def begin_recovery(self, engine: ExecEngine) -> None:
            assert engine._orders is self
            self.lifetime.append("begin")

        def end_recovery(self, engine: ExecEngine) -> None:
            assert engine._orders is self
            self.lifetime.append("end")

        def owns_recovery(self, engine: ExecEngine, record: DispatchRecord) -> bool:
            self.seen.append((engine, record))
            return False

        def commit(self, admitted: AdmittedEntry, record: DispatchRecord) -> RiskCode | None:
            del admitted, record
            raise AssertionError("recovery must not commit")

        async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
            del record, deadline_ns
            raise AssertionError("recovery must not claim")

    with engine_rig(tmp_path) as current:
        journal = current.runtime.journal
        record = make_record()
        journal.reserve(record)
        port = ForeignLane(journal)
        engine = current.engine(orders=port)
        engine.bind_order_machine(port)
        before = journal.record(record.key)
        assert asyncio.run(engine.resume()) == ()
        assert port.seen == [(engine, record)]
        assert port.lifetime == ["begin", "end"]
        assert journal.record(record.key) == before
        assert journal.dispatch_state(record.key) == "CREATED"
        assert current.publisher.acknowledged == []
        assert current.publisher.outcomes == []
        assert current.gate.calls == []
