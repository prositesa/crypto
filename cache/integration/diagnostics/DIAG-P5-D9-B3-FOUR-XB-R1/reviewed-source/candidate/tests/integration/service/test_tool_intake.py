"""E18 crosses native peer framing and the original default PAPER owner.

The abstract socket controls below isolate SO_PEERCRED only; they do not claim
the native Core1001 filesystem endpoint/DAC installation. The PAPER test uses
the genuine default owner, public TLS peers and native FULL publication graph.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import TYPE_CHECKING, cast
from uuid import uuid4

from scripts.linux_uid_peer_fixture import start_sender

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.support.paper_brain_policy import healthy_external_brain
from tests.unit.binance_read.rig import loopback_rig
from tests.unit.ctl import test_market_loopback_hub as peer
from tests.unit.marketdata.support import run_async
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.risk.support import make_intent
from tests.unit.service import test_default_paper_bootstrap as bootstrap_cases
from tests.unit.service import test_default_paper_full_path as full_path
from tests.unit.service import test_native_paper_inputs as input_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service.test_paper_brain_authority import published_authorities
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.service.test_tool_sock import NoDispatch, frame
from trader.execution.settings_writes import SettingsVerdict
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.server import ToolServer
from trader.sys.service.tool_intake import ToolIntake
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_records import plain_object
from trader_domain.tool_wire import ToolReply, decode_reply

if TYPE_CHECKING:
    from asyncio import StreamReader

    import pytest


async def reply_from(reader: StreamReader) -> bytes:
    header = await reader.readexactly(4)
    return header + await reader.readexactly(int.from_bytes(header, "big"))


def test_kernel_uid_1000_reaches_tool_live_refusal_and_other_uid_reads_no_payload() -> None:
    async def scenario() -> None:
        backend = NoDispatch()
        intake = ToolIntake(
            cast("ProductionExecutionBootstrap", backend),
            ManualClock(1),
            maximum_per_minute=10,
            report_wait_ms=1000,
        )
        service = ToolServer(FakePublicHub(), health, path=Path("/unused/tool.sock"), intake=intake)
        target = "\0si5-peer-" + uuid4().hex
        # Own isolated Linux test socket: no product parent/UID ownership is faked.
        listener = await asyncio.start_unix_server(service._accept, path=target)
        try:
            sender = await asyncio.to_thread(
                start_sender, 1001, target, frame(make_intent()), (), 0, finish_write=False
            )
            try:
                await asyncio.to_thread(sender.ready)
            finally:
                await asyncio.to_thread(sender.close)
            # A real forbidden peer offered a complete PAPER AI frame. Removing
            # SO_PEERCRED would reach NoDispatch and fail this causal oracle.
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await asyncio.gather(*tuple(service._tasks))
            assert service.active_clients == 0
            assert backend.calls == 0
            assert os.geteuid() == 1000  # Original ordinary qualifying subject.
            reader, writer = await asyncio.open_unix_connection(target)
            try:
                writer.write(frame(on_book(entry_case(), RiskBook.LIVE)[0]))
                await writer.drain()
                reply = decode_reply(await reply_from(reader))
                assert reply.execution is not None
                assert reply.execution.code == "NTC.LIVE_NOT_AUTHORIZED"
                assert reply.execution.status == "REFUSED"
                assert backend.calls == 0
            finally:
                writer.close()
                await writer.wait_closed()
        finally:
            listener.close()
            await listener.wait_closed()
            # The listener was abstract/test-owned, so it has no filesystem
            # endpoint to retire; original accepted-client cleanup is retained.
            await service.close()
            assert service.active_clients == 0

    asyncio.run(scenario())


def test_actual_default_ai_paper_intake_uses_original_risk_full_and_same_parent(  # noqa: PLR0915 -- Retain real default startup, request/duplicate and unconditional physical cleanup.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- One same-parent native PAPER lifetime and its exact original oracles.
        with loopback_rig() as rig, peer.LoopbackStreams() as streams:
            peer.serve_rest(rig)
            clock = rig.clock
            assert isinstance(clock, SystemClock)  # loopback_rig constructs this actual clock.
            async with input_cases._offloop_actual_core(tmp_path, clock) as (
                settings,
                store,
                _,
            ):
                with published_authorities(tmp_path / "brain", rig.clock) as (
                    authorities,
                    decision_id,
                ):
                    assert decision_id is not None
                    grant = authorities.for_book(RiskBook.PAPER).registered_authorities()[
                        decision_id
                    ]
                    initial = rig, streams, settings, store
                    exchange = actor_cases._declared_native_exchange(rig.futures.server_time_ms())
                    with full_path._one_listed_contract(rig):
                        async with healthy_external_brain(
                            tmp_path, settings, monkeypatch
                        ) as ai_health:
                            owner = ProductionExecutionBootstrap(settings, store)
                            owner.bind_ai_health(ai_health)
                            owner.bind_tool_authorities(authorities)
                            context = owner.runtime(rig.clock)
                            with bootstrap_cases._declared_peer_inputs(
                                owner, rig, streams, monkeypatch
                            ):
                                public = await context.__aenter__()
                                try:
                                    await public.hub.start()
                                    with full_path._startup_primary_peer(
                                        owner, initial, exchange=exchange
                                    ):
                                        runtime = await owner.start_paper()
                                        assert runtime is not None
                                        document = plain_object(
                                            on_book(entry_case(), RiskBook.PAPER)[0]
                                        )
                                        document.update(
                                            created_utc_ns=rig.clock.now_utc_ns(),
                                            origin="AI",
                                            decision_id=decision_id,
                                            authority_ref=decision_id,
                                            authority_kind="PLAN",
                                            authority_valid_until_utc_ns=grant.valid_until_utc_ns,
                                            authority_scope={
                                                "symbols": ["BTCUSDT"],
                                                "clusters": [],
                                                "families": [],
                                                "excluded_symbols": [],
                                                "sides": ["LONG"],
                                            },
                                            sizing={"basis": "RISK_FRACTION", "value": "0.001"},
                                        )
                                        intent = TradeIntent.model_validate_json(
                                            canonical_bytes(document), strict=True
                                        )
                                        deadline = (
                                            rig.clock.monotonic_ns()
                                            + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
                                        )
                                        with _setting_first_fault_capture():
                                            prepared = await owner.prepare_paper_settings(
                                                intent, deadline_ns=deadline
                                            )
                                        assert prepared.verdict is SettingsVerdict.READY
                                        intake = ToolIntake(
                                            owner,
                                            rig.clock,
                                            maximum_per_minute=10,
                                            report_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                                        )
                                        tool = ToolServer(
                                            public.hub,
                                            health,
                                            path=Path("/unused/tool.sock"),
                                            intake=intake,
                                        )
                                        address = "\0si5-peer-" + uuid4().hex
                                        listener = await asyncio.start_unix_server(
                                            tool._accept, path=address
                                        )

                                        async def send_request(request_frame: bytes) -> ToolReply:
                                            reader, writer = await asyncio.open_unix_connection(
                                                address
                                            )
                                            try:
                                                writer.write(request_frame)
                                                await writer.drain()
                                                return decode_reply(await reply_from(reader))
                                            finally:
                                                writer.close()
                                                await writer.wait_closed()

                                        try:
                                            reply = await send_request(frame(intent))
                                            again = await send_request(
                                                frame(intent, request_id="again")
                                            )
                                        finally:
                                            listener.close()
                                            await listener.wait_closed()
                                            await tool.close()
                                        assert reply.error is None
                                        assert reply.risk is not None
                                        assert reply.risk.decision in {
                                            "APPROVED",
                                            "APPROVED_CLIPPED",
                                        }
                                        assert reply.execution is not None
                                        assert reply.execution.code is None
                                        assert reply.execution.intent_id == intent.intent_id
                                        assert reply.execution.status == "RECORDED"
                                        service = owner.paper_service_for_admin()
                                        assert service is not None
                                        assert service.runtime is runtime
                                        assert service.preview_inputs is not None
                                        assert service._execution is not None
                                        assert (
                                            service._execution.risk is service.preview_inputs.risk
                                        )
                                        assert again.execution is not None
                                        assert again.execution.status == "DUPLICATE"
                                finally:
                                    await context.__aexit__(None, None, None)
                            assert owner.workers_retired
                            assert owner.disposal_ready

    run_async(scenario())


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
            monitor.use_tool_id(tool, "p5-b3-intake-setting-first")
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
                "schema": "p5-b3-intake-setting-first-v1", "qualification": "NONE_DIAGNOSTIC_ONLY",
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
                sys.stderr.write("P5_B3_INTAKE_SETTING_FIRST " + json.dumps(payload, sort_keys=True) + "\n")
                sys.stderr.flush()
            except BaseException as error:
                failures.append(error)
            if failures:
                if primary is not None:
                    primary.add_note("SETTING_DIAGNOSTIC_CLEANUP_ERRORS:" + ",".join(type(error).__name__ for error in failures))
                    raise primary from BaseExceptionGroup("setting diagnostic cleanup", failures)
                raise BaseExceptionGroup("setting diagnostic cleanup", failures)

    return capture()
