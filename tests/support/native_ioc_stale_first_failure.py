"""Temporary passive facts at the changed native IOC stale refusal only."""

from __future__ import annotations

import ast
import inspect
import json
import sys
from contextlib import contextmanager
from decimal import Decimal
from enum import Enum
from textwrap import dedent
from time import perf_counter_ns
from typing import TYPE_CHECKING

from trader.adapters.paper.market import PaperMarket
from trader.execution.engine import ExecEngine
from trader.risk import commit_admission
from trader.sys.service import paper_plans
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import _GateRun
from trader_domain.risk_intent import RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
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


def _market_refusal_line() -> int:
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
    assert len(found) == 1
    return found[0]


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


@contextmanager
def original_ioc_stale_first_failure() -> Iterator[None]:  # noqa: C901, PLR0915 -- One bounded original-code observer with unconditional tool retirement.
    """Retain original returns and public API durations; never read a product clock."""
    monitor = sys.monitoring
    previous = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(previous) if name is None)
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
    rows: list[dict[str, object]] = []
    counts: dict[tuple[str, int], int] = {}
    dropped = 0
    stale = False
    api_codes = {
        ProductionExecutionBootstrap.start_paper.__code__: "start_paper",
        ProductionExecutionBootstrap.prepare_paper_settings.__code__: "prepare_paper_settings",
        ProductionExecutionBootstrap.submit_paper.__code__: "submit_paper",
    }
    api_started: dict[CodeType, int] = {}
    api_results: dict[str, dict[str, object]] = {}
    market_code = PaperMarket.observation.__code__
    refusal_line = _market_refusal_line()
    market_refusals: list[dict[str, object]] = []
    market_refusal_count = 0
    market_return_count = 0
    market_last_success: dict[str, object] | None = None
    market_age_ranges: dict[str, dict[str, int]] = {}

    def remember_market(frame: FrameType, *, refused: bool) -> None:
        nonlocal market_refusal_count, market_return_count, market_last_success
        facts, ages = _market_facts(frame)
        for name, age in ages.items():
            bounds = market_age_ranges.setdefault(name, {"min_ns": age, "max_ns": age, "count": 0})
            bounds["min_ns"] = min(bounds["min_ns"], age)
            bounds["max_ns"] = max(bounds["max_ns"], age)
            bounds["count"] += 1
        if refused:
            market_refusal_count += 1
            if len(market_refusals) < 4:
                market_refusals.append(facts)
        else:
            market_return_count += 1
            market_last_success = facts

    def market_line(code: CodeType, line: int) -> None:
        if code is market_code and line == refusal_line:
            frame = sys._getframe(1)
            assert frame.f_code is code
            remember_market(frame, refused=True)
            if market_refusal_count <= 4:
                print(  # noqa: T201 -- Persist the original refusal before teardown can mask it.
                    "NATIVE_IOC_MARKET_FIRST_FAILURE "
                    + json.dumps(market_refusals[-1], sort_keys=True),
                    file=sys.stderr,
                    flush=True,
                )

    def started(code: CodeType, _offset: int) -> None:
        if code in api_started or api_codes[code] in api_results:
            raise AssertionError("IOC calibration needs one call of each public operation")
        api_started[code] = perf_counter_ns()

    def returned(code: CodeType, _offset: int, value: object) -> None:  # noqa: C901, PLR0911, PLR0912 -- Preserve every original return and record its finite role.
        nonlocal dropped, stale
        if code in api_codes:
            end = perf_counter_ns()
            start = api_started.pop(code)
            api_results[api_codes[code]] = {
                "started_perf_ns": start,
                "returned_perf_ns": end,
                "elapsed_ns": end - start,
                "outcome": _fields(value, ("verdict", "status", "code", "order_state")),
                "returned": _scalar(value),
            }
            return
        frame = sys._getframe(1)
        if frame.f_code is not code:
            raise AssertionError("IOC diagnostic lost the original return frame")
        if code is market_code:
            remember_market(frame, refused=False)
            return
        role = roles[code]
        local = frame.f_locals
        if role == "risk_require":
            if local["condition"] or local["code"] is not RiskCode.STALE_MARKET_DATA:
                return
        elif role == "risk_quality":
            judge = local["self"]
            if RiskCode.STALE_MARKET_DATA not in judge.codes:
                return
        elif role == "execution_result":
            stale = getattr(value, "code", None) is RiskCode.STALE_MARKET_DATA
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

    monitor.use_tool_id(tool, "native-ioc-original-stale")
    old_callback = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    old_started = monitor.register_callback(tool, monitor.events.PY_START, started)
    old_line = monitor.register_callback(tool, monitor.events.LINE, market_line)
    masks = {
        code: monitor.get_local_events(tool, code) for code in (*roles, *api_codes, market_code)
    }
    try:
        for code, mask in masks.items():
            events = monitor.events.PY_RETURN
            if code in api_codes:
                events |= monitor.events.PY_START
            if code is market_code:
                events |= monitor.events.LINE
            monitor.set_local_events(tool, code, mask | events)
        yield
    finally:
        for code, mask in masks.items():
            monitor.set_local_events(tool, code, mask)
        monitor.register_callback(tool, monitor.events.PY_RETURN, old_callback)
        monitor.register_callback(tool, monitor.events.PY_START, old_started)
        monitor.register_callback(tool, monitor.events.LINE, old_line)
        monitor.free_tool_id(tool)
        print(  # noqa: T201 -- Original market predicates and bounded age maxima, including startup failure.
            "NATIVE_IOC_MARKET_OBSERVATIONS "
            + json.dumps(
                {
                    "original_refusal_line": refusal_line,
                    "refusals": market_refusals,
                    "refusal_count": market_refusal_count,
                    "successful_returns": market_return_count,
                    "last_success": market_last_success,
                    "age_ranges": market_age_ranges,
                    "refusal_rows_overflow": market_refusal_count > len(market_refusals),
                    "scope": "Original operation-clock values only; no view or clock renewal",
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        print(  # noqa: T201 -- Temporary complete API timings on success and failure.
            "NATIVE_IOC_PUBLIC_OPERATION_TIMINGS "
            + json.dumps(
                {
                    "clock": "diagnostic_perf_counter_ns",
                    "operations": api_results,
                    "unfinished": [api_codes[code] for code in api_started],
                    "complete": len(api_results) == len(api_codes) and not api_started,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        if stale:
            print(  # noqa: T201 -- Temporary diagnostic JSON on original refusal only.
                "NATIVE_IOC_STALE_FIRST_FAILURE "
                + json.dumps({"rows": rows, "dropped": dropped}, sort_keys=True),
                file=sys.stderr,
                flush=True,
            )
        assert tuple(monitor.get_tool(index) for index in range(6)) == previous
