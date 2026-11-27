"""Temporary passive facts at the changed native IOC stale refusal only."""

from __future__ import annotations

import ast
import inspect
import json
import sys
from asyncio import CancelledError
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from textwrap import dedent
from threading import RLock
from time import perf_counter_ns
from types import FunctionType
from typing import TYPE_CHECKING

from trader.adapters.paper.market import PaperMarket
from trader.execution.engine import ExecEngine
from trader.risk import commit_admission, paper_prepared
from trader.risk import engine as risk_engine_module
from trader.risk.native_paper import NativePaperWorkKind
from trader.risk.paper_config import NativePaperConfigurationWork
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_plans
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.paper_financial_source import NativePaperFinancialSource
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import _GateRun
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType, FrameType


def _scalar(value: object) -> object:
    if value is None or type(value) in (bool, int, float, str):
        return value
    if isinstance(value, (Enum, Decimal)):
        return str(value.value) if isinstance(value, Enum) else str(value)
    if isinstance(value, (tuple, list, set, frozenset)):
        return [_scalar(item) for item in tuple(value)[:8]]
    return {"type": type(value).__name__, "identity": id(value)}


def _fields(value: object, names: tuple[str, ...]) -> dict[str, object]:
    """Fixed native DTO/storage fields only; no serializer or producer call."""
    return {name: _scalar(getattr(value, name, None)) for name in names}


def _market_refusal_line() -> int | None:
    """Locate only the original named raise; inspect the code object for strict typing."""
    source, first = inspect.getsourcelines(PaperMarket.observation.__code__)
    found = [
        node.lineno + first - 1
        for node in ast.walk(ast.parse(dedent("".join(source))))
        if isinstance(node, ast.Raise)
        and isinstance(node.exc, ast.Call)
        and any(
            isinstance(argument, ast.Constant)
            and argument.value == "Phase3 market verdict does not permit current Paper matching"
            for argument in node.exc.args
        )
    ]
    return found[0] if len(found) == 1 else None


def _market_facts(frame: FrameType) -> tuple[dict[str, object], dict[str, int]]:
    """Copy the original observation's locals; never read a view, clock or producer again."""
    local = frame.f_locals
    verdict, snapshot, contract = local["verdict"], local["snapshot"], local["contract"]
    details = _fields(
        verdict,
        (
            "symbol",
            "status",
            "state",
            "own_state",
            "reasons",
            "ntc_codes",
            "as_of_mono_ns",
            "provisional",
            "excluded",
            "gate_open",
            "book_judged",
        ),
    )
    inputs = tuple(verdict.inputs)
    details["inputs"] = [
        _fields(
            item,
            ("kind", "status", "state", "reasons", "evidence", "since_mono_ns", "enter_hold_ms"),
        )
        for item in inputs[:8]
    ]
    details["inputs_overflow"] = len(inputs) > 8
    now = local["now"]
    ages = {
        label: now - stamp
        for label, stamp in (
            ("mark_receipt_age_ns", snapshot.mark_received_mono_ns),
            ("top_receipt_age_ns", snapshot.top_received_mono_ns),
            ("contract_receipt_age_ns", contract.received_mono_ns),
            ("verdict_from_operation_clock_ns", verdict.as_of_mono_ns),
        )
        if type(now) is int and type(stamp) is int
    }
    facts = {
        "original_line": frame.f_lineno,
        "operation_now_mono_ns": _scalar(now),
        "max_age_ns": _scalar(local["max_age_ns"]),
        "clock_storage": _fields(local["clock"], ("mono_ns", "utc_ns")),
        "verdict": details,
        "snapshot": _fields(
            snapshot,
            (
                "mark_received_mono_ns",
                "top_received_mono_ns",
                "book_last_update_id",
                "top_throttled",
            ),
        ),
        "mark": _fields(local["mark"], ("symbol", "event_ms", "mark")),
        "top": _fields(local["top"], ("symbol", "event_ms", "tx_ms", "update_id", "bid", "ask")),
        "contract": _fields(contract, ("key", "event_ms", "received_mono_ns", "price")),
        "book": _fields(local["book"], ("symbol", "state", "last_update_id", "version")),
        "prior": _fields(
            local["prior"],
            ("book_update_id", "mark_event_ms", "contract_event_ms", "captured_utc_ns"),
        ),
        "profile": _fields(local["profile"], ("key", "family")),
        "ages": ages,
        "all_age_fields_present": len(ages) == 4,
    }
    return facts, ages


def _facts(frame: FrameType, result: object, role: str) -> dict[str, object]:  # noqa: C901, PLR0912 -- Copy the finite original predicate fields without another producer read.
    local = frame.f_locals
    facts: dict[str, object] = {
        "role": role,
        "function": frame.f_code.co_qualname,
        "line": frame.f_lineno,
        "result": _scalar(result),
        "locals": {
            name: _scalar(local[name])
            for name in (
                "now_mono",
                "mono_ns",
                "now",
                "before",
                "end",
                "deadline_ns",
                "mark_at",
                "top_at",
                "top_age",
                "cap",
                "maximum",
                "invalidated_at",
                "condition",
                "code",
                "inputs",
                "coordinate",
                "current_coordinate",
            )
            if name in local
        },
    }
    for name in ("approved", "intent"):
        if name in local:
            facts[name] = _fields(local[name], ("symbol", "venue", "book", "valid_until_utc_ns"))
    for name in ("global_facts", "facts", "global_now", "symbol_now"):
        if name in local:
            facts[name] = _fields(
                local[name],
                (
                    "as_of_utc_ns",
                    "as_of_mono_ns",
                    "state",
                    "ntc_codes",
                    "excluded",
                    "provisional",
                    "gate_open",
                    "book_judged",
                ),
            )
    if "moment" in local:
        facts["moment"] = _fields(local["moment"], ("mono_ns", "utc_ns", "state", "usable"))
    if "quality" in local:
        facts["quality_policy"] = _fields(
            local["quality"],
            ("max_age_mark_ms", "max_age_book_top_ms", "max_age_book_top_throttled_ms"),
        )
    if "snapshot" in local:
        snapshot = local["snapshot"]
        facts["snapshot"] = _fields(
            snapshot,
            ("mark_received_mono_ns", "top_received_mono_ns", "top_throttled"),
        )
        facts["snapshot_record"] = _fields(getattr(snapshot, "record", None), ("symbol", "venue"))
        facts["snapshot_mark"] = _fields(getattr(snapshot, "mark", None), ("mark", "event_ms"))
        facts["snapshot_top"] = _fields(getattr(snapshot, "top", None), ("bid", "ask", "update_id"))
    for name in (
        "configuration",
        "configuration_epoch",
        "view",
        "held",
        "record",
        "task",
        "active",
        "spec",
        "profile",
        "prices",
    ):
        if name in local:
            facts[name] = _scalar(local[name])
    if "view" in local:
        facts["configuration_view"] = _fields(
            local["view"], ("availability", "activation", "publication_id")
        )
    for name in ("held", "prior"):
        if name in local:
            held = local[name]
            answer = getattr(held, "answer", None)
            verdict = getattr(answer, "verdict", None)
            facts[name + "_answer"] = _fields(answer, ("approval",))
            facts[name + "_verdict"] = _fields(verdict, ("dry_run", "verdict_hash", "codes"))
    for name in ("profile", "spec"):
        if name in local:
            facts[name + "_terms"] = _fields(
                local[name],
                (
                    "key",
                    "family",
                    "qty_unit",
                    "quantity_unit",
                    "margin_asset",
                    "quantity_step",
                    "step",
                    "minimum_quantity",
                    "min_qty",
                    "maximum_quantity",
                    "max_qty",
                    "market_quantity_step",
                    "market_step",
                    "market_minimum_quantity",
                    "market_min_qty",
                    "market_maximum_quantity",
                    "market_max_qty",
                    "price_tick",
                    "tick",
                    "minimum_notional",
                    "min_notional",
                    "percent_price_down",
                    "percent_price_up",
                    "trigger_protect",
                    "market_take_bound",
                    "liquidation_fee",
                    "maker_fee",
                    "taker_fee",
                ),
            )
    if "selection" in local:
        facts["selection"] = _fields(local["selection"], ("maker_rate", "taker_rate"))
    owner = local.get("owner")
    if type(owner) is paper_plans._Owners:
        facts["owner_last_mono"] = owner.state.last_mono
        facts["owner_configuration_epoch_identity"] = id(owner.repository._configuration)
        facts["owner_current_configuration_identity"] = id(
            owner.repository._paper_configurations.get(RiskBook.PAPER)
        )
    if "configuration" in local:
        facts["configuration_epoch_identity"] = id(getattr(local["configuration"], "_epoch", None))
    for name in ("root", "current"):
        root = local.get(name)
        if root is not None and frame.f_code is paper_plans._financially_unmoved.__code__:
            facts[name] = _fields(root, ("head", "books", "receipts", "contexts", "records"))
    current_self = local.get("self")
    if type(current_self) is _GateRun:
        facts["risk_now_utc_ns"] = current_self.inputs.now_utc_ns
        facts["risk_codes"] = _scalar(current_self.codes)
        facts["risk_global_quality"] = _fields(
            current_self.inputs.global_quality,
            ("as_of_utc_ns", "state", "ntc_codes"),
        )
    if role == "execution_result":
        facts["report"] = _fields(result, ("status", "code", "order_state"))
    return facts


@dataclass
class _TimedCall:
    role: str
    tag: str
    ordinal: int
    started_ns: int
    entry: dict[str, object]
    first_yield_ns: int | None = None


def _preparation_yield_line(code: CodeType) -> int | None:
    source, first = inspect.getsourcelines(code)
    found = [
        node.lineno + first - 1
        for node in ast.walk(ast.parse(dedent("".join(source))))
        if isinstance(node, ast.Yield)
        and isinstance(node.value, ast.Name)
        and node.value.id == "entry"
    ]
    return found[0] if len(found) == 1 else None


def _timing_metadata(frame: FrameType) -> dict[str, object]:
    """Only original locals/plain timer storage; no Clock, Source or guard calls."""
    local = frame.f_locals
    result: dict[str, object] = {
        name: _scalar(local[name])
        for name in ("wait_ms", "wait", "deadline_ns", "deadline", "now", "end", "route")
        if name in local
    }
    owner = local.get("self")
    if owner is not None:
        result["owner_timer_storage"] = _fields(
            owner, ("_read_wait", "_report_wait", "_paper_deadline")
        )
    work = local.get("work")
    if "work" in local:
        result["work_type"] = type(work).__name__
        result["work_kind"] = _scalar(getattr(work, "_kind", None))
    return result


@contextmanager
def original_ioc_stale_first_failure() -> Iterator[None]:  # noqa: C901, PLR0912, PLR0915 -- One finite original-frame collector, retired unconditionally.
    """Observe repeated/concurrent original calls without imposing a call census."""
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    state_lock = RLock()
    errors: dict[str, dict[str, int]] = {}
    errors_trimmed = 0

    def unknown(where: str, error: object) -> None:
        nonlocal errors_trimmed
        label = where + ":" + (type(error).__name__ if isinstance(error, Exception) else str(error))
        with state_lock:
            if label not in errors and len(errors) >= 16:
                errors_trimmed += 1
                return
            row = errors.setdefault(label, {"count": 0})
            row["count"] += 1

    def emit(marker: str, value: object) -> None:
        try:
            print(marker + " " + json.dumps(value, sort_keys=True), file=sys.stderr, flush=True)  # noqa: T201 -- Temporary diagnostic only.
        except Exception as error:  # noqa: BLE001 -- Diagnostic I/O cannot replace the subject's result/exception.
            unknown("output", error)

    roles: dict[CodeType, str] = {
        ExecEngine._submit.__code__: "execution_result",
        ExecEngine._preconditions.__code__: "preconditions",
        ExecEngine._stored.__code__: "stored_request",
        paper_plans.NativePaperPlans.inputs.__code__: "plan_inputs",
        paper_plans._held.__code__: "held",
        paper_plans._active.__code__: "active_configuration",
        paper_plans._prices.__code__: "prices",
        paper_plans._build_planned.__code__: "build_planned",
        paper_plans._financially_unmoved.__code__: "financially_unmoved",
        paper_plans._profile_matches.__code__: "profile_matches",
        _GateRun.require.__code__: "risk_require",
        _GateRun.quality.__code__: "risk_quality",
        commit_admission._global_refusal.__code__: "commit_global_quality",
        commit_admission._symbol_refusal.__code__: "commit_symbol_quality",
    }
    public_roles = ("start_paper", "prepare_paper_settings", "submit_paper")
    timed: dict[CodeType, str] = {
        ProductionExecutionBootstrap.start_paper.__code__: public_roles[0],
        ProductionExecutionBootstrap.prepare_paper_settings.__code__: public_roles[1],
        ProductionExecutionBootstrap.submit_paper.__code__: public_roles[2],
        NativePaperRuntime.start.__code__: "runtime_start",
        NativePaperRuntime._observe.__code__: "runtime_observe",
        NativePaperRuntime.record_restart_results.__code__: "runtime_restart_results",
        PaperRepository.record_restart_results.__code__: "store_restart_results",
        paper_plans.NativePaperPlans.setting_inputs.__code__: "plan_setting_inputs",
        risk_engine_module._read_native_paper_setting_inputs.__code__: "risk_setting_inputs",
        NativePaperFinancialSource._observe_market.__code__: "source_observe_market",
    }
    prepared_code: CodeType | None = None
    prepared_line: int | None = None
    try:
        prepared = inspect.unwrap(paper_prepared._prepare_native_paper_entry)
        if isinstance(prepared, FunctionType):
            prepared_code = prepared.__code__
            timed[prepared_code] = "prepared_entry_context"
            prepared_line = _preparation_yield_line(prepared_code)
        if prepared_code is None or prepared_line is None:
            unknown("prepared_code", "unavailable")
    except Exception as error:  # noqa: BLE001 -- Source inspection failure is diagnostic UNKNOWN.
        unknown("prepared_code", error)
    market_code = PaperMarket.observation.__code__
    refusal_line: int | None = None
    try:
        refusal_line = _market_refusal_line()
        if refusal_line is None:
            unknown("market_guard_line", "unavailable")
    except Exception as error:  # noqa: BLE001 -- Never prevent a valid subject because a probe cannot inspect source.
        unknown("market_guard_line", error)

    inflight: dict[tuple[int, CodeType], _TimedCall] = {}
    totals: dict[str, dict[str, int]] = {}
    by_tag: dict[str, dict[str, int]] = {}
    max_spans: dict[str, dict[str, object]] = {}
    spans: list[dict[str, object]] = []
    public_spans: list[dict[str, object]] = []
    public_spans_trimmed = 0
    public_successes: dict[str, int] = {}
    unwound_totals: dict[str, dict[str, int]] = {}
    unwound_by_tag: dict[str, dict[str, int]] = {}
    unwound_spans: list[dict[str, object]] = []
    unwound_spans_trimmed = 0
    spans_trimmed = 0
    inflight_peak = 0
    rows: list[dict[str, object]] = []
    counts: dict[tuple[str, int], int] = {}
    dropped = 0
    stale = False
    market_refusals: list[dict[str, object]] = []
    market_refusal_count = 0
    market_return_count = 0
    market_last_success: dict[str, object] | None = None
    market_age_ranges: dict[str, dict[str, int]] = {}

    def bucket(table: dict[str, dict[str, int]], name: str) -> dict[str, int]:
        return table.setdefault(name, {"started": 0, "completed": 0, "total_ns": 0, "max_ns": 0})

    def tag_for(frame: FrameType, role: str) -> str:  # noqa: PLR0911 -- Finite original timer roles.
        if role == "source_observe_market":
            route = frame.f_locals.get("route")
            if route in ("FLAT", "SETTINGS", "PRIMARY"):
                return str(route)
            unknown("source_route", "unknown")
            return "UNKNOWN"
        if role == "runtime_observe":
            work = frame.f_locals.get("work")
            if work is None:
                return "NONE"
            if type(work) is NativePaperConfigurationWork:
                return "CONFIGURATION"
            kind = getattr(work, "_kind", None)
            if isinstance(kind, NativePaperWorkKind):
                return str(kind.value)
            unknown("runtime_work_kind", "unknown")
            return "UNKNOWN"
        return "CALL"

    def retain_span(  # noqa: PLR0912 -- Preserve all original completion and public-outcome categories.
        call: _TimedCall, end: int, exit_fields: dict[str, object], value: object
    ) -> None:
        nonlocal spans_trimmed, public_spans_trimmed
        elapsed = end - call.started_ns
        outcome: dict[str, object] = {}
        if call.role in public_roles:
            try:
                outcome = _fields(value, ("verdict", "status", "code", "order_state"))
            except Exception as error:  # noqa: BLE001 -- Keep elapsed/count even if optional result copying fails.
                unknown("outcome_copy", error)
        public_success: bool | None = None
        if call.role == "start_paper":
            public_success = isinstance(value, NativePaperRuntime)
        elif call.role == "prepare_paper_settings":
            public_success = outcome.get("verdict") == "READY" and outcome.get("code") is None
        elif call.role == "submit_paper":
            public_success = outcome.get("order_state") == "ACKED" and outcome.get("code") is None
        span = {
            "role": call.role,
            "tag": call.tag,
            "occurrence": call.ordinal,
            "started_perf_ns": call.started_ns,
            "returned_perf_ns": end,
            "elapsed_ns": elapsed,
            "entry": call.entry,
            "exit": exit_fields,
            "returned_type": type(value).__name__,
            "outcome": outcome,
            "public_success": public_success,
            "first_yield_from_start_ns": None
            if call.first_yield_ns is None
            else call.first_yield_ns - call.started_ns,
        }
        with state_lock:
            for table, label in ((totals, call.role), (by_tag, call.role + ":" + call.tag)):
                row = bucket(table, label)
                row["completed"] += 1
                row["total_ns"] += elapsed
                if elapsed >= row["max_ns"]:
                    row["max_ns"] = elapsed
                    max_spans[label] = span
            # Aggregate ALL completions even after the finite occurrence sample fills.
            if len(spans) < 256:
                spans.append(span)
            else:
                spans_trimmed += 1
            if call.role in public_roles:
                if public_success:
                    public_successes[call.role] = public_successes.get(call.role, 0) + 1
                if len(public_spans) < 64:
                    public_spans.append(span)
                else:
                    public_spans_trimmed += 1

    def retain_unwound(
        call: _TimedCall, end: int, exit_fields: dict[str, object], exception: BaseException
    ) -> None:
        """A terminal unwind is partial DATA, never a completed-call timing."""
        nonlocal unwound_spans_trimmed
        elapsed = end - call.started_ns
        cancelled = isinstance(exception, CancelledError)
        span = {
            "role": call.role,
            "tag": call.tag,
            "occurrence": call.ordinal,
            "started_perf_ns": call.started_ns,
            "unwound_perf_ns": end,
            "partial_elapsed_ns": elapsed,
            "entry": call.entry,
            "exit": exit_fields,
            "exception_type": type(exception).__module__ + "." + type(exception).__qualname__,
            "cancelled": cancelled,
            "completed": False,
        }
        with state_lock:
            for table, label in (
                (unwound_totals, call.role),
                (unwound_by_tag, call.role + ":" + call.tag),
            ):
                row = table.setdefault(
                    label, {"count": 0, "cancelled": 0, "total_partial_ns": 0, "max_partial_ns": 0}
                )
                row["count"] += 1
                row["cancelled"] += int(cancelled)
                row["total_partial_ns"] += elapsed
                row["max_partial_ns"] = max(row["max_partial_ns"], elapsed)
            if len(unwound_spans) < 256:
                unwound_spans.append(span)
            else:
                unwound_spans_trimmed += 1

    def metadata(frame: FrameType) -> dict[str, object]:
        try:
            return _timing_metadata(frame)
        except Exception as error:  # noqa: BLE001 -- Missing metadata cannot lose a measured completion.
            unknown("metadata_copy", error)
            return {"copy_unknown": True}

    def remember_market(frame: FrameType, *, refused: bool) -> None:
        nonlocal market_refusal_count, market_return_count, market_last_success
        facts, ages = _market_facts(frame)
        emitted = False
        with state_lock:
            for name, age in ages.items():
                bounds = market_age_ranges.setdefault(
                    name, {"min_ns": age, "max_ns": age, "count": 0}
                )
                bounds["min_ns"] = min(bounds["min_ns"], age)
                bounds["max_ns"] = max(bounds["max_ns"], age)
                bounds["count"] += 1
            if refused:
                market_refusal_count += 1
                if len(market_refusals) < 4:
                    market_refusals.append(facts)
                    emitted = True
            else:
                market_return_count += 1
                market_last_success = facts
        if emitted:
            emit("NATIVE_IOC_MARKET_FIRST_FAILURE", facts)

    def started(code: CodeType, _offset: int) -> None:
        nonlocal inflight_peak
        try:
            start = perf_counter_ns()
            frame = sys._getframe(1)
            if frame.f_code is not code or code not in timed:
                unknown("start_frame", "mismatch")
                return
            role, tag = timed[code], tag_for(frame, timed[code])
            entry_fields = metadata(frame)
            key = id(frame), code
            with state_lock:
                row = bucket(totals, role)
                row["started"] += 1
                bucket(by_tag, role + ":" + tag)["started"] += 1
                if key in inflight:
                    # An exceptional unwind may leave an unreturned id; never forbid reuse.
                    unknown("frame_reuse_without_return", role)
                    del inflight[key]
                if len(inflight) >= 256:
                    unknown("inflight", "overflow")
                    return
                inflight[key] = _TimedCall(role, tag, row["started"], start, entry_fields)
                inflight_peak = max(inflight_peak, len(inflight))
        except Exception as error:  # noqa: BLE001 -- Probe copy errors become UNKNOWN; subject BaseExceptions are outside this callback.
            unknown("start_copy", error)

    def line_observed(code: CodeType, line: int) -> None:
        try:
            frame = sys._getframe(1)
            if frame.f_code is not code:
                unknown("line_frame", "mismatch")
                return
            if code is market_code and line == refusal_line:
                remember_market(frame, refused=True)
            elif code is prepared_code and line == prepared_line:
                moment = perf_counter_ns()
                with state_lock:
                    call = inflight.get((id(frame), code))
                    first = call is not None and call.first_yield_ns is None
                    if first and call is not None:
                        call.first_yield_ns = moment
                if call is None:
                    unknown("prepared_yield", "missing_start")
                elif first:
                    # First actual yield ends preparation. The full context
                    # also includes the original caller body.
                    retain_span(
                        _TimedCall(
                            "prepared_before_yield",
                            "CALL",
                            call.ordinal,
                            call.started_ns,
                            call.entry,
                        ),
                        moment,
                        metadata(frame),
                        None,
                    )
                    with state_lock:
                        bucket(totals, "prepared_before_yield")["started"] += 1
                        bucket(by_tag, "prepared_before_yield:CALL")["started"] += 1
        except Exception as error:  # noqa: BLE001 -- Only diagnostic copying; original yield/raise executes unchanged.
            unknown("line_copy", error)

    def returned(code: CodeType, _offset: int, value: object) -> None:  # noqa: C901, PLR0911, PLR0912 -- Finite original timing and predicate roles.
        nonlocal dropped, stale
        try:
            end = perf_counter_ns()
            frame = sys._getframe(1)
            if frame.f_code is not code:
                unknown("return_frame", "mismatch")
                return
            if code in timed:
                with state_lock:
                    call = inflight.pop((id(frame), code), None)
                if call is None:
                    unknown("return_without_start", timed[code])
                else:
                    retain_span(call, end, metadata(frame), value)
                return
            if code is market_code:
                remember_market(frame, refused=False)
                return
            role = roles[code]
            local = frame.f_locals
            if role == "risk_require":
                if local["condition"] or local["code"] is not RiskCode.STALE_MARKET_DATA:
                    return
            elif role == "risk_quality":
                if RiskCode.STALE_MARKET_DATA not in local["self"].codes:
                    return
            elif role == "execution_result":
                stale = stale or getattr(value, "code", None) is RiskCode.STALE_MARKET_DATA
            elif role in ("preconditions", "stored_request"):
                if not isinstance(value, RiskCode):
                    return
            elif role in ("financially_unmoved", "profile_matches"):
                if value is True:
                    return
            elif value is not None:
                return
            key = role, frame.f_lineno
            count = counts.get(key, 0)
            counts[key] = count + 1
            if count >= 3 or len(rows) >= 48:
                dropped += 1
                return
            facts = _facts(frame, value, role)
            if role == "risk_require" and frame.f_back is not None:
                facts["original_caller"] = _facts(frame.f_back, None, "risk_quality_predicate")
            rows.append(facts)
        except Exception as error:  # noqa: BLE001 -- Preserve the subject's return; diagnostic failure has no product authority.
            unknown("return_copy", error)

    def unwound(code: CodeType, _offset: int, exception: BaseException) -> None:
        # PY_UNWIND is global-only on CPython3.14; unselected frames cost one lookup.
        try:
            if code not in timed:
                return
            end = perf_counter_ns()
            frame = sys._getframe(1)
            if frame.f_code is not code:
                unknown("unwind_frame", "mismatch")
                return
            with state_lock:
                call = inflight.pop((id(frame), code), None)
            if call is None:
                unknown("unwind_without_start", timed[code])
            else:
                retain_unwound(call, end, metadata(frame), exception)
        except Exception as error:  # noqa: BLE001 -- Copy errors only; the original exception argument is never caught/replaced.
            unknown("unwind_copy", error)

    tool = next((index for index, name in enumerate(previous) if name is None), None)
    masks: dict[CodeType, int] = {}
    old_callbacks: dict[int, Callable[..., object] | None] = {}
    old_global_mask: int | None = None
    owned = False
    try:
        if tool is None:
            unknown("tool", "unavailable")
        else:
            try:
                monitor.use_tool_id(tool, "native-ioc-original-stale")
                owned = True
                old_global_mask = monitor.get_events(tool)
                callbacks: tuple[tuple[int, Callable[..., object]], ...] = (
                    (monitor.events.PY_START, started),
                    (monitor.events.PY_RETURN, returned),
                    (monitor.events.LINE, line_observed),
                    (monitor.events.PY_UNWIND, unwound),
                )
                for event, callback in callbacks:
                    old_callbacks[event] = monitor.register_callback(tool, event, callback)
                for code in dict.fromkeys((*roles, *timed, market_code)):
                    masks[code] = monitor.get_local_events(tool, code)
                    events = monitor.events.PY_RETURN
                    if code in timed:
                        events |= monitor.events.PY_START
                    if code is market_code or code is prepared_code:
                        events |= monitor.events.LINE
                    monitor.set_local_events(tool, code, masks[code] | events)
                monitor.set_events(tool, old_global_mask | monitor.events.PY_UNWIND)
            except Exception as error:  # noqa: BLE001 -- A partial probe setup is UNKNOWN, never a product refusal.
                unknown("setup", error)
        yield
    finally:
        if owned and tool is not None:
            if old_global_mask is not None:
                try:
                    monitor.set_events(tool, old_global_mask)
                except Exception as error:  # noqa: BLE001 -- Restore only this collector's original global mask.
                    unknown("restore_global_mask", error)
            for code, mask in masks.items():
                try:
                    monitor.set_local_events(tool, code, mask)
                except Exception as error:  # noqa: BLE001 -- Keep the original subject exception while reporting cleanup debt.
                    unknown("restore_mask", error)
            for event, restored_callback in old_callbacks.items():
                try:
                    monitor.register_callback(tool, event, restored_callback)
                except Exception as error:  # noqa: BLE001 -- Diagnostic cleanup cannot replace product errors.
                    unknown("restore_callback", error)
            try:
                monitor.free_tool_id(tool)
            except Exception as error:  # noqa: BLE001 -- Explicit probe cleanup UNKNOWN.
                unknown("free_tool", error)
        if tuple(monitor.get_tool(index) for index in range(6)) != previous:
            unknown("tool_census", "changed")
        now = perf_counter_ns()
        unfinished = [
            {
                "role": c.role,
                "tag": c.tag,
                "occurrence": c.ordinal,
                "started_perf_ns": c.started_ns,
                "open_elapsed_ns": now - c.started_ns,
                "entry": c.entry,
            }
            for c in inflight.values()
        ]
        if unfinished:
            unknown("unreturned_calls", "incomplete")
        diagnostics = {
            "unknown": bool(errors or errors_trimmed),
            "errors": errors,
            "errors_trimmed": errors_trimmed,
        }
        public_complete = (
            not unfinished
            and not diagnostics["unknown"]
            and all(
                totals.get(role, {}).get("started", 0) > 0
                and totals[role]["started"]
                == totals[role]["completed"]
                == public_successes.get(role, 0)
                for role in public_roles
            )
        )
        emit(
            "NATIVE_IOC_MARKET_OBSERVATIONS",
            {
                "original_refusal_line": refusal_line,
                "refusals": market_refusals,
                "refusal_count": market_refusal_count,
                "successful_returns": market_return_count,
                "last_success": market_last_success,
                "age_ranges": market_age_ranges,
                "refusal_rows_overflow": market_refusal_count > len(market_refusals),
                **diagnostics,
                "scope": "Original operation-clock values only; no view or clock renewal",
            },
        )
        emit(
            "NATIVE_IOC_PUBLIC_OPERATION_TIMINGS",
            {
                "format": "trader.test-only.ioc-complete-calls.v2",
                "clock": "diagnostic_perf_counter_ns",
                "operations": {role: totals.get(role, {}) for role in public_roles},
                "public_occurrences": public_spans,
                "public_occurrences_trimmed": public_spans_trimmed,
                "all_roles": totals,
                "by_tag": by_tag,
                "max_spans": max_spans,
                "occurrence_spans": spans,
                "occurrence_spans_trimmed": spans_trimmed,
                "aggregate_all_completions_even_if_samples_trimmed": True,
                "public_successes": public_successes,
                "unwound_partial_by_role": unwound_totals,
                "unwound_partial_by_tag": unwound_by_tag,
                "unwound_partial_spans": unwound_spans,
                "unwound_partial_spans_trimmed": unwound_spans_trimmed,
                "unwound_partials_excluded_from_completed_max_total_count": True,
                "all_started_completed": all(
                    row["started"] == row["completed"] for row in totals.values()
                ),
                "all_started_settled": all(
                    row["started"]
                    == row["completed"] + unwound_totals.get(role, {}).get("count", 0)
                    for role, row in totals.items()
                ),
                "inclusive_overlapping_do_not_sum": True,
                "unfinished": unfinished,
                "inflight_peak": inflight_peak,
                "complete": public_complete,
                "public_complete": public_complete,
                "complete_is_public_measurement_not_acceptance": True,
                **diagnostics,
            },
        )
        if stale:
            emit(
                "NATIVE_IOC_STALE_FIRST_FAILURE", {"rows": rows, "dropped": dropped, **diagnostics}
            )
        inflight.clear()
