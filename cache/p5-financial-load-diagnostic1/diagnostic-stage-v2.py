"""UNQUALIFIED diagnostic only: nested timings around the unchanged failed case.

All real methods, validators, assertions and the original 500ms wait remain intact.
Timing and monkeypatching can perturb scheduling/native seals: never acceptance.
No cache is cleared, warmed or recreated. Run only by Root after source freezing.
"""

from __future__ import annotations

import json
import sys
from functools import wraps
from threading import Event, Lock, get_ident, local
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING

from tests.unit.service.test_financial_read_wait import (
    test_bounded_reads_match_legacy_and_zero_argument_native_fences_still_publish as original_case,
)
from trader.risk import durable_state as ds
from trader.store.repos import risk_publication as rp

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    import pytest


class NestedTimings:
    def __init__(self) -> None:
        self.active, self.lock, self.thread = Event(), Lock(), local()
        self.next_id = 0
        self.events: list[tuple[int, dict[str, object]]] = []

    def wrap[T, **P](
        self,
        function: Callable[P, T],
        stage: str,
        *,
        activate: bool = False,
        cached_adapter: bool = False,
    ) -> Callable[P, T]:
        @wraps(function)
        def invoke(*args: P.args, **kwargs: P.kwargs) -> T:
            budget = kwargs.get("wait_timeout_ms")
            if activate and budget is not None:
                self.active.set()
            if not self.active.is_set():
                return function(*args, **kwargs)
            if not hasattr(self.thread, "stack"):
                self.thread.stack = []
            stack: list[dict[str, int]] = self.thread.stack
            with self.lock:
                self.next_id += 1
                span_id = self.next_id
            frame = {"id": span_id, "child_wall_ns": 0, "child_cpu_ns": 0}
            parent_id = stack[-1]["id"] if stack else None
            cache_info = getattr(function, "cache_info", None) if cached_adapter else None
            before = cache_info() if callable(cache_info) else None
            stack.append(frame)
            start, cpu = perf_counter_ns(), thread_time_ns()
            returned = False
            try:
                result = function(*args, **kwargs)
                returned = True
                return result
            finally:
                end, ended_cpu = perf_counter_ns(), thread_time_ns()
                wall, used_cpu = end - start, ended_cpu - cpu
                stack.pop()
                if stack:
                    stack[-1]["child_wall_ns"] += wall
                    stack[-1]["child_cpu_ns"] += used_cpu
                after = cache_info() if callable(cache_info) else None
                event: dict[str, object] = {
                    "stage": stage,
                    "span_id": span_id,
                    "parent_id": parent_id,
                    "thread_id": get_ident(),
                    "start_ns": start,
                    "end_ns": end,
                    "wall_ns": wall,
                    "thread_cpu_ns": used_cpu,
                    "exclusive_wall_ns": wall - frame["child_wall_ns"],
                    "exclusive_thread_cpu_ns": used_cpu - frame["child_cpu_ns"],
                    "returned": returned,
                    "wait_timeout_ms": budget if type(budget) is int else None,
                }
                if cached_adapter:
                    event["original_cache_present"] = before is not None
                    event["cache_hits_delta"] = after.hits - before.hits if before else None
                    event["cache_misses_delta"] = after.misses - before.misses if before else None
                with self.lock:
                    self.events.append((span_id, event))

        return invoke

    def report(self) -> None:
        with self.lock:
            ordered = [event for _, event in sorted(self.events, key=lambda item: item[0])]
        sys.stdout.write(
            "UNQUALIFIED-FINANCIAL-NESTED-STAGE-TIMING "
            + json.dumps(
                {
                    "status": "TEST_ONLY_UNQUALIFIED_NOT_PRODUCTION_GATE",
                    "old_test_invoked_unchanged": True,
                    "old_500ms_budget_changed": False,
                    "writer_drained_by_original_fixture_before_output": True,
                    "exclusive_cost_includes_wrapper_overhead": True,
                    "cache_mutation": False,
                    "events": ordered,
                }
            )
            + "\n"
        )


def test_original_positive_case_with_unqualified_nested_stage_timing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trace = NestedTimings()
    monkeypatch.setattr(
        rp.RiskPublicationRepository,
        "load",
        trace.wrap(rp.RiskPublicationRepository.load, "load.caller", activate=True),
    )
    monkeypatch.setattr(
        rp.RiskPublicationRepository,
        "_verified",
        trace.wrap(rp.RiskPublicationRepository._verified, "verified.writer"),
    )
    monkeypatch.setattr(
        ds.FinancialHead, "snapshot", trace.wrap(ds.FinancialHead.snapshot, "snapshot.writer")
    )
    for name in (
        "decode_state",
        "_encode",
        "_validate",
        "_checked_book",
        "_checked_receipt",
        "_receipt_anchor",
        "audit_records",
        "_audit_record",
        "_check_cash",
        "_check_reservations",
    ):
        monkeypatch.setattr(ds, name, trace.wrap(getattr(ds, name), name))
    monkeypatch.setattr(
        ds,
        "_state_adapter",
        trace.wrap(ds._state_adapter, "state_adapter.lookup_or_construct", cached_adapter=True),
    )
    try:
        original_case(tmp_path)  # Exact old function/assertions/budget; no catches or replacement.
    finally:
        trace.report()
