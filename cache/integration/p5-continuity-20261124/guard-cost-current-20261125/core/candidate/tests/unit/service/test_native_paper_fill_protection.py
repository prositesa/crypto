"""Real delayed-fill normal protection and durable reducing-wire assertions."""

from __future__ import annotations

import asyncio
import cProfile
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING, Any

import pytest

from tests.unit.service import test_native_paper_market_delivery as delivery
from trader.execution import protection as protection_module
from trader.execution.engine import ExecEngine
from trader.execution.guard import Guard, GuardJob, GuardResult
from trader.risk.memory_store import InvalidCommit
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
    from concurrent.futures import Future
    from types import FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.execution.system import SystemReport
    from trader.store.repos.paper_protection import PaperProtectionOrigin

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


@dataclass
class _DiagnosticSpan:
    profile: cProfile.Profile | None
    wall_ns: int
    cpu_ns: int
    status: str


class _InnerDiagnostic:
    """One bounded observer, with no authority over a product result or Future."""

    def __init__(self) -> None:
        self.rows: list[dict[str, object]] = []
        self.original_guard = Guard._run
        self.original_engine = ExecEngine.submit_system
        self.original_economic = financial_module._economic_operation_current
        self.original_submit = ThreadPoolExecutor.submit
        self._lock = Lock()
        self.economic_fault_seen = False
        self._guard_reserved = False
        self._window_active = False
        self._guard_profile: dict[str, object] | None = None
        self._workers: list[dict[str, object]] = []
        self._native: list[dict[str, object]] = []
        self._observer_errors: list[str] = []

    def observe[T](self, call: Callable[..., T], *args: Any) -> T | None:
        try:
            return call(*args)
        except BaseException as error:  # noqa: BLE001 -- Only observer code, never product code.
            try:
                with self._lock:
                    if len(self._observer_errors) < 8:
                        self._observer_errors.append(type(error).__name__)
            except BaseException:  # noqa: BLE001 -- Observer failure must not replace the result.
                return None
            return None

    def _append(self, row: dict[str, object]) -> bool:
        with self._lock:
            if len(self.rows) >= 12:
                return False
            self.rows.append(row)
            return True

    def capture_fault(self, error: BaseException, stage: str = "guard") -> None:
        cause: BaseException | None = error
        for depth in range(3):
            if cause is None:
                break
            frames: list[tuple[str, int, str]] = []
            trace = cause.__traceback__
            while trace is not None and len(frames) < 18:
                code = trace.tb_frame.f_code
                frames.append(
                    (
                        code.co_filename.replace("\\", "/").rsplit("/", 1)[-1],
                        trace.tb_lineno,
                        code.co_name,
                    )
                )
                trace = trace.tb_next
            if not self._append(
                {
                    "kind": "fault",
                    "stage": stage,
                    "depth": depth,
                    "type": type(cause).__name__,
                    "frames": frames,
                }
            ):
                break
            cause = cause.__cause__ if cause.__cause__ is not None else cause.__context__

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

    def _profile_start(self) -> _DiagnosticSpan:
        wall, cpu = perf_counter_ns(), thread_time_ns()
        if sys.getprofile() is not None:
            return _DiagnosticSpan(None, wall, cpu, "SKIPPED_PREEXISTING_THREAD_PROFILE")
        profile = cProfile.Profile(timer=thread_time_ns, timeunit=1e-9)
        span = _DiagnosticSpan(profile, wall, cpu, "PROFILED")
        try:
            profile.enable()
        except BaseException:
            installed: object = sys.getprofile()
            if installed is profile:
                profile.disable()
            raise
        return span

    def _profile_finish(self, span: _DiagnosticSpan | None) -> dict[str, object]:
        if span is None:
            return {"profile_status": "OBSERVER_SETUP_FAILED", "worker_cpu": "UNKNOWN"}
        profile = span.profile
        status = span.status
        if profile is not None:
            installed: object = sys.getprofile()
            if installed is profile:
                profile.disable()
            else:
                status = "PROFILE_HOOK_CHANGED_NOT_REPLACED"
        cpu, wall = thread_time_ns(), perf_counter_ns()
        top: list[dict[str, object]] = []
        if profile is not None:
            ordered = sorted(profile.getstats(), key=lambda row: row.totaltime, reverse=True)
            for entry in ordered[:16]:
                code = entry.code
                basename = "<builtin>"
                function = code[:160] if isinstance(code, str) else code.co_name
                if not isinstance(code, str):
                    basename = code.co_filename.replace("\\", "/").rsplit("/", 1)[-1]
                top.append(
                    {
                        "basename": basename,
                        "function": function,
                        "callcount": entry.callcount,
                        "recursive_callcount": entry.reccallcount,
                        "self_cpu_seconds": entry.inlinetime,
                        "cumulative_cpu_seconds": entry.totaltime,
                    }
                )
        return {
            "profile_status": status,
            "wall_ns": wall - span.wall_ns,
            "thread_cpu_ns": cpu - span.cpu_ns,
            "profile_timer": "thread_time_ns",
            "overhead": "NOT_ISOLATED",
            "top16": top,
        }

    def _guard_begin(self) -> bool:
        with self._lock:
            if self._guard_reserved:
                return False
            self._guard_reserved = True
            self._window_active = True
            return True

    def _guard_finish(self, span: _DiagnosticSpan | None, job: GuardJob) -> None:
        with self._lock:
            self._window_active = False
        profile = self._profile_finish(span)
        profile.update(job=job.kind.value, includes_other_tasks_on_guard_thread=True)
        with self._lock:
            self._guard_profile = profile

    def _reserve_worker(self) -> dict[str, object] | None:
        with self._lock:
            if not self._window_active or len(self._workers) >= 8:
                return None
            row: dict[str, object] = {
                "ordinal": len(self._workers) + 1,
                "state": "SUBMITTED_NOT_STARTED",
            }
            self._workers.append(row)
            return row

    def _worker_begin(self, row: dict[str, object]) -> bool:
        with self._lock:
            if not self._window_active:
                row["state"] = "NOT_PROFILED_STARTED_AFTER_GUARD_WINDOW"
                return False
            row["state"] = "STARTED"
            return True

    def _worker_finish(
        self, row: dict[str, object], span: _DiagnosticSpan | None, raised: bool
    ) -> None:
        profile = self._profile_finish(span)
        with self._lock:
            row.update(state="RAISED" if raised else "RETURNED", profile=profile)

    def _submit_failed(self, row: dict[str, object]) -> None:
        with self._lock:
            row["state"] = "ORIGINAL_SUBMIT_RAISED"

    def captured_executor_submit[T](
        self, executor: ThreadPoolExecutor, function: Callable[..., T], /, *args: Any, **kwargs: Any
    ) -> Future[T]:
        row = self.observe(self._reserve_worker) if type(executor) is ThreadPoolExecutor else None
        if row is None:
            return self.original_submit(executor, function, *args, **kwargs)

        def measured_call(*call_args: Any, **call_kwargs: Any) -> T:
            selected = self.observe(lambda: self._worker_begin(row)) is True
            span = self.observe(self._profile_start) if selected else None
            raised = False
            try:
                return function(*call_args, **call_kwargs)
            except BaseException:
                raised = True
                raise
            finally:
                if selected:
                    self.observe(lambda: self._worker_finish(row, span, raised))

        try:
            return self.original_submit(executor, measured_call, *args, **kwargs)
        except BaseException:
            self.observe(lambda: self._submit_failed(row))
            raise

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

    async def captured_guard(self, owner: Guard, job: GuardJob) -> GuardResult:
        selected = self.observe(self._guard_begin) is True
        span = self.observe(self._profile_start) if selected else None
        try:
            result = await self.original_guard(owner, job)
        except Exception as error:
            self.observe(self.capture_fault, error)
            raise
        else:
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
        finally:
            if selected:
                self.observe(lambda: self._guard_finish(span, job))

    def _engine_result(self, result: SystemReport) -> None:
        value = result.result
        outcome = None if value is None else value.outcome
        snapshot = None if value is None else value.snapshot
        status = snapshot.status.value if isinstance(snapshot, (VenueOrder, VenueAlgo)) else None
        write = outcome if isinstance(outcome, ClassifiedWriteOutcome) else None
        self._append(
            {
                "kind": "system_report_before_finish",
                "status": result.status.value,
                "purpose": result.key.purpose.value,
                "code": None if result.code is None else result.code.value,
                "has_result": value is not None,
                "venue_outcome_class": None if outcome is None else outcome.outcome_class.value,
                "venue_snapshot_status": status,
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

    async def captured_engine(self, owner: ExecEngine, *args: Any, **kwargs: Any) -> SystemReport:
        try:
            result = await self.original_engine(owner, *args, **kwargs)
        except Exception as error:
            self.observe(self.capture_fault, error, "engine_before_finish")
            raise
        self.observe(lambda: self._engine_result(result))
        return result

    def captured_economic(self, source: Any, venue: Any) -> Any:
        try:
            return self.original_economic(source, venue)
        except Exception as error:
            if self.observe(self._claim_economic_fault) is True:
                self.observe(lambda: self._economic_callers(source, venue))
                self.observe(self.capture_fault, error, "first_economic_refusal")
            raise

    def _claim_economic_fault(self) -> bool:
        with self._lock:
            first = not self.economic_fault_seen
            self.economic_fault_seen = True
            return first

    def _emit(self) -> None:
        with self._lock:
            payload = {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "overhead": "NOT_ISOLATED",
                "exception_messages_or_values": False,
                "rows": list(self.rows),
                "native_proc_start_end": list(self._native),
                "native_proc_sample_count": len(self._native),
                "native_proc_coverage": "START_END_ONLY_NO_PEAK_OR_ATTRIBUTION",
                "guard_event_loop": self._guard_profile,
                "workers": [dict(row) for row in self._workers],
                "worker_coverage": "UP_TO_8_ACTUAL_CALLBACKS_STARTED_IN_FIRST_GUARD_WINDOW",
                "unmeasured_worker_cpu": "UNKNOWN",
                "observer_error_types": list(self._observer_errors),
            }
        print(  # noqa: T201 -- Names, defined enums and numeric metadata only.
            "CURRENT-GUARD-RESULT " + json.dumps(payload, sort_keys=True)
        )

    def emit_guard_result(self) -> None:
        self.observe(self._emit)


@pytest.fixture
def protection_cause(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[list[dict[str, Any]]]:
    """Retain only the real plan and submit DATA used by the assertions below."""
    rows: list[dict[str, Any]] = []

    diagnostic = _InnerDiagnostic()
    diagnostic.observe(lambda: diagnostic.sample_native("FIXTURE_START"))

    async def guard_call(owner: Guard, job: GuardJob) -> GuardResult:
        return await diagnostic.captured_guard(owner, job)

    async def engine_call(owner: Any, *args: Any, **kwargs: Any) -> Any:
        return await diagnostic.captured_engine(owner, *args, **kwargs)

    def economic_call(source: Any, venue: Any) -> Any:
        return diagnostic.captured_economic(source, venue)

    def executor_call[T](
        executor: ThreadPoolExecutor, function: Callable[..., T], /, *args: Any, **kwargs: Any
    ) -> Future[T]:
        return diagnostic.captured_executor_submit(executor, function, *args, **kwargs)

    monkeypatch.setattr(Guard, "_run", guard_call)
    monkeypatch.setattr(
        ExecEngine,
        "submit_system",
        engine_call,
    )
    monkeypatch.setattr(
        financial_module,
        "_economic_operation_current",
        economic_call,
    )
    monkeypatch.setattr(ThreadPoolExecutor, "submit", executor_call)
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
        diagnostic.observe(lambda: diagnostic.sample_native("FIXTURE_END"))
        diagnostic.emit_guard_result()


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
