"""Original channel DATA and OP15 intents reach the real reducing P4 kernel.

Every stream/book/registration is declared synthetic DATA. No reducing request,
management execution, full audit context, archive qualification or closure report
is manufactured. The terminal control uses only the already-original fixed stop.
"""

from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab import FAMILY, KEY
from tests.unit.lab.management_case import (
    MANAGEMENT_START_MS,
    ManagementExitCase,
    management_entry_case,
    management_exit_case,
    management_partial_exit_case,
)
from tests.unit.lab.test_crp3_plan import MINUTES
from tests.unit.risk.support import TRADE_ID
from trader_domain.candles import CandleKind
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_plan import DispatchPlan, RemainderPolicy
from trader_domain.latency_model import Profile
from trader_domain.manage_eval import management_intent
from trader_domain.manage_vocab import ManageAction, ManageReason
from trader_domain.market_quality import GlobalState
from trader_domain.plan_eval import Tri
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.replay_merge import ReplayLoop
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import IntentAction, IntentEffect
from trader_domain.risk_replay import encode_evaluation_policy
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_core import LiquidityLevel, MarketFrame
from trader_lab.finance import (
    ManagementRiskDecision,
    ProducedManagementIntent,
    ReferenceBook,
    ReferenceFinanceSnapshot,
)
from trader_lab.job import decode_recorded_wire, recorded_wire
from trader_lab.management import ManagementRiskDecision as PublicManagementRiskDecision
from trader_lab.management import (
    ManagementSourceUnavailableError,
    evaluate_management,
    management_intents_of_exit,
)
from trader_lab.management import ProducedManagementIntent as PublicProducedManagementIntent
from trader_lab.runner import RunnerDeadlineError

D = Decimal


@pytest.fixture(scope="module")
def exit_case() -> ManagementExitCase:
    """Read-only source controls share a genuine generated prefix, never a risk stub."""
    return management_exit_case()


@pytest.fixture(scope="module")
def partial_case() -> ManagementExitCase:
    """Original at-price queue DATA leaves only the BASE world partially filled."""
    return management_partial_exit_case()


def test_actual_closed_bar_channel_exit_uses_original_fill_and_factory(
    exit_case: ManagementExitCase,
) -> None:
    entry = exit_case.entry
    assert entry.runner.finance is not None
    assert exit_case.boundary.available_ns // (24 * 3600 * NS_PER_S) == (
        entry.filled_at.available_ns // (24 * 3600 * NS_PER_S)
    )
    for produced in exit_case.produced:
        state, observation = produced.state, produced.observation
        original = entry.economics.exit_condition.observe(
            facts=entry.runner.facts,
            clock=entry.runner.clock,
            initial_fill_ref=state.first_fill_sha256,
            initial_fill_ns=state.first_fill.utc_ns,
        )
        assert observation == original
        assert observation.channel is Tri.TRUE
        assert not observation.time_reached
        assert observation.bar_available_ns == exit_case.boundary.available_ns
        assert observation.evaluated_at_ns == entry.runner.clock.now_utc_ns()
        assert observation.initial_fill_ns == entry.filled_at.exchange_ns
        assert observation.time_exit_ns == (
            state.first_fill.utc_ns
            + entry.economics.exit_condition.hold_max_bars
            * entry.economics.exit_condition.rule.timeframe.milliseconds
            * NS_PER_MS
        )
        assert produced.step.action is ManageAction.CLOSE
        assert produced.step.reason is ManageReason.PLAN_INVALIDATED
        view = state.intent_state()
        assert view is not None
        assert produced.intent == management_intent(
            state.entry.intent,
            trade_ref=state.trade_ref,
            entry_client_id=state.entry_client_id,
            state=view,
            step=produced.step,
            trigger_ref=exit_case.boundary.digest(),
            now_ns=observation.evaluated_at_ns,
        )
        assert produced.intent.action is IntentAction.CLOSE
        assert produced.intent.created_utc_ns == exit_case.boundary.available_ns
        assert produced.intent.plan_id is None
        assert produced.intent.fire_ref_price is None
        assert produced.intent.authority_ref is None
        snapshot = next(
            row for row in entry.runner.finance.snapshots() if row.profile is state.profile
        )
        assert len(snapshot.engine.fills) == 1
        (audit,) = snapshot.engine.fill_audits
        assert audit.reason == "TRADE_THROUGH"
        assert audit.source_event_ref == entry.filled_at.trade_id
        assert audit.trade_sequence == entry.filled_at.seq
        assert state.entry.intent.entry_price is not None
        assert entry.filled_at.price < state.entry.intent.entry_price
        assert state.first_fill.price == state.entry.intent.entry_price
        assert snapshot.engine.quantity == state.quantity
        assert snapshot.engine.quantity > 0
        assert state.state_ver == 0
        assert snapshot.engine.frame is not None
        assert snapshot.engine.frame.mark_price > state.stop
        # Entry completion retained the earlier native book, even though future
        # book/bar bytes were already declared by the original job manifest.
        entry_prefix = next(row for row in entry.completed if row.profile is state.profile)
        assert entry_prefix.financial is not None
        assert entry_prefix.financial.engine.frame is not None
        assert entry_prefix.financial.engine.frame.utc_ns == entry.fired_at.available_ns


def test_current_publication_retains_actual_missing_sources_and_original_observation_time(
    exit_case: ManagementExitCase,
) -> None:
    (captured,) = exit_case.risk_source.snapshots
    now = exit_case.entry.runner.clock.now_utc_ns()
    queried = exit_case.risk_source.current_snapshot(
        event_order_key(exit_case.boundary), exit_case.entry.runner.clock
    )
    publication = captured.publication
    assert publication.available_ns == exit_case.entry.filled_at.available_ns
    assert publication.before_event == event_order_key(exit_case.entry.filled_at)
    assert publication.available_ns < now
    assert publication.observation_json is None
    assert publication.derived_json is None
    assert publication.aggregate_json is None
    assert publication.policy_json.encode("ascii") == encode_evaluation_policy(captured.policy)
    assert queried.publication == publication
    assert queried.inputs.now_utc_ns == now
    assert queried.inputs.model_dump(exclude={"now_utc_ns"}) == captured.inputs.model_dump(
        exclude={"now_utc_ns"}
    )
    assert queried.inputs.markets == ()
    assert queried.inputs.accounts == ()
    assert queried.inputs.operating.as_of_utc_ns == publication.available_ns
    assert queried.inputs.operating.ai_available is None
    assert queried.inputs.global_quality.state is GlobalState.UNKNOWN
    assert queried.inputs.global_quality.as_of_utc_ns == publication.available_ns
    assert queried.observation is None
    assert queried.derived is None
    assert queried.aggregate is None
    assert queried.policy.guard is None
    assert queried.policy.guard_origin is None
    assert queried.policy.guard_leverage is None
    assert queried.policy.ceiling is None
    assert queried.policy.funding == ()


def test_same_p4_approves_only_the_actual_owned_reduction_without_entry_context(
    exit_case: ManagementExitCase,
) -> None:
    assert tuple(row.produced.state.profile for row in exit_case.decisions) == (
        Profile.BASE,
        Profile.STRESS,
    )
    for decision in exit_case.decisions:
        source = exit_case.risk_source.current_snapshot(
            event_order_key(exit_case.boundary), exit_case.entry.runner.clock
        )
        original = decide(
            decision.produced.intent,
            decision.inputs,
            exit_case.risk_source.limits,
            decision.pre_state,
            source.derived,
            source.policy,
            aggregate=source.aggregate,
        )
        assert decision.answer == original
        assert original.verdict.effect is IntentEffect.RISK_REDUCING
        assert original.verdict.decision is VerdictDecision.APPROVED
        assert original.approval is None
        assert original.protection_approval is None
        assert original.verdict.approved_quantity is None
        assert original.verdict.valid_until_utc_ns is None
        assert decision.event == exit_case.boundary
        assert decision.source_publication == source.publication
        assert decision.inputs.now_utc_ns == exit_case.boundary.available_ns
        assert decision.inputs.markets == ()
        assert decision.inputs.instruments == ()
        assert decision.inputs.operating.ai_available is None
        assert decision.context_json is None
        assert decision.context_missing == (
            "ORIGINAL_RISK_CONTEXT_AUDIT_ANCHOR_UNAVAILABLE",
            "ORIGINAL_DERIVED_INPUTS_UNAVAILABLE",
        )
        (account,) = decision.inputs.accounts
        (held,) = account.positions
        assert held.trade_ref == decision.produced.state.trade_ref
        assert held.quantity == decision.produced.state.quantity
        assert held.stop_price == decision.produced.state.stop
        assert account.as_of_utc_ns == exit_case.boundary.available_ns
        assert not account.durable


def test_original_kernel_refuses_a_different_trade_reference_without_native_mutation(
    exit_case: ManagementExitCase,
) -> None:
    produced = exit_case.produced[0]
    view = produced.state.intent_state()
    assert view is not None
    assert produced.state.trade_ref != TRADE_ID
    # A typed but unowned DATA reference reaches the sole original constructor;
    # no native ownership or positive risk answer is asserted for it.
    foreign = management_intent(
        produced.state.entry.intent,
        trade_ref=TRADE_ID,
        entry_client_id=produced.state.entry_client_id,
        state=view,
        step=produced.step,
        trigger_ref=exit_case.boundary.digest(),
        now_ns=exit_case.boundary.available_ns,
    )
    assert exit_case.entry.runner.finance is not None
    before = exit_case.entry.runner.finance.snapshots()
    refused = evaluate_management(
        replace(produced, intent=foreign),
        exit_case.risk_source,
        exit_case.entry.runner,
        exit_case.boundary,
        completed=exit_case.entry.completed,
    )
    assert refused.answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert refused.answer.verdict.decision is VerdictDecision.REJECTED
    assert refused.answer.verdict.reason_codes == (RiskCode.REDUCE_ONLY_REQUIRED,)
    assert refused.answer.approval is None
    assert exit_case.entry.runner.finance.snapshots() == before


def test_original_current_boundary_refuses_an_earlier_real_bar_without_clock_rewrite(
    exit_case: ManagementExitCase,
) -> None:
    now = exit_case.entry.runner.clock.now_utc_ns()
    with pytest.raises(ManagementSourceUnavailableError, match="CURRENT_BOUNDARY_UNAVAILABLE"):
        evaluate_management(
            exit_case.produced[0],
            exit_case.risk_source,
            exit_case.entry.runner,
            exit_case.events[0],
            completed=exit_case.entry.completed,
        )
    assert exit_case.entry.runner.clock.now_utc_ns() == now
    assert exit_case.risk_source.snapshots[0].inputs.now_utc_ns == (
        exit_case.entry.filled_at.available_ns
    )


def test_processing_deadline_retains_the_returned_answer_and_native_prefix() -> None:
    case = management_exit_case()
    earlier = case.decisions[0]
    assert earlier.answer.verdict.decision is VerdictDecision.APPROVED
    processing = case.entry.runner.processing_clock
    assert isinstance(processing, ManualClock)
    assert case.entry.runner.finance is not None
    before = case.entry.runner.finance.snapshots()
    replay_ns = case.entry.runner.clock.now_utc_ns()
    processing.advance_ns(case.entry.runner.deadline_mono_ns - processing.monotonic_ns())
    with pytest.raises(RunnerDeadlineError) as caught:
        evaluate_management(
            case.produced[1],
            case.risk_source,
            case.entry.runner,
            case.boundary,
            completed=case.entry.completed,
        )
    assert caught.value.completed == case.entry.completed
    assert caught.value.finance == before
    assert earlier == case.decisions[0]
    assert earlier.context_json is None
    assert case.entry.runner.clock.now_utc_ns() == replay_ns


def test_original_management_decision_codec_and_public_class_identity(
    exit_case: ManagementExitCase,
) -> None:
    assert PublicManagementRiskDecision is ManagementRiskDecision
    assert PublicProducedManagementIntent is ProducedManagementIntent
    codec = TypeAdapter(tuple[ManagementRiskDecision, ...])
    wire = recorded_wire(codec, exit_case.decisions)
    reopened = decode_recorded_wire(codec, wire)
    assert reopened == exit_case.decisions
    for actual, original in zip(reopened, exit_case.decisions, strict=True):
        assert actual.pre_state == original.pre_state
        assert actual.source_publication == original.source_publication
        assert actual.produced.state.first_fill == original.produced.state.first_fill
        assert actual.context_json is None
        assert actual.context_missing == original.context_missing
    assert exit_case.entry.runner.finance is not None
    snapshot_codec = TypeAdapter(tuple[ReferenceFinanceSnapshot, ...])
    snapshots = exit_case.entry.runner.finance.snapshots()
    snapshot_wire = recorded_wire(snapshot_codec, snapshots)
    assert "management_executions" not in snapshot_wire
    assert decode_recorded_wire(snapshot_codec, snapshot_wire) == snapshots


def test_entry_request_cannot_submit_a_management_decision_without_native_mutation() -> None:
    exit_case = management_exit_case()
    finance = exit_case.entry.runner.finance
    assert finance is not None
    decision = exit_case.decisions[0]
    before = finance.snapshots()
    source = decision.produced.state
    snapshot = next(row for row in before if row.profile is source.profile)
    original_entry = next(
        order for order in snapshot.engine.orders if order.order_id == source.entry_order_id
    )
    with pytest.raises(ValueError, match="ORIGINAL_MANAGEMENT_CURRENT_NATIVE_JOIN_UNAVAILABLE"):
        finance.apply_management(
            decision,
            original_entry.request,
            checkpoint=lambda: exit_case.entry.runner.checkpoint(exit_case.entry.completed),
        )
    after = finance.snapshots()
    for actual, original in zip(after, before, strict=True):
        assert actual.engine == original.engine
        assert actual.boundaries == original.boundaries
        if actual.profile is source.profile:
            (refused,) = actual.management_executions
            assert refused.decision == decision
            assert refused.request == original_entry.request
            assert refused.error_type == "ValueError"
        else:
            assert actual.management_executions == original.management_executions


def test_actual_original_fixed_stop_terminal_has_no_positive_management_view() -> None:
    following = AggTradePrint(
        exchange_ns=MANAGEMENT_START_MS * NS_PER_MS + MINUTES * 60 * NS_PER_S + NS_PER_S,
        available_ns=MANAGEMENT_START_MS * NS_PER_MS + MINUTES * 60 * NS_PER_S + NS_PER_S,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-original-epoch",
        source_ref="synthetic-original-management-native-stop-print",
        seq=MINUTES + 4,
        trade_id="synthetic-original-management-native-stop-print",
        price=D("98.75"),
        quantity=D(100),
        buyer_maker=True,
    )
    book = ReferenceBook(
        event_order_key(following),
        MarketFrame(
            2,
            following.available_ns,
            D("98.75"),
            D("98.75"),
            (LiquidityLevel(D("98.74"), D(100)),),
            (LiquidityLevel(D("98.76"), D(100)),),
        ),
        501,
    )
    entry = management_entry_case(
        future_events=(following,),
        future_books=(book,),
        additional_financial_boundaries=4,
    )
    assert entry.runner.finance is not None
    first = tuple(row.management_states[0] for row in entry.runner.finance.snapshots())
    for event in ReplayLoop(((following,),), entry.runner.clock):
        entry.runner.ingest_replay_event(event, entry.completed)
    for snapshot, initial in zip(entry.runner.finance.snapshots(), first, strict=True):
        terminal = snapshot.management_states[-1]
        assert snapshot.engine.quantity == 0
        assert len(snapshot.engine.fills) == 2
        assert terminal.quantity == 0
        assert terminal.state_ver > initial.state_ver
        assert terminal.first_fill == initial.first_fill
        assert terminal.entry == initial.entry
        assert terminal.intent_state() is None
        assert entry.runner.finance.management_state(snapshot.profile) is None
        observation = entry.economics.exit_condition.observe(
            facts=entry.runner.facts,
            clock=entry.runner.clock,
            initial_fill_ref=initial.first_fill_sha256,
            initial_fill_ns=initial.first_fill.utc_ns,
        )
        assert (
            management_intents_of_exit(terminal, observation, trigger_ref=following.digest()) == ()
        )
        assert snapshot.engine.profile.key == KEY
        assert all(not fill.liquidation for fill in snapshot.engine.fills)
        assert entry.runner.facts.held(KEY, CandleKind.TRADE) > 0


def test_original_queue_partial_and_stop_ack_leave_a_real_entry_before_its_actual_deadline(
    partial_case: ManagementExitCase,
) -> None:
    entry = partial_case.entry
    assert entry.runner.finance is not None
    base = next(row for row in entry.runner.finance.snapshots() if row.profile is Profile.BASE)
    (state,) = base.management_states
    (fill,) = base.engine.fills
    (audit,) = base.engine.fill_audits
    (order,) = base.engine.orders
    assert fill.quantity == D(".001")
    assert fill.quantity < state.entry.approval.quantity
    assert fill.maker
    assert fill.price == state.entry.intent.entry_price == entry.filled_at.price
    assert audit.reason == "QUEUE_FILL"
    assert audit.source_event_ref == entry.filled_at.trade_id
    assert audit.trade_sequence == entry.filled_at.seq
    assert audit.quantity == fill.quantity
    assert audit.ahead_before == entry.runner.finance.original.books[0].frame.bids[0].quantity
    assert audit.ahead_before == D(10)
    assert audit.ahead_after == 0
    assert entry.filled_at.quantity == D("10.001")
    assert order.status is OrderStatus.PARTIALLY_FILLED
    assert order.resting
    assert order.executed_quantity == fill.quantity
    assert state.entry_working
    assert state.entry_status is OrderStatus.PARTIALLY_FILLED
    assert state.entry_order_id == order.order_id
    assert state.entry_client_id == order.request.client_id
    assert state.quantity == fill.quantity
    assert state.state_ver == 0
    assert state.stop == state.entry.approval.stop.trigger_price
    assert state.entry.intent.protection == entry.economics.protection
    assert state.stop == D(98)
    assert state.stop_active
    selected = {item.name: item.value for item in entry.composer.definition.param_values}
    assert selected["s_atr"] == D("2.5")


def test_partial_remainder_uses_the_original_deadline_and_a_book_cannot_invent_more_fills(
    partial_case: ManagementExitCase,
) -> None:
    entry = partial_case.entry
    assert entry.runner.finance is not None
    base, stress = entry.runner.finance.snapshots()
    (order,) = base.engine.orders
    (fill,) = base.engine.fills
    assert entry.facts.execution.remainder_policy is RemainderPolicy.KEEP_UNTIL_EXPIRY
    assert partial_case.risk_source.execution.remainder_policy is RemainderPolicy.KEEP_UNTIL_EXPIRY
    first = next(row for row in entry.completed if row.profile is Profile.BASE)
    assert isinstance(first.dispatch, DispatchPlan)
    assert first.dispatch.protection.remainder_policy is RemainderPolicy.KEEP_UNTIL_EXPIRY
    assert first.dispatch.protection.stop.close_position
    due = first.dispatch.entry_cancel_due_mono_ns
    assert due is not None
    assert entry.facts.execution.gtx_ttl_s == 900
    assert due == entry.facts.execution.now_mono_ns + entry.facts.execution.gtx_ttl_s * NS_PER_S
    assert entry.runner.clock.monotonic_ns() < due
    # A later original book moved below the limit, without any trade. The
    # original FM2 engine preserved exactly the earlier partial quantity.
    assert base.engine.book_sequence == 501
    assert base.engine.trade_sequence == entry.filled_at.seq
    assert base.engine.frame is not None
    assert order.request.price is not None
    assert base.engine.frame.asks[0].price < order.request.price
    assert base.engine.quantity == fill.quantity
    assert not stress.engine.fills
    assert stress.engine.quantity == 0
    assert stress.engine.trade_sequence == entry.filled_at.seq
    assert not stress.management_states
    assert entry.runner.finance.management_state(Profile.STRESS) is None


def test_original_partial_exit_factory_orders_close_then_cancel_and_same_p4_approves_both(
    partial_case: ManagementExitCase,
) -> None:
    close, cancel = partial_case.produced
    assert close.state == cancel.state
    assert close.state.profile is Profile.BASE
    assert close.state.entry_working
    assert close.observation == cancel.observation
    assert close.observation.channel is Tri.TRUE
    assert not close.observation.time_reached
    assert tuple(row.step.action for row in partial_case.produced) == (
        ManageAction.CLOSE,
        ManageAction.CANCEL_ENTRY,
    )
    assert close.step.reason is cancel.step.reason is ManageReason.PLAN_INVALIDATED
    assert close.intent.action is IntentAction.CLOSE
    assert cancel.intent.action is IntentAction.CANCEL_ENTRY
    assert cancel.intent.target_ref == close.state.entry_client_id
    for produced, decision in zip(partial_case.produced, partial_case.decisions, strict=True):
        view = produced.state.intent_state()
        assert view is not None
        assert produced.intent == management_intent(
            produced.state.entry.intent,
            trade_ref=produced.state.trade_ref,
            entry_client_id=produced.state.entry_client_id,
            state=view,
            step=produced.step,
            trigger_ref=partial_case.boundary.digest(),
            now_ns=partial_case.boundary.available_ns,
        )
        current = partial_case.risk_source.current_snapshot(
            event_order_key(partial_case.boundary),
            partial_case.entry.runner.clock,
        )
        assert decision.answer == decide(
            produced.intent,
            decision.inputs,
            partial_case.risk_source.limits,
            decision.pre_state,
            current.derived,
            current.policy,
            aggregate=current.aggregate,
        )
        assert decision.answer.verdict.decision is VerdictDecision.APPROVED
        assert decision.answer.verdict.effect is IntentEffect.RISK_REDUCING
        assert decision.answer.approval is None
        assert decision.answer.protection_approval is None
        assert decision.inputs.markets == ()
        assert current.observation is None
        assert current.derived is None
        assert current.policy.guard is None
        assert decision.source_publication.available_ns == partial_case.entry.filled_at.available_ns
        (held,) = decision.inputs.accounts[0].positions
        (working,) = decision.inputs.accounts[0].working_entries
        assert held.trade_ref == produced.state.trade_ref
        assert held.quantity == D(".001")
        assert working.client_order_id == produced.state.entry_client_id
        assert working.quantity > 0
        assert decision.context_json is None


def test_original_p4_refuses_cancel_targeting_actual_protection_instead_of_entry(
    partial_case: ManagementExitCase,
) -> None:
    _, cancel = partial_case.produced
    assert partial_case.entry.runner.finance is not None
    before = partial_case.entry.runner.finance.snapshots()
    base = next(row for row in before if row.profile is Profile.BASE)
    (stop,) = base.engine.algos
    view = cancel.state.intent_state()
    assert view is not None
    # The protection has an actual native identity, but it is not this owned
    # working entry. The original P4 target join must refuse its cancellation.
    wrong = management_intent(
        cancel.state.entry.intent,
        trade_ref=cancel.state.trade_ref,
        entry_client_id=stop.request.client_id,
        state=view,
        step=cancel.step,
        trigger_ref=partial_case.boundary.digest(),
        now_ns=partial_case.boundary.available_ns,
    )
    decision = evaluate_management(
        replace(cancel, intent=wrong),
        partial_case.risk_source,
        partial_case.entry.runner,
        partial_case.boundary,
        completed=partial_case.entry.completed,
    )
    assert decision.answer.verdict.decision is VerdictDecision.REJECTED
    assert decision.answer.verdict.reason_codes == (RiskCode.REDUCE_ONLY_REQUIRED,)
    assert partial_case.entry.runner.finance.snapshots() == before
