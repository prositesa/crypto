"""Actual generated M15 entry reaches native first-fill/fixed-stop management DATA.

Inputs are explicitly synthetic sources. These controls make no production
registration, archive acceptance, isolation, closure, report or runtime claim.
"""

<<<<<<< HEAD
from dataclasses import replace
=======
from dataclasses import asdict, replace
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.management_case import FRAME, management_entry_case
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exec_plan import DispatchPlan, plan_dispatch
from trader_domain.latency_model import Profile
from trader_domain.manage_vocab import ManagementIntentState
from trader_domain.market_quality import GlobalState
from trader_domain.plan_eval import DecisionKind, intent_of_plan
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import trade_ref_of_intent
from trader_domain.risk_money import LiquidationStatus
from trader_domain.risk_records import content_hash
<<<<<<< HEAD
from trader_domain.venue_content import core_content
from trader_domain.venue_data import core_request_data
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_lab.finance import ReferenceManagementState
from trader_lab.job import decode_recorded_wire, recorded_wire
from trader_lab.runner import RunnerDeadlineError


def test_original_m15_rule_fire_produces_the_sole_original_intent_before_risk() -> None:
    case = management_entry_case()
    produced = case.produced
    fire = produced.fire
    assert fire.decision.kind is DecisionKind.FIRE
    assert fire == case.source.fire(fire.plan.plan_id, fire.decision.seq, fire.occurrence)
    assert case.composer.definition.timeframe is FRAME
    assert case.composer.definition.param_values == case.composer.version.params
    params = {item.name: item.value for item in case.composer.version.params}
    assert params["n_x"] == 5
    assert params["hold_max_bars"] == 20
    assert produced.intent == intent_of_plan(
        fire.plan, produced.authority, produced.seed, produced.ids
    )
    assert produced.ids.decision_id == produced.authority.reference
    assert produced.ids.opportunity_id is None
    assert produced.intent.trigger_ref == f"{fire.plan.plan_id}#{fire.occurrence}"
    assert produced.intent.protection == case.economics.protection
    assert produced.seed.now_utc_ns == case.fired_at.available_ns
    assert case.facts.inputs.markets[0].mark is not None
    assert case.facts.inputs.markets[0].mark.as_of_utc_ns == (
        case.fired_at.available_ns - NS_PER_MS
    )
    assert case.runner.clock.now_utc_ns() == case.filled_at.available_ns


def test_generated_shell_uses_identical_original_risk_and_dispatch_on_actual_accounts() -> None:
    case = management_entry_case()
    assert tuple(row.profile for row in case.completed) == (Profile.BASE, Profile.STRESS)
    for result in case.completed:
        snapshot = result.financial
        assert snapshot is not None
        assert snapshot.decision_account is not None
        assert snapshot.guard is not None
        assert snapshot.guard_origin is not None
        inputs = case.facts.inputs.model_copy(update={"accounts": (snapshot.decision_account,)})
        policy = replace(
            case.facts.policy, guard=snapshot.guard, guard_origin=snapshot.guard_origin
        )
        original = decide(
            case.produced.intent,
            inputs,
            case.facts.limits,
            snapshot.state,
            case.facts.derived,
            policy,
        )
        assert result.answer == original
        assert original.approval is not None
        assert original.verdict.inputs_hash == content_hash(inputs)
        execution = replace(
            case.facts.execution,
            liquidation_price=original.verdict.liq_price_estimate,
            liquidation_status=LiquidationStatus.NONE
            if original.verdict.liq_price_estimate is None
            else LiquidationStatus.PRICE,
        )
        dispatch = plan_dispatch(original.approval, inputs.instruments[0], execution)
        assert isinstance(dispatch, DispatchPlan)
        assert result.dispatch == dispatch
<<<<<<< HEAD
        assert snapshot.accepted[0].dispatch is result.dispatch
        assert dispatch.request.envelope is not None
        assert snapshot.engine.orders[0].request == core_request_data(dispatch.request)
        assert snapshot.engine.orders[0].request.envelope is None
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        assert dispatch.request.tif is not None
        assert case.produced.intent.time_in_force is not None
        assert dispatch.request.tif.value == case.produced.intent.time_in_force.value
        assert not dispatch.request.reduce_only
        assert snapshot.accepted[0].intent is case.produced.intent
        # Resting GTX acceptance has neither a position nor management genesis.
        assert not snapshot.engine.fills
        assert not snapshot.management_states
        assert snapshot.engine.quantity == 0


def test_only_actual_native_entry_fill_and_stop_ack_create_versioned_management_source() -> None:
    case = management_entry_case()
    assert case.runner.finance is not None
    for snapshot in case.runner.finance.snapshots():
        (state,) = snapshot.management_states
        (fill,) = snapshot.engine.fills
        assert fill.maker
        assert fill.utc_ns == case.filled_at.exchange_ns
        assert fill.utc_ns // (24 * 3600 * NS_PER_S) == (
            case.fired_at.exchange_ns // (24 * 3600 * NS_PER_S)
        )
        assert fill.quantity == state.entry.approval.quantity
        assert snapshot.engine.quantity == fill.quantity
        assert snapshot.engine.wallet < case.runner.finance.original.seed.starting_equity_usd
        assert state.job_sha256 == case.runner.job.digest()
        assert state.entry.intent == case.produced.intent
        assert state.entry.instrument == case.facts.inputs.instruments[0]
        assert state.first_fill == fill
<<<<<<< HEAD
        assert state.first_fill_sha256 == content_hash(core_content(fill))
=======
        assert state.first_fill_sha256 == content_hash(asdict(fill))
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        assert state.trade_ref == trade_ref_of_intent(case.produced.intent)
        assert state.state_ver == 0
        assert state.stop_active
        assert state.stop == state.entry.approval.stop.trigger_price
        assert snapshot.boundaries[state.boundary_index].kind == "CONDITIONAL"
        assert state.intent_state() == ManagementIntentState(
            quantity=fill.quantity, stop=state.stop, state_ver=0
        )
        order = next(row for row in snapshot.engine.orders if row.order_id == fill.order_id)
        assert state.entry_order_id == order.order_id
        assert state.entry_client_id == order.request.client_id
        assert order.request.dispatch_key.intent_id == case.produced.intent.intent_id
        stop = next(row for row in snapshot.engine.algos if row.algo_id == state.stop_order_id)
        assert stop.request.dispatch_key.intent_id == case.produced.intent.intent_id
        assert stop.request.close_position
        codec = TypeAdapter(tuple[ReferenceManagementState, ...])
        wire = recorded_wire(codec, snapshot.management_states)
        assert decode_recorded_wire(codec, wire) == snapshot.management_states


def test_actual_p4_refuses_unknown_quality_without_changing_original_samples() -> None:
    case = management_entry_case()
    before = case.facts.inputs
    unknown = before.model_copy(
        update={
            "global_quality": before.global_quality.model_copy(
                update={"state": GlobalState.UNKNOWN}
            )
        }
    )
    refused = decide(
        case.produced.intent,
        unknown,
        case.facts.limits,
        case.facts.state,
        case.facts.derived,
        case.facts.policy,
    )
    assert refused.approval is None
    assert unknown.markets == before.markets
    assert unknown.instruments == before.instruments
    assert unknown.global_quality.as_of_utc_ns == before.global_quality.as_of_utc_ns


def test_original_processing_deadline_retains_completed_decisions_and_native_genesis() -> None:
    case = management_entry_case()
    processing = case.runner.processing_clock
    assert isinstance(processing, ManualClock)
    assert case.runner.finance is not None
    original = case.runner.finance.snapshots()
    replay_ns = case.runner.clock.now_utc_ns()
    processing.advance_ns(case.runner.deadline_mono_ns - processing.monotonic_ns())
    with pytest.raises(RunnerDeadlineError) as caught:
        case.runner.checkpoint(case.completed)
    assert caught.value.completed == case.completed
    assert caught.value.finance == original
    assert all(row.management_states for row in caught.value.finance)
    assert case.runner.clock.now_utc_ns() == replay_ns
