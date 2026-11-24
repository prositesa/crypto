"""Real delayed-fill protection, with bounded first-cause forwarding during repair."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import traceback
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_market_delivery as delivery
from trader.adapters.paper.venue import PaperVenue
from trader.execution import protection as protection_module
from trader.execution.guard import Guard
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import NativePaperSystemPhase, prepare_native_paper_system
from trader.store.repos import paper as paper_repository_module
from trader.store.repos.events import read_events
from trader.store.repos.paper_risk import PaperRiskRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.retained_job import RetainedJob
from trader_domain import exec_plan as plan_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import ProtectionPlan, plan_protection
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import AlgoRequest, OrderRequest

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        NativePaperWork,
        PaperSystemCalculation,
        _NativePaperSystemInput,
    )
    from trader.risk.paper_config import NativePaperConfigurationWork
    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper_protection import PaperProtectionOrigin
    from trader.store.repos.paper_risk import PaperRiskEvent
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperEngineRecord, PaperSaved
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.venue_models import VenuePosition, VenueScope

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


def _error(error: BaseException) -> dict[str, object]:
    return {
        "type": type(error).__name__,
        "message": str(error),
        "trace": [
            {"path": frame.filename, "line": frame.lineno, "name": frame.name}
            for frame in traceback.extract_tb(error.__traceback__)[-10:]
        ],
    }


def _scope_facts(scope: VenueScope) -> dict[str, str]:
    return {
        "book": scope.book.value,
        "venue_id": scope.venue_id.value,
        "segment": scope.segment.value,
    }


def _engine_facts(engine: PaperEngineRecord) -> dict[str, Any]:
    frame = engine.frame
    return {
        "scope": _scope_facts(engine.profile.capabilities.scope),
        "key": {"segment": engine.profile.key.segment.value, "symbol": engine.profile.key.symbol},
        "profile": engine.profile.model_dump(mode="json"),
        "wallet": str(engine.wallet),
        "collateral": str(engine.collateral),
        "leverage": engine.leverage,
        "quantity": str(engine.quantity),
        "entry_price": None if engine.entry_price is None else str(engine.entry_price),
        "frame": None
        if frame is None
        else {
            "sequence": frame.sequence,
            "utc_ns": frame.utc_ns,
            "mark_price": str(frame.mark_price),
            "contract_price": str(frame.contract_price),
            "bids": [[str(level.price), str(level.quantity)] for level in frame.bids],
            "asks": [[str(level.price), str(level.quantity)] for level in frame.asks],
        },
        "captured_utc_ns": engine.captured_utc_ns,
        "last_time_ns": engine.last_time_ns,
        "book_update_id": engine.book_update_id,
        "mark_event_ms": engine.mark_event_ms,
        "contract_event_ms": engine.contract_event_ms,
    }


def _saved_engine_basis(
    origin: PaperProtectionOrigin, position: VenuePosition | None
) -> dict[str, Any]:
    saved = origin.saved
    engines = saved.transition.state.engines
    matches = (
        []
        if position is None
        else [
            engine
            for engine in engines
            if engine.profile.key == position.key
            and engine.profile.capabilities.scope == position.scope
        ]
    )
    agreement: dict[str, bool] = {}
    reason = "MISSING_PLAN_POSITION" if position is None else "MISSING_OR_AMBIGUOUS_SAVED_ENGINE"
    if position is not None and len(matches) == 1:
        engine = matches[0]
        agreement = {
            "quantity": engine.quantity == position.signed_quantity,
            "entry_price": engine.entry_price == position.entry_price,
            "family": engine.profile.family == position.family,
            "leverage": engine.leverage == position.leverage,
            "mark_price": engine.frame is not None
            and engine.frame.mark_price == position.mark_price,
        }
        if engine.quantity == 0:
            reason = "FLAT"
        elif engine.entry_price is None or engine.frame is None:
            reason = "MISSING_ENTRY_OR_FRAME"
        elif not all(agreement.values()):
            reason = "POSITION_MISMATCH"
        else:
            reason = "MATCHED_NONFLAT_SAVED_FACTS_PENDING_CLASSIFICATION"
    return {
        "saved_event_id": saved.event_id,
        "saved_sequence": saved.sequence,
        "saved_audit_sequence": saved.audit_sequence,
        "operation": saved.transition.operation,
        "operation_id": saved.transition.operation_id,
        "transition_utc_ns": saved.transition.utc_ns,
        "scope": _scope_facts(saved.transition.state.scope),
        "calibration": saved.transition.state.calibration,
        "position": None if position is None else position.model_dump(mode="json"),
        "matching_engines": len(matches),
        "agreement": agreement,
        "basis": reason,
        "liquidation_status": "UNKNOWN",
        "engines": [_engine_facts(engine) for engine in engines],
    }


def _failure_budget_facts(error: BaseException, job: Any) -> dict[str, Any]:
    """Retain only existing scalar wait locals and actual post-revocation flags."""
    frames = []
    work = None
    trace = error.__traceback__
    while trace is not None:
        local = trace.tb_frame.f_locals
        if "now" in local and "captured" in local and "system" in local:
            frames.append(
                {
                    "kind": "system_commit",
                    "now_ns": local["now"],
                    "captured_deadline_ns": local["captured"].deadline_ns,
                }
            )
        if "deadline" in local and "wait_ms" in local and "work" in local:
            frames.append(
                {
                    "kind": "runtime_wait",
                    "deadline_ns": local["deadline"],
                    "wait_ms": local["wait_ms"],
                }
            )
            work = local["work"]
        trace = trace.tb_next
    native = None if job is None else job._native
    return {
        "scalar_frames": frames,
        "flags_observed_at": "place_exception_after_runtime_revocation",
        "native_present": native is not None,
        "native_running": None if native is None else native.running(),
        "native_done": None if native is None else native.done(),
        "pending": None if job is None else job.pending,
        "uncollected": None if job is None else job.uncollected,
        "physical_receipt_present": None if work is None else work._physical_commit is not None,
    }


def _uncapped_budget_interval(
    calls: dict[str, dict[str, float | int]], first: str, second: str, wait_ms: int
) -> float | None:
    before, after = calls.get(first), calls.get(second)
    if before is None or after is None or before["deadline_ns"] != after["deadline_ns"]:
        return None
    cap_s = wait_ms / 1000
    initial, final = before["remaining_s"], after["remaining_s"]
    if initial >= cap_s or final >= cap_s or final > initial:
        return None
    return (initial - final) * 1000


def _new_cost_aggregates() -> dict[str, Any]:
    return {
        "semantics": "HIERARCHICAL_INCLUSIVE_NONADDITIVE",
        "clock_role": "DIAGNOSTIC_ONLY_NOT_CONTROL",
        "diagnostic_overhead": "NOT_ISOLATED",
        "late_physical_body_may_outlive_call": True,
        "pure_executor_queue_ns": "UNKNOWN",
        "json_cpu_ns": "UNMEASURED",
        "inline_writer_calls_unmeasured": 0,
        "spans": {
            name: {
                "started": 0,
                "completed": 0,
                "exceptions": 0,
                "wall_ns_inclusive": 0,
                "thread_cpu_ns_inclusive": None if name == "writer_admission_queue_prelude" else 0,
                "max_wall_ns_inclusive": 0,
            }
            for name in (
                "retained_worker",
                "writer_call",
                "writer_admission_queue_prelude",
                "writer_operation",
                "repository_sync",
                "repository_sync.read_events",
                "repository_consume",
                "journal_capture_source",
                "journal_publish_pending",
                "prepare_native_paper_system",
            )
        },
    }


def _begin_cost(row: dict[str, Any], name: str) -> tuple[int, int]:
    row["performance"]["spans"][name]["started"] += 1
    return perf_counter_ns(), thread_time_ns()


def _finish_cost(row: dict[str, Any], name: str, started: tuple[int, int], *, failed: bool) -> None:
    wall_ns, cpu_ns = perf_counter_ns() - started[0], thread_time_ns() - started[1]
    span = row["performance"]["spans"][name]
    span["completed"] += 1
    span["exceptions"] += int(failed)
    span["wall_ns_inclusive"] += wall_ns
    span["thread_cpu_ns_inclusive"] += cpu_ns
    span["max_wall_ns_inclusive"] = max(span["max_wall_ns_inclusive"], wall_ns)


def _cost_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    cost = row["performance"]
    return {
        **{name: value for name, value in cost.items() if name != "spans"},
        "spans": {name: span.copy() for name, span in cost["spans"].items()},
    }


def _retained_budget_report(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    report = []
    for job in jobs:
        row = {name: value for name, value in job.items() if not name.startswith("_")}
        work = job.get("_work")
        if work is not None:
            row["work_kind"] = work._kind.value
            captured = work._capture.system
            if captured is not None:
                row["system_phase"] = captured.phase.value
                row["dispatch_key"] = repr(captured.record.key)
                row["captured_deadline_ns"] = captured.deadline_ns
                row["origin_json_characters"] = len(captured.origin_json)
        row["retained_queue_ms"] = _uncapped_budget_interval(
            row["calls"], "start", "worker", row["wait_ms"]
        )
        row["caller_start_to_collect_ms"] = _uncapped_budget_interval(
            row["calls"], "start", "collect", row["wait_ms"]
        )
        row["pure_json_cpu_time"] = "UNMEASURED"
        row["performance"] = _cost_snapshot(job)
        errors = job.get("_errors", {})
        row["original_seconds_errors"] = {role: _error(error) for role, error in errors.items()}
        report.append(row)
    return report


def _partial_budget_snapshot(
    row: dict[str, Any], event_overflow: int, reason: str
) -> dict[str, Any]:
    """Copy bounded recorded scalars only; concurrent worker updates remain partial."""
    jobs = []
    for job in row["_budget_jobs"][:4]:
        calls = job["calls"].copy()
        association = None
        if reason in {
            "first_place_functional_watchdog",
            "original_place_exception",
            "initial_settings_exception",
        }:
            work = job.get("_work")
            captured = None if work is None else getattr(work, "_capture", None)
            system = None if captured is None else getattr(captured, "system", None)
            kind = None if work is None else getattr(work, "_kind", None)
            association = {
                "observation_boundary": reason,
                "work_argument_present": job["work_argument_present"],
                "work_type": None if work is None else type(work).__name__,
                "work_kind": None if kind is None else kind.value,
                "system_phase": None if system is None else system.phase.value,
                "dispatch_purpose": None if system is None else system.record.key.purpose.value,
                "captured_deadline_ns": None if system is None else system.deadline_ns,
                "origin_json_characters": None if system is None else len(system.origin_json),
            }
        jobs.append(
            {
                "wait_ms": job["wait_ms"],
                "phase": job.get("last_phase", "UNKNOWN"),
                "calls": {
                    role: calls[role].copy()
                    for role in ("start", "worker", "collect")
                    if role in calls
                },
                "repeated_calls": job["repeated_calls"].copy(),
                "original_seconds_error_roles": list(job.get("_errors", {}).copy()),
                "after_subject_horizon_association": association,
                "performance": _cost_snapshot(job),
            }
        )
    failure = row.get("budget_at_error")
    target = row.get("_budget_target")
    native = None if target is None else target._native
    return {
        "reason": reason,
        "diagnostic_role": row["diagnostic_role"],
        "completeness": "PARTIAL_NOT_ATOMIC",
        "unobserved": "UNKNOWN",
        "pre_place_hang": "UNKNOWN_NO_WATCHDOG_BEFORE_FIRST_PLACE",
        "watchdog_delay_ms": None
        if row["kind"] == "initial_settings"
        else FUNCTIONAL_JOURNAL_WAIT_MS,
        "place_phase": row["observation_phase"] if row["kind"] == "place" else None,
        "observation_phase": row["observation_phase"],
        "first_fill_ns": row["first_fill_ns"],
        "deadline_ns": row["deadline_ns"],
        "event_overflow": event_overflow,
        "budget_job_overflow": row["budget_job_overflow"],
        "jobs": jobs,
        "current_runtime_job_at_callback": None
        if reason != "first_place_functional_watchdog"
        else {
            "association": "same runtime job handle; captured operation not inferred",
            "present": target is not None,
            "native_present": native is not None,
            "native_running": None if native is None else native.running(),
            "native_done": None if native is None else native.done(),
        },
        "original_exception_type": row.get("original_exception_type"),
        "error_flags": None
        if failure is None
        else {
            name: failure[name]
            for name in (
                "flags_observed_at",
                "native_present",
                "native_running",
                "native_done",
                "pending",
                "uncollected",
                "physical_receipt_present",
            )
        },
        "scalar_wait_frames": [] if failure is None else failure["scalar_frames"][:4],
    }


@pytest.fixture
def protection_cause(  # noqa: C901, PLR0915 -- One bounded temporary install/teardown; all original returns/exceptions forwarded unchanged.
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    plan = plan_protection
    build = plan_module._build_protection
    answer = PaperVenue._venue_answer
    place = protection_module.ProtectionDesk._place_stop_once
    run_job = Guard._run
    run_due = Guard.run_due
    submit = source_module.submit_protection
    now = protection_module.ProtectionDesk._now
    seconds = RetainedJob._seconds
    retained_run = RetainedJob._run
    writer_call = WriterThread.call
    repository_sync = paper_repository_module.PaperRepository._sync
    repository_consume = paper_repository_module.PaperRepository._consume
    journal_capture_source = PaperRiskRepository.capture_source
    journal_publish_pending = PaperRiskRepository.publish_pending
    prepare_system = prepare_native_paper_system
    runtime_observe = NativePaperRuntime._observe
    # paper.py binds this exact defining function; patch only its local callsite alias.
    repository_read_events = read_events
    cost_scope = threading.local()
    active_place: dict[int, dict[str, Any]] = {}
    budget_target: Any = None
    budget_place: dict[str, Any] | None = None
    budget_thread: int | None = None
    budget_writer: WriterThread | None = None
    budget_repository: paper_repository_module.PaperRepository | None = None
    watchdog: asyncio.TimerHandle | None = None
    exception_snapshot_emitted = False
    initial_exception_snapshot_emitted = False
    initial_row: dict[str, Any] | None = None
    initial_runtime: NativePaperRuntime | None = None
    initial_key: Any = None
    initial_tx1_seen = initial_tx2_seen = False
    job_slots_used = job_overflow_total = 0
    overflow = 0

    def append(row: dict[str, Any]) -> None:
        nonlocal overflow
        if len(rows) < 16:
            rows.append(row)
        else:
            overflow += 1

    def emit_budget_snapshot(row: dict[str, Any], reason: str) -> None:
        snapshot = _partial_budget_snapshot(row, overflow, reason)
        snapshot["total_job_slots_used"] = job_slots_used
        snapshot["total_job_overflow"] = job_overflow_total
        with capfd.disabled():
            print(  # noqa: T201 -- One small partial snapshot must survive outer cleanup hangs.
                "FILL-PROTECTION-BUDGET-PARTIAL " + json.dumps(snapshot, sort_keys=True),
                flush=True,
            )

    def observed_now(desk: Any) -> int:
        value = now(desk)
        row = active_place.get(id(desk))
        if row is not None:
            row.setdefault("actual_first_now_ns", value)
        return value

    def observed_plan(context: Any, fills: Any, capabilities: Any) -> Any:
        result = plan(context, fills, capabilities)
        # Hold the existing immutable planning DATA; decompose only after the horizon.
        append({"kind": "plan", "context": context, "result": result})
        return result

    def observed_build(context: Any, fills: Any, capabilities: Any) -> Any:
        try:
            return build(context, fills, capabilities)
        except (ValueError, TypeError, AttributeError, ArithmeticError) as error:
            append({"kind": "original_build_exception", "original_exception": error})
            raise

    def observed_answer(
        venue: Any, cause: str, snapshot: Any = None, *, code: int | None = None
    ) -> Any:
        if cause == "invalid_request_or_market_state":
            append({"kind": "original_venue_refusal", "original_exception": sys.exception()})
        return answer(venue, cause, snapshot, code=code)

    async def observed_observe(
        runtime: NativePaperRuntime,
        operation: Callable[[], object],
        *,
        wait_ms: int,
        work: NativePaperWork | NativePaperConfigurationWork | None = None,
    ) -> object:
        nonlocal initial_row, initial_runtime, initial_key, initial_tx1_seen, initial_tx2_seen
        nonlocal initial_exception_snapshot_emitted
        nonlocal budget_target, budget_place, budget_thread, budget_writer, budget_repository
        captured = getattr(getattr(work, "_capture", None), "system", None)
        if captured is None or captured.record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE:
            return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        phase = captured.phase
        if phase not in (NativePaperSystemPhase.TX1, NativePaperSystemPhase.TX2):
            return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        if initial_runtime is None:
            initial_runtime, initial_key = runtime, captured.record.key
        if (
            runtime is not initial_runtime
            or captured.record.key != initial_key
            or (phase is NativePaperSystemPhase.TX1 and initial_tx1_seen)
            or (phase is NativePaperSystemPhase.TX2 and initial_tx2_seen)
        ):
            return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        if phase is NativePaperSystemPhase.TX1:
            initial_tx1_seen = True
        else:
            initial_tx2_seen = True
        if initial_row is None:
            initial_row = {
                "kind": "initial_settings",
                "diagnostic_role": "INITIAL_SETTINGS",
                "deadline_ns": captured.deadline_ns,
                "first_fill_ns": None,
                "_budget_jobs": [],
                "_budget_current": None,
                "_budget_target": runtime._job,
                "budget_job_overflow": 0,
                "phase_deadlines_ns": {},
            }
            append(initial_row)
        row = initial_row
        row["observation_phase"] = phase.value + "_entered"
        row["phase_deadlines_ns"][phase.value] = captured.deadline_ns
        previous_budget = (
            budget_target,
            budget_place,
            budget_thread,
            budget_writer,
            budget_repository,
        )
        budget_target, budget_place, budget_thread = runtime._job, row, threading.get_ident()
        budget_writer, budget_repository = runtime._writer, runtime._paper
        try:
            result = await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        except BaseException as error:
            row["observation_phase"] = phase.value + "_raised"
            row["original_exception"] = error
            row["original_exception_type"] = type(error).__name__
            row["budget_at_error"] = _failure_budget_facts(error, runtime._job)
            if not initial_exception_snapshot_emitted:
                initial_exception_snapshot_emitted = True
                emit_budget_snapshot(row, "initial_settings_exception")
            raise
        else:
            row["observation_phase"] = phase.value + "_returned"
            return result
        finally:
            budget_target, budget_place, budget_thread, budget_writer, budget_repository = (
                previous_budget
            )

    def observed_retained_run[T](
        job: RetainedJob[T], operation: Callable[[], T], deadline_ns: int
    ) -> T:
        place_row = budget_place
        current = None if place_row is None else place_row["_budget_current"]
        if job is not budget_target or current is None:
            return retained_run(job, operation, deadline_ns)
        previous = getattr(cost_scope, "current", None)
        cost_scope.current = current, budget_writer, budget_repository
        started = _begin_cost(current, "retained_worker")
        failed = True
        try:
            result: T = retained_run(job, operation, deadline_ns)
            failed = False
            return result
        finally:
            _finish_cost(current, "retained_worker", started, failed=failed)
            cost_scope.current = previous

    def observed_writer_call[T](
        owner: WriterThread,
        operation: Callable[[WriterConnection], T],
        *,
        wait_timeout_ms: int | None = None,
    ) -> T:
        context = getattr(cost_scope, "current", None)
        if context is None or owner is not context[1]:
            return writer_call(owner, operation, wait_timeout_ms=wait_timeout_ms)
        current = context[0]
        if threading.get_ident() == owner._owner:
            current["performance"]["inline_writer_calls_unmeasured"] += 1
            return writer_call(owner, operation, wait_timeout_ms=wait_timeout_ms)
        started = _begin_cost(current, "writer_call")

        def measured_operation(writer: WriterConnection) -> T:
            previous = getattr(cost_scope, "current", None)
            previous_depth = getattr(cost_scope, "sync_depth", 0)
            cost_scope.current, cost_scope.sync_depth = context, 0
            body_started = _begin_cost(current, "writer_operation")
            # Original _work invokes this after require_full: this is not pure queue.
            elapsed = body_started[0] - started[0]
            prelude = current["performance"]["spans"]["writer_admission_queue_prelude"]
            prelude["started"] += 1
            prelude["completed"] += 1
            prelude["wall_ns_inclusive"] += elapsed
            prelude["max_wall_ns_inclusive"] = max(prelude["max_wall_ns_inclusive"], elapsed)
            failed = True
            try:
                result = operation(writer)
                failed = False
                return result
            finally:
                _finish_cost(current, "writer_operation", body_started, failed=failed)
                cost_scope.current, cost_scope.sync_depth = previous, previous_depth

        failed = True
        try:
            result = writer_call(owner, measured_operation, wait_timeout_ms=wait_timeout_ms)
            failed = False
            return result
        finally:
            _finish_cost(current, "writer_call", started, failed=failed)

    def observed_sync(
        repository: paper_repository_module.PaperRepository,
        writer: WriterConnection,
        scopes: Iterable[VenueScope],
    ) -> None:
        context = getattr(cost_scope, "current", None)
        if context is None or repository is not context[2] or writer is not context[1]._writer:
            return repository_sync(repository, writer, scopes)
        current = context[0]
        depth = getattr(cost_scope, "sync_depth", 0)
        cost_scope.sync_depth = depth + 1
        started = _begin_cost(current, "repository_sync")
        failed = True
        try:
            repository_sync(repository, writer, scopes)
            failed = False
        finally:
            _finish_cost(current, "repository_sync", started, failed=failed)
            cost_scope.sync_depth = depth

    def observed_read_events(
        handle: ReaderConnection | WriterConnection, *, after: int, limit: int
    ) -> tuple[OutboxEvent, ...]:
        context = getattr(cost_scope, "current", None)
        if (
            context is None
            or not getattr(cost_scope, "sync_depth", 0)
            or handle is not context[1]._writer
        ):
            return repository_read_events(handle, after=after, limit=limit)
        current = context[0]
        started = _begin_cost(current, "repository_sync.read_events")
        failed = True
        try:
            result = repository_read_events(handle, after=after, limit=limit)
            failed = False
            return result
        finally:
            _finish_cost(current, "repository_sync.read_events", started, failed=failed)

    def observed_consume(
        repository: paper_repository_module.PaperRepository, writer: WriterConnection
    ) -> None:
        context = getattr(cost_scope, "current", None)
        if context is None or repository is not context[2] or writer is not context[1]._writer:
            return repository_consume(repository, writer)
        current = context[0]
        started = _begin_cost(current, "repository_consume")
        failed = True
        try:
            repository_consume(repository, writer)
            failed = False
        finally:
            _finish_cost(current, "repository_consume", started, failed=failed)

    def observed_capture_source(
        journal: PaperRiskRepository, writer: WriterConnection, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        context = getattr(cost_scope, "current", None)
        if context is None or journal is not context[2]._risk or writer is not context[1]._writer:
            return journal_capture_source(journal, writer, cut)
        current = context[0]
        started = _begin_cost(current, "journal_capture_source")
        failed = True
        try:
            result = journal_capture_source(journal, writer, cut)
            failed = False
            return result
        finally:
            _finish_cost(current, "journal_capture_source", started, failed=failed)

    def observed_publish_pending(  # noqa: PLR0913 -- Forward the unchanged original journal signature, including every optional field.
        journal: PaperRiskRepository,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        *,
        economic_saved: PaperSaved | None = None,
        observed_saved: PaperSaved | None = None,
        query_served: PaperSaved | None = None,
        read_check: Callable[[], None] | None = None,
    ) -> str:
        context = getattr(cost_scope, "current", None)
        current: dict[str, Any] | None = None
        if context is not None and journal is context[2]._risk and writer is context[1]._writer:
            current = context[0]
        started = None if current is None else _begin_cost(current, "journal_publish_pending")
        failed = True
        try:
            result = journal_publish_pending(
                journal,
                writer,
                value,
                cut,
                economic_saved=economic_saved,
                observed_saved=observed_saved,
                query_served=query_served,
                read_check=read_check,
            )
            failed = False
            return result
        finally:
            if current is not None and started is not None:
                _finish_cost(current, "journal_publish_pending", started, failed=failed)

    def observed_prepare_system(
        captured: _NativePaperSystemInput, machine: NativePaperMachineSnapshot, *, parent: str
    ) -> PaperSystemCalculation:
        context = getattr(cost_scope, "current", None)
        current: dict[str, Any] | None = None
        if context is not None and threading.get_ident() == context[1]._owner:
            current = context[0]
        started = None if current is None else _begin_cost(current, "prepare_native_paper_system")
        failed = True
        try:
            result = prepare_system(captured, machine, parent=parent)
            failed = False
            return result
        finally:
            if current is not None and started is not None:
                _finish_cost(current, "prepare_native_paper_system", started, failed=failed)

    def observed_seconds(job: Any, deadline_ns: int) -> float:
        nonlocal job_slots_used, job_overflow_total
        place_row = budget_place
        loop_thread = budget_thread
        if job is not budget_target or place_row is None:
            return seconds(job, deadline_ns)
        role = (
            "worker"
            if threading.get_ident() != loop_thread
            else "start"
            if job._native is None
            else "collect"
        )
        if role == "start":
            jobs = place_row["_budget_jobs"]
            if job_slots_used == 4:
                place_row["budget_job_overflow"] += 1
                job_overflow_total += 1
                place_row["_budget_current"] = None
            else:
                caller = sys._getframe(1)
                observe = caller.f_back
                current = {
                    "wait_ms": job._wait_ms,
                    "calls": {},
                    "repeated_calls": {},
                    "_work": None if observe is None else observe.f_locals.get("work"),
                    "work_argument_present": observe is not None and "work" in observe.f_locals,
                    "performance": _new_cost_aggregates(),
                }
                jobs.append(current)
                job_slots_used += 1
                place_row["_budget_current"] = current
        current = place_row["_budget_current"]
        if current is not None:
            current["last_phase"] = role
        try:
            value = seconds(job, deadline_ns)
        except BaseException as error:
            if current is not None:
                current.setdefault("_errors", {})[role] = error
            raise
        else:
            if current is not None:
                if role in current["calls"]:
                    repeated = current["repeated_calls"]
                    repeated[role] = repeated.get(role, 0) + 1
                else:
                    current["calls"][role] = {
                        "deadline_ns": deadline_ns,
                        "remaining_s": value,
                    }
            return value

    async def observed_place(desk: Any, cover: Any) -> None:
        nonlocal budget_target, budget_place, budget_thread, watchdog, exception_snapshot_emitted
        nonlocal budget_writer, budget_repository
        row: dict[str, Any] = {
            "kind": "place",
            "diagnostic_role": "PROTECTION",
            "observation_phase": "entered",
            "deadline_ns": cover.deadline_mono_ns,
            "first_fill_ns": cover.trade.first_fill_mono_ns,
            "attempt": cover.attempt,
            "_budget_jobs": [],
            "_budget_current": None,
            "budget_job_overflow": 0,
        }
        append(row)
        if watchdog is None:
            # The fixed 5s subject horizon precedes this existing 30s functional wait.
            # Hold only this first row, even if another place later owns a new horizon.
            watchdog = asyncio.get_running_loop().call_later(
                FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                emit_budget_snapshot,
                row,
                "first_place_functional_watchdog",
            )
        previous = active_place.get(id(desk))
        active_place[id(desk)] = row
        previous_budget = (
            budget_target,
            budget_place,
            budget_thread,
            budget_writer,
            budget_repository,
        )
        checkpoint = desk._checkpoint_owner
        runtime = None if checkpoint is None else checkpoint._owner.runtime
        budget_target = None if runtime is None else runtime._job
        budget_writer = None if runtime is None else runtime._writer
        budget_repository = None if runtime is None else runtime._paper
        row["_budget_target"] = budget_target
        budget_place, budget_thread = row, threading.get_ident()
        try:
            await place(desk, cover)
        except BaseException as error:
            row["observation_phase"] = "raised"
            row["original_exception"] = error
            row["original_exception_type"] = type(error).__name__
            row["budget_at_error"] = _failure_budget_facts(error, budget_target)
            if not exception_snapshot_emitted:
                exception_snapshot_emitted = True
                emit_budget_snapshot(row, "original_place_exception")
            raise
        else:
            row["observation_phase"] = "returned"
        finally:
            budget_target, budget_place, budget_thread, budget_writer, budget_repository = (
                previous_budget
            )
            row.update(
                status=cover.status,
                incidents=tuple(cover.incidents),
                alarms=tuple(cover.alarms),
            )
            if previous is None:
                del active_place[id(desk)]
            else:
                active_place[id(desk)] = previous

    async def observed_job(guard: Any, job: Any) -> Any:
        try:
            return await run_job(guard, job)
        except BaseException as error:
            append({"kind": "guard_exception", "original_exception": error})
            raise

    async def observed_due(guard: Any) -> Any:
        results = await run_due(guard)
        append({"kind": "guard_results", "results": results})
        return results

    async def observed_submit(
        source: Any, venue: Any, token: Any, request: Any, **kwargs: Any
    ) -> Any:
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        row: dict[str, Any] = {
            "kind": "submit",
            "purpose": request.dispatch_key.purpose,
            "deadline_ns": kwargs["deadline_ns"],
            "_stage": stage,
            "_task": task,
            "_token_key": token.key,
            "_request_key": request.dispatch_key,
            "_request": request,
        }
        if binding is not None:
            runtime = binding.owners.binding
            row.update(
                economic_operations=len(binding.economic.operations),
                economic_issued=len(binding.economic.issued),
                economic_failures=len(binding.economic.failures),
                operating_pending=len(runtime.operating_pending),
                operating_cuts=len(runtime.operating_cuts),
            )
        if stage is not None:
            row.update(
                stage_deadline_ns=stage.deadline_ns,
                _stage_caller=stage.caller,
                _stage_request=stage.request,
                # Retain installed DATA only; strict read/negative controls run after the horizon.
                _machine=stage.binding.records._owner.repository._machine_snapshot,
                _origin=stage.origin,
                stage_revoked=stage.revoked,
            )
        append(row)
        try:
            result = await submit(source, venue, token, request, **kwargs)
        except BaseException as error:
            row["original_exception"] = error
            if binding is not None:
                row["at_error"] = {
                    "economic_operations": len(binding.economic.operations),
                    "economic_issued": len(binding.economic.issued),
                    "economic_failures": len(binding.economic.failures),
                    "operating_pending": len(binding.owners.binding.operating_pending),
                    "operating_cuts": len(binding.owners.binding.operating_cuts),
                }
            raise
        else:
            row["_result"] = result
            return result

    monkeypatch.setattr(protection_module, "plan_protection", observed_plan)
    monkeypatch.setattr(plan_module, "_build_protection", observed_build)
    monkeypatch.setattr(PaperVenue, "_venue_answer", observed_answer)
    monkeypatch.setattr(protection_module.ProtectionDesk, "_place_stop_once", observed_place)
    monkeypatch.setattr(protection_module.ProtectionDesk, "_now", observed_now)
    monkeypatch.setattr(Guard, "_run", observed_job)
    monkeypatch.setattr(Guard, "run_due", observed_due)
    monkeypatch.setattr(source_module, "submit_protection", observed_submit)
    monkeypatch.setattr(RetainedJob, "_seconds", observed_seconds)
    monkeypatch.setattr(RetainedJob, "_run", observed_retained_run)
    monkeypatch.setattr(WriterThread, "call", observed_writer_call)
    monkeypatch.setattr(paper_repository_module.PaperRepository, "_sync", observed_sync)
    monkeypatch.setattr(paper_repository_module, "read_events", observed_read_events)
    monkeypatch.setattr(NativePaperRuntime, "_observe", observed_observe)
    monkeypatch.setattr(paper_repository_module.PaperRepository, "_consume", observed_consume)
    monkeypatch.setattr(PaperRiskRepository, "capture_source", observed_capture_source)
    monkeypatch.setattr(PaperRiskRepository, "publish_pending", observed_publish_pending)
    monkeypatch.setattr(
        paper_repository_module, "prepare_native_paper_system", observed_prepare_system
    )
    try:
        yield rows
    finally:
        if watchdog is not None:
            # A TimerHandle owns no Task/thread to join and never calls the product.
            watchdog.cancel()
    report = []
    plan_context = next((row["context"] for row in rows if row["kind"] == "plan"), None)
    for captured in rows:
        row = dict(captured)
        error = row.pop("original_exception", None)
        if error is not None:
            row["exception"] = _error(error)
        if row["kind"] in {"place", "initial_settings"}:
            row["retained_budget_jobs"] = _retained_budget_report(row.pop("_budget_jobs"))
            row.pop("_budget_current")
            row.pop("_budget_target")
            if row["kind"] == "place":
                row["status"] = row["status"].value
                row["alarms"] = [code.value for code in row["alarms"]]
        elif row["kind"] == "plan":
            context, result = row.pop("context"), row.pop("result")
            row.update(
                result_kind=type(result).__name__,
                refusal_code=getattr(getattr(result, "code", None), "value", None),
                now_ns=context.now_mono_ns,
                position_observed_ns=context.position_observed_mono_ns,
                max_position_age_ns=context.max_position_age_ns,
                first_fill_ns=context.trade.first_fill_mono_ns,
                protection_deadline_ns=context.trade.protection_deadline_mono_ns,
                signed_quantity=str(context.position.signed_quantity),
                mark_price=str(context.position.mark_price),
                liquidation_price=str(context.position.liquidation_price),
                liquidation_status=None
                if context.liquidation_status is None
                else context.liquidation_status.value,
                reference_price=str(context.trade.reference_price),
                stop=repr(context.trade.stop),
            )
        elif row["kind"] == "submit":
            stage = row.pop("_stage")
            task = row.pop("_task")
            request = row.pop("_request")
            result = row.pop("_result", None)
            row["returned_outcome"] = None if result is None else result.outcome.outcome_class.value
            row["purpose"] = row["purpose"].value
            row["stage_present"] = stage is not None
            row["token_key_matches"] = row.pop("_token_key") == row.pop("_request_key")
            if stage is not None:
                row["caller_matches"] = task is row.pop("_stage_caller")
                row["request_matches"] = request is row.pop("_stage_request")
                machine = row.pop("_machine")
                origin = row.pop("_origin")
                row["saved_engine_basis"] = _saved_engine_basis(
                    origin, None if plan_context is None else plan_context.position
                )
                row["durable_row_state"] = (
                    None
                    if machine is None
                    else dict(machine.dispatch_states).get(request.dispatch_key)
                )
        elif row["kind"] == "guard_results":
            row["results"] = [
                {
                    "kind": result.job.kind.value,
                    "status": None if result.status is None else result.status.value,
                    "code": None if result.code is None else result.code.value,
                    "error": result.error,
                }
                for result in row["results"]
            ]
        report.append(row)
    with capfd.disabled():
        print(  # noqa: T201 -- Buffered original results/flags, decomposed only after the real horizon.
            "FILL-PROTECTION-FIRST-CAUSE "
            + json.dumps(
                {
                    "events": report,
                    "overflow": overflow,
                    "total_job_slots_used": job_slots_used,
                    "total_job_overflow": job_overflow_total,
                },
                sort_keys=True,
            )
        )


def _wrong_money_request(
    request: AlgoRequest | OrderRequest, origin: PaperProtectionOrigin
) -> AlgoRequest | OrderRequest:
    data = dict(request)
    if isinstance(request, OrderRequest):
        data["quantity"] = request.quantity + request.quantity
        return OrderRequest.model_validate(data, strict=True)
    assert request.trigger_price is not None
    data["trigger_price"] = request.trigger_price + origin.spec.tick
    return AlgoRequest.model_validate(data, strict=True)


def _assert_durable_reducing_bindings(rows: list[dict[str, Any]]) -> None:
    checked = 0
    accepted = 0
    for row in rows:
        if row["kind"] != "submit" or not isinstance(row["_request"], (AlgoRequest, OrderRequest)):
            continue
        request = row["_request"]
        machine = row["_machine"]
        origin = row["_origin"]
        assert machine is not None
        assert dict(machine.dispatch_states).get(request.dispatch_key) == "SENT"
        body = dict(machine.dispatches).get(request.dispatch_key)
        assert body is not None
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        result = row.get("_result")
        accepted += int(
            result is not None and result.outcome.outcome_class is OutcomeClass.ACCEPTED
        )
        # This exact real TX2 row permits its actual request, including a rebuilt bound DTO.
        records_module.check_reducing_dispatch(record, request, origin)
        # A valid external request with different money is not the command this FULL stored.
        wrong_money = _wrong_money_request(request, origin)
        with pytest.raises(InvalidCommit, match="PAPER_PROTECTION_IMMUTABLE_WIRE_CHANGED"):
            records_module.check_reducing_dispatch(record, wrong_money, origin)
        # The opening trade's genuine PRIMARY row cannot serve as a reducing SYSTEM row.
        with pytest.raises(
            InvalidCommit, match="PAPER_PROTECTION_ORIGINAL_REDUCING_SCOPE_REQUIRED"
        ):
            records_module.check_reducing_dispatch(origin.dispatch, request, origin)
        checked += 1
    assert checked > 0
    assert accepted > 0, "the real safety write must complete its original paired economic commit"


def _assert_normal_cover(rows: list[dict[str, Any]]) -> None:
    plans = [row for row in rows if row["kind"] == "plan"]
    assert plans
    assert isinstance(plans[0]["result"], ProtectionPlan)
    assert plans[0]["context"].position.liquidation_price is None
    assert plans[0]["context"].liquidation_status is LiquidationStatus.NONE
    assert all(
        row["kind"] != "submit" or row["purpose"] is not DispatchPurpose.EMERGENCY for row in rows
    ), "this normal-cover control must not pass through an emergency flattening"
    assert any(
        row["kind"] == "submit"
        and row["purpose"] is DispatchPurpose.PROTECT_STOP
        and row.get("_result") is not None
        and row["_result"].outcome.outcome_class is OutcomeClass.ACCEPTED
        for row in rows
    )


def test_delayed_fill_reaches_durable_cover_or_flat(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: delivery._CrossingPeer,
    protection_cause: list[dict[str, Any]],
) -> None:
    # Reuse the exact genuine ENTRY/peer crossing/FULL/debt assertions, with no fake state.
    delivery.test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
        initial_inputs, monkeypatch, crossing_peer
    )
    _assert_normal_cover(protection_cause)
    _assert_durable_reducing_bindings(protection_cause)
