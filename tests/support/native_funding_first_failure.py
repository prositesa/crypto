"""Bounded original-frame facts for the three existing native failures.

Diagnostic only: no new Clock read, callable replacement, retry or budget change.
Values are copied before teardown; no frame, result or financial Root is retained.
"""

from __future__ import annotations

import ast
import inspect
import json
import sys
import textwrap
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from trader.risk import native_paper
from trader.risk.engine import RiskEngine
from trader.sys.service import paper_funding
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.retained_job import RetainedJob

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from types import CodeType


def _point_facts(point: Any) -> dict[str, object]:
    root = point.source_root
    return {
        "clock_invalidated": point.clock_snapshot.invalidated,
        "clock_samples": len(point.clock_snapshot.samples),
        "root_clock_matches_original_point": root.clock.snapshot == point.clock_snapshot,
        "root_market_present": root.market is not None,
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
def original_funding_first_failure() -> Iterator[None]:  # noqa: C901, PLR0915 -- One bounded observer with unconditional own-tool retirement.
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
    }
    codes = {function.__code__: label for function, label in functions.items()}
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
    last: dict[str, dict[str, object]] = {}
    failures: dict[str, dict[str, Any]] = {}
    workers: dict[int, int] = {}
    budgets: dict[int, dict[str, object]] = {}
    unknown = False

    def failure(row: dict[str, object], key: str) -> None:
        nonlocal unknown
        if key not in failures:
            if len(failures) >= 16:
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
        nonlocal unknown
        try:
            last[codes[actual]] = copied(actual, value)
        except Exception:  # noqa: BLE001 -- A failed diagnostic never changes the subject.
            unknown = True

    def refused(actual: CodeType, line: int) -> None:
        nonlocal unknown
        code = failure_lines.get(actual, {}).get(line)
        if code is None:
            return
        try:
            row = copied(actual)
            row["original_refusal_line"] = line
            row["fixed_error_code"] = code
            failure(row, codes[actual] + ":" + code)
        except Exception:  # noqa: BLE001 -- Preserve the original exact exception.
            unknown = True

    def entered(actual: CodeType, _offset: int) -> None:
        nonlocal unknown
        try:
            frame = sys._getframe(1)
            if codes[actual] == "runtime_revoke":
                error, caller = sys.exception(), frame.f_back
                if error is not None and caller is not None:
                    row = copied(NativePaperRuntime._observe.__code__, supplied=caller.f_locals)
                    row["exception_type"] = (type(error).__module__, type(error).__qualname__)
                    row["actual_revoke_caller"] = caller.f_code.co_name
                    failure(row, "runtime_revoke:" + type(error).__qualname__)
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
            if code in failure_lines:
                events |= monitor.events.LINE
            if label in {"retained_run", "runtime_revoke"}:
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
                        "retired": True,
                        "scope": "DIAGNOSTIC_NOT_PERFORMANCE_OR_ACCEPTANCE_NO_NEW_CLOCK_READS",
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        except Exception:
            if subject_error is None:
                raise
