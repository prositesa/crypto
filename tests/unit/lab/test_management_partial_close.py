"""Original partial entry closes, then rechecks/cancels its remaining native order.

The synthetic native DATA goes through the original producer/risk/planners and
VenueCore. This is a direct management-controller control, not qualification of
the whole generated worker/archive route or a paired STRESS financial result.
"""

from dataclasses import dataclass
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.lab import FAMILY, KEY
from tests.unit.lab.management_case import ManagementExitCase, management_partial_exit_case
from tests.unit.lab.test_crp3_plan import MINUTES
from tests.unit.lab.test_financial_document import references
from tests.unit.lab.test_generated_worker import generated_batch
from tests.unit.lab.test_management_close import controller
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import AlgoStatus, OrderKind, OrderStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_plan import DispatchPlan, plan_management_entry_cancel
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.latency_model import Profile
from trader_domain.manage_vocab import ManageAction
from trader_domain.native_wire import decode_native_wire
from trader_domain.replay_events import AggTradePrint, event_order_key
from trader_domain.replay_merge import ReplayLoop
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import CancelRequest, OrderRequest
from trader_lab.finance import ReferenceEpisodeManagementSource, ReferenceFinanceSnapshot
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.generated_driver import GeneratedCaseDriver
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError

D = Decimal


@dataclass(frozen=True, slots=True)
class PartialClosed:
    case: ManagementExitCase
    driver: GeneratedCaseDriver
    base: ReferenceFinanceSnapshot
    stress: ReferenceFinanceSnapshot


@pytest.fixture(scope="module")
def closed() -> PartialClosed:
    # Independent financial-call allocation: close accept, entry cancellation,
    # then original fixed-stop cleanup. It is not a replay-event allocation.
    case = management_partial_exit_case(additional_financial_boundaries=3)
    driver = controller(case)
    finance = case.entry.runner.finance
    assert finance is not None
    before_stress = next(row for row in finance.snapshots() if row.profile is Profile.STRESS)
    driver.manage_at(Profile.BASE, case.boundary)
    base, stress = finance.snapshots()
    assert stress == before_stress
    return PartialClosed(case, driver, base, stress)


def test_cancel_rechecks_the_flat_account_and_remaining_owned_entry(
    closed: PartialClosed,
) -> None:
    trace = closed.driver.snapshot()
    close, cancel = trace.management_decisions
    assert tuple(row.produced.step.action for row in trace.management_decisions) == (
        ManageAction.CLOSE,
        ManageAction.CANCEL_ENTRY,
    )
    assert close.inputs.accounts[0].positions[0].quantity == D(".001")
    assert cancel.inputs.accounts[0].positions == ()
    (remaining,) = cancel.inputs.accounts[0].working_entries
    assert remaining.client_order_id == cancel.produced.state.entry_client_id
    assert remaining.quantity > 0
    assert cancel.inputs.now_utc_ns == closed.case.boundary.available_ns
    assert cancel.source_publication == close.source_publication
    assert cancel.source_publication.available_ns == closed.case.entry.filled_at.available_ns
    assert cancel != closed.case.decisions[1]
    current = closed.case.risk_source.current_snapshot(
        event_order_key(closed.case.boundary),
        closed.case.entry.runner.clock,
    )
    original = decide(
        cancel.produced.intent,
        cancel.inputs,
        closed.case.risk_source.limits,
        cancel.pre_state,
        current.derived,
        current.policy,
        aggregate=current.aggregate,
    )
    assert cancel.answer == original
    assert original.verdict.effect is IntentEffect.RISK_REDUCING
    assert original.verdict.decision is VerdictDecision.APPROVED
    assert original.approval is None
    assert original.protection_approval is None
    assert current.observation is None
    assert current.derived is None
    assert current.policy.guard is None
    assert cancel.inputs.markets == ()
    assert cancel.context_json is None


def test_exact_original_cancel_request_follows_the_small_close_and_precedes_stop_cleanup(
    closed: PartialClosed,
) -> None:
    trace = closed.driver.snapshot()
    close, cancel = trace.management_executions
    source = close.decision.produced.state
    assert isinstance(close.request, OrderRequest)
    assert close.request.reduce_only
    assert close.request.quantity == D(".001")
    assert close.native_order is not None
    assert close.native_order.status is OrderStatus.FILLED
    assert close.native_order.executed_quantity == D(".001")
    assert close.error_type is None
    assert isinstance(cancel.request, CancelRequest)
    entry = next(row for row in closed.base.engine.orders if row.order_id == source.entry_order_id)
<<<<<<< HEAD
    dispatch = source.entry.dispatch
    assert dispatch is not None
    expected = plan_management_entry_cancel(
        original_request=dispatch.request,
=======
    expected = plan_management_entry_cancel(
        original_request=entry.request,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        intent=cancel.decision.produced.intent,
        step=cancel.decision.produced.step,
    )
    assert cancel.request == expected
    assert set(cancel.request.model_dump()) == {
        "scope",
        "key",
        "dispatch_key",
        "client_id",
        "venue_order_id",
        "store",
    }
    assert "envelope" not in cancel.request.model_dump()
    assert cancel.request.store is OrderKind.ORDER
    assert cancel.request.dispatch_key.purpose is DispatchPurpose.CANCEL_ENTRY
    assert cancel.request.client_id == source.entry_client_id
    assert cancel.request.venue_order_id is None
    assert cancel.native_order == entry
    assert entry.status is OrderStatus.CANCELED
    assert entry.executed_quantity == D(".001")
    assert entry.request.quantity > entry.executed_quantity
    assert cancel.error_type is None
    assert closed.base.engine.quantity == 0
    assert len(closed.base.engine.fills) == 2
    (stop,) = closed.base.engine.algos
    assert stop.algo_id == source.stop_order_id
    assert stop.status is AlgoStatus.CANCELED
    assert close.boundary_index < cancel.boundary_index < len(closed.base.boundaries) - 1
    assert closed.base.boundaries[-1].kind == "CANCEL"
    assert closed.base.boundaries[-1].source_ref == stop.algo_id
    assert closed.base.management_prepared == closed.case.produced
    assert trace.management_pending_cancels == ()
    assert not closed.stress.engine.fills
    assert not closed.stress.management_executions


def test_original_sealed_partial_episode_retains_prepared_intents_and_both_native_operations(
    closed: PartialClosed,
) -> None:
    case, snapshot = closed.case, closed.base
    prefix = reference_lifecycle_prefix(snapshot)
    assert prefix.issues == ()
    assert prefix.open_episode is None
    (source,) = prefix.closed
    assert source.entry_fill_indices == (0,)
    assert source.exit_fill_indices == (1,)
    instrument = source.accepted.instrument
    assert instrument is not None
    job = case.entry.runner.job
    batch = generated_batch(job)
    bound = bind_reference_closure_candidate(
        source,
        snapshot,
        job=job,
        batch_id=batch.batch_id,
        instrument=instrument,
    )
    assert bound is not None
    document = financial_episode_document(job, bound, snapshot, references())
    assert document.management_source_wire is not None
    copied = decode_native_wire(
        TypeAdapter(ReferenceEpisodeManagementSource),
        document.management_source_wire,
    )
    assert copied.prepared == case.produced
    assert copied.decisions == snapshot.management_decisions
    assert copied.executions == snapshot.management_executions
    assert copied.states == snapshot.management_states
    assert copied.native_orders == snapshot.engine.orders
    assert copied.native_algos == snapshot.engine.algos
    assert copied.executions[0].native_order is not None
    assert copied.executions[1].native_order is not None
    assert isinstance(copied.executions[1].request, CancelRequest)
    assert copied.executions[1].native_order.status is OrderStatus.CANCELED
    assert document.net_r == bound.net_r
    assert document.native_cash_change == bound.native_cash_change
    bundle = JobBundle.build(job, (financial_episode_record(document, sequence=0),))
    wire = b"".join(bundle.lines())
    reopened = decode_bundle(wire, max_bytes=16 * 1024 * 1024, max_records=1)
    assert reopened == bundle
    assert reopened.seal.verify(job, reopened.manifest, reopened.records)
    assert len(reopened.records) == 1
    assert reopened.records[0].kind == "FINANCIAL_EPISODE"
    assert document.original_risk.original.profile is Profile.BASE


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_actual_pending_cancel_stop_retains_the_close_and_original_remaining_protection(
    stop: str,
) -> None:
    armed = False
    fired = False
    case: ManagementExitCase | None = None

    def cancelled() -> bool:
        nonlocal fired
        if not armed or case is None or case.entry.runner.finance is None:
            return False
        finance = case.entry.runner.finance
        position = finance.position(Profile.BASE)
        executions = finance.management_executions(Profile.BASE)
        if (
            fired
            or position.quantity != 0
            or position.working_entry_count == 0
            or len(executions) != 2
            or not isinstance(executions[-1].request, CancelRequest)
            or executions[-1].native_order is not None
        ):
            return False
        fired = True
        if stop == "cancel":
            return True
        clock = case.entry.runner.processing_clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(case.entry.runner.deadline_mono_ns - clock.monotonic_ns())
        return False

    case = management_partial_exit_case(additional_financial_boundaries=3, cancelled=cancelled)
    driver = controller(case)
    replay_ns = case.entry.runner.clock.now_utc_ns()
    armed = True
    error_type = RunnerCancelledError if stop == "cancel" else RunnerDeadlineError
    with pytest.raises(error_type) as caught:
        driver.manage_at(Profile.BASE, case.boundary)
    assert isinstance(caught.value, RunnerCancelledError | RunnerDeadlineError)
    assert fired
    trace = driver.snapshot()
    close, cancel = trace.management_executions
    assert close.native_order is not None
    assert close.native_order.status is OrderStatus.FILLED
    assert close.error_type is None
    assert isinstance(cancel.request, CancelRequest)
    assert cancel.native_order is None
    assert cancel.error_type == error_type.__name__
    assert cancel.decision.inputs.accounts[0].positions == ()
    assert cancel.decision.inputs.accounts[0].working_entries
    assert trace.management_pending_cancels == (trace.management_intents[1],)
    finance = case.entry.runner.finance
    assert finance is not None
    base, stress = finance.snapshots()
    assert base.engine.quantity == 0
    assert len(base.engine.fills) == 2
    assert base.management_prepared == case.produced
    assert base.management_executions == trace.management_executions
    original = next(
        row
        for row in base.engine.orders
        if row.order_id == cancel.decision.produced.state.entry_order_id
    )
    assert original.status is OrderStatus.PARTIALLY_FILLED
    (protection,) = base.engine.algos
    assert protection.status is AlgoStatus.NEW
    assert caught.value.finance[0].engine == base.engine
    assert not stress.engine.fills
    assert not stress.management_executions
    assert case.entry.runner.clock.now_utc_ns() == replay_ns


@dataclass(frozen=True, slots=True)
class AsyncPartialClosed:
    case: ManagementExitCase
    driver: GeneratedCaseDriver
    following: AggTradePrint
    before: ReferenceFinanceSnapshot
    between: ReferenceFinanceSnapshot
    after: ReferenceFinanceSnapshot


@pytest.fixture(scope="module")
def asynchronous() -> AsyncPartialClosed:
    # This capture and the model latency are declared before the job/manifest,
    # namespace or FIRE exists. The later actual order must have this ready time.
    latency = NS_PER_MS
    first_ns = (MINUTES + Timeframe.M15.one_minute_bars) * Timeframe.M1.milliseconds * NS_PER_MS
    following = AggTradePrint(
        exchange_ns=first_ns + latency,
        available_ns=first_ns + latency,
        key=KEY,
        family=FAMILY,
        epoch_id="synthetic-original-epoch",
        source_ref="synthetic-original-async-close-following-print",
        seq=MINUTES + 4 + Timeframe.M15.one_minute_bars,
        trade_id="synthetic-original-async-close-following-print",
        price=D(104),
        quantity=D(1),
        buyer_maker=False,
    )
    # Five financial calls: close accept; following print in each world;
    # original entry cancellation; original fixed-stop cleanup.
    case = management_partial_exit_case(
        additional_financial_boundaries=5,
        native_latency_ns=latency,
        following_events=(following,),
    )
    assert case.boundary.available_ns == first_ns
    driver = controller(case)
    finance = case.entry.runner.finance
    assert finance is not None
    driver.manage_at(Profile.BASE, case.boundary)
    before = next(row for row in finance.snapshots() if row.profile is Profile.BASE)
    assert tuple(row.produced.step.action for row in before.management_decisions) == (
        ManageAction.CLOSE,
    )
    assert driver.snapshot().management_pending_cancels == (case.produced[1],)
    for event in ReplayLoop(((following,),), case.entry.runner.clock):
        case.entry.runner.ingest_replay_event(event, case.entry.completed)
    between = next(row for row in finance.snapshots() if row.profile is Profile.BASE)
    assert finance.management_state(Profile.BASE) is None
    assert finance.working_management_orders(Profile.BASE) == ()
    driver.manage_at(Profile.BASE, following)
    after = next(row for row in finance.snapshots() if row.profile is Profile.BASE)
    return AsyncPartialClosed(case, driver, following, before, between, after)


def test_actual_pending_close_advances_at_declared_print_before_original_gtx_deadline(
    asynchronous: AsyncPartialClosed,
) -> None:
    case, following = asynchronous.case, asynchronous.following
    (submitted,) = asynchronous.before.management_executions
    original_submit = submitted.native_order
    assert original_submit is not None
    assert original_submit.status is OrderStatus.NEW
    assert original_submit.ready_ns == following.available_ns
    assert submitted.decision.event == case.boundary
    assert submitted.submitted_at_ns == case.boundary.available_ns
    assert asynchronous.before.engine.profile.latency_ns == NS_PER_MS
    assert asynchronous.before.engine.quantity == D(".001")
    assert len(asynchronous.before.engine.fills) == 1
    entry_result = next(row for row in case.entry.completed if row.profile is Profile.BASE)
    assert isinstance(entry_result.dispatch, DispatchPlan)
    due = entry_result.dispatch.entry_cancel_due_mono_ns
    assert due is not None
    assert case.entry.runner.clock.monotonic_ns() < due
    entry = next(
        row
        for row in asynchronous.between.engine.orders
        if row.order_id == submitted.decision.produced.state.entry_order_id
    )
    assert entry.request.price is not None
    assert following.price > entry.request.price
    assert entry.status is OrderStatus.PARTIALLY_FILLED
    assert entry.executed_quantity == D(".001")
    current_close = next(
        row
        for row in asynchronous.between.engine.orders
        if row.order_id == original_submit.order_id
    )
    assert current_close.status is OrderStatus.FILLED
    assert current_close.updated_ns == following.available_ns
    assert asynchronous.between.engine.quantity == 0
    assert len(asynchronous.between.engine.fills) == 2
    assert asynchronous.between.engine.fills[-1].order_id == current_close.order_id
    assert asynchronous.between.engine.fills[-1].utc_ns == following.exchange_ns
    assert asynchronous.between.engine.frame == asynchronous.before.engine.frame
    assert asynchronous.between.engine.book_sequence == asynchronous.before.engine.book_sequence
    assert asynchronous.between.engine.trade_sequence == following.seq
    assert asynchronous.between.boundaries[-1].kind == "PUBLIC_EVENT"
    assert asynchronous.between.boundaries[-1].source_ref == following.trade_id
    assert asynchronous.between.boundaries[-1].available_ns == following.available_ns
    assert case.entry.manifest.files[-1].end_ns > following.available_ns


def test_async_close_uses_original_book_liquidity_before_processing_new_trade_data(
    asynchronous: AsyncPartialClosed,
) -> None:
    submit = asynchronous.before.management_executions[0].native_order
    assert submit is not None
    audit = next(
        row for row in asynchronous.between.engine.fill_audits if row.order_id == submit.order_id
    )
    assert audit.source_event_ref == "book:501"
    assert audit.book_sequence == asynchronous.before.engine.book_sequence
    assert audit.trade_sequence is None
    assert audit.reason is None
    assert audit.utc_ns == asynchronous.following.exchange_ns
    assert not asynchronous.between.engine.fills[-1].maker


def test_queued_cancel_keeps_old_observation_and_identity_with_fresh_flat_p4_inputs(
    asynchronous: AsyncPartialClosed,
) -> None:
    case, following = asynchronous.case, asynchronous.following
    trace = asynchronous.driver.snapshot()
    close, cancel = trace.management_decisions
    original_cancel = case.produced[1]
    assert cancel.produced == original_cancel
    assert cancel.produced.intent.intent_id == original_cancel.intent.intent_id
    assert cancel.produced.state == close.produced.state
    assert cancel.produced.state.intent_state() is not None
    assert cancel.produced.observation.evaluated_at_ns == case.boundary.available_ns
    assert cancel.produced.observation.evaluated_at_ns < following.available_ns
    assert cancel.event == following
    assert cancel.inputs.now_utc_ns == following.available_ns
    assert cancel.inputs.accounts[0].positions == ()
    (working,) = cancel.inputs.accounts[0].working_entries
    assert working.client_order_id == original_cancel.state.entry_client_id
    assert working.quantity > 0
    current = case.risk_source.current_snapshot(event_order_key(following), case.entry.runner.clock)
    assert cancel.source_publication == current.publication
    assert cancel.answer == decide(
        original_cancel.intent,
        cancel.inputs,
        case.risk_source.limits,
        cancel.pre_state,
        current.derived,
        current.policy,
        aggregate=current.aggregate,
    )
    assert cancel.answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert cancel.answer.verdict.decision is VerdictDecision.APPROVED
    assert cancel.answer.approval is None
    assert cancel.context_json is None
    assert trace.management_pending_cancels == ()
    old_submit = asynchronous.after.management_executions[0].native_order
    assert old_submit is not None
    assert old_submit.status is OrderStatus.NEW
    native_cancel = asynchronous.after.management_executions[1]
    assert isinstance(native_cancel.request, CancelRequest)
    assert native_cancel.native_order is not None
    assert native_cancel.native_order.status is OrderStatus.CANCELED
    assert asynchronous.after.engine.quantity == 0
    assert all(state.quantity == 0 for state in asynchronous.after.management_states[1:])
    (stop,) = asynchronous.after.engine.algos
    assert stop.status is AlgoStatus.CANCELED
    assert asynchronous.after.management_prepared == case.produced
    assert asynchronous.after.management_decisions == trace.management_decisions
