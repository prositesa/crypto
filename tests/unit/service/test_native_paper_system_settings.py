"""Defining originals for the native settings producer, not operational acceptance.

The genuine owner/setting FULL cases accompany the shared-source handback. These
controls exercise actual defining modules in fresh native interpreters; they do
not construct a fake Runtime, approval, Store or settings-send permission.
"""

from __future__ import annotations

import asyncio
import sys
import threading
from contextlib import contextmanager
from contextvars import copy_context
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.marketdata.support import run_async
from tests.unit.risk.support import make_intent
from tests.unit.service import test_native_paper_economic_operation as economic_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.execution.settings_writes import SettingsVerdict
from trader.risk import engine as risk_module
from trader.risk import native_paper as native_module
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.sys.service import paper_financial_source as source_module
from trader_domain.exec_ids import DispatchKey, DispatchPurpose

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import PaperRepository
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource

initial_inputs = economic_cases.initial_inputs
__all__ = ["initial_inputs"]

FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


@contextmanager
def _actual_system_worker_controls(  # noqa: PLR0915 -- One retained callback and the actual worker/Writer/foreign-thread observations.
    loop: asyncio.AbstractEventLoop,
    financial: NativePaperFinancialSource,
    paper: PaperRepository,
    foreign_writer: WriterConnection,
) -> Iterator[dict[str, bool]]:
    """Exercise original issued Work while its genuine retained callback owns it."""
    enter = native_module._enter_system_execution
    require = native_module._require_system_execution
    enter_code, require_code = enter.__code__, require.__code__
    economic_parent = source_module._setting_parent_worker
    economic_code = economic_parent.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    seen = {"controls": False, "retained": False, "writer": False, "economic": False}

    def returned(code: CodeType, offset: int, result: object) -> None:  # noqa: PLR0915 -- Keep the real worker and Writer observations on their original Work.
        del offset
        if code is economic_code and not seen["economic"]:
            seen["economic"] = True
            _origin, binding = source_module._economic_bound(financial)
            assert binding.economic is not None
            issued = tuple(binding.economic.issued.values())
            assert len(issued) == 1
            operation = issued[0][0]
            assert type(operation) is source_module._EconomicOperation
            writer = paper.owner._writer
            assert writer is not None
            assert economic_parent(operation, writer) is result
            with pytest.raises(source_module.NativePaperFinancialUnavailableError):
                economic_parent(operation, foreign_writer)
            revoked = operation.phase.revoked
            operation.phase.revoked = True
            try:
                with pytest.raises(source_module.NativePaperFinancialUnavailableError):
                    economic_parent(operation, writer)
            finally:
                operation.phase.revoked = revoked
            return
        if code is require_code:
            assert type(result) is native_module.NativePaperWork
            execution = result._capture.system_execution
            assert execution is not None
            thread = threading.current_thread()
            seen["retained"] |= thread is execution[4]
            seen["writer"] |= thread is execution[6]
            return
        if code is not enter_code or seen["controls"]:
            return
        seen["controls"] = True
        work = native_module._SYSTEM_CONTEXT_GET(native_module._SYSTEM_WORK)
        assert type(work) is native_module.NativePaperWork
        captured = work._capture.system
        assert require(captured) is work

        # Copy the genuine active Context, not a caller-shaped permission. Its
        # original Work still cannot authorize an unrelated Thread or Task.
        context = copy_context()
        foreign_errors: list[BaseException] = []

        def foreign_thread() -> None:
            try:
                context.run(require, captured)
            except BaseException as failure:  # noqa: BLE001 -- Preserve the real foreign-thread refusal; its exact type is asserted below.
                foreign_errors.append(failure)

        foreign = threading.Thread(target=foreign_thread)
        foreign.start()
        try:
            foreign.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert not foreign.is_alive()
        finally:
            foreign.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert len(foreign_errors) == 1
        assert type(foreign_errors[0]) is InvalidCommit

        async def foreign_task() -> bool:
            with pytest.raises(InvalidCommit):
                require(captured)
            return True

        pending = asyncio.run_coroutine_threadsafe(foreign_task(), loop)
        assert pending.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert require(captured) is work

    sys.monitoring.use_tool_id(tool, "actual-system-worker-provenance-controls")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        for code in (enter_code, require_code, economic_code):
            sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
        yield seen
    finally:
        for code in (enter_code, require_code, economic_code):
            sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
        assert enter.__code__ is enter_code
        assert require.__code__ is require_code
        assert economic_parent.__code__ is economic_code
        assert sys.monitoring.get_tool(tool) is None


def _assert_unstarted_backend(value: native_module.NativePaperBackend) -> None:
    paper = cast("PaperRepository", value._source)
    financial = paper.financial
    assert financial is not None
    actual_source = cast("NativePaperFinancialSource", financial.source)
    _origin, binding = source_module._bound(actual_source)
    runtime = binding.runtime()
    assert runtime is not None
    assert runtime._backend is None
    assert runtime.repository is None
    assert runtime._startup_result is None
    assert paper._native_owner is None
    assert binding.economic is None
    with pytest.raises(RuntimeError, match=r"^PAPER_RUNTIME_ORIGINAL_STARTUP_NOT_OBSERVED$"):
        runtime.require_started_repository()
    value.check_metadata()


def _observe_bootstrap_binding(
    value: object,
    captured: list[native_module.NativePaperBackend],
    seen: dict[str, bool],
) -> None:
    assert type(value) is native_module.NativePaperBackend
    if not captured:
        assert not seen["bootstrap_started"]
        _assert_unstarted_backend(value)
        captured.append(value)
        seen["metadata_only"] = True
    else:
        assert seen["bootstrap_completed"]
        assert value is captured[0]
        seen["same_backend"] = True


@contextmanager
def _actual_bootstrap_backend_order() -> Iterator[dict[str, bool]]:
    """Observe original constructors/returns, with no substituted bootstrap port."""
    issuer = native_module._native_paper_issuer()
    bind = issuer.wrapped_binding
    bootstrap = source_module.NativePaperFinancialSource.bootstrap
    constructor = native_module.NativePaperRiskRepository.__init__
    bind_code, bootstrap_code, constructor_code = (
        bind.__code__,
        bootstrap.__code__,
        constructor.__code__,
    )
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    captured: list[native_module.NativePaperBackend] = []
    seen = {
        "metadata_only": False,
        "bootstrap_started": False,
        "bootstrap_completed": False,
        "risk_after_genesis": False,
        "same_backend": False,
    }

    def started(code: CodeType, offset: int) -> None:
        del offset
        if code is bootstrap_code:
            assert len(captured) == 1
            seen["bootstrap_started"] = True
        elif code is constructor_code:
            assert seen["bootstrap_completed"]
            assert seen["same_backend"]
            seen["risk_after_genesis"] = True

    def returned(code: CodeType, offset: int, value: object) -> None:
        del offset
        if code is bootstrap_code:
            assert seen["bootstrap_started"]
            seen["bootstrap_completed"] = True
        elif code is bind_code:
            _observe_bootstrap_binding(value, captured, seen)

    sys.monitoring.use_tool_id(tool, "actual-bootstrap-backend-order")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        for code in (bootstrap_code, constructor_code):
            sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        sys.monitoring.set_local_events(
            tool, bootstrap_code, sys.monitoring.events.PY_START | sys.monitoring.events.PY_RETURN
        )
        sys.monitoring.set_local_events(tool, bind_code, sys.monitoring.events.PY_RETURN)
        yield seen
    finally:
        for code in (bind_code, bootstrap_code, constructor_code):
            sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
        assert bind.__code__ is bind_code
        assert bootstrap.__code__ is bootstrap_code
        assert constructor.__code__ is constructor_code
        assert sys.monitoring.get_tool(tool) is None


def test_genuine_system_cross_worker_custody_refuses_foreign_execution(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual MANUAL P4 -> SYSTEM/FULL -> original LEVERAGE -> durable OUTCOME."""

    async def scenario() -> None:
        with _actual_bootstrap_backend_order() as bootstrap_seen:
            async with (
                read_cases._active_case(initial_inputs, monkeypatch) as active,
                system_cases._actual_setting_chain(active, initial_inputs) as actual,
            ):
                original = actual.original
                deadline = active.case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_NS
                held = await original.intake.evaluate(
                    original.intent,
                    actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
                )
                assert held.answer is not None, ("BEFORE_WORKER_P4", held.refusal)
                assert held.answer.approval is not None, (
                    "BEFORE_WORKER_APPROVAL",
                    held.answer.verdict.reason_codes,
                )
                key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
                foreign_writer = await asyncio.to_thread(
                    initial_inputs[3].startup_call, lambda _owner, writer: writer
                )
                with _actual_system_worker_controls(
                    asyncio.get_running_loop(),
                    active.case.financial,
                    active.case.paper,
                    foreign_writer,
                ) as seen:
                    outcome = await actual.coordinator.prepare(
                        original.intent, deadline_ns=deadline
                    )
                assert outcome.verdict is SettingsVerdict.READY
                assert outcome.leverage is not None
                assert all(seen.values()), seen
                assert actual.records.dispatch_state(key) == "OUTCOME"
                assert actual.records.order(key) is None
                events = await actor_cases._actual_paper_risk_events(active)
                system_cases._assert_actual_setting_history(events, key, outcome.leverage)
                assert not active.case.owner._works
                assert not active.case.paper._native_commits
            assert all(bootstrap_seen.values()), bootstrap_seen

    run_async(scenario())


def test_actual_setting_input_read_has_no_decision_or_physical_effect(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unknown operating DATA permits no P4; this witnesses only a coherent DATA read."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            owner = actual.plans._owned()
            intent = make_intent()
            before = await physical_census(actual.case)
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            task = asyncio.current_task()
            result = await owner.risk.read_paper_setting_inputs(
                intent,
                deadline_ns=owner.source.clock.monotonic_ns() + FUNCTIONAL_NS,
            )
            assert asyncio.current_task() is task
            assert type(result) is risk_module.PaperSettingInputs
            snapshot = owner.repository.read(intent.book)
            assert snapshot is not None
            assert result.expected == snapshot.stamp
            assert result.inputs.book is intent.book
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            assert await physical_census(actual.case) == before

    run_async(scenario())
