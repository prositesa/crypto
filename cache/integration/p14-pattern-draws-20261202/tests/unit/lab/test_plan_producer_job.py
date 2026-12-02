"""Actual P10 FIRE/producer/risk/P5/GTX queue composition, with synthetic source data."""

import hashlib
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.test_backtest_runner import PROCESSING_DEADLINE
from tests.unit.lab.test_recorded_job import decode
from tests.unit.lab.test_reference_finance import financial_packet
from tests.unit.risk.engine_support import registered_for
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.exec_plan import DispatchPlan, PlanFacts
from trader_domain.guard_wire import GuardFacts
from trader_domain.lab_vocab import DataTier
from trader_domain.plan_eval import AdaptCell, PlanContext, intent_of_plan
from trader_domain.plan_intent import PlanAuthority, PlanIntentIds, PlanIntentInputs
from trader_domain.replay_events import AggTradePrint
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import TimeInForce
from trader_domain.risk_records import GENESIS_HASH, content_hash
from trader_domain.risk_replay import DecisionContextV2
from trader_domain.venue_models import Tif
from trader_domain.venue_profile import ExternalMatchPolicy
from trader_lab.finance import ReferenceFinanceInput
from trader_lab.job import (
    RecordedJobInput,
    RecordedPlanProducer,
    execute_recorded_job,
    recorded_wire,
)
from trader_lab.runner import BacktestMode, BacktestRunner, RunnerBinding, RunnerExecutionError

D = Decimal


def producer_packet() -> RecordedJobInput:
    value, _ = financial_packet()
    restored = decode(value)
    case = restored.cases[0]
    original = case.context.payload.decision
    assert original.intent.authority_ref is not None
    assert original.intent.authority_scope is not None
    assert original.intent.decision_id is not None
    event = restored.streams[0][-1]
    assert isinstance(event, AggTradePrint)
    template = original.intent.model_copy(
        update={
            "time_in_force": TimeInForce.GTX,
            "entry_price": event.price - original.inputs.instruments[0].tick,
        }
    )
    assert template.authority_ref is not None
    assert template.authority_scope is not None
    assert template.decision_id is not None
    registered = registered_for(template)
    authority = PlanAuthority(
        reference=template.authority_ref,
        registered=registered,
        scope=template.authority_scope,
        coverage=None,
    )
    original_policy = case.context.evaluation_policy()
    assert isinstance(original_policy.guard, GuardFacts)
    policy = replace(
        original_policy,
        guard=replace(
            original_policy.guard,
            registered_authorities={template.authority_ref: registered},
        ),
    )
    inputs = PlanIntentInputs(
        template=template,
        now_utc_ns=event.available_ns,
        fire_ref_price=event.price,
        adapt_set_id="genesis",
        authority_margin_ns=0,
    )
    ids = PlanIntentIds(
        strategy_version_id=template.strategy_version_id,
        decision_id=template.decision_id,
        opportunity_id=template.opportunity_id,
        occurrence=1,
    )
    produced = intent_of_plan(restored.plans[0], authority, inputs, ids)
    answer = decide(
        produced,
        original.inputs,
        original.limits,
        original.pre_state,
        original.derived.restore(),
        policy,
    )
    assert answer.approval is not None
    assert isinstance(policy.guard, GuardFacts)
    context = DecisionContextV2.capture(
        produced,
        original.inputs,
        original.limits,
        original.pre_state,
        original.derived.restore(),
        policy,
        original_ceiling=policy.ceiling,
        original_guard=policy.guard,
        expected_answer=answer,
        release_sha256=content_hash("synthetic original producer release"),
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=event.available_ns,
    )
    execution = replace(
        case.execution,
        dispatch_key=replace(
            case.execution.dispatch_key,
            intent_id=produced.intent_id,
        ),
    )
    assert restored.finance is not None
    finance = replace(restored.finance, leverage=answer.approval.target_leverage)
    plan_context = restored.contexts[restored.plans[0].plan_id]
    plan_context = replace(plan_context, cell=AdaptCell(plan_context.cell.state, "genesis"))
    following = event.model_copy(
        update={
            "seq": event.seq + 1,
            "exchange_ns": event.exchange_ns + NS_PER_S // 2,
            "available_ns": event.available_ns + NS_PER_S // 2,
            "trade_id": "synthetic-original-maker-hit",
            "buyer_maker": True,
            "price": produced.entry_price,
            "quantity": D(100),
        }
    )
    stream = (*value.streams[0], following.canonical_bytes().decode("ascii"))
    raw = b"".join(wire.encode("ascii") + b"\n" for wire in stream)
    manifest = value.manifest.model_copy(
        update={
            "files": (
                value.manifest.files[0].model_copy(
                    update={
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "size_bytes": len(raw),
                    }
                ),
            )
        }
    )
    job = value.job.model_copy(
        update={
            "context": value.job.context.model_copy(
                update={
                    "data_manifest_hash": manifest.data_manifest_hash,
                }
            )
        }
    )
    return value.model_copy(
        update={
            "job": job,
            "manifest": manifest,
            "streams": (stream,),
            "finance_wire": recorded_wire(TypeAdapter(ReferenceFinanceInput), finance),
            "plans": (
                value.plans[0].model_copy(
                    update={
                        "context_wire": recorded_wire(TypeAdapter(PlanContext), plan_context),
                    }
                ),
            ),
            "cases": (
                value.cases[0].model_copy(
                    update={
                        "context_hash": context.context_hash,
                        "decision_context_wire": context.to_bytes().decode("ascii"),
                        "execution_wire": recorded_wire(TypeAdapter(PlanFacts), execution),
                        "producer_wire": recorded_wire(
                            TypeAdapter(RecordedPlanProducer),
                            RecordedPlanProducer(
                                authority=authority,
                                inputs=inputs,
                                ids=ids,
                            ),
                        ),
                    }
                ),
            ),
        }
    )


def test_real_p10_producer_keeps_gtx_through_risk_dispatch_and_native_maker_finance() -> None:
    restored = decode(producer_packet())
    original = restored.cases[0].context.payload.decision
    assert original.intent.sizing is not None
    assert restored.finance is not None
    actual = execute_recorded_job(
        restored,
        BacktestRunner(
            restored.recording.job,
            BacktestMode.REFERENCE,
            ManualClock(0),
            bar_capacity=60,
            reference_risk_fraction=D(original.intent.sizing.value),
            deadline_mono_ns=PROCESSING_DEADLINE,
            finance=restored.finance,
            financial_boundary_limit=32,
        ),
    )
    assert RunnerBinding.PLAN_TO_INTENT not in actual.replay.remaining_bindings
    for case, final in zip(actual.replay.cases, actual.replay.financial, strict=True):
        assert isinstance(case.dispatch, DispatchPlan)
        assert case.dispatch.request.tif is Tif.GTX
        assert final.accepted[0].intent == original.intent
        assert final.engine.fills
        assert all(fill.maker for fill in final.engine.fills)
        assert final.engine.wallet < restored.finance.seed.starting_equity_usd


def test_producer_gtx_does_not_use_the_t0_t1_marketable_adapter() -> None:
    value = producer_packet()
    original = decode(value)
    assert original.finance is not None
    finance = replace(
        original.finance,
        books=(),
        base=original.finance.base.model_copy(
            update={
                "maker_queue": None,
                "external_match": ExternalMatchPolicy(tier="T0", profile="BASE"),
            }
        ),
        stress=original.finance.stress.model_copy(
            update={
                "maker_queue": None,
                "external_match": ExternalMatchPolicy(tier="T0", profile="STRESS"),
            }
        ),
    )
    value = value.model_copy(
        update={
            "job": value.job.model_copy(
                update={"context": value.job.context.model_copy(update={"data_tier": DataTier.T0})}
            ),
            "finance_wire": recorded_wire(TypeAdapter(ReferenceFinanceInput), finance),
        }
    )
    restored = decode(value)
    sizing = restored.cases[0].context.payload.decision.intent.sizing
    assert sizing is not None
    with pytest.raises(RunnerExecutionError, match="actual FM2 result") as caught:
        execute_recorded_job(
            restored,
            BacktestRunner(
                value.job,
                BacktestMode.REFERENCE,
                ManualClock(0),
                bar_capacity=60,
                reference_risk_fraction=D(sizing.value),
                deadline_mono_ns=PROCESSING_DEADLINE,
                finance=finance,
                financial_boundary_limit=32,
            ),
        )
    assert len(caught.value.completed) == 1
    actual = caught.value.completed[0]
    assert isinstance(actual.dispatch, DispatchPlan)
    assert actual.dispatch.request.tif is Tif.GTX
    assert actual.entry_match is None
    assert all(not row.engine.fills for row in caught.value.finance)
