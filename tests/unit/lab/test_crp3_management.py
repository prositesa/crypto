"""Original economic exit projections feed bounded management steps.

These controls cover observation consumption only. The quantity/fill reference
are explicit synthetic caller DATA, not an accepted native entry or dispatch.
The native entry/risk/close integration controls belong to the same consumer.
"""

from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.management_case import management_exit_case
from tests.unit.lab.test_crp3_plan import composer_case
from tests.unit.lab.test_reference_finance import finance_case, runner
from tests.unit.lab.test_reference_lifecycle import closed_source
from tests.unit.lab.test_reference_lifecycle_order import funding_after
from tests.unit.lab.test_risk_source import original_wire_case
from tests.unit.plans.test_crp3_economics import append_frame, economics, selected_case
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S
from trader_domain.lab_input import RiskSourcePublication
from trader_domain.latency_model import Profile
from trader_domain.manage_vocab import ManageAction, ManagementIntentState, ManageReason
from trader_domain.plan_eval import Tri
from trader_domain.replay_events import event_order_key
from trader_domain.replay_facts import ReplayMarketFacts
from trader_domain.risk_intent import trade_ref_of_intent
from trader_domain.risk_records import content_hash
from trader_domain.venue_content import core_content
from trader_lab.finance import ReferenceManagementState
from trader_lab.job import decode_recorded_wire, recorded_wire
from trader_lab.management import (
    ManagementSourceUnavailableError,
    crp3_exit_steps,
    evaluate_management,
    held_management_origin,
)
from trader_lab.risk_source import (
    CausalRiskSource,
    RiskSourceUnavailableError,
    decode_risk_publications,
)
from trader_lab.runner import AddressedCase, RunnerExecutionError

D = Decimal


def test_actual_closed_bar_channel_exit_preserves_close_then_owned_entry_cancel() -> None:
    case = selected_case(composer_case(), n_x=D(5))
    original = economics(case)
    fill_ns = case.clock.now_utc_ns()
    append_frame(case, low=D(98), high=D(101), close=D(100))
    for _ in range(5):
        append_frame(case, low=D(99), high=D(101), close=D(100))
    append_frame(case, low=D(98), high=D(101), close=D("98.5"))
    observed = original.exit_condition.observe(
        facts=case.facts,
        clock=case.clock,
        initial_fill_ref="synthetic-original-management-channel-fill",
        initial_fill_ns=fill_ns,
    )
    assert observed.channel is Tri.TRUE
    assert not observed.time_reached
    steps = crp3_exit_steps(observed, quantity=D("0.001"), entry_working=True)
    assert tuple(step.action for step in steps) == (ManageAction.CLOSE, ManageAction.CANCEL_ENTRY)
    assert all(step.reason is ManageReason.PLAN_INVALIDATED for step in steps)
    assert steps[0].quantity == D("0.001")
    assert steps[1].quantity is None


def test_actual_fill_anchored_time_exit_uses_native_closed_bars() -> None:
    case = selected_case(composer_case(timeframe=Timeframe.M15), hold_max_bars=D(20))
    original = economics(case)
    fill_ns = case.clock.now_utc_ns()
    for _ in range(original.exit_condition.hold_max_bars):
        append_frame(case, low=D(98), high=D(104), close=D(103))
    observed = original.exit_condition.observe(
        facts=case.facts,
        clock=case.clock,
        initial_fill_ref="synthetic-original-management-timed-fill",
        initial_fill_ns=fill_ns,
    )
    assert observed.channel is Tri.FALSE
    assert observed.time_reached
    (step,) = crp3_exit_steps(observed, quantity=D("0.001"), entry_working=False)
    assert step.action is ManageAction.CLOSE
    assert step.reason is ManageReason.TIME_STOP_HIT


def test_original_missing_channel_data_without_reached_time_produces_no_step() -> None:
    case = composer_case()
    original = economics(case)
    missing = ReplayMarketFacts(case.clock, bar_capacity=case.facts.bar_capacity)
    observed = original.exit_condition.observe(
        facts=missing,
        clock=case.clock,
        initial_fill_ref="synthetic-original-management-unknown-fill",
        initial_fill_ns=case.clock.now_utc_ns(),
    )
    assert observed.channel is Tri.UNKNOWN
    assert not observed.time_reached
    assert crp3_exit_steps(observed, quantity=D("0.001"), entry_working=False) == ()


def test_actual_first_fill_and_fixed_stop_ack_create_only_the_filled_profile_genesis() -> None:
    job, event, operands, original = finance_case(stress_latency_ns=2 * NS_PER_S)
    bounded = runner(job, operands, original)
    result = bounded.replay(((event,),), (AddressedCase(event_order_key(event), operands),))
    base, stress = result.financial
    (state,) = base.management_states
    assert not stress.management_states
    assert state.state_ver == 0
    assert state.profile is Profile.BASE
    assert state.job_sha256 == job.digest()
    assert state.first_fill == base.engine.fills[state.first_fill_index]
    assert state.first_fill_sha256 == content_hash(core_content(state.first_fill))
    assert state.trade_ref == trade_ref_of_intent(base.accepted[0].intent)
    assert state.entry == base.accepted[0]
    assert state.stop_active
    assert base.boundaries[state.boundary_index].kind == "CONDITIONAL"
    assert state.intent_state() == ManagementIntentState(
        quantity=base.engine.quantity.copy_abs(), stop=state.stop, state_ver=0
    )
    assert bounded.finance is not None
    assert bounded.finance.management_state(Profile.BASE) == state
    assert bounded.finance.management_state(Profile.STRESS) is None
    joined = held_management_origin(base)
    assert joined is not None
    assert joined.first_fill == state.first_fill
    assert joined.trade_ref == state.trade_ref
    assert joined.stop_order_id == state.stop_order_id
    assert held_management_origin(stress) is None
    codec = TypeAdapter(tuple[ReferenceManagementState, ...])
    wire = recorded_wire(codec, base.management_states)
    assert decode_recorded_wire(codec, wire) == base.management_states
    assert operands.policy is not None
    assert operands.observation is not None
    inputs, _, _ = bounded.finance.prepare(
        Profile.BASE, operands.inputs, operands.policy, operands.observation
    )
    (position,) = inputs.accounts[0].positions
    assert position.trade_ref == state.trade_ref
    assert position.stop_price == state.stop


def test_actual_native_close_retains_transition_and_has_no_positive_terminal_view() -> None:
    _, _, snapshots = closed_source()
    for snapshot in snapshots:
        first, terminal = snapshot.management_states
        assert first.state_ver == 0
        assert first.quantity > 0
        assert terminal.state_ver == 1
        assert terminal.quantity == 0
        assert terminal.intent_state() is None
        assert terminal.first_fill == first.first_fill
        assert terminal.entry_order_id == first.entry_order_id
        assert len(snapshot.management_states) <= len(snapshot.boundaries)
        assert snapshot.boundaries[terminal.boundary_index].quantity == 0
        assert held_management_origin(snapshot) is None


def test_actual_legacy_unbound_trace_never_defaults_a_management_version() -> None:
    job, event, operands, original = finance_case()
    bounded = runner(job, operands, original, financial_boundary_limit=None)
    result = bounded.replay(((event,),), (AddressedCase(event_order_key(event), operands),))
    assert result.financial[0].engine.quantity > 0
    assert not result.financial[0].management_states
    assert bounded.finance is not None
    with pytest.raises(ValueError, match="ORIGINAL_MANAGEMENT_STATE_UNAVAILABLE"):
        bounded.finance.management_state(Profile.BASE)
    with pytest.raises(ManagementSourceUnavailableError, match="OPEN_EPISODE_UNAVAILABLE"):
        held_management_origin(result.financial[0])


def test_actual_delayed_fill_without_stop_ack_stays_unavailable_and_preserves_base() -> None:
    job, event, operands, original = finance_case(stress_latency_ns=2 * NS_PER_S)
    with pytest.raises(RunnerExecutionError) as caught:
        runner(job, operands, original).replay(
            ((event, funding_after(event, 3, "0.001")),),
            (AddressedCase(event_order_key(event), operands),),
        )
    base, stress = caught.value.finance
    assert base.management_states[0].state_ver == 0
    assert stress.engine.quantity > 0
    assert not stress.engine.algos
    assert not stress.management_states
    assert stress.management_unavailable == "ORIGINAL_MANAGEMENT_FIXED_STOP_ACK_UNAVAILABLE"
    with pytest.raises(ManagementSourceUnavailableError, match="FIXED_STOP_UNAVAILABLE"):
        held_management_origin(stress)


@pytest.mark.parametrize("aggregate_present", [False, True])
def test_original_management_requires_selected_aggregate_financial_owner(
    aggregate_present: bool,
) -> None:
    case = management_exit_case()
    assert case.entry.runner.finance is not None
    captured = case.risk_source.snapshots[0]
    expected, _ = original_wire_case()
    publication = RiskSourcePublication.capture(
        before_event=captured.publication.before_event,
        source_ref="synthetic-original-management-aggregate-source",
        available_ns=captured.publication.available_ns,
        inputs=captured.inputs,
        policy=captured.policy,
        observation=captured.observation,
        derived=captured.derived,
        aggregate=expected.aggregate if aggregate_present else None,
    )
    decoded = decode_risk_publications(
        (publication,),
        max_publications=1,
        max_publication_bytes=1_048_576,
        checkpoint=lambda: case.entry.runner.checkpoint(case.entry.completed),
    )
    source = CausalRiskSource(
        case.risk_source.job,
        case.risk_source.limits,
        case.risk_source.execution,
        decoded,
        max_publications=1,
        max_publication_bytes=1_048_576,
        checkpoint=lambda: case.entry.runner.checkpoint(case.entry.completed),
    )
    before = case.entry.runner.finance.snapshots()
    if aggregate_present:
        with pytest.raises(
            RiskSourceUnavailableError, match="AGGREGATE_FINANCIAL_OWNER_UNAVAILABLE"
        ):
            evaluate_management(
                case.produced[0],
                source,
                case.entry.runner,
                case.boundary,
                completed=case.entry.completed,
            )
        assert decoded[0].aggregate is None
        assert decoded[0].publication.aggregate_json == publication.aggregate_json
    else:
        decision = evaluate_management(
            case.produced[0],
            source,
            case.entry.runner,
            case.boundary,
            completed=case.entry.completed,
        )
        assert decision.answer == case.decisions[0].answer
    assert case.entry.runner.finance.snapshots() == before
