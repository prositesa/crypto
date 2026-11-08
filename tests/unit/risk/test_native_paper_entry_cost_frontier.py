"""Diagnostic branch only: bounded original ENTRY cost, never product acceptance.

This file intentionally reports a diagnostic failure. It must never be merged
into the product. All original product and selected test bodies stay unchanged.
"""

from __future__ import annotations

import json
import sys
import threading
from time import perf_counter_ns
from typing import TYPE_CHECKING

import pytest
from pydantic import TypeAdapter

from tests.unit.risk import test_native_paper_entry_kernel as original_case
from tests.unit.risk import test_paper_native_issuer as original_data
from trader.risk import memory_store, native_paper
from trader_domain import paper_financial

if TYPE_CHECKING:
    from types import CodeType


class _DiagnosticCut(BaseException):
    """End only this isolated diagnostic, without a product timeout or result."""


def test_native_entry_cost_frontier_diagnostic_only() -> None:  # noqa: C901, PLR0915 -- Keep one bounded original call and unconditional local-monitor retirement together.
    targets = (
        (
            "original_case",
            original_case.test_retained_entry_reuses_original_dispatch_math_without_new_risk_records,
        ),
        ("entry_data", original_case._entry_data),
        ("decision_data", original_data._native_decision_calculation_data),
        ("prepare_decision", native_paper.prepare_native_paper_decision),
        ("prepare_entry", native_paper.prepare_native_paper_entry),
        ("replayed_context", memory_store._replayed_context),
        ("encode_financial", paper_financial.encode_financial),
        ("decode_financial", paper_financial.decode_financial),
        ("schema_adapter", paper_financial._codec_schema_adapter),
        ("definition", paper_financial._codec_definition),
        ("class_definition", paper_financial._codec_class_definition),
        ("metadata_layout", paper_financial._codec_metadata_layout),
        ("type_adapter_init", TypeAdapter.__init__),
    )
    names = {operation.__code__: name for name, operation in targets}
    assert len(names) == len(targets)
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(tools) if owner is None)
    # Finite scalar aggregates only; never retain a frame, argument or return value.
    stats = {code: [0, 0, 0, 0] for code in names}
    stacks: dict[int, list[tuple[CodeType, int, int]]] = {}
    events = 0
    cut = ""
    cut_target = ""
    mismatch = False
    origin = perf_counter_ns()
    deadline = origin + 30_000_000_000

    def started(code: CodeType, _offset: int) -> None:
        nonlocal events, cut, cut_target
        if cut:
            return
        now = perf_counter_ns()
        events += 1
        if events > 100_000 or now >= deadline:
            cut = "EVENT_CAP" if events > 100_000 else "THIRTY_SECOND_DIAGNOSTIC_CUT"
            cut_target = names[code]
            raise _DiagnosticCut(cut)
        stack = stacks.setdefault(threading.get_ident(), [])
        if len(stack) >= 512:
            cut = "OBSERVED_DEPTH_CAP"
            cut_target = names[code]
            raise _DiagnosticCut(cut)
        stats[code][0] += 1
        stack.append((code, now, 0))

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        nonlocal events, mismatch, cut, cut_target
        if cut:
            return
        now = perf_counter_ns()
        events += 1
        stack = stacks.get(threading.get_ident())
        if not stack or stack[-1][0] is not code:
            # Exceptions can omit a local RETURN. Such intervals stay unknown;
            # stop immediately rather than reuse an unknown parent stack.
            mismatch = True
            cut = (
                "EVENT_CAP"
                if events > 100_000
                else "THIRTY_SECOND_DIAGNOSTIC_CUT"
                if now >= deadline
                else "RETURN_STACK_UNKNOWN"
            )
            cut_target = names[code]
            raise _DiagnosticCut(cut)
        _, begin, children = stack.pop()
        elapsed = now - begin
        stats[code][1] += 1
        stats[code][2] += elapsed
        stats[code][3] += elapsed - children
        if stack:
            parent, parent_start, parent_children = stack[-1]
            stack[-1] = parent, parent_start, parent_children + elapsed
        if events > 100_000 or now >= deadline:
            cut = "EVENT_CAP" if events > 100_000 else "THIRTY_SECOND_DIAGNOSTIC_CUT"
            cut_target = names[code]
            raise _DiagnosticCut(cut)

    def document() -> str:
        return json.dumps(
            {
                "grade": "DIAGNOSTIC_ONLY_NO_ORIGINAL_TEST_ACCEPTANCE",
                "cut": cut or "ORIGINAL_BODY_COMPLETED_WITHIN_DIAGNOSTIC",
                "cut_target": cut_target,
                "elapsed_ns": perf_counter_ns() - origin,
                "events": events,
                "return_mismatch": mismatch,
                "incomplete_intervals": sum(len(stack) for stack in stacks.values()),
                "rows": [
                    {
                        "target": names[code],
                        "started": row[0],
                        "completed": row[1],
                        "completed_inclusive_ns": row[2],
                        "completed_exclusive_among_targets_ns": row[3],
                    }
                    for code, row in stats.items()
                ],
                "limits": (
                    "fixed local CodeObjects; completed intervals only; nested inclusive times "
                    "are not additive; observer overhead is not subtracted; open/mismatched "
                    "intervals and unobserved code cost remain unknown; cut is at the next "
                    "selected checkpoint, not a product timeout; no data/frames retained"
                ),
            },
            separators=(",", ":"),
        )

    monitor.use_tool_id(tool, "bounded-original-entry-cost")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        for code in names:
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        try:
            original_case.test_retained_entry_reuses_original_dispatch_math_without_new_risk_records()
        except _DiagnosticCut:
            pass  # A diagnostic cut is never an original product failure or a pass.
        except BaseException as error:
            BaseException.add_note(error, "PAPER-ENTRY-COST-DIAGNOSTIC " + document())
            raise
    finally:
        for code in names:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools
    pytest.fail("PAPER-ENTRY-COST-DIAGNOSTIC " + document())
