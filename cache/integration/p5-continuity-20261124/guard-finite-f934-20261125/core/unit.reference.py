"""Deterministic actual-thread/tool lifetime control for the diagnostic observer."""

from __future__ import annotations

import sys
from contextlib import contextmanager
from threading import Barrier, Thread, get_native_id
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_native_paper_fill_protection import _FiniteGuardMonitor

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import CodeType


@contextmanager
def _foreign_tool(code: CodeType, calls: list[int]) -> Iterator[int]:
    foreign = None
    for slot in (3, 4, 0, 1, 2, 5):
        try:
            sys.monitoring.use_tool_id(slot, "finite-control-foreign")
        except ValueError:
            continue
        foreign = slot
        break
    assert foreign is not None, "official control requires one free monitoring slot"

    def returned(_code: CodeType, _offset: int, _value: object) -> None:
        calls.append(get_native_id())

    try:
        sys.monitoring.register_callback(foreign, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(foreign, code, sys.monitoring.events.PY_RETURN)
        yield foreign
    finally:
        if sys.monitoring.get_tool(foreign) == "finite-control-foreign":
            sys.monitoring.free_tool_id(foreign)


def _busy_and_invalid(code: CodeType, foreign: int) -> None:
    original_mask = sys.monitoring.get_local_events(foreign, code)
    busy = _FiniteGuardMonitor({code: "control.busy"})
    assert not busy.start(preferred=foreign)
    assert busy.status == "BUSY"
    busy.close()
    invalid = _FiniteGuardMonitor({code: "control.invalid"})
    assert not invalid.start(preferred=6)
    invalid.close()
    assert sys.monitoring.get_tool(foreign) == "finite-control-foreign"
    assert sys.monitoring.get_local_events(foreign, code) == original_mask


def _complete_threads(observer: _FiniteGuardMonitor, calls: list[int], owned: int) -> None:
    assert len(set(calls)) == 2
    assert {thread.native_id for thread in observer._threads} == set(calls)
    assert len(observer._rows) == 2
    envelope = observer.ended - observer.started
    for row in observer._rows.values():
        assert row["starts"] == row["returns"] == row["segments"] == 1
        assert 0 <= row["thread_cpu_ns"] <= envelope
        assert 0 < row["wall_ns"] <= envelope
        assert row["open_unknown"] == row["invalid_timer"] == 0
    assert observer.events <= observer.limit
    assert observer.snapshot()["observer_errors"] == 0
    assert sys.monitoring.get_tool(owned) is None


def _cap_and_exception(work: Callable[[], int], code: CodeType, calls: list[int]) -> None:
    capped = _FiniteGuardMonitor({code: "control.cap"}, limit=2)
    assert capped.start()
    try:
        assert [work(), work(), work()] == [7, 7, 7]
    finally:
        capped.close()
    assert capped.capped
    assert capped.events == 2
    assert len(calls) == 5

    def failed_work() -> None:
        raise ValueError("original unit control")

    failed = _FiniteGuardMonitor({failed_work.__code__: "control.exception"})
    assert failed.start()
    try:
        with pytest.raises(ValueError, match="original unit control"):
            failed_work()
    finally:
        failed.close()
    assert sum(row["open_unknown"] for row in failed._rows.values()) == 1


def test_finite_guard_monitor_keeps_thread_and_tool_lifetimes_separate() -> None:
    calls: list[int] = []
    results: list[int] = []
    failures: list[Exception] = []
    gate = Barrier(2, timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    def work() -> int:
        total = 0
        for index in range(20_000):
            total += index
        assert total > 0
        return 7

    def worker() -> None:
        try:
            gate.wait()
            results.append(work())
        except Exception as error:  # noqa: BLE001 -- Report actual thread failure to the test.
            failures.append(error)

    with _foreign_tool(work.__code__, calls) as foreign:
        _busy_and_invalid(work.__code__, foreign)
        observer = _FiniteGuardMonitor({work.__code__: "control.cpu"})
        threads = [Thread(target=worker), Thread(target=worker)]
        try:
            assert observer.start()
            owned = observer.tool
            assert owned is not None
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert not thread.is_alive()
            observer.close()
            assert not failures
            assert results == [7, 7]
            _complete_threads(observer, calls, owned)
            _cap_and_exception(work, work.__code__, calls)
            assert sys.monitoring.get_tool(foreign) == "finite-control-foreign"
            assert sys.monitoring.get_local_events(foreign, work.__code__) == (
                sys.monitoring.events.PY_RETURN
            )
        finally:
            observer.close()
            for thread in threads:
                if thread.ident is not None:
                    thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
