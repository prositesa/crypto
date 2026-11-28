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
from trader.store.repos.paper import PaperRepository
from trader.sys.service import paper_financial_source as source_module
from trader_domain.exec_ids import DispatchKey, DispatchPurpose

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import CodeType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.store.connection import WriterConnection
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
        work = native_module._SYSTEM_WORK.get()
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
    bind = PaperRepository.native_binding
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
                    with _system_custody_first_fault_capture(seen):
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


# Temporary system-custody-only DIAG: original setting outcomes, not another operation.
def _scf_stored(value, name, default=None):
    from types import MemberDescriptorType

    if value is None:
        return default
    try:
        data = object.__getattribute__(value, "__dict__")
    except AttributeError:
        data = None
    if type(data) is dict and name in data:
        return data[name]
    for base in type(value).__mro__:
        descriptor = type.__getattribute__(base, "__dict__").get(name)
        if type(descriptor) is MemberDescriptorType:
            return descriptor.__get__(value, type(value))
    return default


def _scf_literal(value, depth=0):
    from decimal import Decimal

    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str and len(value) <= 256:
        return value
    if type(value) is Decimal:
        return str(value)
    if depth < 4 and type(value) is tuple and len(value) <= 16:
        return [_scf_literal(item, depth + 1) for item in value]
    enum = _scf_stored(value, "_value_")
    if enum is not None:
        return _scf_literal(enum, depth + 1)
    raise TypeError("SETTING_DIAGNOSTIC_LITERAL_UNKNOWN")


def _scf_fields(value, names):
    return None if value is None else {
        name: _scf_literal(_scf_stored(value, name)) for name in names
    }


def _scf_error(error):
    import re

    if error is None:
        return None
    row = {"type": type(error).__name__, "code": _scf_literal(_scf_stored(error, "code"))}
    # Only finite internal refusal labels; never repr/str an exception or a response.
    args = object.__getattribute__(error, "args")
    if type(args) is tuple and args and type(args[0]) is str and re.fullmatch(
        r"(?:PAPER|EXEC|DISPATCH|JOURNAL|DB)_[A-Z0-9_.]{1,160}", args[0]
    ):
        row["internal_refusal"] = args[0]
    # Copy only actual exception traceback metadata, not messages or frame locals.
    chain = []
    current = error
    for _ in range(4):
        if current is None:
            break
        trace = object.__getattribute__(current, "__traceback__")
        tail = []
        scanned = 0
        while trace is not None and scanned < 64:
            code = trace.tb_frame.f_code
            tail.append({"file": code.co_filename[-180:], "function": code.co_qualname,
                         "line": trace.tb_lineno})
            tail = tail[-8:]
            scanned += 1
            trace = trace.tb_next
        chain.append({"type": type(current).__name__, "traceback_tail": tail,
                      "traceback_truncated": trace is not None})
        cause = object.__getattribute__(current, "__cause__")
        current = cause if cause is not None else object.__getattribute__(current, "__context__")
    row["original_exception_chain"] = chain
    row["exception_chain_truncated"] = current is not None
    return row


def _scf_result(value):
    outcome = _scf_stored(value, "outcome")
    return {
        "type": type(value).__name__,
        "snapshot": _scf_fields(_scf_stored(value, "snapshot"), ("leverage", "margin_type")),
        "outcome": _scf_fields(outcome, (
            "outcome_class", "rule", "http_status", "reason_code", "exchange_code", "guard_code", "refusal_kind",
        )),
    }


def _scf_row(stage, event, frame, value):
    local = frame.f_locals
    row = {"stage": stage, "event": event, "line": frame.f_lineno, "offset": frame.f_lasti}
    for name in ("deadline_ns", "deadline", "read_deadline", "latest_sign", "_cutoff", "leverage", "code"):
        if name in local:
            row[name] = _scf_literal(local[name])
    request = local.get("request")
    if request is not None:
        row["request"] = _scf_fields(request, ("leverage", "margin_type"))
        row["dispatch_key"] = _scf_fields(_scf_stored(request, "dispatch_key"), ("intent_id", "purpose", "attempt", "leg"))
    record = local.get("record")
    if record is not None:
        row["record"] = _scf_fields(record, ("horizon_local_ns", "recv_window_ms", "tx2_boot_id", "sign_ts_ms"))
    if event == "return" and stage in ("settings_write", "settings_readback", "settings_prepare", "system_handoff"):
        report = local.get("report") if stage == "settings_write" else value
        row["original_return"] = _scf_literal(value) if type(value) is bool else _scf_fields(value, ("verdict", "code", "leverage", "writes", "status", "row_state"))
        if stage in ("settings_write", "system_handoff"):
            row["system_report"] = _scf_fields(report, ("status", "code", "row_state", "client_id"))
            row["system_result"] = _scf_result(_scf_stored(report, "result"))
    if stage in ("settings_prepare", "settings_readback"):
        row["original_config"] = _scf_fields(local.get("config"), ("kind", "leverage", "margin_type"))
        row["target"] = _scf_fields(local.get("target"), ("leverage", "family_cap", "bracket_cap"))
    context = local.get("context")
    if stage == "scope_enter":
        context = _scf_stored(local.get("self"), "context")
    if context is not None:
        setting = _scf_stored(context, "stage")
        results = _scf_stored(_scf_stored(context, "binding"), "setting_results")
        row["context_stage_id"] = id(setting)
        if type(results) is dict:
            if len(results) > 8:
                raise OverflowError("SETTING_DIAGNOSTIC_RESULTS_CAP")
            row["retained_stage_ids"] = list(results)
    if stage == "finish_setting":
        row["original_pending_present"] = local.get("pending") is not None
        row["audit"] = _scf_fields(local.get("audit"), ("operation", "leverage", "margin_type", "status", "exchange_code"))
    operation = local.get("operation")
    # SettingsWriter's operation is an enum; only the Source worker carries phase/setting.
    phase = _scf_stored(operation, "phase")
    if phase is not None:
        setting = _scf_stored(operation, "setting")
        row["operation_stage_id"] = None if setting is None else id(setting)
        row["operation_deadline_ns"] = _scf_literal(_scf_stored(operation, "deadline_ns"))
        row["phase"] = _scf_fields(phase, ("installed", "reaped", "revoked"))
        row["physical_present"] = _scf_stored(phase, "physical") is not None
        inputs = _scf_stored(setting, "inputs")
        row["stage_deadline_ns"] = _scf_literal(_scf_stored(inputs, "deadline_ns"))
        results = _scf_stored(_scf_stored(operation, "binding"), "setting_results")
        if type(results) is dict:
            if len(results) > 8:
                raise OverflowError("SETTING_DIAGNOSTIC_RESULTS_CAP")
            row["retained_stage_ids"] = list(results)
        outcome = local.get("outcome")
        if outcome is not None:
            row["worker_error"] = _scf_error(_scf_stored(outcome, "error"))
            row["worker_result"] = _scf_result(_scf_stored(outcome, "value"))
    for name in ("error", "cleanup_error"):
        if name in local:
            row[name] = _scf_error(local[name])
    return row


def _system_custody_first_fault_capture(seen):
    from contextlib import contextmanager
    import json
    import sys
    from trader.execution.engine import ExecEngine
    from trader.execution.settings_writes import SettingsWriter
    from trader.sys.service import paper_financial_source as source

    # Fixed source-pinned original lines; generated/validated by development AST+compile only.
    line_labels = {'source_submit': {3062: 'raise:PAPER_SETTING_ACTUAL_SYSTEM_CALL_REQUIRED', 3066: 'raise:PAPER_ECONOMIC_RECOVERY_CANNOT_SEND', 3072: 'raise:PAPER_ECONOMIC_ACTUAL_TX2_REQUIRED', 3075: 'raise:PAPER_ECONOMIC_ORIGINAL_TX1_TASK_REQUIRED', 3081: 'raise:PAPER_ECONOMIC_ORIGINAL_COMMAND_CHANGED', 3087: 'raise:PAPER_ECONOMIC_ORIGINAL_HORIZON_EXPIRED', 3094: 'raise:PAPER_ECONOMIC_CALLER_CHANGED_BEFORE_READ', 3099: 'raise:PAPER_ECONOMIC_FINANCIAL_ROOT_REQUIRED', 3109: 'raise:PAPER_ECONOMIC_CURRENT_ACTIVE_REQUIRED', 3116: 'raise:PAPER_ECONOMIC_SENT_CHANGED_DURING_READ', 3122: 'raise:PAPER_ECONOMIC_CALLER_CHANGED_AFTER_READ', 3174: 'raise:PAPER_ECONOMIC_ORIGINAL_VENUE_RESULT_REQUIRED', 3086: 'original_bounds'}, 'retain_result': {4641: 'raise:PAPER_SETTING_ACTUAL_FULL_RESULT_REQUIRED', 4656: 'raise:PAPER_SETTING_ORIGINAL_SAVED_RESULT_CHANGED', 4661: 'raise:PAPER_SETTING_ACTUAL_PUBLICATION_REQUIRED'}, 'finish_setting': {4702: 'raise:PAPER_SETTING_READ_CONTEXT_REQUIRED', 4705: 'raise:PAPER_SETTING_ORIGINAL_RESULT_UNAVAILABLE', 4713: 'raise:PAPER_SETTING_ORIGINAL_AUDIT_REQUIRED', 4724: 'raise:PAPER_SETTING_AUDIT_RESULT_READBACK_CHANGED'}, 'worker': {4048: 'caught_error', 4090: 'caught_cleanup_error'}, 'system_handoff': {1469: 'caught_error'}}
    targets = {
        SettingsWriter._write.__code__: "settings_write",
        SettingsWriter._read_back.__code__: "settings_readback",
        SettingsWriter.prepare.__code__: "settings_prepare",
        ExecEngine._system_handoff.__code__: "system_handoff",
        source.NativePaperFinancialSource.submit_setting.__code__: "source_submit",
        source.NativePaperFinancialSource._run_economic.__code__: "worker",
        source.NativePaperFinancialSource._retain_setting_result.__code__: "retain_result",
        source.NativePaperFinancialSource.finish_setting.__code__: "finish_setting",
        source._SettingsReadScope.__aenter__.__code__: "scope_enter",
    }
    return_mask = sys.monitoring.events.PY_RETURN
    line_mask = sys.monitoring.events.LINE

    @contextmanager
    def capture():
        monitor = sys.monitoring
        before_tools = tuple(monitor.get_tool(i) for i in range(6))
        rows, errors, counts, masks, callbacks = [], [], {}, {}, {}
        state = {"active": False, "overflow": False, "first_fault": None}
        tool = None
        claimed = False
        global_before = None
        primary = None

        def observe(code, event, value=None, line=None):
            # Filter exact original code and original line BEFORE touching frames.
            if not state["active"] or code not in targets:
                return
            stage = targets[code]
            if event == "line" and line not in line_labels.get(stage, {}):
                return
            try:
                frame = sys._getframe(2)
                if frame.f_code is not code:
                    raise RuntimeError("SETTING_DIAGNOSTIC_ORIGINAL_FRAME_MISSING")
                if stage in ("worker", "retain_result"):
                    operation = frame.f_locals.get("operation")
                    if _scf_stored(operation, "setting") is None:
                        return
                counts[stage + "." + event] = counts.get(stage + "." + event, 0) + 1
                row = {"stage": stage, "event": event, "line": frame.f_lineno}
                if event == "line":
                    row["original_branch"] = line_labels[stage][line]
                if len(rows) < 96:
                    rows.append(row)
                else:
                    state["overflow"] = True
                if event == "line" and row["original_branch"] != "original_bounds":
                    if state["first_fault"] is None:
                        state["first_fault"] = row
                row.update(_scf_row(stage, event, frame, value))
            except Exception as error:
                if len(errors) < 8:
                    errors.append({"stage": stage, "event": event, "error_type": type(error).__name__})
                else:
                    state["overflow"] = True

        def returned(code, _offset, value):
            observe(code, "return", value)

        def line(code, line_number):
            observe(code, "line", line=line_number)

        try:
            tool = next((i for i in range(5, -1, -1) if before_tools[i] is None), None)
            if tool is None:
                raise RuntimeError("SETTING_DIAGNOSTIC_NO_FREE_TOOL")
            monitor.use_tool_id(tool, "p5-system-custody-first")
            claimed = True
            global_before = monitor.get_events(tool)
            for event, callback in ((return_mask, returned), (line_mask, line)):
                callbacks[event] = monitor.register_callback(tool, event, callback)
            for code, stage in targets.items():
                masks[code] = monitor.get_local_events(tool, code)
                monitor.set_local_events(tool, code, masks[code] | return_mask | (line_mask if stage in line_labels else 0))
            state["active"] = True
            yield
        except BaseException as error:
            primary = error
            raise
        finally:
            state["active"] = False
            failures = []
            local_restored = global_unchanged = tools_restored = False
            if claimed:
                for code, mask in masks.items():
                    try:
                        monitor.set_local_events(tool, code, mask)
                    except BaseException as error:
                        failures.append(error)
                try:
                    local_restored = all(monitor.get_local_events(tool, code) == mask for code, mask in masks.items())
                    global_unchanged = monitor.get_events(tool) == global_before
                except BaseException as error:
                    failures.append(error)
                for event, callback in callbacks.items():
                    try:
                        monitor.register_callback(tool, event, callback)
                    except BaseException as error:
                        failures.append(error)
                try:
                    monitor.free_tool_id(tool)
                except BaseException as error:
                    failures.append(error)
            try:
                tools_restored = tuple(monitor.get_tool(i) for i in range(6)) == before_tools
            except BaseException as error:
                failures.append(error)
            payload = {
                "schema": "p5-system-custody-first-v1", "qualification": "NONE_DIAGNOSTIC_ONLY",
                "status": "OBSERVED_ONLY" if rows and not (errors or state["overflow"] or failures or not local_restored or not global_unchanged or not tools_restored) else "UNKNOWN",
                "rows": rows, "counts": counts, "first_original_fault": state["first_fault"],
                "original_controls_seen": dict(seen),
                "observer_errors": errors, "overflow": state["overflow"],
                "own_local_masks_restored": local_restored, "own_global_mask_unchanged": global_unchanged,
                "monitoring_tools_restored": tools_restored,
                "cleanup_error_types": [type(error).__name__ for error in failures],
                "limits": {"rows": 96, "errors": 8, "retained_results": 8},
                "timing": "Only already stored original deadlines/horizons; no extra Clock or timing call. Missing original now/elapsed stays UNKNOWN.",
                "missing_return_rule": "No unwind is monitored; no return is never claimed as completion.",
            }
            try:
                sys.stderr.write("P5_SYSTEM_CUSTODY_FIRST " + json.dumps(payload, sort_keys=True) + "\n")
                sys.stderr.flush()
            except BaseException as error:
                failures.append(error)
            if failures:
                if primary is not None:
                    primary.add_note("SETTING_DIAGNOSTIC_CLEANUP_ERRORS:" + ",".join(type(error).__name__ for error in failures))
                    raise primary from BaseExceptionGroup("setting diagnostic cleanup", failures)
                raise BaseExceptionGroup("setting diagnostic cleanup", failures)

    return capture()
