"""Actual original managed entry -> reducing native close -> sealed/reopened DATA.

The source/registration/book observations are explicitly synthetic fixture DATA.
The real entry, economic exit, P4 answer, owner request and VenueCore produce the
results. These controls do not qualify a whole generated archive job or worker.
"""

from dataclasses import dataclass
<<<<<<< HEAD
from typing import TYPE_CHECKING
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

import pytest
from pydantic import TypeAdapter

from tests.unit.lab.management_case import (
    ManagementExitCase,
    management_exit_case,
    management_partial_exit_case,
)
from tests.unit.lab.test_financial_document import references
from tests.unit.lab.test_generated_driver import NoSignalInputs
from tests.unit.lab.test_generated_intent import declared_strategy, family_bytes
from tests.unit.lab.test_generated_worker import generated_batch
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import ManualClock
from trader_domain.crp3_economics import Crp3Economics
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_plan import plan_management_order, system_envelope
from trader_domain.guard_wire import GateEffect, GateOrigin
from trader_domain.lab_bundle import JobBundle, decode_bundle
from trader_domain.lab_financial_document import parse_financial_episode_document
from trader_domain.latency_model import Profile
from trader_domain.manage_vocab import ManageAction
from trader_domain.native_wire import decode_native_wire, native_wire
from trader_domain.replay_merge import ReplayClock
from trader_domain.venue_core import VenueCore
<<<<<<< HEAD
from trader_domain.venue_data import core_request_data
=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
from trader_lab.finance import ReferenceEpisodeManagementSource, ReferenceFinanceSnapshot
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.generated_driver import GeneratedAllocation, GeneratedCaseDriver
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError

<<<<<<< HEAD
if TYPE_CHECKING:
    from trader_domain.venue_core import CoreOrder
    from trader_domain.venue_models import OrderRequest

=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973

class OriginalManagementInputs(NoSignalInputs):
    """Only original already-produced economic/publication DATA, never a risk callback."""

    def __init__(self, case: ManagementExitCase) -> None:
        self.case, self.risk = case, case.risk_source

    def economics_for(self, profile: Profile, plan_id: str) -> Crp3Economics | None:
        if plan_id != self.case.entry.produced.intent.plan_id or not any(
            row.produced.state.profile is profile for row in self.case.decisions
        ):
            return None
        return self.case.entry.economics


def controller(case: ManagementExitCase, *, max_cases: int = 4) -> GeneratedCaseDriver:
    """Attach the actual management controller to its previously executed native DATA.

    The entry was produced by the original public fixture path. This control
    exercises manage_at itself, not a second complete single-pass entry replay.
    """
    entry, original = case.entry, case.entry.composer
    return GeneratedCaseDriver(
        entry.runner,
        original.definition,
        original.version,
        original.adaptation,
        entry.manifest,
        OriginalManagementInputs(case),
        key=entry.economics.key,
        allocation=GeneratedAllocation(
            max_events=entry.source.max_events,
            max_projections=entry.source.max_projections,
            max_plans=1,
            max_rule_observations=1,
            max_setups=1,
            max_cases=max_cases,
        ),
        family_rule_spec=family_bytes(original.definition),
        strategy=declared_strategy(entry.runner.job, original.definition),
    )


@dataclass(frozen=True, slots=True)
class ClosedManagementCase:
    original: ManagementExitCase
    driver: GeneratedCaseDriver
    snapshots: tuple[ReferenceFinanceSnapshot, ...]


@pytest.fixture(scope="module")
def closed() -> ClosedManagementCase:
    # Two actual owner close accepts and two public fixed-stop cancellations.
    case = management_exit_case(additional_financial_boundaries=4)
    driver = controller(case)
    for profile in (Profile.BASE, Profile.STRESS):
        driver.manage_at(profile, case.boundary)
    assert case.entry.runner.finance is not None
    return ClosedManagementCase(case, driver, case.entry.runner.finance.snapshots())


<<<<<<< HEAD
def _assert_native_close_data(
    native: "CoreOrder", entry: "CoreOrder", request: "OrderRequest", *, at_ns: int
) -> None:
    assert native.status is OrderStatus.FILLED
    assert native.ready_ns == at_ns
    assert native.updated_ns == at_ns
    assert entry.request.envelope is None
    assert native.request == core_request_data(request)
    assert native.request.envelope is None


=======
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
def test_owner_planner_native_close_and_public_protection_cleanup(
    closed: ClosedManagementCase,
) -> None:
    case = closed.original
    assert case.entry.runner.finance is not None
    trace = closed.driver.snapshot()
    assert trace.management_intents == case.produced
    assert trace.management_decisions == case.decisions
    assert len(trace.management_executions) == 2
    for snapshot, decision in zip(closed.snapshots, case.decisions, strict=True):
        (execution,) = snapshot.management_executions
        source = decision.produced.state
        entry = next(row for row in snapshot.engine.orders if row.order_id == source.entry_order_id)
<<<<<<< HEAD
        dispatch = source.entry.dispatch
        assert dispatch is not None
        original_request = dispatch.request
        assert entry.request == core_request_data(original_request)
        request = plan_management_order(
            original_request=original_request,
=======
        request = plan_management_order(
            original_request=entry.request,
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
            intent=decision.produced.intent,
            step=decision.produced.step,
            scope=entry.request.scope,
            key=entry.request.key,
            entry_side=entry.request.side,
        )
        assert execution.request == request
        assert execution.decision == decision
        assert execution.error_type is None
        assert execution.native_order is not None
<<<<<<< HEAD
        _assert_native_close_data(
            execution.native_order, entry, request, at_ns=case.boundary.available_ns
        )
=======
        assert execution.native_order.status is OrderStatus.FILLED
        assert execution.native_order.ready_ns == case.boundary.available_ns
        assert execution.native_order.updated_ns == case.boundary.available_ns
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        assert (
            execution.native_order.request.dispatch_key.purpose is DispatchPurpose.MANAGEMENT_CLOSE
        )
        assert request.envelope is not None
<<<<<<< HEAD
        assert original_request.envelope is not None
        assert request.envelope == system_envelope(original_request.envelope)
=======
        assert entry.request.envelope is not None
        assert request.envelope == system_envelope(entry.request.envelope)
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        assert request.envelope.origin is GateOrigin.SYSTEM
        assert request.envelope.effect is GateEffect.RISK_REDUCING
        assert request.envelope.authority_ref is None
        assert request.reduce_only
        assert request.quantity == source.quantity
        assert snapshot.engine.quantity == 0
        assert len(snapshot.engine.fills) == 2
        assert snapshot.engine.fills[-1].order_id == execution.native_order.order_id
        assert not snapshot.engine.fills[-1].maker
        assert snapshot.engine.fills[-1].commission > 0
        assert snapshot.management_states[-1].quantity == 0
        assert snapshot.management_states[-1].state_ver > source.state_ver
        assert snapshot.management_states[-1].intent_state() is None
        assert all(algo.status is not AlgoStatus.NEW for algo in snapshot.engine.algos)
        (stop,) = snapshot.engine.algos
        assert stop.status is AlgoStatus.CANCELED
        assert stop.algo_id == source.stop_order_id
        assert snapshot.boundaries[-1].source_ref == source.stop_order_id
        assert snapshot.boundaries[-1].kind == "CANCEL"
        prefix = reference_lifecycle_prefix(snapshot)
        assert prefix.issues == ()
        assert prefix.open_episode is None
        (episode,) = prefix.closed
        assert episode.entry_fill_indices == (0,)
        assert episode.exit_fill_indices == (1,)
        assert case.entry.runner.finance.management_state(snapshot.profile) is None


def test_original_management_source_seals_and_reopens_with_native_restart(
    closed: ClosedManagementCase,
) -> None:
    case, snapshots = closed.original, closed.snapshots
    finance = case.entry.runner.finance
    assert finance is not None
    job, rows = case.entry.runner.job, []
    batch = generated_batch(job)
    for index, snapshot in enumerate(snapshots):
        source = reference_lifecycle_prefix(snapshot).closed[0]
        instrument = source.accepted.instrument
        assert instrument is not None
        bound = bind_reference_closure_candidate(
            source, snapshot, job=job, batch_id=batch.batch_id, instrument=instrument
        )
        assert bound is not None
        document = financial_episode_document(job, bound, snapshot, references())
        assert document.management_source_wire is not None
        original = decode_native_wire(
            TypeAdapter(ReferenceEpisodeManagementSource), document.management_source_wire
        )
        assert original.states == snapshot.management_states
        assert original.executions == snapshot.management_executions
        assert original.prepared == snapshot.management_prepared
        assert original.native_orders == snapshot.engine.orders
        assert original.native_algos == snapshot.engine.algos
        assert original.indexed_boundaries[-1] == (
            len(snapshot.boundaries) - 1,
            snapshot.boundaries[-1],
        )
        assert document.native_cash_change == bound.native_cash_change
        assert document.net_r == bound.net_r
        assert document.original_risk == bound.original_risk
        assert parse_financial_episode_document(document.canonical_bytes()) == document
        rows.append(financial_episode_record(document, sequence=index))
        native_clock = ReplayClock(finance.original.initial_state.last_observed_ns)
        native_clock.advance_to(snapshot.engine.last_time_ns)
        restarted = VenueCore.restore_snapshot(
            snapshot.engine,
            native_clock,
            initial_wallet=finance.original.seed.starting_equity_usd,
            initial_collateral=finance.original.isolated_collateral,
            initial_leverage=finance.original.leverage,
        )
        assert restarted.export_state() == snapshot.engine
        assert restarted.quantity == 0
        assert all(algo.status is not AlgoStatus.NEW for algo in restarted.algos.values())
    bundle = JobBundle.build(job, rows)
    wire = b"".join(bundle.lines())
    reopened = decode_bundle(wire, max_bytes=16 * 1024 * 1024, max_records=2)
    assert reopened == bundle
    assert reopened.seal.verify(job, reopened.manifest, reopened.records)
    for row, snapshot in zip(reopened.records, snapshots, strict=True):
        assert row.kind == "FINANCIAL_EPISODE"
        assert row.document.management_source_wire is not None
        assert row.document.management_source_wire == native_wire(
            TypeAdapter(ReferenceEpisodeManagementSource),
            decode_native_wire(
                TypeAdapter(ReferenceEpisodeManagementSource), row.document.management_source_wire
            ),
        )
        assert row.document.original_risk.original.profile is snapshot.profile


def test_legacy_document_omits_absent_management_source(closed: ClosedManagementCase) -> None:
    document = financial_episode_document
    snapshot = closed.snapshots[0]
    # The original management join is needed to identify this management exit,
    # so legacy omission is checked on the actual old canonical document bytes.
    source = reference_lifecycle_prefix(snapshot).closed[0]
    instrument = source.accepted.instrument
    assert instrument is not None
    job = closed.original.entry.runner.job
    bound = bind_reference_closure_candidate(
        source, snapshot, job=job, batch_id=generated_batch(job).batch_id, instrument=instrument
    )
    assert bound is not None
    actual = document(job, bound, snapshot, references())
    old = canonical_bytes(actual.model_dump(mode="json", exclude={"management_source_wire"}))
    reopened = parse_financial_episode_document(old)
    assert reopened.management_source_wire is None
    assert reopened.canonical_bytes() == old


@pytest.mark.parametrize("stop", ["cancel", "deadline"])
def test_earlier_actual_close_and_new_request_survive_stop_before_second_native_call(
    stop: str,
) -> None:
    cancelled = False
    case = management_exit_case(additional_financial_boundaries=4, cancelled=lambda: cancelled)
    finance = case.entry.runner.finance
    assert finance is not None

    def checkpoint() -> None:
        case.entry.runner.checkpoint(case.entry.completed)

    first, second = case.decisions
    finance.apply_management(first, finance.management_order(first), checkpoint=checkpoint)
    request = finance.management_order(second)
    before = finance.snapshots()
    error_type: type[RunnerCancelledError | RunnerDeadlineError]
    if stop == "cancel":
        cancelled = True
        error_type = RunnerCancelledError
    else:
        clock = case.entry.runner.processing_clock
        assert isinstance(clock, ManualClock)
        clock.advance_ns(case.entry.runner.deadline_mono_ns - clock.monotonic_ns())
        error_type = RunnerDeadlineError
    with pytest.raises(error_type) as caught:
        finance.apply_management(second, request, checkpoint=checkpoint)
    assert isinstance(caught.value, RunnerCancelledError | RunnerDeadlineError)
    assert caught.value.completed == case.entry.completed
    after = finance.snapshots()
    assert after[0] == before[0]
    assert after[0].engine.quantity == 0
    assert after[1].engine == before[1].engine
    (attempt,) = after[1].management_executions
    assert attempt.decision == second
    assert attempt.request == request
    assert attempt.native_order is None
    assert attempt.error_type == error_type.__name__


def test_real_financial_budget_refusal_keeps_completed_first_profile() -> None:
    case = management_exit_case(additional_financial_boundaries=2)
    finance = case.entry.runner.finance
    assert finance is not None

    def checkpoint() -> None:
        case.entry.runner.checkpoint(case.entry.completed)

    first, second = case.decisions
    finance.apply_management(first, finance.management_order(first), checkpoint=checkpoint)
    before = finance.snapshots()
    with pytest.raises(ValueError, match="caller-admitted allocation"):
        finance.apply_management(second, finance.management_order(second), checkpoint=checkpoint)
    after = finance.snapshots()
    assert after[0] == before[0]
    assert after[1].engine == before[1].engine
    assert after[1].management_executions[-1].error_type == "ValueError"
    assert after[1].management_executions[-1].native_order is None


def test_partial_keeps_original_steps_at_actual_financial_budget_refusal() -> None:
    case = management_partial_exit_case()
    driver = controller(case)
    finance = case.entry.runner.finance
    assert finance is not None
    before = finance.snapshots()
    with pytest.raises(ValueError, match="caller-admitted allocation"):
        driver.manage_at(Profile.BASE, case.boundary)
    trace = driver.snapshot()
    assert tuple(row.step.action for row in trace.management_intents) == (
        ManageAction.CLOSE,
        ManageAction.CANCEL_ENTRY,
    )
    assert len(trace.management_decisions) == 1
    assert trace.management_decisions[0].produced.step.action is ManageAction.CLOSE
    assert trace.management_pending_cancels == (trace.management_intents[1],)
    (attempt,) = trace.management_executions
    assert attempt.error_type == "ValueError"
    assert attempt.native_order is None
    for actual, original in zip(finance.snapshots(), before, strict=True):
        assert actual.engine == original.engine
        assert actual.boundaries == original.boundaries
