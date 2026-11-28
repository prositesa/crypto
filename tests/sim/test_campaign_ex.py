"""E19 IOC/reopen baseline: preserve the terminal order before another submit.

This is a prerequisite vertical slice, not closure of an EX fault row. The current
shared recovery join is a known product blocker; this case has no skip or xfail.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.sim.campaign_support import (
    assert_flat_and_audited,
    assert_public_loopback_only,
    assert_same_primary,
    campaign_events,
    environment,
    external_book_gap,
    reopened,
    started,
    submit_ioc,
    submit_resting_entry,
    wait_entry_canceled,
    wait_missing_book,
)
from trader.execution.engine import ExecStatus
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.guard_wire import WriteRequest, decode
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_ioc_same_files_recovery_preserves_terminal_and_never_resends_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                terminal = await submit_ioc(case)
                await assert_same_primary(case, terminal)
            async with reopened(actual, monkeypatch) as restored:
                await assert_same_primary(restored, terminal)
                report = await restored.bootstrap.submit_paper(
                    terminal.intent, deadline_ns=restored.deadline()
                )
                assert report.status is ExecStatus.DUPLICATE
                assert report.code is RiskCode("RISK.DUPLICATE_INTENT")
                await assert_same_primary(restored, terminal)
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())


def test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EX-T18 no-trade-condition variant, zero fills; never a fake Guard receipt."""

    async def scenario() -> None:
        async with environment(tmp_path, monkeypatch) as actual:
            async with started(actual.initial, monkeypatch, exchange=actual.exchange) as case:
                with _setting_first_fault_capture():
                    entry = await submit_resting_entry(case)
                events = campaign_events(case)
                deadline = case.deadline()
                try:
                    with external_book_gap(actual) as requests:
                        await wait_missing_book(case, events, deadline)
                        await wait_entry_canceled(case, entry, events, deadline)
                        assert requests
                        assert case.execution._records.record(entry.key) == entry.record
                        machine = case.runtime.require_started_repository().machine_snapshot()
                        cancel_rows = [
                            DispatchRecord.from_body(loads_strict(raw.encode("ascii")))
                            for key, raw in machine.dispatches
                            if key.purpose is DispatchPurpose.CANCEL_ENTRY
                        ]
                        assert len(cancel_rows) == 1
                        cancel = cancel_rows[0]
                        assert cancel.safety_exit
                        assert cancel.scope == entry.record.scope
                        assert cancel.instrument == entry.record.instrument
                        wire = decode(WriteRequest, cancel.canonical_request)
                        assert wire.params["origClientOrderId"] == entry.order.client_id
                        assert [
                            key
                            for key, _raw in machine.dispatches
                            if key.purpose is DispatchPurpose.PRIMARY
                        ] == [entry.key]
                        await assert_flat_and_audited(case)
                finally:
                    events.close()
            assert_public_loopback_only(actual.trace)

    asyncio.run(scenario())


# Temporary EX_T18-only DIAG: original setting outcomes, not another operation.
def _sff_stored(value, name, default=None):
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


def _sff_literal(value, depth=0):
    from decimal import Decimal

    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str and len(value) <= 256:
        return value
    if type(value) is Decimal:
        return str(value)
    if depth < 4 and type(value) is tuple and len(value) <= 16:
        return [_sff_literal(item, depth + 1) for item in value]
    enum = _sff_stored(value, "_value_")
    if enum is not None:
        return _sff_literal(enum, depth + 1)
    raise TypeError("SETTING_DIAGNOSTIC_LITERAL_UNKNOWN")


def _sff_fields(value, names):
    return None if value is None else {
        name: _sff_literal(_sff_stored(value, name)) for name in names
    }


def _sff_error(error):
    import re

    if error is None:
        return None
    row = {"type": type(error).__name__, "code": _sff_literal(_sff_stored(error, "code"))}
    # Only finite internal refusal labels; never repr/str an exception or a response.
    args = object.__getattribute__(error, "args")
    if type(args) is tuple and args and type(args[0]) is str and re.fullmatch(
        r"(?:PAPER|EXEC|DISPATCH|JOURNAL|DB)_[A-Z0-9_.]{1,160}", args[0]
    ):
        row["internal_refusal"] = args[0]
    return row


def _sff_result(value):
    outcome = _sff_stored(value, "outcome")
    return {
        "type": type(value).__name__,
        "snapshot": _sff_fields(_sff_stored(value, "snapshot"), ("leverage", "margin_type")),
        "outcome": _sff_fields(outcome, (
            "outcome_class", "reason_code", "exchange_code", "guard_code", "refusal_kind", "note",
        )),
    }


def _sff_row(stage, event, frame, value):
    local = frame.f_locals
    row = {"stage": stage, "event": event, "line": frame.f_lineno, "offset": frame.f_lasti}
    for name in ("deadline_ns", "deadline", "read_deadline", "latest_sign", "_cutoff", "leverage", "code"):
        if name in local:
            row[name] = _sff_literal(local[name])
    request = local.get("request")
    if request is not None:
        row["request"] = _sff_fields(request, ("leverage", "margin_type"))
        row["dispatch_key"] = _sff_fields(_sff_stored(request, "dispatch_key"), ("intent_id", "purpose", "attempt", "leg"))
    record = local.get("record")
    if record is not None:
        row["record"] = _sff_fields(record, ("horizon_local_ns", "recv_window_ms", "tx2_boot_id", "sign_ts_ms"))
    if event == "return" and stage in ("settings_write", "settings_readback", "settings_prepare", "system_handoff"):
        report = local.get("report") if stage == "settings_write" else value
        row["original_return"] = _sff_literal(value) if type(value) is bool else _sff_fields(value, ("verdict", "code", "leverage", "writes", "status", "row_state"))
        if stage in ("settings_write", "system_handoff"):
            row["system_report"] = _sff_fields(report, ("status", "code", "row_state", "client_id"))
            row["system_result"] = _sff_result(_sff_stored(report, "result"))
    context = local.get("context")
    if stage == "scope_enter":
        context = _sff_stored(local.get("self"), "context")
    if context is not None:
        setting = _sff_stored(context, "stage")
        results = _sff_stored(_sff_stored(context, "binding"), "setting_results")
        row["context_stage_id"] = id(setting)
        if type(results) is dict:
            if len(results) > 8:
                raise OverflowError("SETTING_DIAGNOSTIC_RESULTS_CAP")
            row["retained_stage_ids"] = list(results)
    if stage == "finish_setting":
        row["original_pending_present"] = local.get("pending") is not None
        row["audit"] = _sff_fields(local.get("audit"), ("operation", "leverage", "margin_type", "status", "exchange_code"))
    operation = local.get("operation")
    # SettingsWriter's operation is an enum; only the Source worker carries phase/setting.
    phase = _sff_stored(operation, "phase")
    if phase is not None:
        setting = _sff_stored(operation, "setting")
        row["operation_stage_id"] = None if setting is None else id(setting)
        row["operation_deadline_ns"] = _sff_literal(_sff_stored(operation, "deadline_ns"))
        row["phase"] = _sff_fields(phase, ("installed", "reaped", "revoked"))
        row["physical_present"] = _sff_stored(phase, "physical") is not None
        inputs = _sff_stored(setting, "inputs")
        row["stage_deadline_ns"] = _sff_literal(_sff_stored(inputs, "deadline_ns"))
        results = _sff_stored(_sff_stored(operation, "binding"), "setting_results")
        if type(results) is dict:
            if len(results) > 8:
                raise OverflowError("SETTING_DIAGNOSTIC_RESULTS_CAP")
            row["retained_stage_ids"] = list(results)
        outcome = local.get("outcome")
        if outcome is not None:
            row["worker_error"] = _sff_error(_sff_stored(outcome, "error"))
            row["worker_result"] = _sff_result(_sff_stored(outcome, "value"))
    for name in ("error", "cleanup_error"):
        if name in local:
            row[name] = _sff_error(local[name])
    return row


def _setting_first_fault_capture():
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
                    if _sff_stored(operation, "setting") is None:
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
                row.update(_sff_row(stage, event, frame, value))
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
            monitor.use_tool_id(tool, "p5-ex-t18-setting-first")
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
                "schema": "p5-ex-t18-setting-first-v1", "qualification": "NONE_DIAGNOSTIC_ONLY",
                "status": "OBSERVED_ONLY" if rows and not (errors or state["overflow"] or failures or not local_restored or not global_unchanged or not tools_restored) else "UNKNOWN",
                "rows": rows, "counts": counts, "first_original_fault": state["first_fault"],
                "observer_errors": errors, "overflow": state["overflow"],
                "own_local_masks_restored": local_restored, "own_global_mask_unchanged": global_unchanged,
                "monitoring_tools_restored": tools_restored,
                "cleanup_error_types": [type(error).__name__ for error in failures],
                "limits": {"rows": 96, "errors": 8, "retained_results": 8},
                "timing": "Only already stored original deadlines/horizons; no extra Clock or timing call. Missing original now/elapsed stays UNKNOWN.",
                "missing_return_rule": "No unwind is monitored; no return is never claimed as completion.",
            }
            try:
                sys.stderr.write("P5_EX_T18_SETTING_FIRST " + json.dumps(payload, sort_keys=True) + "\n")
                sys.stderr.flush()
            except BaseException as error:
                failures.append(error)
            if failures:
                if primary is not None:
                    primary.add_note("SETTING_DIAGNOSTIC_CLEANUP_ERRORS:" + ",".join(type(error).__name__ for error in failures))
                    raise primary from BaseExceptionGroup("setting diagnostic cleanup", failures)
                raise BaseExceptionGroup("setting diagnostic cleanup", failures)

    return capture()
