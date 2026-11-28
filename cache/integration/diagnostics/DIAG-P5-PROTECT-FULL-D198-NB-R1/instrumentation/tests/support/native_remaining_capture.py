"""Additive passive original-frame DATA for three already measured native refusals.

No product clock/getter, producer, recheck, Future method or process is called.
The original official pytest session/cleanup remains the only execution owner.
"""
from __future__ import annotations

from collections import deque
import inspect
import sys
from time import perf_counter_ns
from types import CodeType
import weakref

CASES = {
    "tests/unit/service/test_default_paper_execution.py::test_actual_service_primary_submit_has_original_answer_and_unchanged_parent": "market",
    "tests/unit/service/test_native_paper_primary_effect_receiver.py::test_genuine_single_commit_refuses_only_restricting_content[quality]": "quality",
    "tests/sim/test_campaign_ex.py::test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id": "system",
    "tests/integration/service/test_p5_nonflat_recovery_debt_diagnostic.py::test_actual_default_nonflat_restart_reports_original_recovery_debts": "system",
}
HISTORY = 8
STAGES = 64
FAULTS = 8
INFLIGHT = 64
KEYS = frozenset(("exec.gate.read_timeout_ms", "exec.gate.write_timeout_ms", "exec.report_wait_ms"))


def _field(value, name):
    return object.__getattribute__(value, name)


def _optional(value, name):
    try:
        return _field(value, name)
    except AttributeError:
        return None


def _literal(value, depth=0):
    if value is None or type(value) in (bool, int, float):
        return value
    if type(value) is str and len(value) <= 512:
        return value
    if type(value) in (tuple, list) and len(value) <= 32 and depth < 4:
        return [_literal(item, depth + 1) for item in value]
    if depth >= 4:
        raise OverflowError("literal nesting/type cap")
    return _literal(_field(value, "_value_"), depth + 1)


def _copy_report_data(value, budget, depth=0):
    """Copy only this observer's primitive JSON tree, never a product object."""
    budget[0] -= 1
    if budget[0] < 0 or depth > 16:
        raise OverflowError("own report copy size/depth cap")
    kind = type(value)
    if value is None or kind in (bool, int, float, str):
        return value
    if kind is dict:
        if len(value) > STAGES or any(type(key) is not str for key in value):
            raise OverflowError("own report mapping cap/type")
        return {key: _copy_report_data(item, budget, depth + 1) for key, item in value.items()}
    if kind in (list, tuple):
        if len(value) > STAGES:
            raise OverflowError("own report sequence cap")
        return [_copy_report_data(item, budget, depth + 1) for item in value]
    raise TypeError("own primitive JSON report data required")


def _global(value):
    if value is None:
        return None
    row = {name: _literal(_field(value, name)) for name in (
        "state", "symbol_floor", "as_of_mono_ns", "rest_state", "clock_state",
        "reasons", "floor_reasons", "ntc_codes",
    )}
    inputs = _field(value, "inputs")
    if type(inputs) is not tuple or len(inputs) > 32:
        raise OverflowError("global input cap")
    row["inputs"] = [{name: _literal(_field(item, name)) for name in (
        "kind", "state", "status", "reasons", "since_mono_ns", "enter_hold_ms", "evidence",
    )} for item in inputs]
    return row


def _root_globals(root):
    market = None if root is None else _field(root, "market")
    if market is None:
        return None
    observations = _field(market, "observations")
    native = _field(market, "native_quality")
    winner = None if native is None else _field(native, "last_winner")
    publication = None if winner is None else _field(winner, "publication")
    return {
        "legacy": _global(_field(observations, "legacy_global")),
        "native": _global(None if publication is None else _field(publication, "global_verdict")),
    }


def _outcome(value):
    if value is None:
        return None
    row = {"type": type(value).__name__}
    if type(value).__name__ == "_Outcome":
        error, answer = _field(value, "error"), _field(value, "value")
        row.update(error_type=None if error is None else type(error).__name__,
                   value_type=None if answer is None else type(answer).__name__)
        applied = _optional(answer, "applied")
        if type(applied) is bool:
            row["applied"] = applied
    return row


def _future(value):
    if value is None:
        return None
    state = _optional(value, "_state")
    error = _optional(value, "_exception")
    return {"type": type(value).__name__, "state": _literal(state),
            "exception_type": None if error is None else type(error).__name__,
            "held_outcome": _outcome(_optional(value, "_result")) if state == "FINISHED" else None}


def _job(value):
    if value is None:
        return None
    pool, lock = _field(value, "_pool"), _field(value, "_collect_lock")
    threads = _field(pool, "_threads")
    if len(threads) > 4:
        raise OverflowError("retained thread cap")
    waiters = _field(lock, "_waiters")
    loop = _field(value, "_loop")
    return {"job_object_id": id(value), "native": _future(_field(value, "_native")),
            "bridge": _future(_field(value, "_bridge")),
            "closed": _field(value, "_closed"), "pool_closed": _field(value, "_pool_closed"),
            "pool_reaped": _field(value, "_pool_reaped"), "wait_ms": _field(value, "_wait_ms"),
            "collect_lock_held": _field(lock, "_locked"),
            "collect_waiters": 0 if waiters is None else len(waiters),
            "pool_thread_idents": [_optional(thread, "_ident") for thread in threads],
            "loop_thread_id": _optional(loop, "_thread_id"),
            "loop_ready_count": len(_field(loop, "_ready")),
            "snapshot_is_atomic": False}


def _await_chain(work):
    task = _optional(work, "_task")
    coroutine = _optional(task, "_coro")
    result = []
    for _ in range(12):
        if coroutine is None:
            break
        frame = _optional(coroutine, "cr_frame") or _optional(coroutine, "gi_frame")
        row = {"type": type(coroutine).__name__}
        if frame is not None:
            row.update(file=frame.f_code.co_filename[-180:], function=frame.f_code.co_name,
                       line=frame.f_lineno)
        result.append(row)
        coroutine = _optional(coroutine, "cr_await") or _optional(coroutine, "gi_yieldfrom")
    return {"task_state": _literal(_optional(task, "_state")), "chain": result,
            "waiter": _future(_optional(task, "_fut_waiter"))}


def _system_work_data(work):
    """Held original capture/receipt DATA only; no check, method or Clock call."""
    if work is None:
        return {"present": False}
    capture = _optional(work, "_capture")
    system = None if capture is None else _optional(capture, "system")
    record = None if system is None else _optional(system, "record")
    key = None if record is None else _optional(record, "key")
    receipt = _optional(work, "_physical_commit")
    result = _optional(work, "_physical_result")
    return {"present": True, "work_object_id": id(work),
        "kind": _literal(_optional(work, "_kind")),
        "phase": None if system is None else _literal(_optional(system, "phase")),
        "capture_deadline_ns": None if system is None else _optional(system, "deadline_ns"),
        "dispatch_purpose": None if key is None else _literal(_optional(key, "purpose")),
        "record_horizon_ns": None if record is None else _optional(record, "horizon_local_ns"),
        "physical_receipt_present": receipt is not None,
        "physical_receipt_type": None if receipt is None else type(receipt).__name__,
        "physical_result_present": result is not None,
        "physical_result_type": None if result is None else type(result).__name__,
        "physical_result_applied": None if result is None else _optional(result, "applied"),
        "accounted_root_present": _optional(work, "_accounted_root") is not None,
        "consumed": _optional(work, "_consumed"),
        "scope": "non-atomic original held fields; absence is not proof of no FULL"}


def _primary_debt_data(values):
    """Copy the actual pending tuple; the DTO declares no status field."""
    if type(values) is not tuple or len(values) > 32:
        raise OverflowError("original debt tuple cap/type")
    copied = []
    for debt in values:
        key, effects = _field(debt, "dispatch_key"), _field(debt, "effects")
        if type(effects) is not tuple or len(effects) > 32:
            raise OverflowError("original effect tuple cap/type")
        copied.append({"publication_id": _literal(_field(debt, "publication_id")),
            "saved_sequence": _literal(_field(debt, "saved_sequence")),
            "event_ordinal": _literal(_field(debt, "event_ordinal")),
            "dispatch_key": {name: _literal(_field(key, name))
                for name in ("intent_id", "purpose", "attempt", "slice")},
            "effect_kinds": [_literal(_field(effect, "kind")) for effect in effects],
            "status": None,
            "status_source": "No status field on original PaperPrimaryEffectDebt; original pending-selector DATA only"})
    return {"original_count": len(values), "debts": copied,
        "provenance": "Original returned tuple only; no extra Store read/verification/release"}


def _primary_terminal_reasons(values):
    if type(values) is not tuple or len(values) > 32:
        raise OverflowError("original terminal reason cap/type")
    return [{"dispatch_key": {name: _literal(_field(key, name))
        for name in ("intent_id", "purpose", "attempt", "slice")},
        "reason": _literal(reason)} for key, reason in values]


def _original_error_data(error):
    if error is None:
        return None
    frames, traceback = [], _field(error, "__traceback__")
    for _ in range(16):
        if traceback is None:
            break
        frame = traceback.tb_frame
        frames.append({"function": frame.f_code.co_name,
            "file": frame.f_code.co_filename[-180:], "line": traceback.tb_lineno})
        traceback = traceback.tb_next
    return {"type": type(error).__name__, "args": _literal(_field(error, "args")),
        "original_traceback": frames, "traceback_truncated": traceback is not None}


def _effect_delivery_data(local):
    completed, operation = local.get("completed"), local.get("operation")
    if operation is None and completed is not None:
        operation = _optional(completed, "operation")
    phase = None if operation is None else _optional(operation, "phase")
    if completed is None and phase is not None:
        completed = _optional(phase, "primary")
    progress = None if completed is None else _optional(completed, "progress")
    event = local.get("event")
    received = local.get("received")
    if event is None and received is not None:
        event = _optional(received, "event")
    record = None if operation is None else _optional(operation, "record")
    key = None if record is None else _optional(record, "key")
    machine = local.get("machine")
    row = {"operation_type": None if operation is None else type(operation).__name__,
        "operation_object_id": None if operation is None else id(operation),
        "operation_deadline_ns": None if operation is None else _optional(operation, "deadline_ns"),
        "completion_deadline_ns": None if completed is None else _optional(completed, "deadline_ns"),
        "entry_cancel_present": operation is not None and _optional(operation, "entry_cancel") is not None,
        "physical_present": phase is not None and _optional(phase, "physical") is not None,
        "phase_installed": None if phase is None else _optional(phase, "installed"),
        "phase_reaped": None if phase is None else _optional(phase, "reaped"),
        "phase_revoked": None if phase is None else _optional(phase, "revoked"),
        "dispatch_key": None if key is None else {name: _literal(_field(key, name))
            for name in ("intent_id", "purpose", "attempt", "slice")},
        "event_type": None if event is None else type(event).__name__,
        "event_status": None if event is None else _literal(_optional(event, "status")),
        "execution_type": None if event is None else _literal(_optional(event, "execution_type")),
        "event_applied": local.get("applied"),
        "received_ordinal": None if received is None else _optional(received, "ordinal"),
        "local_publication_id": None if machine is None else _optional(machine, "publication_id"),
        "progress": None if progress is None else {name: _literal(_field(progress, name))
            for name in ("publication_id", "last_saved_sequence", "last_ordinal", "received_sequence",
                "received_ordinal", "order_steps", "finished")},
        "scope": "Original held execution/retirement DATA; not a fresh census or authority"}
    terminal = local.get("terminal")
    if terminal is not None:
        row["local_terminal"] = {name: _literal(_field(terminal, name))
            for name in ("state", "census_fresh", "protection_only")}
        row["local_terminal_remaining"] = _primary_debt_data(_field(terminal, "remaining"))
    return row


class Capture:
    def __init__(self, mode):
        self.mode = mode
        self.codes = {}
        self.lines = set()
        self.rows = {}
        self.counts = {}
        self.trimmed = {}
        self.faults = []
        self.overflow = False
        self.inflight = {}
        self.reused = 0
        self.peer_case = None
        self.prepare_code = None
        self.serial = 0
        self.first_faults = {}

    def targets(self):
        if self.mode == "market":
            from tests.unit.service import test_native_paper_order_records as fixture
            from trader.adapters.paper.market import PaperMarket
            from trader.admin.ctl.market_source import BinanceMarketSource
            from trader.marketdata.ingest import FrameIngest
            from trader.marketdata.state import MarketStateStore
            from trader.marketdata.candle_store import CandleStore
            self.market_code = PaperMarket.observation.__code__
            self.codes = {fixture._DeclaredNativePeer.frames.__code__: "peer.frames",
                FrameIngest._book_top.__code__: "ingest.top", FrameIngest._kline.__code__: "ingest.kline",
                MarketStateStore.apply_book_top.__code__: "store.top",
                CandleStore._stage_contract_price.__code__: "store.contract",
                BinanceMarketSource._source_complete.__code__: "source.publication",
                self.market_code: "market.observation"}
            self.lines = {self.market_code}
        elif self.mode == "quality":
            from tests.unit.service import test_native_paper_primary_effect_receiver as fixture
            from trader.risk import commit_admission as admission
            from trader.risk.native_paper import prepare_native_paper_decision
            self.codes = {admission._global_refusal.__code__: "global.refusal",
                admission._quality_refusal.__code__: "quality.refusal",
                prepare_native_paper_decision.__code__: "decision.calculation",
                fixture._advance_original_decision_quality.__code__: "fixture.quality_publication"}
        elif self.mode == "system":
            from trader.config.settings import Settings
            from trader.sys.service.paper_runtime import NativePaperRuntime
            from trader.sys.service.paper_settings import NativePaperSettings
            from trader.sys.service.retained_job import RetainedJob
            self.prepare_code = NativePaperSettings.prepare.__code__
            self.codes = {Settings.get.__code__: "settings.original_get",
                self.prepare_code: "settings.prepare", NativePaperRuntime._observe.__code__: "runtime.observe",
                NativePaperRuntime._run_system.__code__: "runtime.worker",
                RetainedJob._run.__code__: "retained.worker", RetainedJob._collect.__code__: "retained.collect"}
            self.lines = {self.prepare_code, NativePaperRuntime._observe.__code__}
            from trader.store.repos.paper import PaperRepository
            writer_method = PaperRepository._publish_native_system.__code__
            writer_bodies = tuple(value for value in writer_method.co_consts
                if isinstance(value, CodeType) and value.co_name == "publish")
            if len(writer_bodies) != 1:
                raise ValueError("original SYSTEM Writer body unavailable")
            self.codes[writer_method] = "system.writer_publish"
            self.codes[writer_bodies[0]] = "system.writer_body"
            from tests.sim import campaign_support
            from trader.sys.service.paper_financial_source import NativePaperFinancialSource
            self.codes[NativePaperFinancialSource.primary_effect_debts.__code__] = "effects.original_query"
            self.codes[PaperRepository._native_primary_effects.__code__] = "effects.original_writer_read"
            self.audit_code = campaign_support.assert_flat_and_audited.__code__
            self.codes[self.audit_code] = "campaign.original_audit"
            audit_lines, audit_start = inspect.getsourcelines(campaign_support.assert_flat_and_audited)
            audit_matches = [audit_start + index for index, line in enumerate(audit_lines)
                if line.strip() == "assert debts == ()"]
            if len(audit_matches) != 1:
                raise ValueError("original campaign debt assertion unavailable")
            self.audit_assert_line = audit_matches[0]
            self.lines.add(self.audit_code)
            from trader.sys.service.paper_entry_cancel import _cancel_one
            from trader.sys.service.paper_execution import NativePaperExecution
            producer_functions = {
                "effects.producer.observe_reception": NativePaperFinancialSource._observe_reception,
                "effects.producer.complete": NativePaperFinancialSource._complete_primary_observed,
                "effects.producer.verify_delivery": NativePaperFinancialSource._verify_protected_primary_delivery,
                "effects.producer.run_economic": NativePaperFinancialSource._run_economic,
                "effects.producer.run_market": NativePaperFinancialSource._run_market,
                "effects.producer.retire": NativePaperFinancialSource._retire_primary_completion,
                "effects.producer.cancel": _cancel_one,
                "effects.producer.market_events": NativePaperExecution._market_events,
            }
            self.effect_catches = {}
            for label, function in producer_functions.items():
                self.codes[function.__code__] = label
                producer_lines, producer_start = inspect.getsourcelines(function)
                caught_lines = {producer_start + index for index, line in enumerate(producer_lines)
                    if line.strip() in {"failure = error", "outcome.error = error",
                        "life.revoked = True", "self._last_error = failure"}}
                if caught_lines:
                    self.effect_catches[function.__code__] = caught_lines
                    self.lines.add(function.__code__)
            self.codes[NativePaperFinancialSource.finish_primary_stage.__code__] = "effects.query_finish"
        return tuple(self.codes)

    def start_targets(self):
        return tuple(code for code, role in self.codes.items()
                     if self.mode == "system" and role != "settings.original_get" or role == "peer.frames")

    def line_targets(self):
        return tuple(self.lines)

    def _add(self, stage, row):
        if stage not in self.rows:
            if len(self.rows) >= STAGES:
                self.overflow = True
                return
            self.rows[stage] = deque(maxlen=HISTORY)
        values = self.rows[stage]
        self.counts[stage] = self.counts.get(stage, 0) + 1
        if len(values) == HISTORY:
            self.trimmed[stage] = self.trimmed.get(stage, 0) + 1
        self.serial += 1
        values.append({"observer_event_serial": self.serial, **row})

    def _freeze_report(self, key, stage):
        if key in self.first_faults:
            return
        if len(self.first_faults) >= FAULTS:
            self.overflow = True
            return
        # Reserve FIRST before copying: a failed copy must never become a later fault.
        reservation = {"status": "UNKNOWN_COPY_INCOMPLETE",
            "trigger_stage": stage, "observer_event_serial": self.serial}
        if self.first_faults.setdefault(key, reservation) is not reservation:
            return
        own_rows = dict(self.rows)
        source = {"status": "FROZEN_OWN_REPORT_DATA", "trigger_stage": stage,
            "observer_event_serial": self.serial, "trigger": own_rows[stage][-1],
            "rows_by_original_stage": {name: list(rows) for name, rows in own_rows.items()},
            "original_return_counts": dict(self.counts), "history_trimmed": dict(self.trimmed)}
        self.first_faults[key] = _copy_report_data(source, [STAGES * STAGES * HISTORY])

    def _fault(self, role, error):
        if len(self.faults) < FAULTS:
            self.faults.append({"role": role, "type": type(error).__name__})
        else:
            self.overflow = True

    def _flags(self):
        case = None if self.peer_case is None else self.peer_case()
        if case is None:
            return {"status": "UNKNOWN_NO_LIVE_FIXTURE_REFERENCE"}
        return {"peer_quiet": _field(case, "peer_quiet")[0],
                "peer_emitting": _field(case, "peer_emitting")[0]}

    def _selected(self, role, frame):
        local = frame.f_locals
        if role == "settings.original_get":
            key = local.get("key")
            if key is None or _field(key, "name") not in KEYS:
                return False
            caller = frame.f_back
            for _ in range(8):
                if caller is None:
                    return False
                if caller.f_code is self.prepare_code:
                    return True
                caller = caller.f_back
            return False
        if role.startswith("ingest.") or role == "store.top":
            event = local["event"]
            symbol = _field(_field(event, "top"), "symbol") if role.endswith("top") else _field(event, "symbol")
            return symbol == "BTCUSDT" and (role != "ingest.kline" or _field(event, "interval") == "1m")
        if role == "store.contract":
            return (_field(local["sym"], "symbol") == "BTCUSDT"
                    and _literal(_field(local["candle"], "timeframe")) == "1m")
        if role == "source.publication":
            return "BTCUSDT" in _field(local["invocation"], "key")
        return True

    def on_start(self, code, frame):
        role = self.codes.get(code)
        if role is None or frame is None:
            return
        try:
            if not self._selected(role, frame):
                return
            if self.mode == "system" and role != "settings.original_get":
                key = code, id(frame)
                if key in self.inflight:
                    self.reused += 1
                    self.inflight.pop(key)
                if len(self.inflight) >= INFLIGHT:
                    self.overflow = True
                else:
                    self.inflight[key] = (role, perf_counter_ns())
                local = frame.f_locals
                row = {"deadline_ns": local.get("deadline_ns"), "work_type": type(local.get("work")).__name__,
                       "work_object_id": None if local.get("work") is None else id(local["work"])}
                if role == "runtime.observe":
                    row.update(wait_ms=local.get("wait_ms"),
                        original_work_metadata=_system_work_data(local.get("work")))
                if role.startswith("effects.producer."):
                    row["original_delivery_context"] = _effect_delivery_data(local)
                if role == "retained.collect":
                    row["job"] = _job(local["self"])
                if role == "retained.worker":
                    row["job_object_id"] = id(local["self"])
                self._add(role + ".start", row)
            if role == "peer.frames":
                case = _field(_field(frame.f_locals["self"], "active"), "case")
                self.peer_case = weakref.ref(case)
        except Exception as error:
            self._fault(role + ".start", error)

    def on_line(self, code, frame, line):
        role = self.codes.get(code)
        if role is None or frame is None:
            return
        try:
            local = frame.f_locals
            if role == "market.observation" and line in (89, 112):
                self._add("market.original_refusal", {"line": line, "fixture": self._flags()})
                self._freeze_report("market.first_original_refusal", "market.original_refusal")
            elif role == "settings.prepare" and line == 146:
                self._add("settings.original_clamp", {"handoff_ms": local["handoff"],
                    "caller_deadline_ns": local["deadline_ns"]})
            elif role == "runtime.observe" and line in (504, 518):
                work = local.get("work")
                self._add("runtime.original_boundary", {"line": line, "deadline_ns": local.get("deadline"),
                    "wait_ms": local.get("wait_ms"), "job": _job(_field(local["self"], "_job")),
                    "work_object_id": None if work is None else id(work),
                    "work_await_chain": _await_chain(work),
                    "local_outcome_present": "outcome" in local,
                    "local_outcome": _outcome(local.get("outcome")),
                    "original_work_metadata": _system_work_data(work)})
                if line == 518:
                    own = self.rows["runtime.original_boundary"][-1]
                    self._freeze_report("runtime.observe:518:work:" + str(own["work_object_id"]),
                                        "runtime.original_boundary")
            elif self.mode == "system" and line in self.effect_catches.get(code, ()):
                original_error = local.get("error") or local.get("failure") or sys.exception()
                row = {"line": line, "original_error": _original_error_data(original_error),
                    "original_delivery_context": _effect_delivery_data(local)}
                self._add(role + ".original_catch", row)
                if original_error is not None:
                    self._freeze_report(role + ".first_original_error", role + ".original_catch")
            elif role == "campaign.original_audit" and line == self.audit_assert_line:
                copied = _primary_debt_data(local["debts"])
                self._add("campaign.original_debt_assert", copied)
                if copied["original_count"]:
                    self._freeze_report("campaign.first_original_nonempty_debts", "campaign.original_debt_assert")
        except Exception as error:
            self._fault(role + ".line", error)

    def on_return(self, code, frame, value):
        role = self.codes.get(code)
        if role is None or frame is None:
            return
        try:
            if not self._selected(role, frame):
                return
            local = frame.f_locals
            row = {}
            if self.mode == "system":
                span = self.inflight.pop((code, id(frame)), None)
                if span is not None:
                    row["completed_elapsed_ns"] = perf_counter_ns() - span[1]
                if role == "settings.original_get":
                    name = _field(local["key"], "name")
                    row.update(key=name, original_return=_literal(value),
                               version=_field(local["self"], "versions").get(name, 0))
                elif role in ("runtime.worker", "retained.worker", "retained.collect"):
                    row["original_return"] = _outcome(value)
                    if role == "retained.collect":
                        row.update(job=_job(local["self"]), held_local_bridge=_future(local.get("bridge")))
                elif role in ("system.writer_publish", "system.writer_body"):
                    row.update(original_return_type=type(value).__name__,
                        original_applied=_optional(value, "applied"),
                        original_work_metadata=_system_work_data(local.get("work")),
                        original_post_error_type=None if local.get("post_error") is None
                            else type(local["post_error"]).__name__)
                elif role.startswith("effects.producer."):
                    row.update(original_delivery_context=_effect_delivery_data(local),
                        original_return_type=type(value).__name__,
                        original_error=_original_error_data(_optional(value, "error")))
                elif role == "effects.query_finish":
                    row.update(original_state=_literal(_field(value, "state")),
                        original_census_fresh=_field(value, "census_fresh"),
                        original_protection_only=_field(value, "protection_only"),
                        original_reasons=_primary_terminal_reasons(_field(value, "reasons")),
                        original_remaining=_primary_debt_data(_field(value, "remaining")),
                        original_fresh_local=local.get("fresh"))
                elif role in ("effects.original_query", "effects.original_writer_read"):
                    row.update(_primary_debt_data(value))
                    row.update(original_caller_deadline_ns=local.get("deadline_ns"),
                        original_deadline_ns=local.get("deadline"), original_now_ns=local.get("now"))
                elif role == "runtime.observe":
                    row.update(return_type=type(value).__name__, job=_job(_field(local["self"], "_job")))
                elif role == "settings.prepare":
                    row.update(handoff_ms=local.get("handoff"), caller_deadline_ns=local.get("deadline_ns"))
            elif self.mode == "quality":
                if role == "global.refusal":
                    row = {"original_return": _literal(value), "selected_global": _global(local["global_now"])}
                elif role == "quality.refusal":
                    row = {"original_return": _literal(value), "current_held_globals": _root_globals(local["current"])}
                elif role == "decision.calculation":
                    row = {"before_held_globals": _root_globals(_field(value, "before"))}
                elif role == "fixture.quality_publication":
                    row = {"before_held_globals": _root_globals(local["before"]),
                           "after_held_globals": _root_globals(local["current"])}
            elif role == "peer.frames":
                due = local["due"]
                row = {"fixture": self._flags(), "original_quiet": local["quiet"],
                    "original_now_ms": local["now_ms"], "original_now_mono_ns": local["now_mono_ns"],
                    "relevant_requested_topics": [name for name in local["names"]
                        if name == "!bookTicker" or name.lower().startswith("btcusdt@")],
                    "btc_aggregate_top_next_due_ns": due.get("top:0"),
                    "top_epoch_ns": due.get("top_epoch"), "top_quiet": due.get("top_quiet"),
                    "top_resumed_ns": due.get("top_resumed"),
                    "original_wire_count": len(local["wires"]), "returned_wire_count": len(value)}
            elif role in ("ingest.top", "ingest.kline", "store.top"):
                event = local["event"]
                native = local["frame"] if role.startswith("ingest.") else local["receipt"]
                row = {"stream": _field(event, "stream"), "symbol": "BTCUSDT",
                    "received_mono_ns": _field(native, "received_mono_ns" if role.startswith("ingest.") else "mono_ns"),
                    "event_ms": _field(_field(event, "top") if role.endswith("top") else event, "event_ms")}
                if role.endswith("top"):
                    row["update_id"] = _field(_field(event, "top"), "update_id")
                if role == "store.top":
                    row.update(original_apply_result=_literal(value), source_class=_literal(local["source_class"]),
                               connection=local["connection"])
                else:
                    row["connection"] = _field(local["source"], "name")
            elif role == "store.contract":
                held = _field(local["frame"], "contract_price")
                price = None if held is None else held[0]
                row = {"held_price": None if price is None else {name: _literal(_field(price, name))
                    for name in ("event_ms", "received_mono_ns", "open_time_ms", "closed")},
                    "actual_publish_result": _literal(local.get("result")),
                    "issued_row_present": _field(local["frame"], "contract_published") is not None}
            elif role == "source.publication":
                invocation = local["invocation"]
                row = {"key": _literal(_field(invocation, "key")), "family": _literal(_field(invocation, "family")),
                    "callsite": _field(invocation, "callsite"), "original_publish_result": _literal(value)}
            else:
                return
            self._add(role + ".return", row)
            if (self.mode == "quality" and role in ("global.refusal", "quality.refusal")
                    and row.get("original_return") is not None):
                self._freeze_report("quality.first_original_refusal", role + ".return")
        except Exception as error:
            self._fault(role + ".return", error)

    def snapshot(self):
        return {"mode": self.mode,
            "status": "UNKNOWN" if self.faults or self.overflow or not self.rows else "OBSERVED_ONLY",
            "rows_by_original_stage": {key: list(rows) for key, rows in self.rows.items()},
            "original_return_counts": dict(self.counts), "history_trimmed": dict(self.trimmed),
            "first_original_faults": dict(self.first_faults),
            "observer_errors": list(self.faults), "overflow": self.overflow,
            "unreturned_spans": [{"role": item[0], "status": "UNKNOWN_UNRETURNED"} for item in self.inflight.values()],
            "unreturned_reused_frame_count": self.reused,
            "limits": {"last_snapshots_per_stage": HISTORY, "stages": STAGES, "faults": FAULTS, "inflight": INFLIGHT,
                       "first_fault_snapshots": FAULTS, "copy_cells_per_snapshot": STAGES * STAGES * HISTORY},
            "scope": "original-frame snapshots only; all future/loop fields non-atomic, no completion inferred from timeout",
            "session": "same original official pytest session; this observer starts no process or task",
            "qualification": "NONE_PASSIVE_DIAGNOSTIC"}
