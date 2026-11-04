"""UNQUALIFIED test-only timing: delegate the unchanged original failing positive case.

Wrappers may change native seals/scheduling. No result is production acceptance.
The old case keeps every assertion and 500ms budget; its fixture drains the real
writer before timing output. Root should run this diagnostic with pytest -s.
"""

from __future__ import annotations

import json
import sys
from threading import Event, Lock, get_ident
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING

from tests.unit.service.test_financial_read_wait import (
    test_bounded_reads_match_legacy_and_zero_argument_native_fences_still_publish as original_case,
)
from trader.risk import durable_state as ds
from trader.store.repos import risk_publication as rp

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from trader.risk.durable_state import NativeFinancialState
    from trader.store.connection import WriterConnection


def test_original_positive_case_with_unqualified_delegated_native_stage_timing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active, lock = Event(), Lock()
    events: list[tuple[int, dict[str, object]]] = []
    load, verified, snapshot = (
        rp.RiskPublicationRepository.load,
        rp.RiskPublicationRepository._verified,
        ds.FinancialHead.snapshot,
    )
    encode, decode = ds._encode, ds.decode_state

    def record(stage: str, start: int, cpu: int, wait: int | None = None) -> None:
        end, ended_cpu = perf_counter_ns(), thread_time_ns()
        with lock:
            events.append(
                (
                    start,
                    {
                        "stage": stage,
                        "start_ns": start,
                        "end_ns": end,
                        "wall_ns": end - start,
                        "cpu_ns": ended_cpu - cpu,
                        "thread_id": get_ident(),
                        "wait_timeout_ms": wait,
                    },
                )
            )

    def timed_load(
        self: rp.RiskPublicationRepository, *, wait_timeout_ms: int | None = None
    ) -> rp.FinancialPublication | None:
        if wait_timeout_ms is not None:
            active.set()
        if not active.is_set():
            return load(self, wait_timeout_ms=wait_timeout_ms)
        start, cpu = perf_counter_ns(), thread_time_ns()
        try:
            return load(self, wait_timeout_ms=wait_timeout_ms)
        finally:
            record("load.caller", start, cpu, wait_timeout_ms)

    def timed_verified(
        self: rp.RiskPublicationRepository, writer: WriterConnection
    ) -> rp._Verified | None:
        if not active.is_set():
            return verified(self, writer)
        start, cpu = perf_counter_ns(), thread_time_ns()
        try:
            return verified(self, writer)
        finally:
            record("verified.writer", start, cpu)

    def timed_snapshot(self: ds.FinancialHead) -> bytes:
        if not active.is_set():
            return snapshot(self)
        start, cpu = perf_counter_ns(), thread_time_ns()
        try:
            return snapshot(self)
        finally:
            record("snapshot.writer", start, cpu)

    def timed_encode(value: NativeFinancialState) -> bytes:
        if not active.is_set():
            return encode(value)
        start, cpu = perf_counter_ns(), thread_time_ns()
        try:
            return encode(value)
        finally:
            record("encode", start, cpu)

    def timed_decode(data: bytes) -> NativeFinancialState:
        if not active.is_set():
            return decode(data)
        start, cpu = perf_counter_ns(), thread_time_ns()
        try:
            return decode(data)
        finally:
            record("decode_validate", start, cpu)

    monkeypatch.setattr(rp.RiskPublicationRepository, "load", timed_load)
    monkeypatch.setattr(rp.RiskPublicationRepository, "_verified", timed_verified)
    monkeypatch.setattr(ds.FinancialHead, "snapshot", timed_snapshot)
    monkeypatch.setattr(ds, "_encode", timed_encode)
    monkeypatch.setattr(ds, "decode_state", timed_decode)
    try:
        original_case(tmp_path)  # The exact old function, assertions and existing wait budget.
    finally:
        with lock:
            ordered = [event for _, event in sorted(events, key=lambda item: item[0])]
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
