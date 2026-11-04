"""UNQUALIFIED test-only timing; delegate the unchanged original failed positive case.

Wrappers may change native seals/scheduling. No result is production acceptance.
Original assertions/500ms stay exact; original fixture drains writer before output.
Root should run this diagnostic with pytest -s.
"""

from __future__ import annotations

import json
import sys
from functools import wraps
from threading import Event, Lock, get_ident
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


class Timings:
    def __init__(self) -> None:
        self.active, self.lock = Event(), Lock()
        self.events: list[tuple[int, dict[str, object]]] = []

    def wrap[T, **P](
        self,
        function: Callable[P, T],
        stage: str,
        *,
        activate: bool = False,
    ) -> Callable[P, T]:
        @wraps(function)
        def invoke(*args: P.args, **kwargs: P.kwargs) -> T:
            budget = kwargs.get("wait_timeout_ms")
            if activate and budget is not None:
                self.active.set()
            if not self.active.is_set():
                return function(*args, **kwargs)
            start, cpu = perf_counter_ns(), thread_time_ns()
            try:
                return function(*args, **kwargs)
            finally:
                end, ended_cpu = perf_counter_ns(), thread_time_ns()
                with self.lock:
                    self.events.append(
                        (
                            start,
                            {
                                "stage": stage,
                                "start_ns": start,
                                "end_ns": end,
                                "wall_ns": end - start,
                                "cpu_ns": ended_cpu - cpu,
                                "thread_id": get_ident(),
                                "wait_timeout_ms": budget if type(budget) is int else None,
                            },
                        )
                    )

        return invoke

    def report(self) -> None:
        with self.lock:
            ordered = [event for _, event in sorted(self.events, key=lambda item: item[0])]
        sys.stdout.write(
            "UNQUALIFIED-FINANCIAL-LOAD-TIMING "
            + json.dumps(
                {
                    "status": "TEST_ONLY_UNQUALIFIED_NOT_PRODUCTION_GATE",
                    "old_test_invoked_unchanged": True,
                    "old_500ms_budget_changed": False,
                    "writer_drained_by_original_fixture_before_output": True,
                    "events": ordered,
                }
            )
            + "\n"
        )


def test_original_positive_case_with_unqualified_delegated_native_stage_timing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trace = Timings()
    monkeypatch.setattr(
        rp.RiskPublicationRepository,
        "load",
        trace.wrap(
            rp.RiskPublicationRepository.load,
            "load.caller",
            activate=True,
        ),
    )
    monkeypatch.setattr(
        rp.RiskPublicationRepository,
        "_verified",
        trace.wrap(
            rp.RiskPublicationRepository._verified,
            "verified.writer",
        ),
    )
    monkeypatch.setattr(
        ds.FinancialHead, "snapshot", trace.wrap(ds.FinancialHead.snapshot, "snapshot.writer")
    )
    monkeypatch.setattr(ds, "_encode", trace.wrap(ds._encode, "encode"))
    monkeypatch.setattr(ds, "decode_state", trace.wrap(ds.decode_state, "decode_validate"))
    try:
        original_case(tmp_path)  # Exact old function/assertions/budget; no catches or replacement.
    finally:
        trace.report()
