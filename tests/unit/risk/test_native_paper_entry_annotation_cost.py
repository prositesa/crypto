"""Bounded annotation-cost diagnostic only; NEVER merge or accept as a test pass.

The unchanged first ENTRY case runs once. Only fixed original CodeObjects and
closed declaration-census ordinals are observed. No model values or owner data
are inspected, and nested inclusive times must never be added together.
"""

from __future__ import annotations

import json
import sys
import threading
from time import perf_counter_ns
from typing import TYPE_CHECKING

import pytest

from tests.unit.risk import test_native_paper_entry_kernel as original_case
from trader_domain import paper_financial
from trader_domain.risk_inputs import NativePaperSource, NativePaperSourceV2

if TYPE_CHECKING:
    from types import CodeType


class _AnnotationDiagnosticCut(BaseException):
    """An isolated diagnostic checkpoint, never a product deadline or outcome."""


def test_native_entry_annotation_cost_diagnostic_only() -> None:  # noqa: C901, PLR0915 -- One unchanged original call, bounded aggregates and unconditional monitor retirement.
    targets = (
        (
            "original_case",
            original_case.test_retained_entry_reuses_original_dispatch_math_without_new_risk_records,
        ),
        ("schema_adapter", paper_financial._codec_schema_adapter),
        ("encode_financial", paper_financial.encode_financial),
        ("decode_financial", paper_financial.decode_financial),
        ("source_v1_original_bytes", NativePaperSource._original_bytes),
        ("source_v2_original_bytes", NativePaperSourceV2._original_bytes),
    )
    names = {operation.__code__: name for name, operation in targets}
    assert len(names) == len(targets)
    schema_code = paper_financial._codec_schema_adapter.__code__
    # This is the existing defining-module declaration census, never input DATA.
    annotations = tuple(row[0] for row in paper_financial._CODEC_SCHEMA_ADAPTERS)
    assert len(annotations) == 60
    unknown_index = len(annotations)
    annotation_stats = [[0, 0, 0] for _ in range(len(annotations) + 1)]
    stats = {code: [0, 0, 0, 0] for code in names}
    # Only fixed code, times, child elapsed and closed integer ordinal survive a callback.
    stacks: dict[int, list[tuple[CodeType, int, int, int]]] = {}
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(tools) if owner is None)
    events = 0
    cut = ""
    cut_target = ""
    mismatch = False
    unmatched_frame = False
    origin = perf_counter_ns()
    deadline = origin + 30_000_000_000

    def started(code: CodeType, _offset: int) -> None:
        nonlocal events, cut, cut_target, unmatched_frame
        if cut:
            return
        now = perf_counter_ns()
        events += 1
        if events > 100_000 or now >= deadline:
            cut = "EVENT_CAP" if events > 100_000 else "THIRTY_SECOND_DIAGNOSTIC_CUT"
            cut_target = names[code]
            raise _AnnotationDiagnosticCut(cut)
        stack = stacks.setdefault(threading.get_ident(), [])
        if len(stack) >= 512:
            cut = "OBSERVED_DEPTH_CAP"
            cut_target = names[code]
            raise _AnnotationDiagnosticCut(cut)
        ordinal = unknown_index
        if code is schema_code:
            frame = sys._getframe(1)  # Exact original LOCAL event; no frame retained.
            if frame.f_code is code:
                annotation = frame.f_locals.get("annotation")
                ordinal = next(
                    (index for index, original in enumerate(annotations) if annotation is original),
                    unknown_index,
                )
            else:
                unmatched_frame = True
            annotation_stats[ordinal][0] += 1
        stats[code][0] += 1
        stack.append((code, now, 0, ordinal))

    def returned(code: CodeType, _offset: int, _value: object) -> None:
        nonlocal events, mismatch, cut, cut_target
        if cut:
            return
        now = perf_counter_ns()
        events += 1
        stack = stacks.get(threading.get_ident())
        if not stack or stack[-1][0] is not code:
            # A missing exception-unwind RETURN never becomes a future matched interval.
            mismatch = True
            cut = (
                "EVENT_CAP"
                if events > 100_000
                else "THIRTY_SECOND_DIAGNOSTIC_CUT"
                if now >= deadline
                else "RETURN_STACK_UNKNOWN"
            )
            cut_target = names[code]
            raise _AnnotationDiagnosticCut(cut)
        _, begin, children, ordinal = stack.pop()
        elapsed = now - begin
        stats[code][1] += 1
        stats[code][2] += elapsed
        stats[code][3] += elapsed - children
        if code is schema_code:
            annotation_stats[ordinal][1] += 1
            annotation_stats[ordinal][2] += elapsed
        if stack:
            parent, parent_start, parent_children, parent_ordinal = stack[-1]
            stack[-1] = parent, parent_start, parent_children + elapsed, parent_ordinal
        if events > 100_000 or now >= deadline:
            cut = "EVENT_CAP" if events > 100_000 else "THIRTY_SECOND_DIAGNOSTIC_CUT"
            cut_target = names[code]
            raise _AnnotationDiagnosticCut(cut)

    def document() -> str:
        return json.dumps(
            {
                "grade": "DIAGNOSTIC_ONLY_NO_ORIGINAL_TEST_ACCEPTANCE",
                "cut": cut or "ORIGINAL_BODY_COMPLETED_WITHIN_DIAGNOSTIC",
                "cut_target": cut_target,
                "elapsed_ns": perf_counter_ns() - origin,
                "events": events,
                "return_mismatch": mismatch,
                "unmatched_schema_frame": unmatched_frame,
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
                "annotation_rows": [
                    {
                        "index": index if index != unknown_index else "UNKNOWN",
                        "started": row[0],
                        "completed": row[1],
                        "completed_inclusive_ns": row[2],
                    }
                    for index, row in enumerate(annotation_stats)
                ],
                "limits": (
                    "60 defining-module annotation entries; first identical entry wins, "
                    "duplicates remain zero; UNKNOWN is not classified; fixed LOCAL codes; "
                    "completed intervals only, per-thread matching; nested inclusive times "
                    "are not additive, observer overhead not subtracted; no values/frames/"
                    "owners/annotations retained or printed from calls; 30s cut at next "
                    "selected checkpoint is not a product deadline; no speed/ENTRY acceptance"
                ),
            },
            separators=(",", ":"),
        )

    monitor.use_tool_id(tool, "bounded-entry-annotation-cost")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, started) is None
        assert monitor.register_callback(tool, monitor.events.PY_RETURN, returned) is None
        for code in names:
            monitor.set_local_events(tool, code, monitor.events.PY_START | monitor.events.PY_RETURN)
        try:
            original_case.test_retained_entry_reuses_original_dispatch_math_without_new_risk_records()
        except _AnnotationDiagnosticCut:
            pass  # Deliberately RED diagnostic; never an original product pass/failure.
        except BaseException as error:
            BaseException.add_note(error, "PAPER-ENTRY-ANNOTATION-DIAGNOSTIC " + document())
            raise
    finally:
        for code in names:
            monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.register_callback(tool, monitor.events.PY_RETURN, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools
    pytest.fail("PAPER-ENTRY-ANNOTATION-DIAGNOSTIC " + document())
