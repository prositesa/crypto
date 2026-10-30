"""E11 ExecEngine over the actual Store journal and the REAL keyless trade face; fake gate only.

No LIVE authority, network or exchange truth: the gate is a synthetic spy, the risk admission
is a synthetic owner that commits TX1 through the actual DbJournal.reserve, and the OMS ports
are recording spies over the original E2 machine. The face rebuilds every frame with the same
domain builder the engine used for the stored row (PR20 review M1), so a send happens only when
the rebuilt frame hashes equal to the stored gate_request_sha256.
"""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from tests.unit.adapters.binance.test_trade_face import PIN, GateData, RegistryData
from tests.unit.execution import oms_normal_inputs as oms_inputs
from tests.unit.execution import test_plan as plan_cases
from tests.unit.execution.test_journal_model import make_record
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.support import make_intent
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.adapters.binance.trade_face import BinanceTradeFace, RegistryBinding, RegistryInput
from trader.execution.dispatch import DispatchStage, send_window
from trader.execution.engine import (
    ExecEngine,
    ExecEngineError,
    ExecStatus,
    ExecTiming,
    acceptance_bounds,
    request_id,
    stored_horizon_ns,
)
from trader.execution.oms import OrderOutcomeTransition, OrderTransition
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal, key_text
from trader.store.repos.base import load_row
from trader.store.repos.models import DispatchRow
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.production_ports import DispatchContextError, StoreDispatchContexts
from trader_domain.binance_write import build_write_request, frame_sha256
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.exec_plan import DispatchPlan, PlanFacts, plan_dispatch
from trader_domain.guard_wire import WriteRequest, decode, encode
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import IntentOrigin, RiskBook, TradeIntent
from trader_domain.risk_records import UNSEALED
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


def native() -> tuple[TradeIntent, ApprovedOrderIntent]:
    """A LIVE-book MANUAL entry and its sealed approval (the face serves the LIVE book only)."""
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
    # The E2 plan fixture's approval (MANUAL provenance), bound to this LIVE intent.
    template = plan_cases.approval()
    approved = ApprovedOrderIntent.model_validate(
        template.model_copy(
            update={
                "intent_id": intent.intent_id,
                "book": RiskBook.LIVE,
                "approval_hash": UNSEALED,
            }
        ).model_dump()
    ).sealed()
    assert approved.book is RiskBook.LIVE
    assert approved.provenance is not None
    assert approved.provenance.origin is intent.origin
    return intent, approved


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

    def engine(
        self,
        *,
        writes: VenueWrites | None = None,
        journal: object | None = None,
        order_state: OrderState | None = None,
    ) -> ExecEngine:
        return ExecEngine(
            clock=self.clock,
            journal=cast("DbJournal", self.runtime.journal if journal is None else journal),
            writes=self.face if writes is None else writes,
            rows=WRITE_TABLE,
            admission=self.admission,
            plans=self.plans,
            uncertainty=self.uncertainty,
            orders=Orders(self.runtime.journal, order_state),
            oms=self.publisher,
            outcomes=self.publisher,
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
    runtime = ExecutionStoreRuntime(clock, journal_timeout_ms=500)
    try:
        runtime.open_writer(
            core_database_settings(tmp_path, busy_timeout_ms=500), wait_for_dead_holder=True
        )
        intent, approved = native()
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
