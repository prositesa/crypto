"""Original-code observation controls, including a real Store Writer-thread exception."""

import asyncio
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import CodeType, FrameType

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.paper_startup_observation import (
    FailureSite,
    FrozenFailure,
    freeze_original_raise,
    original_failure_site,
)
from tests.unit.service.test_native_paper_financial_source import actual_core
from trader.store.connection import WriterConnection
from trader_domain.clock import SystemClock

_WORD = "ORIGINAL_WRITER_REFUSAL"
_CONDITION = "value < 0 or enabled"


def _original_refusal(value: int, enabled: bool) -> None:
    if (
        value < 0  # Distinct original LINE events identify the short-circuited guard.
        or enabled
    ):
        raise ValueError("ORIGINAL_WRITER_REFUSAL")


def _foreign_same_word(value: int, enabled: bool) -> None:
    if (
        value < 0  # Distinct original LINE events identify the short-circuited guard.
        or enabled
    ):
        raise ValueError("ORIGINAL_WRITER_REFUSAL")


@contextmanager
def _observe(
    site: FailureSite, facts: Callable[[FrameType], dict[str, object]]
) -> Iterator[list[FrozenFailure]]:
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if before[index] is None)
    reached: list[int] = []
    captured: list[FrozenFailure] = []

    def line_seen(code: CodeType, line: int) -> None:
        assert code is site.code
        if line in site.clauses and line not in reached:
            reached.append(line)
        if line == site.refusal_line:
            frame = sys._getframe(1)
            observed = freeze_original_raise(site, frame, tuple(reached), facts(frame))
            if observed is not None:
                captured.append(observed)

    monitor.use_tool_id(tool, "startup-original-frame-control")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.LINE, line_seen) is None
        monitor.set_local_events(tool, site.code, monitor.events.LINE)
        yield captured
    finally:
        monitor.set_local_events(tool, site.code, 0)
        monitor.register_callback(tool, monitor.events.LINE, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@pytest.mark.parametrize(("value", "enabled", "clause"), [(-7, False, 0), (7, True, 1)])
def test_original_writer_failure_facts_survive_cross_thread_delivery(
    tmp_path: Path, value: int, enabled: bool, clause: int
) -> None:
    site = original_failure_site(_original_refusal, _CONDITION, _WORD)
    caller = threading.get_ident()
    # Actual Store/Writer construction remains outside the coroutine.
    with actual_core(tmp_path, SystemClock()) as (_settings, _store, owner):
        original_errors: list[BaseException] = []
        mutable_facts: dict[str, object] = {"value": value, "enabled": enabled}

        def apply(writer: WriterConnection) -> None:
            assert owner.audit_connection_is_owned(writer)
            try:
                _original_refusal(value, enabled)
            except ValueError as error:
                original_errors.append(error)
                raise

        def facts(frame: FrameType) -> dict[str, object]:
            assert frame.f_locals["value"] == value
            assert frame.f_locals["enabled"] is enabled
            return mutable_facts

        async def scenario() -> None:
            with _observe(site, facts) as captured:
                with pytest.raises(ValueError, match="^" + _WORD + "$") as caught:
                    await asyncio.wait_for(owner.run(apply), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert original_errors == [caught.value]
                assert original_errors[0] is caught.value
                assert len(captured) == 1
                saved = captured[0]
                assert saved.thread_id != caller
                mutable_facts["value"] = 999
                report = saved.report()
                assert report["stored"] == {"value": value, "enabled": enabled}
                assert report["clause_index"] == clause
                traceback = caught.value.__traceback__
                matched = 0
                while traceback is not None:
                    if saved.matches(traceback, caught.value):
                        matched += 1
                        # A same-word foreign code and a stale source position cannot join.
                        foreign = replace(
                            saved, site=replace(site, code=_foreign_same_word.__code__)
                        )
                        shifted = replace(
                            saved, site=replace(site, refusal_line=site.refusal_line + 1)
                        )
                        assert not foreign.matches(traceback, caught.value)
                        assert not shifted.matches(traceback, caught.value)
                        assert not saved.matches(traceback, ValueError("OTHER_WORD"))
                    traceback = traceback.tb_next
                assert matched == 1

        asyncio.run(scenario())


def test_observer_refuses_changed_guard_before_monitor_registration() -> None:
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    with pytest.raises(AssertionError, match=r"^original guard condition changed$"):
        original_failure_site(_original_refusal, "value > 0 or enabled", _WORD)
    assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before


def test_nonprimitive_facts_remain_unknown_and_preserve_original_error() -> None:
    site = original_failure_site(_original_refusal, _CONDITION, _WORD)
    with (
        _observe(site, lambda _frame: {"forbidden_live_object": object()}) as captured,
        pytest.raises(ValueError, match="^" + _WORD + "$"),
    ):
        _original_refusal(-1, enabled=False)
    assert captured == []
