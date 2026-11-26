"""Real delayed-fill normal protection and durable reducing-wire assertions."""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock, get_native_id, local
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from trader.adapters.paper.venue import PaperVenue
from trader.execution import dispatch as dispatch_module
from trader.execution import protection as protection_module
from trader.execution.engine import ExecEngine
from trader.execution.guard import Guard, GuardJob, GuardResult
from trader.risk.memory_store import InvalidCommit
from trader.store.repos import events as events_module
from trader.store.repos import paper_protection as journal_module
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PaperRiskEvent, PaperRiskRepository
from trader.sys.service import paper_financial_source as financial_module
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import ProtectionPlan, plan_protection
from trader_domain.outcomes import ClassifiedWriteOutcome, OutcomeClass
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import (
    AlgoRequest,
    CancelRequest,
    OrderRequest,
    VenueAlgo,
    VenueOrder,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType, FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.execution.system import SystemReport
    from trader.store.repos.paper_protection import PaperProtectionOrigin

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


@dataclass(slots=True)
class _FiniteThread:
    sequence: int
    native_id: int
    stacks: dict[CodeType, list[tuple[int, int]]] = field(default_factory=dict)


class _FiniteGuardMonitor:
    """Finite local-code active segments; no profile hook, frame or business DATA.

    START/RESUME begins a segment, RETURN/YIELD ends it on the SAME native
    thread. Await gaps are excluded; nested targets are inclusive/nonadditive.
    UNWIND/THROW are non-local events and deliberately not installed: exceptional
    or late unmatched tails are UNKNOWN, never invented completed durations.
    """

    def __init__(
        self, targets: dict[CodeType, str], *, arm: CodeType | None = None, limit: int = 1024
    ) -> None:
        self.targets = dict(targets)
        self.arm = arm
        self.limit = min(limit, 1024)
        self.tool: int | None = None
        self.name = f"p5-finite-{id(self):x}"
        self.status = "NOT_STARTED"
        self.active = arm is None
        self.started = 0
        self.ended = 0
        self.events = self.drops = self.errors = 0
        self.capped = False
        self._closed = False
        self._lock = Lock()
        self._local = local()
        self._threads: list[_FiniteThread] = []
        self._rows: dict[tuple[int, str], dict[str, int]] = {}

    def start(self, preferred: int | None = None) -> bool:
        if preferred is not None and preferred not in range(6):
            self.status = "INVALID_TOOL_ID"
            return False
        if self._closed or self.tool is not None or len(self.targets) > 16:
            self.status = "INVALID_SETUP"
            return False
        for slot in (preferred,) if preferred is not None else (3, 4, 0, 1, 2, 5):
            try:
                sys.monitoring.use_tool_id(slot, self.name)
            except ValueError:
                continue  # Atomic busy-slot refusal; never replace another tool.
            self.tool = slot
            break
        if self.tool is None:
            self.status = "BUSY"
            return False
        try:
            events = sys.monitoring.events
            for event, callback in (
                (events.PY_START, self._start),
                (events.PY_RESUME, self._resume),
                (events.PY_RETURN, self._return),
                (events.PY_YIELD, self._yield),
            ):
                sys.monitoring.register_callback(self.tool, event, callback)
            mask = events.PY_START | events.PY_RESUME | events.PY_RETURN | events.PY_YIELD
            for code in self.targets:
                sys.monitoring.set_local_events(self.tool, code, mask)
        except BaseException:  # noqa: BLE001 -- Observer setup only; no product call here.
            self.errors += 1
            self.close()
            self.status = "SETUP_UNKNOWN"
            return False
        self.status = "OBSERVING_LOCAL_SEGMENTS"
        return True

    def _disable(self) -> None:
        tool = self.tool
        if tool is not None and sys.monitoring.get_tool(tool) == self.name:
            for code in self.targets:
                sys.monitoring.set_local_events(tool, code, 0)

    def _start(self, code: CodeType, _offset: int) -> None:
        self._event(code, "starts")

    def _resume(self, code: CodeType, _offset: int) -> None:
        self._event(code, "resumes")

    def _return(self, code: CodeType, _offset: int, _value: object) -> None:
        self._event(code, "returns")

    def _yield(self, code: CodeType, _offset: int, _value: object) -> None:
        self._event(code, "yields")

    def _event(self, code: CodeType, kind: str) -> None:
        try:
            self._record(code, kind)
        except BaseException:  # noqa: BLE001 -- Diagnostic failure must not enter product code.
            self.errors += 1
            self.active = False
            try:
                self._disable()
            except BaseException:  # noqa: BLE001 -- Do not replace the original event outcome.
                self.errors += 1

    def _closed_now(self) -> bool:
        return self._closed

    def _record(self, code: CodeType, kind: str) -> None:
        if self._closed_now():
            return
        if not self.active:
            if self.capped or code is not self.arm or kind != "starts":
                return
            self.active = True
        # Both endpoints of EVERY completed duration belong to this callback's
        # actual thread. No copied context, task lookup or cross-thread timer.
        wall, cpu = perf_counter_ns(), thread_time_ns()
        disable = False
        with self._lock:
            if self._closed:
                return
            if self.events >= self.limit:
                self.capped, self.active, disable = True, False, True
            else:
                self.events += 1
                if not self.started:
                    self.started = wall
                state = getattr(self._local, "state", None)
                if not isinstance(state, _FiniteThread):
                    if len(self._threads) >= 4:
                        self.drops += 1
                        return
                    state = _FiniteThread(len(self._threads) + 1, get_native_id())
                    self._threads.append(state)
                    self._local.state = state
                disable = self._segment(state, code, kind, wall, cpu)
        if disable:
            self._disable()

    def _segment(
        self, state: _FiniteThread, code: CodeType, kind: str, wall: int, cpu: int
    ) -> bool:
        disable = False
        key = state.sequence, self.targets[code]
        row = self._rows.setdefault(
            key,
            {
                "starts": 0,
                "resumes": 0,
                "returns": 0,
                "yields": 0,
                "segments": 0,
                "wall_ns": 0,
                "thread_cpu_ns": 0,
                "unmatched_ends": 0,
                "open_unknown": 0,
                "invalid_timer": 0,
            },
        )
        row[kind] += 1
        stack = state.stacks.setdefault(code, [])
        if kind in ("starts", "resumes"):
            if len(stack) >= 16:
                self.drops += 1
                self.capped, self.active, disable = True, False, True
            else:
                stack.append((wall, cpu))
        elif stack:
            before_wall, before_cpu = stack.pop()
            dw, dc = wall - before_wall, cpu - before_cpu
            if dw < 0 or dc < 0:
                row["invalid_timer"] += 1
            else:
                row["segments"] += 1
                row["wall_ns"] += dw
                row["thread_cpu_ns"] += dc
        else:
            row["unmatched_ends"] += 1
        return disable

    def close(self) -> None:
        self._closed = True
        self.active = False
        try:
            self._disable()
        finally:
            tool = self.tool
            if tool is not None and sys.monitoring.get_tool(tool) == self.name:
                sys.monitoring.free_tool_id(tool)  # 3.14 also clears own callbacks/local events.
            self.tool = None
            with self._lock:
                self.ended = perf_counter_ns()
                for state in self._threads:
                    for code, stack in state.stacks.items():
                        row = self._rows.get((state.sequence, self.targets[code]))
                        if row is not None:
                            row["open_unknown"] += len(stack)
                    state.stacks.clear()

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "status": self.status,
                "capped": self.capped,
                "events": self.events,
                "event_cap": self.limit,
                "drops": self.drops,
                "observer_errors": self.errors,
                "threads": [
                    {"sequence": t.sequence, "native_id": t.native_id} for t in self._threads
                ],
                "rows": [
                    {"thread_sequence": key[0], "phase": key[1], **value}
                    for key, value in self._rows.items()
                ],
                "unreached_or_uncaptured": sorted(
                    set(self.targets.values()) - {key[1] for key in self._rows}
                ),
                "window_perf_ns": [self.started, self.ended],
                "scope": "ACTIVE_SEGMENTS_ONLY_NESTED_INCLUSIVE_NONADDITIVE",
                "async_waits_exceptions_late_tails": "UNKNOWN_UNMEASURED",
                "other_tasks_threads_using_same_codes": "POSSIBLE_NO_TASK_ATTRIBUTION",
                "overhead": "NOT_ISOLATED",
            }


def _guard_phase_codes() -> dict[CodeType, str]:
    """Sixteen fixed current targets; matching only, never code authentication."""
    return {
        source_module.read_origin.__code__: "source.read_origin",
        source_module.begin_stage.__code__: "source.begin_stage",
        events_module._outbox_payload.__code__: "events.outbox_payload",
        Guard._run.__code__: "guard.run",
        source_module.finish_dispatch.__code__: "source.finish_dispatch",
        PaperRiskEvent.from_bytes.__code__: "event.from_bytes",
        PaperRepository._sync.__code__: "repository.sync",
        PaperRepository._consume.__code__: "repository.consume",
        PaperRiskRepository.verify.__code__: "risk.verify",
        journal_module.publish_checkpoint.__code__: "journal.publish_checkpoint",
        journal_module.check_checkpoint.__code__: "journal.check_checkpoint",
        journal_module._protection_origin_at.__code__: "journal.origin_history",
        PaperRiskEvent.to_bytes.__code__: "event.to_bytes",
        PaperRiskRepository._advance_risk.__code__: "risk.advance",
        PaperRiskRepository._check_risk.__code__: "risk.check",
        PaperRiskRepository._check_setting_economic.__code__: "risk.check_setting_economic",
    }


class _FiniteDiagnostic:
    def __init__(self) -> None:
        self.rows: list[dict[str, object]] = []
        self.original_guard = Guard._run
        self.original_engine = ExecEngine.submit_system
        self.original_economic = financial_module._economic_operation_current
        self._lock = Lock()
        self.economic_fault_seen = False
        self._native: list[dict[str, object]] = []
        self._observer_errors: list[str] = []
        self.row_drops = 0
        self.venue_intervals: dict[str, list[dict[str, object]]] = {
            phase: [] for phase in ("prepare", "persist", "response")
        }
        self.venue_interval_drops = dict.fromkeys(self.venue_intervals, 0)
        self.monitor = _FiniteGuardMonitor(
            _guard_phase_codes(), arm=source_module.read_origin.__code__
        )

    def observe[T](self, call: Callable[..., T], *args: Any) -> T | None:
        try:
            return call(*args)
        except BaseException as error:  # noqa: BLE001 -- Observer code only, never product calls.
            if len(self._observer_errors) < 8:
                self._observer_errors.append(type(error).__name__)
            return None

    def _append(self, row: dict[str, object]) -> bool:
        with self._lock:
            if len(self.rows) >= 12:
                self.row_drops += 1
                return False
            self.rows.append(row)
            return True

    def failed_call(self, phase: str, error: BaseException) -> None:
        """Original exception type and fixed stack addresses only, after the call failed."""
        frames: list[dict[str, object]] = []
        current = error.__traceback__
        try:
            for _ in range(30):
                if current is None:
                    break
                code = current.tb_frame.f_code
                frames.append(
                    {
                        "file": Path(code.co_filename).name,
                        "line": current.tb_lineno,
                        "function": code.co_name,
                    }
                )
                current = current.tb_next
            self._append(
                {
                    "kind": "original_failed_call",
                    "phase": phase,
                    "exception_type": type(error).__name__,
                    "frames": frames,
                }
            )
        finally:
            del current

    def _economic_callers(self, source: Any, venue: Any) -> None:
        callers: list[tuple[str, int, str]] = []
        frame: FrameType | None = sys._getframe(1)  # Names only, never locals.
        try:
            while frame is not None and len(callers) < 14:
                code = frame.f_code
                callers.append(
                    (
                        code.co_filename.replace("\\", "/").rsplit("/", 1)[-1],
                        frame.f_lineno,
                        code.co_name,
                    )
                )
                frame = frame.f_back
        finally:
            del frame
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        request = None if stage is None else stage.request
        purpose = (
            request.dispatch_key.purpose.value
            if isinstance(request, (AlgoRequest, OrderRequest, CancelRequest))
            else None
        )
        self._append(
            {
                "kind": "first_economic_caller_context",
                "stage_present": stage is not None,
                "purpose": purpose,
                "callers": callers,
            }
        )

    def response_plan(
        self, rtt_ns: int, fault: str, operation_mono_ns: int, deadline_ns: int
    ) -> None:
        self._append(
            {
                "kind": "original_response_plan",
                "rtt_ns": rtt_ns,
                "fault": fault,
                "operation_mono_ns": operation_mono_ns,
                "deadline_ns": deadline_ns,
                "scheduled_deadline_gap_ns": deadline_ns - operation_mono_ns - rtt_ns,
                "clock_source": "ORIGINAL_CAPTURED_DATA_NO_EXTRA_LIVE_CLOCK_READ",
            }
        )

    def venue_started(self, phase: str) -> dict[str, object] | None:
        """Four calls per fixed phase, only in the existing armed guard window."""
        if not self.monitor.active:
            return None
        rows = self.venue_intervals[phase]
        if len(rows) >= 4:
            self.venue_interval_drops[phase] += 1
            return None
        row: dict[str, object] = {
            "start_perf_ns": perf_counter_ns(),
            "end_perf_ns": None,
            "elapsed_ns": None,
            "sync_thread_cpu_ns": None,
            "original_returned": None,
            "timer_valid": None,
        }
        if phase == "prepare":
            row["sync_thread_cpu_start_ns"] = thread_time_ns()
        rows.append(row)
        return row

    @staticmethod
    def venue_ended(row: dict[str, object] | None, returned: bool) -> None:
        if row is None:
            return
        ended = perf_counter_ns()
        cpu_start = row.get("sync_thread_cpu_start_ns")
        cpu_end = thread_time_ns() if type(cpu_start) is int else None
        started = row["start_perf_ns"]
        assert type(started) is int
        row.update(end_perf_ns=ended, elapsed_ns=ended - started, original_returned=returned)
        row["timer_valid"] = ended >= started
        if type(cpu_start) is int and cpu_end is not None:
            row["sync_thread_cpu_ns"] = cpu_end - cpu_start
            row["timer_valid"] = ended >= started and cpu_end >= cpu_start

    def _engine_result(self, result: SystemReport) -> None:
        value = result.result
        outcome = None if value is None else value.outcome
        snapshot = None if value is None else value.snapshot
        status = snapshot.status.value if isinstance(snapshot, (VenueOrder, VenueAlgo)) else None
        write = outcome if isinstance(outcome, ClassifiedWriteOutcome) else None
        rule_tag = "UNRECORDED"
        if write is not None and write.rule in (
            "write:indeterminate:paper:committed_reply_lost",
            "dispatch:unclassified_write_failure",
        ):
            rule_tag = write.rule
        self._append(
            {
                "kind": "system_report_before_finish",
                "status": result.status.value,
                "purpose": result.key.purpose.value,
                "code": None if result.code is None else result.code.value,
                "has_result": value is not None,
                "venue_outcome_class": None if outcome is None else outcome.outcome_class.value,
                "venue_snapshot_status": status,
                "venue_fixed_classification": rule_tag,
                "venue_guard_code": None
                if write is None or write.guard_code is None
                else write.guard_code.value,
                "venue_refusal_kind": None
                if write is None or write.refusal_kind is None
                else write.refusal_kind.value,
                "venue_not_ready": None
                if write is None or write.not_ready is None
                else write.not_ready.value,
            }
        )

    def sample_native(self, label: str) -> None:
        start = perf_counter_ns()
        with Path("/proc/loadavg").open(encoding="utf-8") as handle:
            load = handle.readline(512).split()
        running, total = load[3].split("/")
        with Path("/proc/stat").open(encoding="utf-8") as handle:
            cpu = handle.readline(512).split()
        names = (
            "user",
            "nice",
            "system",
            "idle",
            "iowait",
            "irq",
            "softirq",
            "steal",
            "guest",
            "guest_nice",
        )
        ticks = {name: int(value) for name, value in zip(names, cpu[1:11], strict=False)}
        wanted = {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}
        memory: dict[str, int] = {}
        with Path("/proc/meminfo").open(encoding="utf-8") as handle:
            for _ in range(128):
                line = handle.readline(256)
                if not line:
                    break
                key, _, value = line.partition(":")
                if key in wanted:
                    memory[key] = int(value.split()[0])
        row: dict[str, object] = {
            "label": label,
            "observed_perf_counter_ns": start,
            "sample_wall_ns": perf_counter_ns() - start,
            "load_1_5_15": [float(value) for value in load[:3]],
            "runnable_tasks": int(running),
            "total_tasks": int(total),
            "cpu_ticks": ticks,
            "meminfo_kib": memory,
            "scope": "KERNEL_PROC_METADATA_NOT_ISOLATED",
        }
        with self._lock:
            if len(self._native) < 2:
                self._native.append(row)

    async def guard(self, owner: Guard, job: GuardJob) -> GuardResult:
        try:
            result = await self.original_guard(owner, job)
        except Exception as error:
            self.observe(self.failed_call, "guard.run", error)
            raise
        self.observe(
            lambda: self._append(
                {
                    "kind": "result",
                    "job": job.kind.value,
                    "status": None if result.status is None else result.status.value,
                    "error_present": result.error is not None,
                }
            )
        )
        return result

    async def engine(self, owner: ExecEngine, *args: Any, **kwargs: Any) -> SystemReport:
        result = await self.original_engine(owner, *args, **kwargs)
        self.observe(lambda: self._engine_result(result))
        return result

    def _economic_after_failure(self, error: Exception) -> None:
        row: dict[str, object] = {
            "kind": "first_economic_after_failure",
            "sampling": "READ_AFTER_FAILURE_NOT_ORIGINAL_GUARD_SAMPLE",
            "original_failed_operand": "UNKNOWN_NOT_OBSERVED",
            "sampling_atomic": False,
            "status": "UNKNOWN_SOURCE_FRAME",
            "phase_task_matches": None,
            "phase_revoked": None,
            "caller_done": None,
            "caller_cancelling": None,
            "venue_locked": None,
            "deadline_delta_ns": None,
        }
        traceback = error.__traceback__
        frame: FrameType | None = None
        values: Any = None
        operation: Any = None
        origin: Any = None
        actual_task: Any = None
        actual_venue: Any = None
        try:
            for _ in range(16):
                if traceback is None:
                    break
                if traceback.tb_frame.f_code is self.original_economic.__code__:
                    frame = traceback.tb_frame
                    break
                traceback = traceback.tb_next
            if frame is not None:
                values = frame.f_locals
                operation = values.get("operation")
                origin = values.get("origin")
                actual_task = values.get("task")
                actual_venue = values.get("venue")
                row["status"] = "UNKNOWN_MISSING_LOCALS"
                if all(
                    value is not None for value in (operation, origin, actual_task, actual_venue)
                ):
                    labels = (
                        "phase_task_mismatch",
                        "phase_revoked",
                        "caller_done",
                        "caller_cancelling",
                        "deadline_expired",
                        "venue_unlocked",
                    )
                    original = {
                        label: values.get(f"_p5_guard_{index}")
                        for index, label in enumerate(labels)
                    }
                    row["original_guard_operands"] = original
                    row["original_clock_read_mono_ns"] = values.get("_p5_guard_mono")
                    row["original_deadline_ns"] = values.get("_p5_guard_deadline")
                    failed = next((label for label in labels if original[label]), None)
                    if failed is not None:
                        row["original_failed_operand"] = failed
                        row["sampling"] = "EXACT_ORIGINAL_SHORT_CIRCUIT_EVALUATIONS"
                    # Values are original branch reads, not one atomic state snapshot.
                    row["sampling_atomic"] = False
                    row["phase_task_matches"] = operation.phase.task is actual_task
                    row["phase_revoked"] = operation.phase.revoked
                    row["caller_done"] = operation.caller.done()
                    row["caller_cancelling"] = operation.caller.cancelling()
                    row["venue_locked"] = actual_venue._lock.locked()
                    # Exactly one new product Clock read, only after the original error.
                    row["deadline_delta_ns"] = operation.deadline_ns - origin.clock.monotonic_ns()
                    row["status"] = "COMPLETE_POST_FAILURE_SAMPLE"
        except Exception as observation_error:  # noqa: BLE001 -- Diagnostic sample only; original error still re-raised.
            row["status"] = "PARTIAL_SAMPLE_ERROR"
            row["observation_error_type"] = type(observation_error).__name__
        finally:
            del actual_venue, actual_task, origin, operation, values, frame, traceback
        self._append(row)

    def economic(self, source: Any, venue: Any) -> Any:
        try:
            return self.original_economic(source, venue)
        except Exception as error:
            if not self.economic_fault_seen:
                self.economic_fault_seen = True
                self.observe(lambda: self._economic_callers(source, venue))
                self.observe(self._economic_after_failure, error)
            raise

    def emit(self) -> None:
        payload = {
            "scope": "DIAGNOSTIC_NOT_QUALIFYING",
            "overhead": "NOT_ISOLATED",
            "finite_phase_segments": self.monitor.snapshot(),
            "rows": self.rows,
            "row_cap": 12,
            "row_drops": self.row_drops,
            "venue_caller_intervals": self.venue_intervals,
            "venue_interval_drops": self.venue_interval_drops,
            "venue_interval_call_cap_per_phase": 4,
            "venue_interval_scope": "ELAPSED_INCLUDES_AWAIT_SCHEDULING_NESTED_NONADDITIVE",
            "venue_interval_cpu_scope": "PREPARE_SYNC_INCLUSIVE_ONLY_ASYNC_CPU_UNMEASURED",
            "venue_interval_task_attribution": "NO_CROSS_CALL_OR_TASK_ATTRIBUTION",
            "native_proc_start_end": self._native,
            "native_proc_sample_count": len(self._native),
            "native_proc_coverage": "START_END_ONLY_NO_PEAK_OR_ATTRIBUTION",
            "observer_error_types": self._observer_errors,
            "exception_messages_or_values": False,
        }
        print("CURRENT-GUARD-FINITE " + json.dumps(payload, sort_keys=True))  # noqa: T201 -- Fixed scalar diagnostic only.


def _install_response_and_finish(
    diagnostic: _FiniteDiagnostic,
    monkeypatch: pytest.MonkeyPatch,
    finish_call: Callable[..., Any],
) -> None:
    payload = source_module.outcome_payload

    def captured_payload(records: Any, proof: Any, *, deadline_ns: int) -> str:
        # An actual retained FULL cannot authorize recording beyond that request's
        # own deadline; the real captured report budget still records its truth.
        expired = records_module._cleanup_owned(records).clock.monotonic_ns()
        with pytest.raises(InvalidCommit, match=r"^PAPER_PROTECTION_STAGE_HORIZON_EXPIRED$"):
            payload(records, proof, deadline_ns=expired)
        return payload(records, proof, deadline_ns=deadline_ns)

    monkeypatch.setattr(source_module, "outcome_payload", captured_payload)

    original_prepare = PaperVenue._prepare
    original_persist = PaperVenue._persist
    original_response = PaperVenue._response

    def prepare_call(owner: PaperVenue, *args: Any, **kwargs: Any) -> Any:
        row = diagnostic.observe(diagnostic.venue_started, "prepare")
        returned = False
        try:
            result = original_prepare(owner, *args, **kwargs)
            returned = True
            return result
        finally:
            diagnostic.observe(diagnostic.venue_ended, row, returned)

    async def persist_call(owner: PaperVenue, *args: Any, **kwargs: Any) -> Any:
        row = diagnostic.observe(diagnostic.venue_started, "persist")
        returned = False
        try:
            result = await original_persist(owner, *args, **kwargs)
            returned = True
            return result
        finally:
            diagnostic.observe(diagnostic.venue_ended, row, returned)

    async def response_call(
        owner: PaperVenue,
        saved: Any,
        snapshot: Any,
        reply_type: Any,
        plan: Any,
        clock: Any,
        deadline_ns: int,
    ) -> Any:
        diagnostic.observe(
            diagnostic.response_plan, plan.rtt_ns, plan.fault, clock.mono_ns, deadline_ns
        )
        row = diagnostic.observe(diagnostic.venue_started, "response")
        returned = False
        try:
            result = await original_response(
                owner, saved, snapshot, reply_type, plan, clock, deadline_ns
            )
            returned = True
            return result
        finally:
            diagnostic.observe(diagnostic.venue_ended, row, returned)

    monkeypatch.setattr(source_module, "finish_dispatch", finish_call)
    monkeypatch.setattr(PaperVenue, "_prepare", prepare_call)
    monkeypatch.setattr(PaperVenue, "_persist", persist_call)
    monkeypatch.setattr(PaperVenue, "_response", response_call)


@pytest.fixture
def protection_cause(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[list[dict[str, Any]]]:
    """Retain only the real plan and submit DATA used by the assertions below."""
    rows: list[dict[str, Any]] = []
    diagnostic = _FiniteDiagnostic()
    diagnostic.observe(diagnostic.monitor.start)
    diagnostic.observe(lambda: diagnostic.sample_native("FIXTURE_START"))

    async def guard_call(owner: Guard, job: GuardJob) -> GuardResult:
        return await diagnostic.guard(owner, job)

    async def engine_call(owner: ExecEngine, *args: Any, **kwargs: Any) -> SystemReport:
        return await diagnostic.engine(owner, *args, **kwargs)

    def economic_call(source: Any, venue: Any) -> Any:
        return diagnostic.economic(source, venue)

    original_write = dispatch_module._write
    original_finish = source_module.finish_dispatch

    async def write_call(*args: Any, **kwargs: Any) -> Any:
        try:
            return await original_write(*args, **kwargs)
        except BaseException as error:
            diagnostic.observe(diagnostic.failed_call, "dispatch.write", error)
            raise

    async def finish_call(*args: Any, **kwargs: Any) -> Any:
        try:
            return await original_finish(*args, **kwargs)
        except BaseException as error:
            diagnostic.observe(diagnostic.failed_call, "source.finish_dispatch", error)
            raise

    monkeypatch.setattr(Guard, "_run", guard_call)
    monkeypatch.setattr(ExecEngine, "submit_system", engine_call)
    monkeypatch.setattr(financial_module, "_economic_operation_current", economic_call)
    monkeypatch.setattr(dispatch_module, "_write", write_call)
    _install_response_and_finish(diagnostic, monkeypatch, finish_call)
    plan = plan_protection
    submit = source_module.submit_protection

    def captured_plan(context: Any, fills: Any, capabilities: Any) -> Any:
        result = plan(context, fills, capabilities)
        rows.append({"kind": "plan", "context": context, "result": result})
        return result

    async def captured_submit(
        source: Any, venue: Any, token: Any, request: Any, **kwargs: Any
    ) -> Any:
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        row: dict[str, Any] = {
            "kind": "submit",
            "purpose": request.dispatch_key.purpose,
            "_request": request,
        }
        if stage is not None:
            row.update(
                _machine=stage.binding.records._owner.repository._machine_snapshot,
                _origin=stage.origin,
            )
        rows.append(row)
        result = await submit(source, venue, token, request, **kwargs)
        row["_result"] = result
        return result

    monkeypatch.setattr(protection_module, "plan_protection", captured_plan)
    monkeypatch.setattr(source_module, "submit_protection", captured_submit)
    try:
        yield rows
    finally:
        diagnostic.observe(diagnostic.monitor.close)
        diagnostic.observe(lambda: diagnostic.sample_native("FIXTURE_END"))
        with capfd.disabled():
            diagnostic.observe(diagnostic.emit)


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
