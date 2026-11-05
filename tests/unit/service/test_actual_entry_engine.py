"""Actual ExecEngine/intake/risk/native TX1; plans and sender answers are explicit DATA."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.execution.test_engine import (
    DEADLINE,
    START_MONO,
    AnsweringWrites,
    NativePlans,
    Orders,
    Uncertainty,
    native_engine,
    snapshot_of,
)
from tests.unit.execution.test_native_tx1 import counts, dispatch_data, publication
from tests.unit.execution.test_reservations_handoff import HandoffSource, handoff_rig
from trader.execution.engine import ExecStatus
from trader.execution.intake import OccupiedInstruments
from trader.risk.memory_store import (
    EvaluationRequest,
    InvalidCommit,
    LifecycleApplied,
    RecheckRequest,
)
from trader.risk.prepared import EntryCommitted
from trader.risk.reservations import Revoke
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.venue_models import OrderStatus, VenueScope
from trader_domain.venues import venue_of

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.execution.test_reservations_handoff import HandoffRig
    from trader_domain.clock import ManualClock
    from trader_domain.exec_plan import PlanFacts
    from trader_domain.risk_inputs import InstrumentRiskSpec
    from trader_domain.risk_verdict import ApprovedOrderIntent


class InterleavedPlans(NativePlans):
    def __init__(self, risk: HandoffRig, change: str) -> None:
        super().__init__(risk)
        self.change = change
        self.calls = 0
        self.approved: ApprovedOrderIntent | None = None
        self.uncertainty: Uncertainty | None = None

    async def inputs(
        self, approved: ApprovedOrderIntent, key: DispatchKey, *, deadline_ns: int
    ) -> tuple[InstrumentRiskSpec, PlanFacts] | None:
        self.calls += 1
        self.approved = approved
        original = await super().inputs(approved, key, deadline_ns=deadline_ns)
        repository = self.risk.durable.repository
        before = repository._capture_root()
        before_snapshot = repository.read(RiskBook.LIVE)
        assert before_snapshot is not None
        source = cast("HandoffSource", self.risk.engine._source)
        if self.change == "clock":
            await repository.clock_source().probe_once()  # Actual owned publication replaces root.
            assert repository._capture_root() is not before
            after_snapshot = repository.read(RiskBook.LIVE)
            assert after_snapshot is not None
            assert after_snapshot.stamp == before_snapshot.stamp
        elif self.change == "uncertainty":
            assert self.uncertainty is not None
            self.uncertainty.value = None
        elif self.change == "config":
            source.world = replace(
                source.world,
                policy=replace(source.world.policy, gate_codes=(RiskCode.STATE_NOT_RESTORED,)),
            )
        elif self.change == "expiry":
            source.world = replace(
                source.world,
                inputs=source.world.inputs.model_copy(
                    update={"now_utc_ns": approved.valid_until_utc_ns}
                ),
            )
        elif self.change == "financial":
            snapshot = repository.read(RiskBook.LIVE)
            assert snapshot is not None
            assert approved.reservation_id is not None
            changed = repository.apply_lifecycle(
                RiskBook.LIVE,
                snapshot.stamp,
                Revoke(approved.reservation_id, approved.valid_until_utc_ns - 1),
            )
            assert isinstance(changed, LifecycleApplied)
        await asyncio.sleep(0)
        return original


@pytest.mark.parametrize("change", ["stable", "rechecked", "clock"])
def test_actual_engine_dispatches_the_exact_latest_rechecked_receipt_after_planning(
    tmp_path: Path, change: str
) -> None:
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        orders = Orders(risk.runtime.journal, OrderState.SENT)
        writes = AnsweringWrites(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED,
            snapshot_of(orders, OrderStatus.NEW),
        )
        engine, _unused_test_admission = native_engine(risk, writes, orders, intent)
        engine._admission = NativeEntryAdmission(risk.runtime, risk.engine, publication(risk))
        plans = InterleavedPlans(risk, change)
        engine._plans = plans
        repository = risk.durable.repository
        original = repository.lookup(EvaluationRequest(intent))
        assert original is not None
        if change == "rechecked":
            source = cast("HandoffSource", risk.engine._source)
            spec = source.world.inputs.instrument(intent.instrument_key)
            assert spec is not None
            assert spec.onboard_ms is not None
            changed_spec = spec.model_copy(update={"onboard_ms": spec.onboard_ms + 1})
            source.world = replace(
                source.world,
                inputs=source.world.inputs.model_copy(
                    update={
                        "instruments": tuple(
                            changed_spec if item.key == spec.key else item
                            for item in source.world.inputs.instruments
                        )
                    }
                ),
            )
            assert changed_spec.onboard_ms != spec.onboard_ms
            prior = engine._intake.latest(intent)
            assert prior is not None
            checked = asyncio.run(engine._intake.recheck(prior, OccupiedInstruments({})))
            assert checked.answer is not None
            assert checked.answer.approval is not None
            actual = repository.lookup(RecheckRequest(intent, original.records[-1].record_hash))
            assert actual is not None
            assert actual.answer.approval is not None
            assert original.answer.approval is not None
            assert actual.answer.approval.approval_hash != original.answer.approval.approval_hash
        report = asyncio.run(engine.submit(intent, deadline_ns=DEADLINE))
        assert report.status is ExecStatus.RECORDED
        assert report.order_state is OrderState.ACKED
        assert len(writes.calls) == plans.calls == 1
        assert not repository._entry_leases
        successor = repository.lookup(RecheckRequest(intent, original.records[-1].record_hash))
        if change == "rechecked":
            assert successor is not None
            assert successor.answer.approval is not None
            assert original.answer.approval is not None
            assert successor.answer.approval.approval_hash != original.answer.approval.approval_hash
            assert plans.approved is not None
            assert plans.approved.approval_hash == successor.answer.approval.approval_hash
        else:
            assert successor is None  # No speculative/double risk decision was committed.


@pytest.mark.parametrize("change", ["config", "expiry", "financial"])
def test_actual_governing_changes_during_plan_never_dispatch_or_acquire_a_stale_lease(
    tmp_path: Path, change: str
) -> None:
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        orders = Orders(risk.runtime.journal, OrderState.SENT)
        writes = AnsweringWrites(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED,
            snapshot_of(orders, OrderStatus.NEW),
        )
        engine, _unused_test_admission = native_engine(risk, writes, orders, intent)
        engine._admission = NativeEntryAdmission(risk.runtime, risk.engine, publication(risk))
        engine._plans = InterleavedPlans(risk, change)
        native_error: str | None = None
        try:
            report = asyncio.run(engine.submit(intent, deadline_ns=DEADLINE))
        except InvalidCommit as error:
            native_error = str(error)
        else:
            assert report.status is ExecStatus.REFUSED
            assert report.code is RiskCode.CALC_FAILURE
        if native_error is not None:
            assert native_error.startswith("native retained entry ")
        key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        assert risk.runtime.journal.dispatch_state(key) is None
        assert writes.calls == []
        assert not risk.durable.repository._entry_leases


def test_actual_engine_keeps_k3_clock_check_current_after_awaited_plan(tmp_path: Path) -> None:
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        intent = risk.world.intents[0]
        orders = Orders(risk.runtime.journal, OrderState.SENT)
        writes = AnsweringWrites(
            VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue),
            OutcomeClass.ACCEPTED,
            snapshot_of(orders, OrderStatus.NEW),
        )
        engine, _unused_test_admission = native_engine(risk, writes, orders, intent)
        engine._admission = NativeEntryAdmission(risk.runtime, risk.engine, publication(risk))
        plans = InterleavedPlans(risk, "uncertainty")
        plans.uncertainty = cast("Uncertainty", engine._uncertainty)
        engine._plans = plans
        report = asyncio.run(engine.submit(intent, deadline_ns=DEADLINE))
        assert report.status is ExecStatus.REFUSED
        assert report.code is RiskCode.CLOCK_SKEW
        key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
        assert risk.runtime.journal.dispatch_state(key) is None
        assert writes.calls == []
        assert not risk.durable.repository._entry_leases


def test_actual_dispatched_retry_cannot_publish_a_changed_retained_dispatch(tmp_path: Path) -> None:
    with handoff_rig(tmp_path, requested_leverage=1) as risk:
        service = publication(risk)
        intent = risk.world.intents[0]

        async def run() -> None:
            async with risk.engine.prepare_entry(intent) as prepared:
                first = service.commit(prepared, dispatch_data(prepared))
                assert isinstance(first, EntryCommitted)
                assert not first.duplicate
            before = counts(risk)
            snapshot = risk.durable.repository.financial_snapshot()
            async with risk.engine.prepare_entry(intent) as prepared:
                key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
                retained = service.retained(prepared, key)
                assert retained is not None
                changed = replace(retained, horizon_local_ns=retained.horizon_local_ns + 1)
                assert changed.body() != retained.body()
                with pytest.raises(AuditWriteError, match="native FULL entry Store did not commit"):
                    service.commit(prepared, changed)
            assert counts(risk) == before
            assert risk.durable.repository.financial_snapshot() == snapshot
            assert risk.durable.is_durable() is True

        asyncio.run(run())
        assert not risk.durable.repository._entry_leases
