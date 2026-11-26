"""Real delayed-fill normal protection and durable reducing-wire assertions."""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock, get_native_id, local
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from tests.unit.service import test_native_paper_primary_effect_receiver as diagnostics
from trader.adapters.paper.venue import PaperVenue
from trader.execution import protection as protection_module
from trader.execution.guard import Guard
from trader.risk.memory_store import InvalidCommit
from trader.store.connection import WriterConnection
from trader.store.repos import paper_protection as journal_module
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_financial import PaperFinancialRepository
from trader.store.repos.paper_risk import PaperRiskEvent, PaperRiskRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service import paper_financial_source as financial_module
from trader.sys.service import paper_protection as protection_service
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader_domain import paper_ports as paper_ports_module
from trader_domain import paper_protection as domain_protection_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import ProtectionPlan, plan_protection
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_models import AlgoRequest, OrderRequest

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.execution.guard import GuardJob, GuardResult
    from trader.store.repos.paper_protection import PaperProtectionOrigin

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


def _retain_guard_failure(rows: list[dict[str, Any]], error: Exception) -> None:
    """Same finite failure projection as the existing observer; no error values or messages."""
    current = error.__traceback__
    try:
        frames: list[dict[str, object]] = []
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
        rows.append(
            {
                "kind": "original_failed_call",
                "phase": "guard.run",
                "exception_type": type(error).__name__,
                "frames": frames,
            }
        )
    except BaseException:  # noqa: BLE001 -- Observer failure cannot replace the original Guard exception.
        return
    finally:
        del current


def _protection_failure_note(error: Exception, rows: list[dict[str, Any]]) -> None:
    """Failure-only output from already captured fixture DATA, using existing observer fields."""
    try:
        failures = [row for row in rows if row["kind"] == "original_failed_call"][:1]
        observed: list[dict[str, object]] = []
        for row in rows[:12]:
            if row["kind"] == "result":
                observed.append(row)
            elif row["kind"] == "plan":
                observed.append({"kind": "plan", "result_type": type(row["result"]).__name__})
            elif row["kind"] == "submit":
                result = row.get("_result")
                outcome = None if result is None else result.outcome
                rule = None if outcome is None else outcome.rule
                observed.append(
                    {
                        "kind": "submit",
                        "purpose": row["purpose"].value,
                        "venue_outcome_class": None
                        if outcome is None
                        else outcome.outcome_class.value,
                        "venue_fixed_classification": rule
                        if rule
                        in (
                            "write:indeterminate:paper:committed_reply_lost",
                            "dispatch:unclassified_write_failure",
                        )
                        else "UNRECORDED",
                    }
                )
        error.add_note(
            "ORIGINAL_PROTECTION_CAUSE "
            + json.dumps(
                {"first_guard_failure": failures, "rows": observed, "row_cap": 12}, sort_keys=True
            )
        )
    except BaseException:  # noqa: BLE001 -- Classification must preserve the original outward failure.
        return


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


def _inner_phase_codes() -> dict[CodeType, str]:
    """Existing sixteen local-code targets; no wrappers or code authentication."""
    transaction: Any = WriterConnection.transaction
    economic_prepare = financial_module.NativePaperFinancialSource._prepare_economic_commit
    journal_decoder = domain_protection_module._protection_journal_data_full
    return {
        WriterThread._work.__code__: "writer.work",
        transaction.__wrapped__.__code__: "writer.begin_commit_control",
        PaperRepository._commit_pending.__code__: "repository.commit_pending",
        PaperRepository._sync.__code__: "repository.sync",
        PaperRepository._consume.__code__: "repository.consume",
        economic_prepare.__code__: "source.prepare_economic_commit",
        PaperFinancialRepository.propose.__code__: "financial.propose",
        paper_ports_module._encode_transition_full.__code__: "codec.encode_transition_full",
        PaperRiskRepository.publish_pending.__code__: "risk.publish_pending",
        PaperRiskRepository.verify.__code__: "risk.verify",
        PaperRiskEvent.to_bytes.__code__: "event.to_bytes",
        PaperRiskEvent.from_bytes.__code__: "event.from_bytes",
        journal_module.check_system_origin.__code__: "journal.check_system_origin",
        journal_module._protection_origin_at.__code__: "journal.origin_history",
        journal_decoder.__code__: "codec.protection_journal_full",
        records_module.cover_bytes.__code__: "codec.cover_bytes",
    }


class _FiniteDiagnostic:
    """Existing bounded caller spans, scoped to the original retained protection call."""

    def __init__(self) -> None:
        self.active = 0
        self._observer_errors: list[str] = []
        self.venue_intervals: dict[str, list[dict[str, object]]] = {
            phase: []
            for phase in (
                "retained",
                "read_origin",
                "begin_stage",
                "guard",
                "checkpoint",
                "prepare",
                "persist",
                "response",
                "finish_dispatch",
                "record_outcome",
                "verify",
            )
        }
        self.venue_interval_drops = dict.fromkeys(self.venue_intervals, 0)
        self.response_plans: list[dict[str, object]] = []
        self.response_plan_drops = 0
        self.inner_targets = _inner_phase_codes()
        self.inner_monitors: dict[str, _FiniteGuardMonitor] = {}
        self.inner_later_unmeasured = dict.fromkeys(("persist", "record_outcome"), 0)

    def observe[T](self, call: Callable[..., T], *args: Any) -> T | None:
        try:
            return call(*args)
        except BaseException as error:  # noqa: BLE001 -- Observer only; never product calls.
            if len(self._observer_errors) < 8:
                self._observer_errors.append(type(error).__name__)
            return None

    def venue_started(self, phase: str) -> dict[str, object] | None:
        """Existing four-call cap and perf/thread clocks; no product Clock read."""
        if not self.active:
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

    def begin(self, phase: str) -> dict[str, object] | None:
        if phase == "retained":
            self.active += 1
        return self.venue_started(phase)

    def end(self, phase: str, row: dict[str, object] | None, returned: bool) -> None:
        try:
            self.venue_ended(row, returned)
        finally:
            if phase == "retained":
                self.active -= 1

    def returned_anchor(self, phase: str, row: dict[str, object] | None, result: Any) -> None:
        if row is None:
            return
        if phase == "read_origin":
            row["original_first_fill_mono_ns"] = result.first_fill_mono_ns
        elif phase == "begin_stage":
            row["original_stage_deadline_ns"] = result.deadline_ns

    def response_plan(
        self, rtt_ns: int, fault: str, operation_mono_ns: int, deadline_ns: int
    ) -> None:
        if not self.active:
            return
        if len(self.response_plans) >= 4:
            self.response_plan_drops += 1
            return
        self.response_plans.append(
            {
                "rtt_ns": rtt_ns,
                "fault": fault,
                "operation_mono_ns": operation_mono_ns,
                "deadline_ns": deadline_ns,
                "scheduled_deadline_gap_ns": deadline_ns - operation_mono_ns - rtt_ns,
                "clock_source": "ORIGINAL_CAPTURED_DATA_NO_EXTRA_LIVE_CLOCK_READ",
            }
        )

    def inner_begin(self, phase: str) -> _FiniteGuardMonitor | None:
        """Observe only the first original await in each of two reached windows."""
        if not self.active or phase not in self.inner_later_unmeasured:
            return None
        if phase in self.inner_monitors:
            self.inner_later_unmeasured[phase] += 1
            return None
        monitor = _FiniteGuardMonitor(self.inner_targets)
        self.inner_monitors[phase] = monitor
        self.observe(monitor.start)
        return monitor

    @staticmethod
    def inner_end(monitor: _FiniteGuardMonitor | None) -> None:
        if monitor is not None:
            monitor.close()

    def close_inner(self) -> None:
        for monitor in self.inner_monitors.values():
            if monitor.tool is not None:
                self.observe(monitor.close)

    def emit(self) -> None:
        payload = {
            "scope": "DIAGNOSTIC_NOT_QUALIFYING",
            "overhead": "NOT_ISOLATED",
            "venue_caller_intervals": self.venue_intervals,
            "venue_interval_drops": self.venue_interval_drops,
            "venue_interval_call_cap_per_phase": 4,
            "venue_interval_scope": "ELAPSED_INCLUDES_AWAIT_SCHEDULING_NESTED_NONADDITIVE",
            "venue_interval_cpu_scope": "PREPARE_SYNC_INCLUSIVE_ONLY_ASYNC_CPU_UNMEASURED",
            "venue_interval_task_attribution": "RETAINED_CALL_WINDOW_NOT_EXCLUSIVE_CPU_ATTRIBUTION",
            "timestamp_domains": "PERF_ONLY_FOR_ELAPSED_NEVER_SUBTRACT_FROM_ORIGINAL_MONO",
            "response_plans": self.response_plans,
            "response_plan_drops": self.response_plan_drops,
            "observer_error_types": self._observer_errors,
            "exception_messages_or_values": False,
            "inner_first_windows": {
                phase: None
                if phase not in self.inner_monitors
                else self.observe(self.inner_monitors[phase].snapshot)
                for phase in self.inner_later_unmeasured
            },
            "inner_later_unmeasured_calls": self.inner_later_unmeasured,
            "inner_windows_per_phase": 1,
            "inner_transaction_scope": "BEGIN_COMMIT_CONTROL_INCLUSIVE_NOT_FSYNC",
            "inner_cpu_scope": "ACTIVE_SAME_THREAD_SEGMENTS_NESTED_NONADDITIVE",
            "inner_async_waits_exception_tails": "UNKNOWN_UNMEASURED",
            "inner_other_task_overlap": "POSSIBLE_NO_EXCLUSIVE_TASK_ATTRIBUTION",
        }
        print("CURRENT-GUARD-FINITE " + json.dumps(payload, sort_keys=True))  # noqa: T201 -- Existing fixed scalar diagnostic channel.


def _timed_async(
    diagnostic: _FiniteDiagnostic, phase: str, original: Callable[..., Awaitable[Any]]
) -> Callable[..., Awaitable[Any]]:
    async def call(*args: Any, **kwargs: Any) -> Any:
        row = diagnostic.observe(diagnostic.begin, phase)
        inner = diagnostic.observe(diagnostic.inner_begin, phase)
        returned = False
        try:
            result = await original(*args, **kwargs)
            returned = True
            diagnostic.observe(diagnostic.returned_anchor, phase, row, result)
            return result
        finally:
            diagnostic.observe(diagnostic.inner_end, inner)
            diagnostic.observe(diagnostic.end, phase, row, returned)

    return call


def _install_verification_intervals(
    diagnostic: _FiniteDiagnostic, monkeypatch: pytest.MonkeyPatch
) -> None:
    for owner, name, phase in (
        (protection_service.NativePaperProtection, "_run", "retained"),
        (source_module, "read_origin", "read_origin"),
        (source_module, "begin_stage", "begin_stage"),
        (Guard, "_run", "guard"),
        (source_module, "checkpoint_protection", "checkpoint"),
        (source_module, "finish_dispatch", "finish_dispatch"),
        (records_module.NativePaperProtectionRecords, "record_outcome", "record_outcome"),
        (protection_module.ProtectionDesk, "_verify", "verify"),
    ):
        monkeypatch.setattr(owner, name, _timed_async(diagnostic, phase, getattr(owner, name)))
    original_prepare, original_persist, original_response = (
        PaperVenue._prepare,
        PaperVenue._persist,
        PaperVenue._response,
    )

    def prepare_call(owner: PaperVenue, *args: Any, **kwargs: Any) -> Any:
        row = diagnostic.observe(diagnostic.venue_started, "prepare")
        returned = False
        try:
            result = original_prepare(owner, *args, **kwargs)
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

    monkeypatch.setattr(PaperVenue, "_prepare", prepare_call)
    monkeypatch.setattr(
        PaperVenue, "_persist", _timed_async(diagnostic, "persist", original_persist)
    )
    monkeypatch.setattr(PaperVenue, "_response", response_call)


@pytest.fixture
def protection_cause(
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[list[dict[str, Any]]]:
    """Retain only the real plan and submit DATA used by the assertions below."""
    rows: list[dict[str, Any]] = []
    plan = plan_protection
    submit = source_module.submit_protection
    payload = source_module.outcome_payload
    guard = Guard._run

    async def captured_guard(owner: Guard, job: GuardJob) -> GuardResult:
        try:
            result = await guard(owner, job)
        except Exception as error:
            _retain_guard_failure(rows, error)
            raise
        # Observer failure cannot replace the original Guard result.
        with suppress(BaseException):
            rows.append(
                {
                    "kind": "result",
                    "job": job.kind.value,
                    "status": None if result.status is None else result.status.value,
                    "error_present": result.error is not None,
                }
            )
        return result

    def captured_payload(records: Any, proof: Any, *, deadline_ns: int) -> str:
        # An actual retained FULL cannot authorize recording beyond that request's
        # own deadline; the real captured report budget still records its truth.
        expired = records_module._cleanup_owned(records).clock.monotonic_ns()
        with pytest.raises(InvalidCommit, match=r"^PAPER_PROTECTION_STAGE_HORIZON_EXPIRED$"):
            payload(records, proof, deadline_ns=expired)
        return payload(records, proof, deadline_ns=deadline_ns)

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
    monkeypatch.setattr(source_module, "outcome_payload", captured_payload)
    monkeypatch.setattr(Guard, "_run", captured_guard)
    diagnostic = _FiniteDiagnostic()
    _install_verification_intervals(diagnostic, monkeypatch)
    try:
        yield rows
    finally:
        diagnostic.observe(diagnostic.close_inner)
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
    initial_inputs = diagnostics._functional_volatile_inputs(initial_inputs, "protection")
    try:
        with diagnostics._functional_volatile_market(initial_inputs, monkeypatch, "protection"):
            delivery.test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
                initial_inputs, monkeypatch, crossing_peer
            )
    except Exception as error:
        _protection_failure_note(error, protection_cause)
        raise
    _assert_normal_cover(protection_cause)
    _assert_durable_reducing_bindings(protection_cause)
