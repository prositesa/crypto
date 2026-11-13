"""Defining originals for the native settings producer, not operational acceptance.

The genuine owner/setting FULL cases accompany the shared-source handback. These
controls exercise actual defining modules in fresh native interpreters; they do
not construct a fake Runtime, approval, Store or settings-send permission.
"""

from __future__ import annotations

import asyncio
import copy
import inspect
import os
import sys
import threading
import weakref
from contextlib import contextmanager
from contextvars import copy_context
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution import test_settings_writes as legacy_setting_cases
from tests.unit.marketdata.support import run_async
from tests.unit.risk.support import make_intent
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service import test_native_paper_economic_operation as economic_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service import test_native_paper_system_journal as system_cases
from tests.unit.service.test_native_paper_initial_state import physical_census
from trader.execution import settings_writes as writer_module
from trader.execution.settings_writes import SettingsVerdict
from trader.risk import engine as risk_module
from trader.risk import native_paper as native_module
from trader.risk import paper_prepared as preparation_module
from trader.risk.memory_store import EvaluationRequest, InvalidCommit
from trader.sys.service import paper_financial_source as source_module
from trader.sys.service import paper_order_records as record_module
from trader.sys.service import paper_plans as plan_module
from trader.sys.service import paper_runtime as runtime_module
from trader.sys.service import paper_settings as setting_module
from trader_domain.exec_ids import DispatchKey, DispatchPurpose

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType, FunctionType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection
    from trader.store.repos.paper import PaperRepository
    from trader.sys.service.paper_financial_source import NativePaperFinancialSource
    from trader_domain.exec_journal import DispatchRecord

initial_inputs = economic_cases.initial_inputs
__all__ = ["initial_inputs"]

FUNCTIONAL_NS = FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000


_VERDICT_CONTROL = r"""
import importlib
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
mode = sys.argv[2]
module = importlib.import_module("trader.execution.settings_writes")
original = module.SettingsVerdict
ready = original.READY
calls = []
def donor(*args):
    calls.append("getter")
    raise AssertionError("donated verdict member getter ran")
if mode == "alias":
    class Meta(type):
        def __getattr__(cls, name):
            return donor(name)
    class Foreign(metaclass=Meta):
        pass
    module.SettingsVerdict = Foreign
elif mode == "member":
    value = object.__getattribute__(ready, "__dict__")["_value_"]
    object.__setattr__(ready, "_value_", "FOREIGN")
elif mode == "descriptor":
    type.__setattr__(original, "READY", property(donor))
else:
    raise AssertionError(mode)
try:
    assert "trader.sys.service.paper_settings" not in sys.modules
    consumer = importlib.import_module("trader.sys.service.paper_settings")
    try:
        consumer._definitions()
    except module.SettingsError as failure:
        assert str(failure) == "PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED"
    else:
        raise AssertionError("cold verdict donation accepted")
    assert not calls
finally:
    module.SettingsVerdict = original
    if mode == "member":
        object.__setattr__(ready, "_value_", value)
    elif mode == "descriptor":
        type.__setattr__(original, "READY", ready)
consumer._definitions()
kinds = module._require_native_paper_settings_writer(
    module._NATIVE_PAPER_SETTINGS_WRITER_COMPLETION
)
assert len(kinds) == 4 and kinds[-1] is module.SettingAuditEntry
assert not calls
print("PAPER_SETTINGS_ORIGINAL_VERDICT_RESTORED_OK")
"""


@pytest.mark.parametrize("mode", ["alias", "member", "descriptor"])
def test_verdict_defining_completion_refuses_cold_donors(mode: str) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [sys.executable, "-I", "-W", "error", "-c", _VERDICT_CONTROL, str(root), mode],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_ORIGINAL_VERDICT_RESTORED_OK"]


def test_actual_settings_entry_and_original_legacy_writer_refuse_verdict_donors(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real native binding and original legacy algorithm, no fabricated approval."""
    legacy = legacy_setting_cases.flat_rig()
    original = writer_module.SettingsVerdict
    ready = original.READY

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            coordinator = setting_module.NativePaperSettings(
                runtime=actual.case.runtime, records=actual.records, plans=actual.plans
            )
            try:
                before = await physical_census(actual.case)
                for mode in ("alias", "member", "descriptor"):
                    calls: list[str] = []

                    def donor(*_args: object, bucket: list[str] = calls) -> object:
                        bucket.append("verdict")
                        raise AssertionError("donated verdict getter ran")

                    class Meta(type):
                        def __getattr__(cls, name: str) -> object:
                            return donor(name)

                    class Foreign(metaclass=Meta):
                        pass

                    value = object.__getattribute__(ready, "__dict__")["_value_"]
                    if mode == "alias":
                        monkeypatch.setattr(writer_module, "SettingsVerdict", Foreign)
                    elif mode == "member":
                        object.__setattr__(ready, "_value_", "FOREIGN")
                    else:
                        type.__setattr__(original, "READY", property(donor))
                    try:
                        with pytest.raises(
                            writer_module.SettingsError,
                            match=r"^PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED$",
                        ):
                            await coordinator.prepare(
                                make_intent(),
                                deadline_ns=actual.case.paper.owner.clock.monotonic_ns()
                                + FUNCTIONAL_NS,
                            )
                        with pytest.raises(
                            writer_module.SettingsError,
                            match=r"^PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED$",
                        ):
                            await legacy.writer.prepare(legacy_setting_cases.target())
                        assert calls == []
                    finally:
                        monkeypatch.setattr(writer_module, "SettingsVerdict", original)
                        object.__setattr__(ready, "_value_", value)
                        type.__setattr__(original, "READY", ready)
                    coordinator.check_current()
                    assert await physical_census(actual.case) == before
                # Preserve the existing legacy full write/read-back algorithm;
                # this Sim/Memory path supplies no native PAPER permission.
                restored = await legacy.writer.prepare(legacy_setting_cases.target())
                assert restored.verdict is ready
            finally:
                coordinator.close()

    run_async(scenario())


_WORKER_COMPLETION_CONTROL = r"""
import importlib
import sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / "src"))
mode = sys.argv[2]
runtime = importlib.import_module("trader.sys.service.paper_runtime")
prepared = importlib.import_module("trader.risk.paper_prepared")
from trader.risk.memory_store import InvalidCommit
assert "trader.sys.service.paper_plans" not in sys.modules
original = runtime._SYSTEM_WORKER_SURFACES
calls = []
def donor(*args):
    calls.append("donor")
    raise AssertionError("donated worker role ran")
if mode == "tuple":
    runtime._SYSTEM_WORKER_SURFACES = tuple(iter(original))
elif mode == "class":
    runtime.Event = donor
elif mode == "code":
    operation = original[1].cls.running
    code = operation.__code__
    assert code.co_freevars == donor.__code__.co_freevars
    assert code.co_flags & (32 | 128 | 512) == donor.__code__.co_flags & (32 | 128 | 512)
    operation.__code__ = donor.__code__
elif mode == "getter":
    kind = type(original[0])
    slot = vars(kind)["cls"]
    kind.cls = property(donor)
else:
    raise AssertionError(mode)
try:
    try:
        importlib.import_module("trader.sys.service.paper_plans")
    except InvalidCommit as failure:
        assert str(failure) == "PAPER_PREPARATION_CANONICAL_METADATA_REQUIRED"
    else:
        raise AssertionError("changed defining worker metadata was accepted")
    assert not calls
finally:
    runtime._SYSTEM_WORKER_SURFACES = original
    if mode == "class":
        runtime.Event = original[3].cls
    elif mode == "code":
        operation.__code__ = code
    elif mode == "getter":
        kind.cls = slot
prepared._RuntimeMetadata.check(runtime._NATIVE_PAPER_PREPARATION_METADATA)
plans = importlib.import_module("trader.sys.service.paper_plans")
assert plans._RUNTIME_METADATA is runtime._NATIVE_PAPER_PREPARATION_METADATA
assert not calls
print("PAPER_SYSTEM_WORKER_DEFINING_COMPLETION_RESTORED_OK")
"""


@pytest.mark.parametrize("mode", ["tuple", "class", "code", "getter"])
def test_worker_defining_completion_refuses_before_consumer_import(mode: str) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [sys.executable, "-I", "-W", "error", "-c", _WORKER_COMPLETION_CONTROL, str(root), mode],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SYSTEM_WORKER_DEFINING_COMPLETION_RESTORED_OK"]


@pytest.mark.parametrize("mode", ["tuple", "nested", "code", "getter"])
def test_actual_worker_completion_refuses_after_binding_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            metadata = runtime_module._NATIVE_PAPER_PREPARATION_METADATA
            original = runtime_module._SYSTEM_WORKER_SURFACES
            assert metadata.system_worker is original
            before = await physical_census(actual.case)
            original_functions = original[0].functions
            calls: list[str] = []

            def donor(*_args: object) -> object:
                globals()["_SYSTEM_WORKER_COMPLETION_DONORS"].append("code")
                raise AssertionError("donated worker callback executed")

            def property_donor(_self: object) -> object:
                calls.append("getter")
                return original[0].cls

            with monkeypatch.context() as patch:
                if mode == "tuple":
                    patch.setattr(runtime_module, "_SYSTEM_WORKER_SURFACES", tuple(iter(original)))
                elif mode == "nested":
                    object.__setattr__(original[0], "functions", ())
                elif mode == "code":
                    operation = cast("FunctionType", vars(original[1].cls)["running"])
                    kinds = inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
                    assert operation.__code__.co_freevars == donor.__code__.co_freevars
                    assert operation.__code__.co_flags & kinds == donor.__code__.co_flags & kinds
                    patch.setitem(operation.__globals__, "_SYSTEM_WORKER_COMPLETION_DONORS", calls)
                    patch.setattr(operation, "__code__", donor.__code__)
                else:
                    patch.setattr(type(original[0]), "cls", property(property_donor))
                try:
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_PREPARATION_CANONICAL_METADATA_REQUIRED$"
                    ):
                        runtime_module.NativePaperRuntime._check_system_workers()
                    assert calls == []
                finally:
                    if mode == "nested":
                        object.__setattr__(original[0], "functions", original_functions)
            preparation_module._RuntimeMetadata.check(metadata)
            assert plan_module._PLAN_OWNED(actual.plans).runtime is actual.case.runtime
            assert await physical_census(actual.case) == before
            assert calls == []

    run_async(scenario())


def test_actual_system_port_refuses_unissued_and_changed_callbacks_before_binding(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real native owners, no P4/send grant: scope is port origin and donor-zero."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            port = actual.records.system_ledger()
            kind = type(port)
            assert actual.records.system_ledger() is port
            assert record_module._system_ledger_owner(port) is actual.records
            machine = record_module._snapshot(actual.records)
            copied = object.__new__(kind)
            object.__setattr__(copied, "actor", weakref.ref(actual.records))
            with pytest.raises(InvalidCommit, match=r"^PAPER_SYSTEM_UNISSUED_LEDGER$"):
                record_module._system_ledger_owner(copied)
            assert record_module._snapshot(actual.records) is machine
            calls: list[str] = []

            def property_donor(_self: object) -> object:
                calls.append("property")
                return weakref.ref(actual.records)

            with monkeypatch.context() as patch:
                patch.setattr(kind, "actor", property(property_donor))
                with pytest.raises(InvalidCommit):
                    record_module._system_ledger_owner(port)
                assert calls == []
            assert record_module._system_ledger_owner(port) is actual.records

            async def code_donor(_self: object, _record: object, *, deadline_ns: int) -> None:
                del deadline_ns
                globals()["_SYSTEM_PORT_TEST_CALLS"].append("code")
                raise AssertionError("donated SYSTEM port Code executed")

            original = vars(kind)["reserve_async"]
            kinds = inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
            assert original.__code__.co_freevars == code_donor.__code__.co_freevars
            assert original.__code__.co_flags & kinds == code_donor.__code__.co_flags & kinds
            with monkeypatch.context() as patch:
                patch.setattr(record_module, "_SYSTEM_PORT_TEST_CALLS", calls, raising=False)
                patch.setattr(original, "__code__", code_donor.__code__)
                with pytest.raises(InvalidCommit):
                    # No DispatchRecord is offered: the changed callback must be
                    # rejected at binding before any argument/row is consulted.
                    await port.reserve_async(cast("DispatchRecord", None), deadline_ns=0)
                assert calls == []
            assert record_module._system_ledger_owner(port) is actual.records
            assert record_module._snapshot(actual.records) is machine
            assert calls == []

    run_async(scenario())


@contextmanager
def _actual_system_worker_controls(  # noqa: C901, PLR0915 -- One retained original callback, hostile contexts, exact restoration and one monitoring lifetime.
    loop: asyncio.AbstractEventLoop,
    monkeypatch: pytest.MonkeyPatch,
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

    def returned(code: CodeType, offset: int, result: object) -> None:  # noqa: C901, PLR0915 -- Keep all before-effect controls on this same genuine physical Work.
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
            with pytest.raises(source_module.NativePaperFinancialUnavailableError):
                economic_parent(copy.copy(operation), writer)
            revoked = operation.phase.revoked
            operation.phase.revoked = True
            try:
                with pytest.raises(source_module.NativePaperFinancialUnavailableError):
                    economic_parent(operation, writer)
            finally:
                operation.phase.revoked = revoked
            stage = operation.setting
            assert type(stage) is record_module._SystemStage
            parent = stage.parent
            parent_donors: list[str] = []

            class DonatedParent:
                @property
                def owner(self) -> object:
                    parent_donors.append("parent")
                    raise AssertionError("donated parent getter ran")

            stage.parent = DonatedParent()
            try:
                with pytest.raises(InvalidCommit):
                    economic_parent(operation, writer)
                assert parent_donors == []
            finally:
                stage.parent = parent
            assert economic_parent(operation, writer) is result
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

        # A copied Context on another real Thread must also fail when Python's
        # current_thread helper would be fooled by a changed stdlib global.
        prepared, begin, observed, restored = (threading.Event() for _ in range(4))
        spoof_errors: list[BaseException] = []
        leaf_calls: list[str] = []
        copied_context = copy_context()
        execution = work._capture.system_execution
        assert execution is not None
        retained_ident = execution[7]

        def spoofed_ident() -> int:
            leaf_calls.append("get_ident")
            return cast("int", retained_ident)

        def spoofed_foreign() -> None:
            prepared.set()
            assert begin.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            try:
                copied_context.run(require, captured)
            except BaseException as failure:  # noqa: BLE001 -- Assert the original refusal and preserve unexpected failures below.
                spoof_errors.append(failure)
            finally:
                observed.set()
                assert restored.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        spoofed = threading.Thread(target=spoofed_foreign)
        spoofed.start()
        try:
            assert prepared.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            with monkeypatch.context() as patch:
                patch.setattr(threading, "get_ident", spoofed_ident)
                begin.set()
                assert observed.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert leaf_calls == []
        finally:
            # Restore the real C alias BEFORE either Thread's original cleanup.
            restored.set()
            begin.set()
            spoofed.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not spoofed.is_alive()
        assert len(spoof_errors) == 1
        assert type(spoof_errors[0]) is InvalidCommit
        assert require(captured) is work

        async def foreign_task() -> bool:
            with pytest.raises(InvalidCommit):
                require(captured)
            return True

        pending = asyncio.run_coroutine_threadsafe(foreign_task(), loop)
        assert pending.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert require(captured) is work

        for supplied in (copy.copy(work), object.__new__(native_module.NativePaperWork)):
            token = native_module._SYSTEM_CONTEXT_SET(native_module._SYSTEM_WORK, supplied)
            try:
                with pytest.raises(InvalidCommit):
                    require(captured)
            finally:
                native_module._SYSTEM_CONTEXT_RESET(native_module._SYSTEM_WORK, token)
            assert require(captured) is work

        original_capture = work._capture
        del original_capture.registry[work]
        try:
            with pytest.raises(InvalidCommit):
                require(captured)
        finally:
            original_capture.registry[work] = original_capture
        assert require(captured) is work

        donors: list[str] = []

        def donor(*args: object) -> object:
            del args
            globals()["_SYSTEM_EXECUTION_TEST_DONORS"].append("code")
            raise AssertionError("donated execution Code ran")

        kinds = inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
        assert require.__code__.co_freevars == donor.__code__.co_freevars
        assert require.__code__.co_flags & kinds == donor.__code__.co_flags & kinds
        with monkeypatch.context() as patch:
            patch.setattr(native_module, "_SYSTEM_EXECUTION_TEST_DONORS", donors, raising=False)
            patch.setattr(require, "__code__", donor.__code__)
            with pytest.raises(InvalidCommit):
                native_module._require_native_paper_system_execution(
                    native_module._NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
                    "_require_system_execution",
                )
            assert donors == []
        assert require(captured) is work

        def donated_capture(_self: object) -> object:
            donors.append("property")
            return original_capture

        with monkeypatch.context() as patch:
            patch.setattr(
                native_module.NativePaperWork, "_capture", property(donated_capture), raising=False
            )
            with pytest.raises(InvalidCommit):
                require(captured)
            assert donors == []
        assert require(captured) is work
        assert work._capture is original_capture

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


def test_genuine_system_cross_worker_custody_refuses_copies_and_foreign_execution(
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
                    monkeypatch,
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


_DEFINING_CONTROL = r"""
import importlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "src"))
producer, mutation = sys.argv[2:]
module_name, public_name = {
    "envelope": ("trader_domain.exec_plan", "_envelope"),
    "h5": ("trader_domain.risk_evaluate", "check_setting_change"),
    "writer": ("trader.execution.settings_writes", "SettingsWriter"),
}[producer]
module = importlib.import_module(module_name)
original = vars(module)[public_name]
calls = 0
def donor(*args, **kwargs):
    global calls
    calls += 1
    raise AssertionError("donated operation executed")

if mutation == "before-import":
    setattr(module, public_name, donor)
settings = importlib.import_module("trader.sys.service.paper_settings")
if mutation == "after-import":
    setattr(module, public_name, donor)
try:
    try:
        settings._definitions()
    except ValueError as error:
        assert str(error).startswith("PAPER_SETTINGS_ORIGINAL_"), str(error)
    else:
        raise AssertionError("replaced defining operation was accepted")
    assert calls == 0
finally:
    setattr(module, public_name, original)
settings._definitions()
assert calls == 0
print("PAPER_SETTINGS_DEFINING_ORIGINAL_AND_RESTORED_OK")
"""

_ISSUED_COMPLETION_CONTROL = r"""
import importlib
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "src"))
producer, moment, mutation = sys.argv[2:]
module_name, getter_name, role_name, completion_name = {
    "envelope": ("trader_domain.exec_plan", "_native_paper_setting_envelope",
                 "_NATIVE_PAPER_SETTING_ENVELOPE_ROLE",
                 "_NATIVE_PAPER_SETTING_ENVELOPE_COMPLETION"),
    "h5": ("trader_domain.risk_evaluate", "_native_paper_setting_check",
           "_NATIVE_PAPER_SETTING_CHECK_ROLE", "_NATIVE_PAPER_SETTING_CHECK_COMPLETION"),
    "writer": ("trader.execution.settings_writes", "_native_paper_settings_writer",
               "_NATIVE_PAPER_SETTINGS_WRITER_ROLE", "_NATIVE_PAPER_SETTINGS_WRITER_COMPLETION"),
}[producer]
module = importlib.import_module(module_name)
originals = {name: vars(module)[name] for name in (getter_name, role_name, completion_name)}
calls = 0
def donor():
    global calls
    calls += 1
    raise AssertionError("counterfeit matching getter executed")
def replace():
    if mutation == "matching-pair":
        setattr(module, getter_name, donor)
        setattr(module, role_name, (donor, donor.__code__, donor.__globals__, None, ()))
    else:
        setattr(module, completion_name, object())
if moment == "before-import":
    replace()
settings = importlib.import_module("trader.sys.service.paper_settings")
if moment == "after-import":
    replace()
try:
    try:
        settings._definitions()
    except ValueError as error:
        assert str(error) in {
            "PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION",
            "PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED",
        }, str(error)
    else:
        raise AssertionError("counterfeit defining origin accepted")
    assert calls == 0
finally:
    for name, value in originals.items():
        setattr(module, name, value)
settings._definitions()
assert calls == 0
print("PAPER_SETTINGS_ISSUED_COMPLETION_AND_RESTORED_OK")
"""


_READ_PARENT_COMPLETION_CONTROL = r"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "src"))
producer, moment, mutation = sys.argv[2:]
module_name, getter_name, role_name, completion_name, require_name = {
    "read": ("trader.risk.engine", "_native_paper_setting_read_definition",
             "_NATIVE_PAPER_SETTING_READ_ROLE", "_NATIVE_PAPER_SETTING_READ_COMPLETION",
             "_require_native_paper_setting_read"),
    "parent": ("trader.sys.service.paper_plans", "_setting_parent_operations_current",
               "_SETTING_PARENT_CHECK_ROLE", "_NATIVE_PAPER_SETTING_PARENT_COMPLETION",
               "_require_native_paper_setting_parent"),
}[producer]
module = importlib.import_module(module_name)
originals = {name: vars(module)[name] for name in (getter_name, role_name, completion_name)}
require = vars(module)[require_name]
calls = 0

def donor(*args):
    global calls
    calls += 1
    raise AssertionError("donated native read/parent function executed")

def replace():
    if mutation == "unissued-completion":
        setattr(module, completion_name, object())
    else:
        setattr(module, getter_name, donor)
        if mutation == "matching-pair":
            value = (donor, donor.__code__, donor.__globals__)
            if producer == "read":
                value = (*value, donor.__closure__, ())
            setattr(module, role_name, value)

if moment == "before-import":
    replace()
importlib.import_module("trader.sys.service.paper_settings")
if moment == "after-import":
    replace()
try:
    try:
        require(vars(module)[completion_name])
    except ValueError as error:
        assert str(error) in {
            "PAPER_SETTINGS_UNISSUED_DEFINING_COMPLETION",
            "PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED",
        }, str(error)
    else:
        raise AssertionError("counterfeit read/parent origin accepted")
    assert calls == 0
finally:
    for name, value in originals.items():
        setattr(module, name, value)
assert require(vars(module)[completion_name]) is originals[getter_name]
assert calls == 0
print("PAPER_SETTINGS_READ_PARENT_ORIGIN_RESTORED_OK")
"""


@pytest.mark.parametrize("producer", ["read", "parent"])
@pytest.mark.parametrize("moment", ["before-import", "after-import"])
@pytest.mark.parametrize("mutation", ["getter", "matching-pair", "unissued-completion"])
def test_native_read_parent_completions_refuse_before_callbacks(
    producer: str, moment: str, mutation: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _READ_PARENT_COMPLETION_CONTROL,
            str(root),
            producer,
            moment,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_READ_PARENT_ORIGIN_RESTORED_OK"]


@pytest.mark.parametrize("producer", ["envelope", "h5", "writer"])
@pytest.mark.parametrize("mutation", ["before-import", "after-import"])
def test_defining_originals_refuse_replacement_before_binding(producer: str, mutation: str) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _DEFINING_CONTROL,
            str(root),
            producer,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_DEFINING_ORIGINAL_AND_RESTORED_OK"]


@pytest.mark.parametrize("producer", ["envelope", "h5", "writer"])
@pytest.mark.parametrize("moment", ["before-import", "after-import"])
@pytest.mark.parametrize("mutation", ["matching-pair", "unissued-completion"])
def test_issued_defining_completions_refuse_matching_counterfeits(
    producer: str, moment: str, mutation: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-W",
            "error",
            "-c",
            _ISSUED_COMPLETION_CONTROL,
            str(root),
            producer,
            moment,
            mutation,
        ],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert result.stdout.splitlines() == ["PAPER_SETTINGS_ISSUED_COMPLETION_AND_RESTORED_OK"]


def test_actual_setting_input_read_has_no_decision_or_physical_effect(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unknown operating DATA permits no P4; this witnesses only a coherent DATA read."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            owner = plan_module._PLAN_OWNED(actual.plans)
            intent = make_intent()
            before = await physical_census(actual.case)
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            reader = risk_module._native_paper_setting_read_definition(owner.risk)
            task = asyncio.current_task()
            result = await reader(
                owner.risk,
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


@pytest.mark.parametrize("mutation", ["alias", "code", "property"])
def test_actual_setting_input_read_refuses_donors_and_restores(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    """The actual native owner is used; no fake receipt, Root, Engine or Source."""

    async def scenario() -> None:
        async with economic_cases._actual_owners(initial_inputs, monkeypatch) as actual:
            owner = plan_module._PLAN_OWNED(actual.plans)
            intent = make_intent()
            before = await physical_census(actual.case)
            definition = risk_module._native_paper_setting_read_definition
            reader = definition(owner.risk)
            calls: list[str] = []

            def donor(*_args: object, **_kwargs: object) -> object:
                calls.append("called")
                raise AssertionError("donated settings read executed")

            async def code_donor(*_args: object, **_kwargs: object) -> object:
                globals()["_SETTING_READ_TEST_CALLS"].append("called")
                raise AssertionError("donated settings read Code executed")

            with monkeypatch.context() as patch:
                if mutation == "alias":
                    patch.setattr(risk_module, "_native_paper_setting_read_definition", donor)
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED$"
                    ):
                        await reader(
                            owner.risk,
                            intent,
                            deadline_ns=owner.source.clock.monotonic_ns() + FUNCTIONAL_NS,
                        )
                else:
                    if mutation == "code":
                        patch.setattr(risk_module, "_SETTING_READ_TEST_CALLS", calls, raising=False)
                        kind_flags = (
                            inspect.CO_GENERATOR | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR
                        )
                        assert reader.__code__.co_freevars == code_donor.__code__.co_freevars
                        assert (
                            reader.__code__.co_flags & kind_flags
                            == code_donor.__code__.co_flags & kind_flags
                        )
                        patch.setattr(reader, "__code__", code_donor.__code__)
                    else:
                        patch.setattr(
                            risk_module.RiskEngine, "read_paper_setting_inputs", property(donor)
                        )
                    with pytest.raises(
                        InvalidCommit, match=r"^PAPER_SETTINGS_ORIGINAL_INPUT_READ_REQUIRED$"
                    ):
                        definition(owner.risk)
                assert calls == []
            reader = definition(owner.risk)
            restored = await reader(
                owner.risk,
                intent,
                deadline_ns=owner.source.clock.monotonic_ns() + FUNCTIONAL_NS,
            )
            assert type(restored) is risk_module.PaperSettingInputs
            assert calls == []
            assert owner.repository.lookup(EvaluationRequest(intent)) is None
            assert await physical_census(actual.case) == before

    run_async(scenario())
