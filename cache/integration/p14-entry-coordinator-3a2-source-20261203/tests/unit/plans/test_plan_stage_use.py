"""Optional stage-use DATA follows actual FIRE; unit ports are not native acceptance."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.plans.test_book import (
    AuthorityReader,
    PreviewRisk,
    RecordingJournal,
    ResourceReader,
)
from tests.unit.plans.test_plan_intent import NOW_NS, STRATEGY_ID, execution_record, intent_case
from tests.unit.plans.test_trigger import (
    DEADLINE_NS,
    EVENT_AT_MS,
    RecordingExecutor,
    healthy_events,
)
from trader.plans.book import PlanBook, PlanBookLimits
from trader.plans.trigger import TriggerEngine
from trader_domain.canonical_json import canonical_bytes
from trader_domain.plan_eval import (
    AdaptCell,
    CellState,
    CostFacts,
    CoverageFacts,
    Decision,
    DecisionKind,
    Evaluation,
    LastTrade,
    PlanContext,
    PlanState,
    PlanStatus,
)
from trader_domain.plan_fire import ORIGIN_V1, ORIGIN_V3, split_plan_origin
from trader_domain.plan_intent import PlanIntentInputs
from trader_domain.plan_records import (
    ExecutionPlanRecord,
    ExecutionPlanRequest,
    ExecutionPlanStatus,
    PendingPlanFire,
    PlanTransition,
)
from trader_domain.plan_stage_use import (
    FireUseContext,
    PlanStageUse,
    capture_plan_stage_use,
)
from trader_domain.plan_vocab import PlanOrigin
from trader_domain.promo_stage import Stage
from trader_domain.promotion_mode import StageUseSnapshot

if TYPE_CHECKING:
    from trader_domain.plan_eval import TriggerEvent
    from trader_domain.promotion_mode import StageUseView
    from trader_domain.risk_ports import RiskGate


class SnapshotReader:
    """Explicit immutable publication DATA; this fixture asserts no Core source authority."""

    def __init__(self, value: StageUseSnapshot | None) -> None:
        self.value = value
        self.calls: list[str] = []

    def capture(self, version_id: str) -> StageUseSnapshot | None:
        self.calls.append(version_id)
        return self.value


def snapshot(*, version_id: str = STRATEGY_ID, niche_id: str = "unit.stage") -> StageUseSnapshot:
    return StageUseSnapshot(
        version_id=version_id,
        niche_id=niche_id,
        stage=Stage.PAPER,
        stage_entered_ns=NOW_NS - 100,
        revision=2,
        current_niche_revision=3,
        original_audit_sequence=4,
        payload_sha256="a" * 64,
        prm_record_id="prm_" + "0" * 26,
        observed_utc_ns=NOW_NS - 1,
    )


@dataclass
class StageCase:
    book: PlanBook
    journal: RecordingJournal
    request: ExecutionPlanRequest
    inputs: PlanIntentInputs
    risk: PreviewRisk


def stage_case(
    view: StageUseView | None,
    *,
    journal: RecordingJournal | None = None,
    origin: PlanOrigin = PlanOrigin.RULE,
) -> StageCase:
    plan, authority, inputs, ids = intent_case(origin=origin)
    journal = RecordingJournal() if journal is None else journal
    risk = PreviewRisk()
    request = ExecutionPlanRequest(
        plan=plan.spec,
        template=inputs.template,
        ids=ids,
        family="CRYPTO",
        cluster="L1",
        adapt_set_id=inputs.adapt_set_id,
    )
    book = PlanBook(
        journal=journal,
        authorities=AuthorityReader(authority),
        risk=cast("RiskGate", risk),
        resources=ResourceReader(),
        limits=PlanBookLimits(max_records=20, max_live=5, max_per_symbol=2, max_per_lineage=5),
        current_utc_ns=lambda: NOW_NS,
        stage_use_view=view,
    )
    return StageCase(book, journal, request, inputs, risk)


async def prepare_fire(case: StageCase) -> PendingPlanFire:
    record = await case.book.admit(case.request, inputs=case.inputs)
    await case.book.arm(record.plan_id, now_utc_ns=NOW_NS)
    fire = Decision(
        11,
        record.plan_id,
        DecisionKind.FIRE,
        rv=record.request.plan.rv,
        adapt_set_id=case.inputs.adapt_set_id,
    )
    evaluation = Evaluation(PlanState(status=PlanStatus.FIRED, entries=1), (fire,))
    prepared = await case.book.evaluated(record.plan_id, evaluation, inputs=case.inputs)
    assert isinstance(prepared, PendingPlanFire)
    return prepared


async def confirm_and_close(case: StageCase, pending: PendingPlanFire) -> None:
    case.journal.commit_batch(pending)
    assert await case.book.reconcile_fire(pending) is not None
    await case.book.close()


def test_stage_use_actual_evaluator_cross_captures_only_the_single_fire() -> None:
    async def scenario() -> None:
        view = SnapshotReader(snapshot())
        case = stage_case(view, origin=PlanOrigin.BRAIN_PLAN)
        context = PlanContext(
            cell=AdaptCell(CellState.ON, case.inputs.adapt_set_id),
            cost=CostFacts(Decimal("0.02"), Decimal("0.001"), Decimal("0.05")),
            coverage=CoverageFacts((), frozenset({"lin_test"}), "CRYPTO", "L1"),
        )

        def event_inputs(_record: ExecutionPlanRecord, event: TriggerEvent) -> PlanIntentInputs:
            observed = event.exch_ms if event.receipt_ms is None else event.receipt_ms
            return PlanIntentInputs(
                template=case.inputs.template,
                now_utc_ns=observed * 1_000_000,
                fire_ref_price=case.inputs.fire_ref_price,
                adapt_set_id=case.inputs.adapt_set_id,
                authority_margin_ns=case.inputs.authority_margin_ns,
            )

        executor = RecordingExecutor(case.journal)
        engine = TriggerEngine(
            book=case.book,
            executor=executor,
            context=lambda _record: context,
            inputs=event_inputs,
            current_utc_ns=lambda: NOW_NS,
        )
        try:
            record = await case.book.admit(case.request, inputs=case.inputs)
            await case.book.arm(record.plan_id, now_utc_ns=NOW_NS)
            assert view.calls == []  # Admission DRY_RUN does not capture a prospective FIRE.
            for event in healthy_events():
                assert await engine.process(event, deadline_ns=DEADLINE_NS) == ()
            below = LastTrade(8, EVENT_AT_MS + 1, EVENT_AT_MS + 1, "ETHUSDT", Decimal(1999))
            above = LastTrade(9, EVENT_AT_MS + 2, EVENT_AT_MS + 2, "ETHUSDT", Decimal(2001))
            assert await engine.process(below, deadline_ns=DEADLINE_NS) == ()
            assert view.calls == []
            (result,) = await engine.process(above, deadline_ns=DEADLINE_NS)
            assert result.submitted is True
            assert len(executor.calls) == 1
            pending, deadline = executor.calls[0]
            use = pending.primary.fire_stage_use
            assert use is not None
            assert view.calls == [case.request.ids.strategy_version_id]
            assert use.context.plan_id == record.plan_id
            assert use.context.fire_seq == 9
            assert use.context.ids == case.request.ids
            assert use.context.ids.occurrence == 7
            assert use.context.instrument == case.inputs.template.instrument_key
            assert use.context.fire_utc_ns == (EVENT_AT_MS + 2) * 1_000_000
            assert use.snapshot == snapshot()
            assert deadline == DEADLINE_NS
            assert len(case.risk.calls) == 1
            assert case.book.get(record.plan_id).status is ExecutionPlanStatus.COMPLETED
            assert await engine.process(above, deadline_ns=DEADLINE_NS) == ()
            assert view.calls == [case.request.ids.strategy_version_id]
        finally:
            await engine.close()
            await case.book.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("wired", [False, True])
def test_stage_use_missing_keeps_legacy_fire_and_financial_identity(wired: bool) -> None:
    async def scenario() -> None:
        view = SnapshotReader(None) if wired else None
        case = stage_case(view)
        pending = await prepare_fire(case)
        assert pending.primary.fire_stage_use is None
        assert b'"fire_stage_use"' not in pending.canonical_bytes()
        assert pending.intent.trigger_ref == f"{pending.plan_id}#7"
        assert pending.intent.entry_price == Decimal(2000)
        if view is not None:
            assert view.calls == [STRATEGY_ID]
        baseline_intent = pending.intent
        await confirm_and_close(case, pending)

        captured = stage_case(SnapshotReader(snapshot()))
        captured_pending = await prepare_fire(captured)
        assert captured_pending.primary.fire_stage_use is not None
        assert captured_pending.intent == baseline_intent
        assert captured_pending.intent.intent_id == baseline_intent.intent_id
        await confirm_and_close(captured, captured_pending)

    asyncio.run(scenario())


def test_stage_use_none_omission_preserves_legacy_record_and_pending_bytes() -> None:
    record = execution_record()
    legacy_record = canonical_bytes(record.model_dump(mode="json", exclude={"fire_stage_use"}))
    assert record.canonical_bytes() == legacy_record
    assert ExecutionPlanRecord.from_bytes(legacy_record) == record
    pending = PendingPlanFire(
        transitions=(PlanTransition(previous_revision=record.revision - 1, record=record),)
    )
    legacy_pending = canonical_bytes(
        {
            "transitions": [
                {
                    "previous_revision": record.revision - 1,
                    "record": record.model_dump(mode="json", exclude={"fire_stage_use"}),
                }
            ]
        }
    )
    assert pending.canonical_bytes() == legacy_pending
    assert PendingPlanFire.from_bytes(legacy_pending) == pending


def test_stage_use_copied_valid_native_data_preserves_the_original_long_niche() -> None:
    record = execution_record()
    original = snapshot(niche_id="N" * 200)
    copied = StageUseSnapshot.from_bytes(original.canonical_bytes())
    context = FireUseContext(
        plan_id=record.plan_id,
        fire_seq=11,
        ids=record.request.ids,
        instrument=record.request.template.instrument_key,
        fire_utc_ns=NOW_NS,
    )
    use = capture_plan_stage_use(SnapshotReader(copied), context=context)
    assert use is not None
    assert use.snapshot == original
    assert use.snapshot.niche_id == "N" * 200
    assert PlanStageUse.from_bytes(use.canonical_bytes()) == use


def test_stage_use_refuses_a_different_registered_native_version() -> None:
    record = execution_record()
    context = FireUseContext(
        plan_id=record.plan_id,
        fire_seq=11,
        ids=record.request.ids,
        instrument=record.request.template.instrument_key,
        fire_utc_ns=NOW_NS,
    )
    view = SnapshotReader(snapshot(version_id="brk_vol@v1.3#9f3a1c23"))
    with pytest.raises(ValueError, match="actual registered strategy version"):
        capture_plan_stage_use(view, context=context)
    assert view.calls == [STRATEGY_ID]


@pytest.mark.parametrize("completed", [False, True])
def test_stage_use_restore_and_completion_retain_capture_without_a_new_read(
    completed: bool,
) -> None:
    async def scenario() -> None:
        source = SnapshotReader(snapshot())
        case = stage_case(source)
        pending = await prepare_fire(case)
        use = pending.primary.fire_stage_use
        assert use is not None
        case.journal.commit_batch(pending)
        assert await case.book.reconcile_fire(pending) is not None
        if completed:
            complete = await case.book.complete(
                pending.plan_id, reason="unit_completed", now_utc_ns=NOW_NS + 5
            )
            assert complete.fire_stage_use == use
            assert complete.observed_utc_ns == NOW_NS + 5
            assert use.context.fire_utc_ns == NOW_NS
        await case.book.close()
        assert source.calls == [STRATEGY_ID]

        later_view = SnapshotReader(None)
        restored = stage_case(later_view, journal=case.journal)
        await restored.book.restore(now_utc_ns=NOW_NS + 10, restart_gap_ms=0)
        actual = restored.book.get(pending.plan_id)
        assert actual.fire_stage_use == use
        assert actual.intent == pending.intent
        assert later_view.calls == []
        assert restored.risk.calls == []
        await restored.book.close()

    asyncio.run(scenario())


def test_stage_use_original_v3_envelope_retains_the_pending_wire_data() -> None:
    async def scenario() -> None:
        case = stage_case(SnapshotReader(snapshot()))
        pending = await prepare_fire(case)
        # Opaque unit DATA, as in the original origin-codec tests; no financial approval.
        legacy = {
            "format": ORIGIN_V1,
            "approval_json": "{}",
            "spec_json": "{}",
            "facts_json": "{}",
            "request_json": "{}",
            "record_json": "{}",
        }
        raw = canonical_bytes(
            {
                **legacy,
                "format": ORIGIN_V3,
                "pending_plan_fire_json": pending.canonical_bytes().decode("ascii"),
            }
        )
        financial, decoded = split_plan_origin(raw)
        assert financial == canonical_bytes(legacy)
        assert decoded == pending
        assert decoded is not None
        assert decoded.primary.fire_stage_use == pending.primary.fire_stage_use
        assert decoded.intent == pending.intent
        await confirm_and_close(case, pending)

    asyncio.run(scenario())


@pytest.mark.parametrize("field", ["plan_id", "fire_seq", "ids", "instrument", "fire_utc_ns"])
def test_stage_use_external_record_decode_binds_original_fire_coordinates(field: str) -> None:
    async def scenario() -> None:
        case = stage_case(SnapshotReader(snapshot()))
        pending = await prepare_fire(case)
        document = pending.primary.model_dump(mode="json")
        context = document["fire_stage_use"]["context"]
        replacements: dict[str, object] = {
            "plan_id": "pln_" + "0" * 26,
            "fire_seq": 12,
            "ids": {**context["ids"], "occurrence": 8},
            "instrument": {**context["instrument"], "symbol": "BTCUSDT"},
            "fire_utc_ns": NOW_NS + 1,
        }
        context[field] = replacements[field]
        with pytest.raises(ValueError, match="stage-use coordinates"):
            ExecutionPlanRecord.from_bytes(canonical_bytes(document))
        await confirm_and_close(case, pending)

    asyncio.run(scenario())
