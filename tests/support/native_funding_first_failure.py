"""Bounded original-frame facts for the three existing native failures.

Diagnostic only: separate monotonic timing, no product Clock, retry or budget change.
Values are copied before teardown; no frame, result or financial Root is retained.
"""

from __future__ import annotations

import ast
import inspect
import json
import sys
import textwrap
import threading
from collections import deque
from contextlib import contextmanager
from time import perf_counter_ns
from types import CodeType
from typing import TYPE_CHECKING, Any

from trader.adapters.paper.venue import PaperVenue
from trader.risk import native_paper
from trader.risk.engine import RiskEngine
from trader.risk.paper_config import NativePaperConfigurationOwner
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import PaperRiskRepository
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import paper_financial_source as financial_source
from trader.sys.service import paper_funding
from trader.sys.service.paper_configuration import NativePaperConfiguration
from trader.sys.service.paper_execution import NativePaperExecution
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.retained_job import RetainedJob
from trader_domain import paper_config, risk_evaluate

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from types import FrameType


def _thread_stacks() -> dict[str, object]:
    """Read all current Python threads; copy only bounded code/line DATA."""
    frames = sys._current_frames()
    names = {thread.ident: thread.name for thread in threading.enumerate()}
    rows: list[dict[str, object]] = []
    for ident, first in tuple(frames.items())[:16]:
        frame: FrameType | None = first
        stack: list[tuple[str, str, int]] = []
        while frame is not None and len(stack) < 24:
            stack.append((frame.f_code.co_filename, frame.f_code.co_name, frame.f_lineno))
            frame = frame.f_back
        rows.append(
            {
                "thread": ident,
                "name": names.get(ident),
                "stack": stack,
                "stack_overflow": frame is not None,
            }
        )
    return {"threads": rows, "thread_overflow": len(frames) > 16}


def _gate_facts(
    local: Mapping[str, Any], label: str, caller: Any, value: object = None
) -> dict[str, object]:
    """Original evaluated conditions and snapshot ages, without a new source read."""
    row: dict[str, object] = {"original": label}
    if caller is not None:
        row["caller"] = (caller.f_code.co_filename, caller.f_code.co_name, caller.f_lineno)
    if label == "gate_fresh":
        at, maximum = local["at"], local["maximum"]
        now = local["self"].inputs.now_utc_ns
        row.update(
            {
                "original_age_ns": now - at if type(at) is int else None,
                "original_maximum_ns": maximum,
                "actual_return": value,
                "stamp_present": at is not None,
                "maximum_present": maximum is not None,
            }
        )
    elif label == "gate_require":
        row["actual_rejected_code"] = local["code"].value
        row["condition_type"] = type(local["condition"]).__name__
    elif label.startswith("gate_direct_"):
        run = local["self"]
        row["spec_present"] = run.spec is not None
        row["market_present"] = run.market is not None
        row["account_local_present"] = local.get("account") is not None
        row["original_caught_exception"] = (
            None
            if sys.exception() is None
            else (type(sys.exception()).__module__, type(sys.exception()).__qualname__)
        )
    elif label == "kernel_verdict":
        row["reason_codes"] = tuple(code.value for code in local["codes"])
        gates = local["sized"].get("gates")
        row["gate_notes"] = (
            tuple(str(note)[:200] for note in gates.notes[:32]) if gates is not None else None
        )
        error = sys.exception()
        row["original_caught_exception"] = (
            None if error is None else (type(error).__module__, type(error).__qualname__)
        )
        trace = None if error is None else error.__traceback__
        sites: list[tuple[str, str, int]] = []
        while trace is not None and len(sites) < 16:
            sites.append(
                (trace.tb_frame.f_code.co_filename, trace.tb_frame.f_code.co_name, trace.tb_lineno)
            )
            trace = trace.tb_next
        row["original_exception_sites"] = sites
        row["trace_overflow"] = trace is not None
    return row


def _point_facts(point: Any) -> dict[str, object]:
    root = point.source_root
    return {
        "clock_invalidated": point.clock_snapshot.invalidated,
        "clock_samples": len(point.clock_snapshot.samples),
        "root_clock_matches_original_point": root.clock.snapshot == point.clock_snapshot,
        "root_market_present": root.market is not None,
    }


def _market_timeout_facts(local: Mapping[str, Any]) -> dict[str, object]:
    """The actual caller timeout before its original revocation/cleanup statement."""
    error = sys.exception()
    phase, pending, task = local["phase"], local["pending"], local["task"]
    economic, caller = local["economic"], local["caller"]
    operation = economic.operations.get(task)
    coroutine = task.get_coro()
    await_stack: list[tuple[str, str, int]] = []
    for _ in range(16):
        frame = getattr(coroutine, "cr_frame", None)
        if frame is None:
            frame = getattr(coroutine, "gi_frame", None)
        if frame is not None:
            await_stack.append((frame.f_code.co_filename, frame.f_code.co_name, frame.f_lineno))
        waiting = getattr(coroutine, "cr_await", None)
        if waiting is None:
            waiting = getattr(coroutine, "gi_yieldfrom", None)
        if waiting is None:
            coroutine = None
            break
        coroutine = waiting
    cut = phase.funding
    return {
        "original": "market_observer_timeout",
        "exception_type": None
        if error is None
        else (type(error).__module__, type(error).__qualname__),
        "before_original_revocation": True,
        "route": local["route"],
        "initial_remaining_seconds": local["remaining"],
        "effective_horizon_from_original_now_ns": local["deadline"] - local["now"],
        "requested_horizon_from_original_now_ns": local["deadline_ns"] - local["now"],
        "configured_read_wait_ns": local["origin"].read_wait_ns,
        "funding_max_age_ns": local["origin"].max_age_ns,
        "ready_set": local["ready"].is_set(),
        "task_done": task.done(),
        "task_cancelled": task.cancelled(),
        "task_cancelling": task.cancelling(),
        "caller_done": caller.done(),
        "caller_cancelling": caller.cancelling(),
        "same_phase_task": phase.task is task,
        "pending_membership": economic.market_pending.get(task) is pending,
        "operation_present": operation is not None,
        "operation_shares_phase": None if operation is None else operation.phase is phase,
        "issued_membership": None if operation is None else id(operation) in economic.issued,
        "phase_revoked": phase.revoked,
        "phase_reaped": phase.reaped,
        "phase_installed": phase.installed,
        "physical_result_present": phase.physical is not None,
        "history_present": phase.history is not None,
        "clock_present": phase.clock is not None,
        "funding_present": cut is not None,
        "cut_to_deadline_ns": None if cut is None else local["deadline"] - cut.mono_ns,
        "transition_present": phase.transition is not None,
        "proposed_present": phase.proposed is not None,
        "primary_completion_present": phase.primary is not None,
        "resources_present": phase.resources is not None,
        "venue_lock_held": economic.venue._lock.locked(),
        "retained_failure_types": tuple(type(item).__qualname__ for item in economic.failures[:4]),
        "await_stack": await_stack,
        "await_stack_overflow": coroutine is not None,
        "all_thread_stacks": _thread_stacks(),
    }


def _forecast_facts(local: Mapping[str, Any]) -> dict[str, object]:
    required = ("rows", "mark", "point", "history", "observation", "key", "received")
    if not all(name in local for name in required):
        return {"all_original_forecast_locals": False}
    rows, mark, point = local["rows"], local["mark"], local["point"]
    history, observation = local["history"], local["observation"]
    key, age, received = local["key"], local["max_age_ns"], local["received"]
    two = len(rows) == 2
    return {
        "all_original_forecast_locals": True,
        "symbol": key.symbol,
        "two_rows": two,
        "history_ordered": rows[0].funding_time_ms < rows[1].funding_time_ms if two else None,
        "regular_only": all(row.rate_type in (None, "Regular") for row in rows),
        "next_matches": history.next_funding_ms == mark.next_funding_ms,
        "interval_matches": mark.next_funding_ms - rows[1].funding_time_ms
        == rows[1].funding_time_ms - rows[0].funding_time_ms
        if two
        else None,
        "event_in_period": rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms
        if two
        else None,
        "settlement_after_point": mark.next_funding_ms * 1_000_000 > point.utc_ns,
        "receipt_age_ns": point.mono_ns - received,
        "event_age_ns": point.utc_ns - mark.event_ms * 1_000_000,
        "max_age_ns": age,
        "receipt_age_in_limit": 0 <= point.mono_ns - received <= age,
        "event_age_in_limit": 0 <= point.utc_ns - mark.event_ms * 1_000_000 <= age,
        "body_page_point_order": observation.body_available_mono_ns
        <= observation.page_accepted_mono_ns
        <= point.mono_ns,
        "request_symbol_matches": observation.page.request.symbol == key.symbol,
        "request_venue_matches": observation.page.request.venue is key.segment,
        **_point_facts(point),
    }


def _funding_facts(local: Mapping[str, Any], value: Any = None) -> dict[str, object]:
    origin = local.get("origin")
    point = local.get("current", local.get("point"))
    cut = local.get("cut", value)
    if origin is None or point is None or cut is None:
        return {"all_original_cut_locals": False}
    periods = tuple(
        (
            origin.history[key].observation.page.rows[-1].funding_time_ms,
            origin.history[key].next_funding_ms,
        )
        for key in origin.keys
    )
    age = local["age"]
    return {
        "all_original_cut_locals": True,
        "cut_age_ns": point.mono_ns - cut.mono_ns,
        "max_age_ns": age,
        "cut_age_in_limit": 0 <= point.mono_ns - cut.mono_ns <= age,
        "same_periods": periods == cut.periods,
        "period_pairs": [
            (a - b, c - d) for (a, c), (b, d) in zip(periods, cut.periods, strict=True)
        ],
        "selected_keys_match": tuple(row.key for row in cut.forecasts) == origin.keys,
        "period_count_matches": len(cut.periods) == len(origin.keys),
        **_point_facts(point),
    }


def _decision_facts(local: Mapping[str, Any], value: Any) -> dict[str, object]:
    if type(value) is not native_paper.PaperDecisionCalculation:
        return {"actual_decision_calculation": False}
    expected, current = local.get("expected"), local.get("current")
    source, book, base = local.get("source"), local.get("book"), local.get("base")
    return {
        "actual_decision_calculation": True,
        "after_present": value.after is not None,
        "step_present": value.step is not None,
        "context_present": value.context is not None,
        "result_kind": type(value.result).__name__,
        "expected_and_current_read": expected is not None and current is not None,
        "expected_matches_current": expected == current,
        "source_revision_matches": source.risk_revision == book.revision
        if source is not None and book is not None
        else None,
        "source_head_matches": source.risk_audit_head == base.head
        if source is not None and base is not None
        else None,
        "source_ledger_matches": source.reservation_ledger == book.ledger
        if source is not None and book is not None
        else None,
    }


@contextmanager
def original_funding_first_failure() -> Iterator[None]:  # noqa: C901, PLR0912, PLR0915 -- One bounded observer with unconditional own-tool retirement.
    """Observe existing original-code predicates; never supply replacement facts."""
    monitor = sys.monitoring
    original_tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(original_tools) if name is None)
    functions = {
        paper_funding._forecast: "forecast",
        paper_funding.NativePaperFunding.capture: "capture",
        paper_funding.NativePaperFunding.validate: "validate",
        native_paper.prepare_native_paper_decision: "decision_calculation",
        RiskEngine._decide: "decide",
        RetainedJob._seconds: "retained_seconds",
        RetainedJob._run: "retained_run",
        RetainedJob.collect: "retained_collect",
        NativePaperRuntime._observe: "runtime_observe",
        NativePaperRuntime._revoke_exposure: "runtime_revoke",
        financial_source.NativePaperFinancialSource._observe_market: "market_observer",
        NativePaperExecution._start: "market_execution_start",
        NativePaperRuntime.start: "market_runtime_start",
        NativePaperConfigurationOwner.activate_initial_async: "config_activation_total",
        native_paper.NativePaperRiskRepository.capture_source_async: "market_initial_read",
        financial_source.NativePaperFinancialSource._new_market_operation: "market_constructor",
        financial_source.NativePaperFinancialSource._prepare_market_commit: "market_final_prepare",
        financial_source.NativePaperFinancialSource.market_operation_clock: "market_read_clock",
        financial_source._core_generation: "market_core_generation",
        PaperVenue._plan: "market_venue_plan",
        PaperVenue._prepare: "market_venue_prepare",
        PaperVenue._persist: "market_venue_persist",
        PaperRepository.operation: "market_operation_lookup",
        PaperRepository.commit: "market_repository_commit",
        PaperRepository.native_flat_history: "market_history",
        PaperRepository._publish_native_configuration: "config_store",
        PaperRepository._sync: "config_verified_replay",
        PaperRiskRepository.publish_configuration_pending: "config_journal",
        NativePaperConfigurationOwner._match_record: "config_match_record",
        NativePaperConfigurationOwner._account_physical: "config_account_physical",
        NativePaperConfigurationOwner.check_generation: "config_owner_generation",
        NativePaperConfiguration.check_generation: "config_source_generation",
        ExecutionStoreRuntime.observe_configuration: "config_core_observation",
        paper_config.native_paper_configuration_bytes: "config_activation_encode",
        paper_config.native_paper_configuration_from_bytes: "config_activation_decode",
        paper_config.native_paper_risk_selection_record: "config_risk_record",
        paper_config.copy_paper_risk_selection: "config_risk_copy",
        risk_evaluate._GateRun.require: "gate_require",
        risk_evaluate._GateRun.fresh: "gate_fresh",
        risk_evaluate._verdict: "kernel_verdict",
        risk_evaluate.evaluate_gates: "kernel_gates",
        risk_evaluate.evaluate: "kernel_evaluate",
        risk_evaluate._evaluate_increasing: "kernel_increasing",
        risk_evaluate._GateRun.account: "gate_direct_account",
        risk_evaluate._GateRun.instrument: "gate_direct_instrument",
        risk_evaluate._GateRun.quality: "gate_direct_quality",
        risk_evaluate._GateRun.aggregate_layer: "gate_direct_aggregate",
    }
    codes = {function.__code__: label for function, label in functions.items()}
    market_code = financial_source.NativePaperFinancialSource._observe_market.__code__
    market_source, market_first = inspect.getsourcelines(market_code)
    market_ast = ast.parse(textwrap.dedent("".join(market_source)))
    market_timeout_lines = {
        market_first + node.body[0].lineno - 1
        for node in ast.walk(market_ast)
        if isinstance(node, ast.ExceptHandler)
        and node.body
        and ast.unparse(node.body[0]) == "phase.revoked = True"
    }
    assert len(market_timeout_lines) == 1
    for nested_function, nested_names, prefix in (
        (PaperRepository._publish_native_configuration, {"preflight", "publish"}, "config_"),
        (PaperRepository.operation, {"read"}, "market_lookup_"),
        (PaperRepository.native_flat_history, {"read"}, "market_history_"),
    ):
        for nested in nested_function.__code__.co_consts:
            if isinstance(nested, CodeType) and nested.co_name in nested_names:
                codes[nested] = prefix + nested.co_name
    timed = {
        code
        for code, label in codes.items()
        if label.startswith(("market_", "config_")) or label in {"capture", "validate"}
    }
    failure_lines: dict[CodeType, dict[int, str]] = {}
    for function, label in functions.items():
        if label not in {"forecast", "capture", "validate"}:
            continue
        lines, first = inspect.getsourcelines(function.__code__)
        parsed = ast.parse(textwrap.dedent("".join(lines)))
        failure_lines[function.__code__] = {
            first + node.lineno - 1: node.exc.args[0].value
            for node in ast.walk(parsed)
            if isinstance(node, ast.Raise)
            and isinstance(node.exc, ast.Call)
            and node.exc.args
            and isinstance(node.exc.args[0], ast.Constant)
            and isinstance(node.exc.args[0].value, str)
        }
    require_code = risk_evaluate._GateRun.require.__code__
    require_source, require_first = inspect.getsourcelines(require_code)
    require_ast = ast.parse(textwrap.dedent("".join(require_source)))
    require_lines = {
        require_first + node.lineno - 1
        for node in ast.walk(require_ast)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and ast.unparse(node.value.func) == "self.codes.add"
    }
    direct_lines: dict[CodeType, set[int]] = {}
    catch_lines: dict[CodeType, set[int]] = {}
    for function, label in functions.items():
        if not label.startswith(("gate_direct_", "kernel_")) or label == "kernel_verdict":
            continue
        source, first = inspect.getsourcelines(function.__code__)
        parsed = ast.parse(textwrap.dedent("".join(source)))
        direct_lines[function.__code__] = {
            first + node.lineno - 1
            for node in ast.walk(parsed)
            if isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and ast.unparse(node.value) == "self.codes.add(RiskCode.CALC_FAILURE)"
        }
        catch_lines[function.__code__] = {
            first + node.body[0].lineno - 1
            for node in ast.walk(parsed)
            if isinstance(node, ast.ExceptHandler) and node.body
        }
    last: dict[str, dict[str, object]] = {}
    failures: dict[str, dict[str, Any]] = {}
    workers: dict[int, int] = {}
    budgets: dict[int, dict[str, object]] = {}
    phase_starts: dict[int, tuple[str, int, int]] = {}
    phase_spans: deque[dict[str, Any]] = deque(maxlen=128)
    phase_totals: dict[str, tuple[int, int, int]] = {}
    cut_returns: dict[int, int] = {}
    diagnostic_start = perf_counter_ns()
    phase_unknown = False
    unknown = False

    def phases(cut: Any = None) -> dict[str, object]:
        now = perf_counter_ns()
        point = cut_returns.get(id(cut), diagnostic_start)
        completed = [
            dict(row) for row in phase_spans if row["end_from_start_ns"] >= point - diagnostic_start
        ]
        running = [
            {
                "phase": label,
                "thread": thread,
                "start_from_cut_return_ns": started - point,
                "open_elapsed_ns": now - started,
            }
            for label, started, thread in phase_starts.values()
        ]
        return {
            "completed_totals": {
                label: {"count": count, "total_ns": total, "max_ns": maximum}
                for label, (count, total, maximum) in phase_totals.items()
            },
            "diagnostic_clock_only": True,
            "inclusive_overlapping_do_not_sum": True,
            "original_cut_return_observed": id(cut) in cut_returns,
            "cut_return_to_observer_ns": now - point if id(cut) in cut_returns else None,
            "completed": completed[-32:],
            "open": running[:32],
            "unknown_or_overflow": phase_unknown or len(completed) > 32 or len(running) > 32,
        }

    def failure(row: dict[str, object], key: str) -> None:
        nonlocal unknown
        row["relative_diagnostic_ns"] = perf_counter_ns() - diagnostic_start
        if key not in failures:
            if len(failures) >= 32:
                unknown = True
                return
            failures[key] = {"first": row, "last": row, "count": 1}
        else:
            failures[key]["last"] = row
            failures[key]["count"] += 1

    def copied(
        actual: CodeType, value: Any = None, *, supplied: Mapping[str, Any] | None = None
    ) -> dict[str, object]:
        local = sys._getframe(2).f_locals if supplied is None else supplied
        label = codes[actual]
        row: dict[str, object] = {"original": label}
        if label == "forecast":
            row.update(_forecast_facts(local))
        elif label in {"capture", "validate"}:
            row.update(_funding_facts(local, value))
        elif label == "decision_calculation":
            row.update(_decision_facts(local, value))
        elif label == "decide":
            answer = getattr(value, "answer", None)
            row.update(
                {
                    "step_kind": type(value).__name__,
                    "answer_present": answer is not None,
                    "approval_present": answer.approval is not None if answer is not None else None,
                    "decision": answer.verdict.decision.value if answer is not None else None,
                    "reason_codes": tuple(code.value for code in answer.verdict.reason_codes)
                    if answer is not None
                    else None,
                }
            )
        elif label == "retained_seconds":
            owner = local["self"]
            row.update(
                {
                    "wait_ms": owner._wait_ms,
                    "remaining_ns": local.get("remaining"),
                    "wait_seconds_returned": value,
                }
            )
            if len(budgets) < 32 or id(owner) in budgets:
                budgets[id(owner)] = dict(row)
        elif label in {"retained_collect", "runtime_observe"}:
            owner = local["self"]
            job = owner if label == "retained_collect" else owner._job
            native = job._native
            row.update(
                {
                    "configured_wait_ms": job._wait_ms,
                    "job_closed": job._closed,
                    "native_present": native is not None,
                    "native_done": None if native is None else native.done(),
                    "original_wait": budgets.get(id(job)),
                }
            )
            worker = workers.get(id(job))
            frame = sys._current_frames().get(worker) if worker is not None else None
            stack: list[tuple[str, str, int]] = []
            while frame is not None and len(stack) < 16:
                stack.append((frame.f_code.co_filename, frame.f_code.co_name, frame.f_lineno))
                frame = frame.f_back
            row["worker_stack"] = stack
            row["worker_stack_overflow"] = frame is not None
        return row

    def returned(actual: CodeType, _offset: int, value: object) -> None:
        nonlocal unknown, phase_unknown
        try:
            frame = sys._getframe(1)
            if actual in timed:
                now = perf_counter_ns()
                start = phase_starts.pop(id(frame), None)
                if start is None:
                    phase_unknown = True
                else:
                    label, started, thread = start
                    elapsed = now - started
                    count, total, maximum = phase_totals.get(label, (0, 0, 0))
                    phase_totals[label] = (count + 1, total + elapsed, max(maximum, elapsed))
                    phase_spans.append(
                        {
                            "phase": label,
                            "thread": thread,
                            "start_from_start_ns": started - diagnostic_start,
                            "end_from_start_ns": now - diagnostic_start,
                            "inclusive_ns": now - started,
                        }
                    )
            label = codes[actual]
            if label == "capture":
                if len(cut_returns) < 32 or id(value) in cut_returns:
                    cut_returns[id(value)] = perf_counter_ns()
                else:
                    phase_unknown = True
            if label == "gate_fresh" and value is False:
                row = _gate_facts(frame.f_locals, label, frame.f_back, value)
                caller = frame.f_back
                failure(
                    row,
                    "gate_fresh:"
                    + str(None if caller is None else (caller.f_code.co_name, caller.f_lineno)),
                )
            if label.startswith(("market_", "config_")):
                return
            last[codes[actual]] = copied(actual, value)
        except Exception:  # noqa: BLE001 -- A failed diagnostic never changes the subject.
            unknown = True

    def refused(actual: CodeType, line: int) -> None:  # noqa: C901, PLR0915 -- Bounded original failure facts share one unchanged callback lifetime.
        nonlocal unknown
        if actual is market_code and line in market_timeout_lines:
            try:
                frame = sys._getframe(1)
                row = _market_timeout_facts(frame.f_locals)
                row["original_phases"] = phases()
                row["original_cut_phases"] = phases(frame.f_locals["phase"].funding)
                started = phase_starts.get(id(frame))
                row["observer_elapsed_ns"] = (
                    None if started is None else perf_counter_ns() - started[1]
                )
                failure(row, "market_observer:" + str(row["exception_type"]))
            except Exception:  # noqa: BLE001 -- Preserve the original timeout and retained task.
                unknown = True
            return
        if line in direct_lines.get(actual, set()):
            try:
                frame = sys._getframe(1)
                row = _gate_facts(frame.f_locals, codes[actual], frame)
                failure(row, codes[actual] + ":" + str(line))
            except Exception:  # noqa: BLE001 -- Copy only actual direct CALC refusal locals.
                unknown = True
            return
        if line in catch_lines.get(actual, set()):
            try:
                error = sys.exception()
                row = {
                    "original": codes[actual],
                    "line": line,
                    "caught_type": None
                    if error is None
                    else (type(error).__module__, type(error).__qualname__),
                }
                trace = None if error is None else error.__traceback__
                sites: list[tuple[str, str, int]] = []
                while trace is not None and len(sites) < 16:
                    sites.append(
                        (
                            trace.tb_frame.f_code.co_filename,
                            trace.tb_frame.f_code.co_name,
                            trace.tb_lineno,
                        )
                    )
                    trace = trace.tb_next
                row["original_exception_sites"] = sites
                row["trace_overflow"] = trace is not None
                failure(row, codes[actual] + ":catch:" + str(line))
            except Exception:  # noqa: BLE001 -- Preserve the kernel's actual caught exception.
                unknown = True
            return
        if actual is require_code and line in require_lines:
            try:
                frame = sys._getframe(1)
                local = frame.f_locals
                if local["code"].value == "RISK.CALC_FAILURE":
                    row = _gate_facts(local, "gate_require", frame.f_back)
                    caller = frame.f_back
                    failure(
                        row,
                        "gate_require:"
                        + str(None if caller is None else (caller.f_code.co_name, caller.f_lineno)),
                    )
            except Exception:  # noqa: BLE001 -- Keep the original gate evaluation unchanged.
                unknown = True
            return
        code = failure_lines.get(actual, {}).get(line)
        if code is None:
            return
        try:
            row = copied(actual)
            row["original_refusal_line"] = line
            row["fixed_error_code"] = code
            row["original_phases"] = phases(sys._getframe(1).f_locals.get("cut"))
            failure(row, codes[actual] + ":" + code)
        except Exception:  # noqa: BLE001 -- Preserve the original exact exception.
            unknown = True

    def entered(actual: CodeType, _offset: int) -> None:
        nonlocal unknown, phase_unknown
        try:
            frame = sys._getframe(1)
            if actual in timed:
                if id(frame) in phase_starts:
                    phase_unknown = True
                if len(phase_starts) < 64:
                    phase_starts[id(frame)] = (
                        codes[actual],
                        perf_counter_ns(),
                        threading.get_ident(),
                    )
                else:
                    phase_unknown = True
            if codes[actual] == "kernel_verdict":
                local = frame.f_locals
                if any(code.value == "RISK.CALC_FAILURE" for code in local["codes"]):
                    row = _gate_facts(local, "kernel_verdict", frame.f_back)
                    row["original_phases"] = phases()
                    failure(row, "kernel_verdict:CALC_FAILURE")
                return
            if codes[actual] == "runtime_revoke":
                error, caller = sys.exception(), frame.f_back
                if error is not None and caller is not None:
                    row = copied(NativePaperRuntime._observe.__code__, supplied=caller.f_locals)
                    row["exception_type"] = (type(error).__module__, type(error).__qualname__)
                    row["actual_revoke_caller"] = caller.f_code.co_name
                    row["all_thread_stacks"] = _thread_stacks()
                    row["original_phases"] = phases()
                    failure(row, "runtime_revoke:" + type(error).__qualname__)
                return
            if codes[actual] != "retained_run":
                return
            owner = frame.f_locals["self"]
            if len(workers) < 32 or id(owner) in workers:
                workers[id(owner)] = threading.get_ident()
            else:
                unknown = True
        except Exception:  # noqa: BLE001 -- Passive thread identity DATA only.
            unknown = True

    monitor.use_tool_id(tool, "native-funding-first-failure")
    try:
        monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
        monitor.register_callback(tool, monitor.events.LINE, refused)
        monitor.register_callback(tool, monitor.events.PY_START, entered)
        for code, label in codes.items():
            events = monitor.events.PY_RETURN
            if (
                code in failure_lines
                or code is market_code
                or code is require_code
                or code in direct_lines
                or code in catch_lines
            ):
                events |= monitor.events.LINE
            if code in timed or label in {"retained_run", "runtime_revoke", "kernel_verdict"}:
                events |= monitor.events.PY_START
            monitor.set_local_events(tool, code, events)
        yield
    finally:
        subject_error = sys.exception()
        try:
            for code in codes:
                monitor.set_local_events(tool, code, 0)
            for event in (monitor.events.PY_RETURN, monitor.events.LINE, monitor.events.PY_START):
                monitor.register_callback(tool, event, None)
            monitor.free_tool_id(tool)
            assert tuple(monitor.get_tool(index) for index in range(6)) == original_tools
            sys.stdout.write(
                "NATIVE_FUNDING_FIRST_FAILURE "
                + json.dumps(
                    {
                        "last_original_returns": last,
                        "first_original_failures": failures,
                        "unknown_or_overflow": unknown,
                        "original_phases_final": phases(),
                        "retired": True,
                        "scope": (
                            "DIAGNOSTIC_NOT_PERFORMANCE_OR_ACCEPTANCE_NO_PRODUCT_CLOCK_RENEWAL"
                        ),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:
            if subject_error is None:
                raise
