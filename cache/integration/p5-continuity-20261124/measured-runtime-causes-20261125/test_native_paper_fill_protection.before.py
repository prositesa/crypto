"""Real delayed-fill protection, with bounded first-cause forwarding during repair."""

from __future__ import annotations

import asyncio
import dis
import hashlib
import json
import math
import sys
import threading
import traceback
from contextvars import ContextVar
from dataclasses import dataclass, field
from decimal import Decimal
from threading import Lock, get_ident
from time import perf_counter_ns, thread_time_ns
from typing import TYPE_CHECKING, Any, NamedTuple, Protocol, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_native_paper_market_delivery as delivery
from trader.adapters.paper.venue import PaperVenue
from trader.execution import protection as protection_module
from trader.execution.guard import Guard
from trader.risk import durable_state as durable_state_module
from trader.risk import native_paper as native_module
from trader.risk import replay_scope as replay_scope_module
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import prepare_native_paper_system
from trader.store.repos import paper as paper_repository_module
from trader.store.repos import paper_risk as risk_repository_module
from trader.store.repos.events import read_events
from trader.store.repos.paper_risk import PaperRiskEvent, PaperRiskRepository
from trader.store.writer_thread import WriterThread
from trader.sys.service import paper_financial_source as financial_source_module
from trader.sys.service import paper_plans as plans_module
from trader.sys.service import paper_protection as protection_service_module
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as source_module
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.retained_job import RetainedJob
from trader_domain import exec_plan as plan_module
from trader_domain import risk_replay as risk_replay_module
from trader_domain.canonical_json import loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_plan import ProtectionPlan, plan_protection
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_money import LiquidationStatus
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import AlgoRequest, OrderRequest

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator
    from types import MethodType

    from tests.unit.service.test_native_paper_initial_state import InitialInputs
    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        NativePaperWork,
        PaperSystemCalculation,
        _NativePaperSystemInput,
    )
    from trader.risk.paper_config import NativePaperConfigurationWork
    from trader.store.connection import ReaderConnection, WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper_protection import PaperProtectionOrigin
    from trader.store.repos.paper_risk import PaperRiskPublication, _PaperMachineState
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperEngineRecord, PaperSaved
    from trader_domain.risk_inputs import NativePaperSourceV2
    from trader_domain.venue_models import VenuePosition, VenueScope

initial_inputs = delivery.initial_inputs
crossing_peer = delivery.crossing_peer
__all__ = ["crossing_peer", "initial_inputs"]


if TYPE_CHECKING:
    from types import CodeType, FrameType


type _PlanProbeTarget = tuple[CodeType, str, tuple[str, ...]]


type _PlanProbeScalar = bool | int | float | str | Decimal | None


type _PlanProbePosition = tuple[str, int | None, int | None, int | None, int | None]


type _PlanProbeRow = tuple[int, int, int, dict[str, _PlanProbeScalar], tuple[str, ...]]


_PLAN_PROBE_SCALARS = (type(None), bool, int, float, str, Decimal)


_PLAN_PROBE_ERRORS = (
    AttributeError,
    LookupError,
    TypeError,
    ValueError,
    RuntimeError,
    OSError,
    MemoryError,
    ArithmeticError,
)


_PLAN_PROBE_ABSENT = object()


class _PlanReturnProbe:
    """Three local PY_RETURN subscriptions with bounded passive scalar capture."""

    def __init__(self, targets: tuple[_PlanProbeTarget, ...]) -> None:
        self.repository: object | None = None
        self._targets = targets
        self._monitor: Any = None
        self._tool_id: int | None = None
        self._reserved_id: int | None = None
        self._index: dict[CodeType, int] = {}
        self._positions: list[dict[int, _PlanProbePosition]] = [{}, {}, {}]
        self._rows: list[_PlanProbeRow] = []
        self._success_returns = [0, 0, 0]
        self._none_returns = [0, 0, 0]
        self._scope_skips = [0, 0, 0]
        self._callbacks = 0
        self._post_disable_callbacks = 0
        self._observed_drops = 0
        self._callback_faults = 0
        self._registration_faults = 0
        self._disable_faults = 0
        self._cleanup_faults = 0
        self._timer_faults = 0
        self._callback_body_ns = 0
        self._callback_body_max_ns = 0
        self._disabled = False
        self._disable_reason: str | None = None
        self._availability = "NOT_STARTED"
        self._cleanup = "NOT_REQUIRED"
        self._configuration_known = False
        self._attempted = False
        try:
            if len(targets) != 3:
                self._availability = "UNKNOWN_TARGET_CONFIGURATION"
                return
            for index, (code, _label, _names) in enumerate(targets):
                self._index[code] = index
                for instruction in dis.get_instructions(code, show_caches=True):
                    position = instruction.positions
                    self._positions[index][instruction.offset] = (
                        instruction.opname,
                        None if position is None else position.lineno,
                        None if position is None else position.end_lineno,
                        None if position is None else position.col_offset,
                        None if position is None else position.end_col_offset,
                    )
            self._configuration_known = len(self._index) == 3
            if not self._configuration_known:
                self._availability = "UNKNOWN_DUPLICATE_TARGET"
        except _PLAN_PROBE_ERRORS:
            self._registration_faults += 1
            self._availability = "UNKNOWN_DISASSEMBLY"

    def start(self) -> bool:
        """Reserve one free monitoring ID; failure leaves diagnostics UNKNOWN."""
        if self._attempted:
            return False
        self._attempted = True
        if not self._configuration_known:
            return False
        try:
            self._monitor = getattr(sys, "monitoring", None)
            if self._monitor is None:
                self._availability = "UNKNOWN_MONITORING_UNAVAILABLE"
                return False
            if not self._reserve_id():
                self._availability = "UNKNOWN_NO_FREE_TOOL_ID"
                return False
            self._cleanup = "PENDING"
            self._monitor.register_callback(
                self._tool_id, self._monitor.events.PY_RETURN, self._callback
            )
            for code, _label, _names in self._targets:
                if self._disabled:
                    break
                self._monitor.set_local_events(self._tool_id, code, self._monitor.events.PY_RETURN)
            if self._disabled:
                # A concurrent return can exhaust the budget while registration finishes.
                self._disable_local("REGISTRATION_BUDGET", retry=True)
        except Exception:  # noqa: BLE001 -- This block calls only the optional diagnostic registration API.
            self._registration_faults += 1
            self._availability = "UNKNOWN_REGISTRATION"
            self.stop()
            return False
        else:
            self._availability = "ACTIVE"
            return True

    def _reserve_id(self) -> bool:
        for candidate in range(6):
            if self._monitor.get_tool(candidate) is not None:
                continue
            try:
                self._monitor.use_tool_id(candidate, "p5-plan-return-probe")
            except ValueError:
                # Another actual tool may reserve the previously free ID first.
                continue
            self._tool_id = self._reserved_id = candidate
            return True
        return False

    def _disable_local(self, reason: str, *, retry: bool = False) -> None:
        if self._disabled and not retry:
            return
        self._disabled = True
        if self._disable_reason is None:
            self._disable_reason = reason
        tool_id = self._tool_id
        if tool_id is None:
            return
        for code, _label, _names in self._targets:
            try:
                self._monitor.set_local_events(tool_id, code, 0)
            except _PLAN_PROBE_ERRORS:
                self._disable_faults += 1

    def _callback(self, code: CodeType, offset: int, retval: object) -> None:
        # PY_RETURN frame-stack behavior is documented by CPython's frame_stack test.
        frame: FrameType | None = None
        started: int | None = None
        try:
            if self._disabled:
                self._post_disable_callbacks += 1
                self._observed_drops += 1
                return
            self._callbacks += 1
            try:
                started = perf_counter_ns()
            except _PLAN_PROBE_ERRORS:
                self._timer_faults += 1
            index = self._index.get(code)
            if index is None:
                self._observed_drops += 1
                return
            frame = sys._getframe(1)
            self._capture_return(index, offset, frame, retval)
        except _PLAN_PROBE_ERRORS:
            # Only this instrumentation's reads/cache/counters can raise here.
            self._callback_faults += 1
        finally:
            frame = None
            if self._callbacks >= 24 or len(self._rows) >= 12:
                reason = "CALLBACK_BUDGET" if self._callbacks >= 24 else "NONE_ROW_BUDGET"
                self._disable_local(reason)
            if started is not None:
                try:
                    elapsed = perf_counter_ns() - started
                    self._callback_body_ns += elapsed
                    self._callback_body_max_ns = max(self._callback_body_max_ns, elapsed)
                except _PLAN_PROBE_ERRORS:
                    self._timer_faults += 1

    def _capture_return(self, index: int, offset: int, frame: FrameType, retval: object) -> None:
        local_values = frame.f_locals
        owner = local_values.get("owner", _PLAN_PROBE_ABSENT)
        if self.repository is None or owner is _PLAN_PROBE_ABSENT:
            self._scope_skips[index] += 1
            return
        try:
            # The three actual owners retain repository as a plain slots field.
            same_repository = owner.repository is self.repository
        except AttributeError:
            self._scope_skips[index] += 1
            return
        if not same_repository:
            self._scope_skips[index] += 1
            return
        if retval is not None:
            self._success_returns[index] += 1
            return
        self._none_returns[index] += 1
        if len(self._rows) >= 12:
            self._observed_drops += 1
            return
        scalars: dict[str, _PlanProbeScalar] = {}
        unknown: list[str] = []
        for name in self._targets[index][2]:
            value = local_values.get(name, _PLAN_PROBE_ABSENT)
            if type(value) in _PLAN_PROBE_SCALARS:
                scalars[name] = value
            else:
                unknown.append(name)
        self._rows.append((index, offset, frame.f_lineno, scalars, tuple(unknown)))

    def stop(self) -> None:
        """Clear only this reserved ID, preserving any original source exception."""
        tool_id = self._tool_id
        if tool_id is None:
            return
        self._disable_local("STOP", retry=True)
        try:
            self._monitor.register_callback(tool_id, self._monitor.events.PY_RETURN, None)
        except Exception:  # noqa: BLE001 -- Only our monitoring callback unregister call can fail here.
            self._cleanup_faults += 1
        try:
            # CPython3.14 free_tool_id first clears this ID's callbacks/local events.
            self._monitor.free_tool_id(tool_id)
        except Exception:  # noqa: BLE001 -- Only our diagnostic tool-ID release call can fail here.
            self._cleanup_faults += 1
            self._cleanup = "UNKNOWN_FREE_TOOL_ID"
        else:
            self._tool_id = None
            self._cleanup = "OWNED_ID_FREED_AND_CLEARED"
            if self._availability == "ACTIVE":
                self._availability = "STOPPED"

    @staticmethod
    def _json_scalar(value: _PlanProbeScalar) -> object:
        if type(value) is Decimal:
            text = str(value)
            if len(text) > 512:
                return {"state": "TRUNCATED_DECIMAL", "prefix": text[:512], "characters": len(text)}
            return text
        if type(value) is float and not math.isfinite(value):
            return {"state": "UNKNOWN_NONFINITE_FLOAT", "observed_text": str(value)}
        if type(value) is str and len(value) > 512:
            return {"state": "TRUNCATED_SCALAR", "prefix": value[:512], "characters": len(value)}
        return value

    def report(self) -> dict[str, object]:
        """Decompose only after the horizon; no source object appears in output."""
        try:
            rows: list[dict[str, object]] = []
            for index, offset, line, scalars, unknown in self._rows:
                position = self._positions[index].get(offset)
                values = {name: self._json_scalar(value) for name, value in scalars.items()}
                values.update({name: {"state": "UNKNOWN_ABSENT_OR_COMPOUND"} for name in unknown})
                rows.append(
                    {
                        "target": self._targets[index][1],
                        "instruction_offset": offset,
                        "actual_frame_line": line,
                        "cached_instruction_position": position,
                        "locals": values,
                        "compound_guard_terms": "UNKNOWN_NOT_EVALUATED",
                    }
                )
            return {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "availability": self._availability,
                "repository_bound": self.repository is not None,
                "reserved_tool_id": self._reserved_id,
                "target_labels": [
                    self._targets[index][1] if index < len(self._targets) else "UNKNOWN"
                    for index in range(3)
                ],
                "cleanup": self._cleanup,
                "events": "THREE_LOCAL_PY_RETURN_ONLY",
                "callbacks_observed_before_disable": self._callbacks,
                "none_rows": rows,
                "success_returns": list(self._success_returns),
                "none_returns": list(self._none_returns),
                "scope_skips": list(self._scope_skips),
                "observed_drops": self._observed_drops,
                "post_disable_callbacks_observed": self._post_disable_callbacks,
                "future_returns_after_disable": "UNKNOWN_NOT_OBSERVED",
                "disable_reason": self._disable_reason,
                "callback_faults": self._callback_faults,
                "registration_faults": self._registration_faults,
                "disable_faults": self._disable_faults,
                "cleanup_faults": self._cleanup_faults,
                "timer_faults": self._timer_faults,
                "callback_body_perf_counter_ns": self._callback_body_ns,
                "callback_body_max_perf_counter_ns": self._callback_body_max_ns,
                "caveats": [
                    "Non-None success counters do not imply business approval or authority.",
                    "Offsets locate actual returns; absent and compound terms remain UNKNOWN.",
                    "Missing, dropped or disabled observations do not prove absent returns.",
                    "Callback-body timing excludes VM dispatch and isolated business cost.",
                    "Only whitelisted exact scalars are retained; no frame/owner/DTO is retained.",
                    "Report runs after the horizon; functional clocks remain untouched.",
                ],
            }
        except _PLAN_PROBE_ERRORS:
            return {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "availability": "UNKNOWN_REPORT_FAULT",
                "callback_faults": self._callback_faults,
                "cleanup": self._cleanup,
                "future_returns_after_disable": "UNKNOWN_NOT_OBSERVED",
            }


def _error(error: BaseException) -> dict[str, object]:
    return {
        "type": type(error).__name__,
        "message": str(error),
        "trace": [
            {"path": frame.filename, "line": frame.lineno, "name": frame.name}
            for frame in traceback.extract_tb(error.__traceback__)[-10:]
        ],
    }


def _scope_facts(scope: VenueScope) -> dict[str, str]:
    return {
        "book": scope.book.value,
        "venue_id": scope.venue_id.value,
        "segment": scope.segment.value,
    }


def _engine_facts(engine: PaperEngineRecord) -> dict[str, Any]:
    frame = engine.frame
    return {
        "scope": _scope_facts(engine.profile.capabilities.scope),
        "key": {"segment": engine.profile.key.segment.value, "symbol": engine.profile.key.symbol},
        "profile": engine.profile.model_dump(mode="json"),
        "wallet": str(engine.wallet),
        "collateral": str(engine.collateral),
        "leverage": engine.leverage,
        "quantity": str(engine.quantity),
        "entry_price": None if engine.entry_price is None else str(engine.entry_price),
        "frame": None
        if frame is None
        else {
            "sequence": frame.sequence,
            "utc_ns": frame.utc_ns,
            "mark_price": str(frame.mark_price),
            "contract_price": str(frame.contract_price),
            "bids": [[str(level.price), str(level.quantity)] for level in frame.bids],
            "asks": [[str(level.price), str(level.quantity)] for level in frame.asks],
        },
        "captured_utc_ns": engine.captured_utc_ns,
        "last_time_ns": engine.last_time_ns,
        "book_update_id": engine.book_update_id,
        "mark_event_ms": engine.mark_event_ms,
        "contract_event_ms": engine.contract_event_ms,
    }


def _saved_engine_basis(
    origin: PaperProtectionOrigin, position: VenuePosition | None
) -> dict[str, Any]:
    saved = origin.saved
    engines = saved.transition.state.engines
    matches = (
        []
        if position is None
        else [
            engine
            for engine in engines
            if engine.profile.key == position.key
            and engine.profile.capabilities.scope == position.scope
        ]
    )
    agreement: dict[str, bool] = {}
    reason = "MISSING_PLAN_POSITION" if position is None else "MISSING_OR_AMBIGUOUS_SAVED_ENGINE"
    if position is not None and len(matches) == 1:
        engine = matches[0]
        agreement = {
            "quantity": engine.quantity == position.signed_quantity,
            "entry_price": engine.entry_price == position.entry_price,
            "family": engine.profile.family == position.family,
            "leverage": engine.leverage == position.leverage,
            "mark_price": engine.frame is not None
            and engine.frame.mark_price == position.mark_price,
        }
        if engine.quantity == 0:
            reason = "FLAT"
        elif engine.entry_price is None or engine.frame is None:
            reason = "MISSING_ENTRY_OR_FRAME"
        elif not all(agreement.values()):
            reason = "POSITION_MISMATCH"
        else:
            reason = "MATCHED_NONFLAT_SAVED_FACTS_PENDING_CLASSIFICATION"
    return {
        "saved_event_id": saved.event_id,
        "saved_sequence": saved.sequence,
        "saved_audit_sequence": saved.audit_sequence,
        "operation": saved.transition.operation,
        "operation_id": saved.transition.operation_id,
        "transition_utc_ns": saved.transition.utc_ns,
        "scope": _scope_facts(saved.transition.state.scope),
        "calibration": saved.transition.state.calibration,
        "position": None if position is None else position.model_dump(mode="json"),
        "matching_engines": len(matches),
        "agreement": agreement,
        "basis": reason,
        "liquidation_status": "UNKNOWN",
        "engines": [_engine_facts(engine) for engine in engines],
    }


_DECODE_LABELS = (
    "replay_scope._job_decode",
    "domain.decode_decision_context",
    "domain._decode_decision_context_full",
)


class _DecodeSample(NamedTuple):
    scope_id: int
    label: str
    raw: bytes
    wall_ns: int
    thread_cpu_ns: int
    error_type: str | None
    expected_context_hash: str | None
    release_sha256: str | None
    expected_record_bytes: bytes | None


class _DeferredDecodeSamples:
    """Keep at most32 original-byte records TOTAL for this helper's lifetime."""

    LIMIT = 32

    def __init__(self) -> None:
        self._samples: list[_DecodeSample] = []
        self._accepted = 0
        self._dropped = 0

    def add(  # noqa: PLR0913 -- Retain the three original anchors without constructing/reencoding DATA.
        self,
        label: str,
        raw: bytes,
        wall_ns: int,
        thread_cpu_ns: int,
        *,
        scope_id: int,
        error_type: str | None = None,
        expected_context_hash: str | None = None,
        release_sha256: str | None = None,
        expected_record_bytes: bytes | None = None,
    ) -> None:
        # Static label/elapsed scalars and immutable byte references only. No body work.
        if self._accepted >= self.LIMIT:
            self._dropped += 1
            return
        self._samples.append(
            _DecodeSample(
                scope_id,
                label,
                raw,
                wall_ns,
                thread_cpu_ns,
                error_type,
                expected_context_hash,
                release_sha256,
                expected_record_bytes,
            )
        )
        self._accepted += 1

    @staticmethod
    def _stats(samples: tuple[_DecodeSample, ...], indices: list[int]) -> dict[str, object]:
        labels = {
            label: {
                "count": 0,
                "wall_ns_sum": 0,
                "wall_ns_max": 0,
                "thread_cpu_ns_sum": 0,
                "thread_cpu_ns_max": 0,
                "error_count": 0,
            }
            for label in _DECODE_LABELS
        }
        unknown_labels = 0
        for index in indices:
            sample = samples[index]
            values = labels.get(sample.label)
            if values is None:
                unknown_labels += 1
                continue
            values["count"] += 1
            values["wall_ns_sum"] += sample.wall_ns
            values["wall_ns_max"] = max(values["wall_ns_max"], sample.wall_ns)
            values["thread_cpu_ns_sum"] += sample.thread_cpu_ns
            values["thread_cpu_ns_max"] = max(values["thread_cpu_ns_max"], sample.thread_cpu_ns)
            values["error_count"] += int(sample.error_type is not None)
        return {"count": len(indices), "by_label": labels, "unknown_label_count": unknown_labels}

    def report(self, clear: bool = True) -> dict[str, object]:
        """Group only after the horizon; by default release all retained byte refs."""
        samples = tuple(self._samples)
        try:
            data_keys: list[tuple[int, bytes]] = []
            data_members: list[list[int]] = []
            anchor_keys: list[tuple[int, str, str, bytes]] = []
            anchor_members: list[list[int]] = []
            data_ids: list[int] = []
            anchor_ids: list[int | None] = []
            for index, sample in enumerate(samples):
                data_key = (sample.scope_id, sample.raw)
                data_id = next((i for i, key in enumerate(data_keys) if key == data_key), None)
                if data_id is None:
                    data_id = len(data_keys)
                    data_keys.append(data_key)
                    data_members.append([])
                data_members[data_id].append(index)
                data_ids.append(data_id)
                context_hash = sample.expected_context_hash
                release_hash = sample.release_sha256
                expected = sample.expected_record_bytes
                if context_hash is None or release_hash is None or expected is None:
                    anchor_ids.append(None)
                    continue
                anchor_key = (sample.scope_id, context_hash, release_hash, expected)
                anchor_id = next(
                    (i for i, key in enumerate(anchor_keys) if key == anchor_key), None
                )
                if anchor_id is None:
                    anchor_id = len(anchor_keys)
                    anchor_keys.append(anchor_key)
                    anchor_members.append([])
                anchor_members[anchor_id].append(index)
                anchor_ids.append(anchor_id)
            data_groups = [
                {
                    "data_group": index,
                    "scope_id": scope_id,
                    "bytes_length": len(raw),
                    "bytes_sha256": hashlib.sha256(raw).hexdigest(),
                    "known_anchor_groups": sorted(
                        {
                            anchor_id
                            for i in data_members[index]
                            if (anchor_id := anchor_ids[i]) is not None
                        }
                    ),
                    "unknown_anchor_count": sum(anchor_ids[i] is None for i in data_members[index]),
                    **self._stats(samples, data_members[index]),
                }
                for index, (scope_id, raw) in enumerate(data_keys)
            ]
            anchor_groups = [
                {
                    "anchor_group": index,
                    "scope_id": scope_id,
                    "expected_context_hash": context_hash[:128],
                    "release_sha256": release_hash[:128],
                    "anchor_text_truncated": len(context_hash) > 128 or len(release_hash) > 128,
                    "expected_record_bytes_length": len(expected),
                    "expected_record_bytes_sha256": hashlib.sha256(expected).hexdigest(),
                    "data_groups": sorted({data_ids[i] for i in anchor_members[index]}),
                    **self._stats(samples, anchor_members[index]),
                }
                for index, (scope_id, context_hash, release_hash, expected) in enumerate(
                    anchor_keys
                )
            ]
            return {
                "scope": "DIAGNOSTIC_NOT_QUALIFYING",
                "capture_limit_total": self.LIMIT,
                "accepted_total": self._accepted,
                "records_in_report": len(samples),
                "dropped_total": self._dropped,
                "coverage_after_cap": "UNKNOWN_NOT_OBSERVED",
                "byte_refs_cleared_after_report": clear,
                "data_groups": data_groups,
                "anchor_groups": anchor_groups,
                "unknown_anchor_count": sum(group is None for group in anchor_ids),
                "samples": [
                    {
                        "sample": index,
                        "scope_id": sample.scope_id,
                        "label": sample.label[:128],
                        "data_group": data_ids[index],
                        "anchor_group": "UNKNOWN"
                        if anchor_ids[index] is None
                        else anchor_ids[index],
                        "wall_ns": sample.wall_ns,
                        "thread_cpu_ns": sample.thread_cpu_ns,
                        "error_type": None
                        if sample.error_type is None
                        else sample.error_type[:128],
                    }
                    for index, sample in enumerate(samples)
                ],
                "caveats": [
                    "Actual byte equality groups are per physical job/direct-operation scope.",
                    "Data equality and complete anchor equality are separate grouping axes.",
                    "Missing anchors remain UNKNOWN; missing values prove no anchor equality.",
                    "Nested wall/thread CPU spans are nonadditive across the three labels.",
                    "OVERHEAD_NOT_ISOLATED: observed span costs include wrappers and nested calls.",
                    "Full-decode counts show calls, not cache authority or business success.",
                    "No raw financial body is included; digests are computed only during report.",
                ],
            }
        finally:
            if clear:
                self._samples.clear()


type _StepJSON = bool | int | str | list[_StepJSON] | dict[str, _StepJSON] | None

_STEP_SAMPLE_LIMIT = 24
_STEP_SCOPE_LIMIT = 5
_STEP_LABELS = (
    "decision.prepare",
    "paper_step.encode",
    "paper_step.decode",
    "paper_step.decode_full",
    "financial_step.decode",
    "financial_step.prepare",
)
_STEP_PHASES = ("RETAINED", "WRITER")
_STEP_DECODE_LABELS = (
    "paper_step.decode",
    "paper_step.decode_full",
    "financial_step.decode",
)


@dataclass(slots=True)
class _StepSample:
    label: str
    execution_phase: str
    wall_ns: int
    cpu_ns: int
    raw: bytes | None
    returned: object
    step: object
    error_type: str | None


@dataclass(slots=True)
class _StepScope:
    samples: list[_StepSample] = field(default_factory=list)
    dropped: int = 0


@dataclass(slots=True)
class _StepByteGroup:
    raw: bytes
    samples: list[_StepSample] = field(default_factory=list)


def _step_timing(samples: list[_StepSample]) -> dict[str, _StepJSON]:
    errors: dict[str, _StepJSON] = {}
    for sample in samples:
        if sample.error_type is not None:
            previous = errors.get(sample.error_type, 0)
            errors[sample.error_type] = (previous if isinstance(previous, int) else 0) + 1
    return {
        "calls": len(samples),
        "wall_ns_inclusive": sum(sample.wall_ns for sample in samples),
        "thread_cpu_ns_inclusive": sum(sample.cpu_ns for sample in samples),
        "errors": errors,
    }


def _step_phase_timings(samples: list[_StepSample]) -> dict[str, _StepJSON]:
    phases: dict[str, _StepJSON] = {}
    for phase in _STEP_PHASES:
        phase_samples = [sample for sample in samples if sample.execution_phase == phase]
        labels: dict[str, _StepJSON] = {}
        for label in _STEP_LABELS:
            selected = [sample for sample in phase_samples if sample.label == label]
            if selected:
                labels[label] = _step_timing(selected)
        phases[phase] = {"timing": _step_timing(phase_samples), "labels": labels}
    return phases


def _step_sample_bytes(sample: _StepSample, samples: list[_StepSample]) -> tuple[bytes | None, str]:
    if sample.raw is not None:
        return sample.raw, "RAW_ARGUMENT"
    if sample.label == "paper_step.encode" and isinstance(sample.returned, bytes):
        return sample.returned, "ENCODE_RETURN"
    if sample.step is None:
        return None, "UNKNOWN"
    matched: bytes | None = None
    for decoded in samples:
        if (
            decoded.label != "financial_step.decode"
            or decoded.returned is None
            or decoded.returned is not sample.step
            or decoded.raw is None
        ):
            continue
        # The FinancialStep preparation consumes the INNER decode, whose exact
        # bytes are separate from the outer PAPER envelope's encoding.
        # Identity links diagnostic returns only, after the horizon; no grant.
        if matched is None:
            matched = decoded.raw
        elif matched != decoded.raw:
            return None, "UNKNOWN_AMBIGUOUS_DECODE_BYTES"
    if matched is None:
        return None, "UNKNOWN"
    return matched, "DECODE_RETURN_REFERENCE"


class _StepReconstructionSamples:
    """At most five scopes and 24 original-reference samples per scope.

    The caller supplies actual scope serials and timing values.  add() neither
    inspects objects nor compares/hashes/decodes bodies.  report() must be called
    only after the measured horizon; it always drops all held references.
    """

    def __init__(self) -> None:
        self._scopes: dict[int, _StepScope] = {}
        self._seen = 0
        self._scope_limit_drops = 0
        self._sample_limit_drops = 0
        self._metadata_drops = 0
        self._after_report_drops = 0
        self._reported = False
        self._label_drops = dict.fromkeys(_STEP_LABELS, 0)

    def add(  # noqa: PLR0913 -- Retain original byte/object references without rebuilding DATA.
        self,
        label: str,
        scope_id: int,
        execution_phase: str,
        wall_ns: int,
        cpu_ns: int,
        *,
        raw: bytes | None = None,
        returned: object = None,
        step: object = None,
        error_type: str | None = None,
    ) -> None:
        self._seen += 1
        if self._reported:
            self._after_report_drops += 1
            return
        # These are observer routing labels, not product or DATA validation.
        if label not in _STEP_LABELS or execution_phase not in _STEP_PHASES:
            self._metadata_drops += 1
            return
        scope = self._scopes.get(scope_id)
        if scope is None:
            if len(self._scopes) >= _STEP_SCOPE_LIMIT:
                self._scope_limit_drops += 1
                self._label_drops[label] += 1
                return
            scope = _StepScope()
            self._scopes[scope_id] = scope
        if len(scope.samples) >= _STEP_SAMPLE_LIMIT:
            scope.dropped += 1
            self._sample_limit_drops += 1
            self._label_drops[label] += 1
            return
        scope.samples.append(
            _StepSample(label, execution_phase, wall_ns, cpu_ns, raw, returned, step, error_type)
        )

    def report(self) -> dict[str, _StepJSON]:
        """Group exact bytes per scope across phases, then discard references."""
        try:
            scopes: list[_StepJSON] = []
            for scope_id, scope in self._scopes.items():
                groups: list[_StepByteGroup] = []
                unknown: list[_StepSample] = []
                associations: dict[str, _StepJSON] = {}
                for sample in scope.samples:
                    raw, association = _step_sample_bytes(sample, scope.samples)
                    previous = associations.get(association, 0)
                    associations[association] = (previous if isinstance(previous, int) else 0) + 1
                    if raw is None:
                        unknown.append(sample)
                        continue
                    group = next((group for group in groups if group.raw == raw), None)
                    if group is None:
                        group = _StepByteGroup(raw)
                        groups.append(group)
                    group.samples.append(sample)
                byte_groups: list[_StepJSON] = []
                for group_index, group in enumerate(groups, 1):
                    byte_groups.append(
                        {
                            "group": group_index,
                            "bytes": len(group.raw),
                            "sha256": hashlib.sha256(group.raw).hexdigest(),
                            "phases": _step_phase_timings(group.samples),
                        }
                    )
                scopes.append(
                    {
                        "scope_id": scope_id,
                        "retained_samples": len(scope.samples),
                        "sample_limit_drops": scope.dropped,
                        "associations": associations,
                        "byte_groups": byte_groups,
                        "unknown_association_phases": _step_phase_timings(unknown),
                        "all_samples_phases": _step_phase_timings(scope.samples),
                    }
                )
            label_drops: dict[str, _StepJSON] = dict(self._label_drops)
            return {
                "schema": "step-reconstruction-diagnostic-v1",
                "scope_limit": _STEP_SCOPE_LIMIT,
                "samples_per_scope_limit": _STEP_SAMPLE_LIMIT,
                "samples_seen": self._seen,
                "scopes_retained": len(self._scopes),
                "scope_limit_dropped_calls": self._scope_limit_drops,
                "sample_limit_dropped_calls": self._sample_limit_drops,
                "metadata_dropped_calls": self._metadata_drops,
                "after_report_dropped_calls": self._after_report_drops,
                "dropped_calls_by_label": label_drops,
                "scopes": scopes,
                "references_cleared_on_exit": True,
                "timings": "INCLUSIVE_NONADDITIVE_NESTED_SPANS",
                "observer_overhead": "NOT_ISOLATED",
                "missing_or_ambiguous_reference_association": "UNKNOWN",
                "identity_association": "DIAGNOSTIC_ONLY_NO_AUTHORITY",
                "raw_bodies_in_report": False,
            }
        finally:
            self.clear()

    def clear(self) -> None:
        self._reported = True
        for scope in self._scopes.values():
            scope.samples.clear()
        self._scopes.clear()


def _failure_budget_facts(error: BaseException, job: Any) -> dict[str, Any]:
    """Retain only existing scalar wait locals and actual post-revocation flags."""
    frames = []
    work = None
    trace = error.__traceback__
    while trace is not None:
        local = trace.tb_frame.f_locals
        if "now" in local and "captured" in local and "system" in local:
            frames.append(
                {
                    "kind": "system_commit",
                    "now_ns": local["now"],
                    "captured_deadline_ns": local["captured"].deadline_ns,
                }
            )
        if "deadline" in local and "wait_ms" in local and "work" in local:
            frames.append(
                {
                    "kind": "runtime_wait",
                    "deadline_ns": local["deadline"],
                    "wait_ms": local["wait_ms"],
                }
            )
            work = local["work"]
        trace = trace.tb_next
    native = None if job is None else job._native
    return {
        "scalar_frames": frames,
        "flags_observed_at": "place_exception_after_runtime_revocation",
        "native_present": native is not None,
        "native_running": None if native is None else native.running(),
        "native_done": None if native is None else native.done(),
        "pending": None if job is None else job.pending,
        "uncollected": None if job is None else job.uncollected,
        "physical_receipt_present": None if work is None else work._physical_commit is not None,
    }


def _uncapped_budget_interval(
    calls: dict[str, dict[str, float | int]], first: str, second: str, wait_ms: int
) -> float | None:
    before, after = calls.get(first), calls.get(second)
    if before is None or after is None or before["deadline_ns"] != after["deadline_ns"]:
        return None
    cap_s = wait_ms / 1000
    initial, final = before["remaining_s"], after["remaining_s"]
    if initial >= cap_s or final >= cap_s or final > initial:
        return None
    return (initial - final) * 1000


def _new_cost_aggregates() -> dict[str, Any]:
    return {
        "semantics": "HIERARCHICAL_INCLUSIVE_NONADDITIVE",
        "clock_role": "DIAGNOSTIC_ONLY_NOT_CONTROL",
        "diagnostic_overhead": "NOT_ISOLATED",
        "verify_sample_caps": {"journal_verify": 16, "each_direct_child": 64},
        "verify_sample_drops": dict.fromkeys(
            (
                "journal_verify",
                "journal_verify.from_bytes",
                "journal_verify.economic",
                "journal_verify.next_machine",
                "journal_verify.advance_risk",
            ),
            0,
        ),
        "late_physical_body_may_outlive_call": True,
        "pure_executor_queue_ns": "UNKNOWN",
        "json_cpu_ns": "UNMEASURED",
        "inline_writer_calls_unmeasured": 0,
        "spans": {
            name: {
                "started": 0,
                "completed": 0,
                "exceptions": 0,
                "wall_ns_inclusive": 0,
                "thread_cpu_ns_inclusive": None if name == "writer_admission_queue_prelude" else 0,
                "max_wall_ns_inclusive": 0,
            }
            for name in (
                "retained_worker",
                "writer_call",
                "writer_admission_queue_prelude",
                "writer_operation",
                "repository_sync",
                "repository_sync.read_events",
                "repository_consume",
                "journal_capture_source",
                "journal_publish_pending",
                "prepare_native_paper_system",
                "journal_verify",
                "journal_verify.from_bytes",
                "journal_verify.economic",
                "journal_verify.next_machine",
                "journal_verify.advance_risk",
            )
        },
    }


def _begin_cost(row: dict[str, Any], name: str) -> tuple[int, int]:
    row["performance"]["spans"][name]["started"] += 1
    return perf_counter_ns(), thread_time_ns()


def _finish_cost(row: dict[str, Any], name: str, started: tuple[int, int], *, failed: bool) -> None:
    wall_ns, cpu_ns = perf_counter_ns() - started[0], thread_time_ns() - started[1]
    span = row["performance"]["spans"][name]
    span["completed"] += 1
    span["exceptions"] += int(failed)
    span["wall_ns_inclusive"] += wall_ns
    span["thread_cpu_ns_inclusive"] += cpu_ns
    span["max_wall_ns_inclusive"] = max(span["max_wall_ns_inclusive"], wall_ns)


def _cost_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    cost = row["performance"]
    return {
        **{name: value for name, value in cost.items() if name != "spans"},
        "spans": {name: span.copy() for name, span in cost["spans"].items()},
        "verify_sample_drops": cost["verify_sample_drops"].copy(),
    }


def _retained_budget_report(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    report = []
    for job in jobs:
        row = {name: value for name, value in job.items() if not name.startswith("_")}
        work = job.get("_work")
        if work is not None:
            row["work_kind"] = work._kind.value
            captured = work._capture.system
            if captured is not None:
                row["system_phase"] = captured.phase.value
                row["dispatch_key"] = repr(captured.record.key)
                row["captured_deadline_ns"] = captured.deadline_ns
                row["origin_json_characters"] = len(captured.origin_json)
        row["retained_queue_ms"] = _uncapped_budget_interval(
            row["calls"], "start", "worker", row["wait_ms"]
        )
        row["caller_start_to_collect_ms"] = _uncapped_budget_interval(
            row["calls"], "start", "collect", row["wait_ms"]
        )
        row["pure_json_cpu_time"] = "UNMEASURED"
        row["performance"] = _cost_snapshot(job)
        errors = job.get("_errors", {})
        row["original_seconds_errors"] = {role: _error(error) for role, error in errors.items()}
        report.append(row)
    return report


def _partial_budget_snapshot(
    row: dict[str, Any], event_overflow: int, reason: str
) -> dict[str, Any]:
    """Copy bounded recorded scalars only; concurrent worker updates remain partial."""
    jobs = []
    for job in row["_budget_jobs"][:4]:
        calls = job["calls"].copy()
        association = None
        if reason in {
            "first_place_functional_watchdog",
            "original_place_exception",
            "initial_settings_exception",
        }:
            work = job.get("_work")
            captured = None if work is None else getattr(work, "_capture", None)
            system = None if captured is None else getattr(captured, "system", None)
            kind = None if work is None else getattr(work, "_kind", None)
            association = {
                "observation_boundary": reason,
                "work_argument_present": job["work_argument_present"],
                "work_type": None if work is None else type(work).__name__,
                "work_kind": None if kind is None else kind.value,
                "system_phase": None if system is None else system.phase.value,
                "dispatch_purpose": None if system is None else system.record.key.purpose.value,
                "captured_deadline_ns": None if system is None else system.deadline_ns,
                "origin_json_characters": None if system is None else len(system.origin_json),
            }
        jobs.append(
            {
                "wait_ms": job["wait_ms"],
                "phase": job.get("last_phase", "UNKNOWN"),
                "calls": {
                    role: calls[role].copy()
                    for role in ("start", "worker", "collect")
                    if role in calls
                },
                "repeated_calls": job["repeated_calls"].copy(),
                "original_seconds_error_roles": list(job.get("_errors", {}).copy()),
                "after_subject_horizon_association": association,
                "performance": _cost_snapshot(job),
            }
        )
    failure = row.get("budget_at_error")
    target = row.get("_budget_target")
    native = None if target is None else target._native
    return {
        "reason": reason,
        "diagnostic_role": row["diagnostic_role"],
        "completeness": "PARTIAL_NOT_ATOMIC",
        "unobserved": "UNKNOWN",
        "pre_place_hang": "UNKNOWN_NO_WATCHDOG_BEFORE_FIRST_PLACE",
        "watchdog_delay_ms": None
        if row["kind"] == "initial_settings"
        else FUNCTIONAL_JOURNAL_WAIT_MS,
        "place_phase": row["observation_phase"] if row["kind"] == "place" else None,
        "observation_phase": row["observation_phase"],
        "first_fill_ns": row["first_fill_ns"],
        "deadline_ns": row["deadline_ns"],
        "event_overflow": event_overflow,
        "budget_job_overflow": row["budget_job_overflow"],
        "jobs": jobs,
        "current_runtime_job_at_callback": None
        if reason != "first_place_functional_watchdog"
        else {
            "association": "same runtime job handle; captured operation not inferred",
            "present": target is not None,
            "native_present": native is not None,
            "native_running": None if native is None else native.running(),
            "native_done": None if native is None else native.done(),
        },
        "original_exception_type": row.get("original_exception_type"),
        "error_flags": None
        if failure is None
        else {
            name: failure[name]
            for name in (
                "flags_observed_at",
                "native_present",
                "native_running",
                "native_done",
                "pending",
                "uncollected",
                "physical_receipt_present",
            )
        },
        "scalar_wait_frames": [] if failure is None else failure["scalar_frames"][:4],
    }


"""Finite stdlib profile.Profile CPU sampling on only the invoking thread.

CPython 3.14 profile.py: scalar dispatch reads/writes t at 201-211; __init__
initializes it at 178.  Resetting t before runcall excludes disabled CPU gaps.
set_cmd/simulate_cmd_complete are the stdlib's synthetic-root/flush methods;
runcall at 430-436 installs only sys.setprofile and removes it in finally.
"""


if TYPE_CHECKING:
    from profile import Profile
    from types import FrameType

type _ThreadCpuJSON = (
    bool | int | float | str | list[_ThreadCpuJSON] | dict[str, _ThreadCpuJSON] | None
)
_THREAD_CPU_LIMITS = {"JOURNAL_RETAINED": 1, "JOURNAL_WRITER": 6, "ORIGIN_WRITER": 1}
_THREAD_CPU_FAULT_LIMIT = 12
_THREAD_CPU_TOP_LIMIT = 20


class _ThreadProfileState(Protocol):
    dispatcher: Callable[[FrameType, str, object], object]
    t: int
    cur: object | None
    timings: dict[object, object]


@dataclass(slots=True)
class _ThreadCpuSlot:
    limit: int
    profile: Profile | None = None
    attempted: bool = False
    active: bool = False
    owner_thread: int | None = None
    calls: int = 0
    completed: int = 0
    profiled: int = 0
    drops: int = 0
    faults: int = 0
    partial: bool = False
    unavailable: bool = False


def _new_thread_profile() -> Profile:
    from profile import Profile  # noqa: PLC0415 -- Optional guarded diagnostic factory.

    return Profile(timer=thread_time_ns, bias=0)


def _release_thread_profile(profile: Profile) -> None:
    """Only a detached inactive profile, or the original's own worker finally."""
    state = cast("_ThreadProfileState", profile)
    state.cur = None
    state.timings.clear()
    # Break the guard -> bound dispatcher -> Profile cycle after its own hook left.
    state.dispatcher = lambda _frame, _event, _argument: None
    profile.stats = {}


def _thread_profile_rows(profile: Profile) -> list[dict[str, _ThreadCpuJSON]]:
    profile.snapshot_stats()
    rows: list[dict[str, _ThreadCpuJSON]] = []
    for (filename, line, function), values in profile.stats.items():
        primitive, calls, own, cumulative, _callers = values
        rows.append(
            {
                "filename": filename,
                "line": line,
                "function": function,
                "primitive_calls": primitive,
                "calls": calls,
                "cumulative_cpu_s": cumulative / 1_000_000_000,
                "self_cpu_s": own / 1_000_000_000,
            }
        )
    return rows


def _thread_row_cpu(row: dict[str, _ThreadCpuJSON], field: str) -> float:
    value = row[field]
    return float(value) if isinstance(value, (int, float)) else 0.0


class _ProtectionCpuProfiles:
    """One lazy Profile per fixed key; at most 1/6/1 admitted original calls."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._slots = {key: _ThreadCpuSlot(limit) for key, limit in _THREAD_CPU_LIMITS.items()}
        self._closed = False
        self._closed_drops = 0
        self._unknown_key_drops = 0
        self._faults: list[_ThreadCpuJSON] = []
        self._fault_drops = 0

    def _claim(self, key: str) -> _ThreadCpuSlot | None:
        thread = get_ident()
        with self._lock:
            slot = self._slots.get(key)
            if slot is None:
                self._unknown_key_drops += 1
                return None
            if self._closed:
                self._closed_drops += 1
                slot.drops += 1
                return None
            if (
                slot.active
                or slot.calls >= slot.limit
                or any(
                    other.active and other.owner_thread == thread for other in self._slots.values()
                )
            ):
                slot.drops += 1
                slot.partial = True
                return None
            slot.calls += 1
            slot.active = True
            slot.owner_thread = thread
            return slot

    def _fault(self, key: str, slot: _ThreadCpuSlot, stage: str, error: BaseException) -> None:
        with self._lock:
            slot.faults += 1
            slot.partial = True
            slot.unavailable = True
            if len(self._faults) < _THREAD_CPU_FAULT_LIMIT:
                self._faults.append(
                    {"key": key, "stage": stage, "error_type": type(error).__name__}
                )
            else:
                self._fault_drops += 1

    def _guard_dispatcher(self, key: str, slot: _ThreadCpuSlot, profile: Profile) -> None:
        state = cast("_ThreadProfileState", profile)
        original_dispatcher = state.dispatcher

        def guarded(frame: FrameType, event: str, argument: object) -> object:
            try:
                return original_dispatcher(frame, event, argument)
            except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                # Delegate once to the actual stdlib profiler.  Its own error
                # must not replace a business return/exception or abort a call.
                self._fault(key, slot, "dispatcher", error)
                try:
                    sys.setprofile(None)
                except Exception as cleanup:  # noqa: BLE001 -- Only diagnostic hook cleanup is suppressed and recorded.
                    self._fault(key, slot, "dispatcher_disable", cleanup)
                return None

        state.dispatcher = guarded

    def run[T](self, key: str, operation: Callable[[], T]) -> T:  # noqa: C901, PLR0912, PLR0915 -- Same-thread profiler setup and finally custody stay around one original call.
        slot = self._claim(key)
        profile: Profile | None = None
        previous = None
        attempted_hook = False
        original_entered = False
        try:
            if slot is not None:
                try:
                    previous = sys.getprofile()
                    if previous is not None:
                        with self._lock:
                            slot.partial = True
                            slot.drops += 1
                    else:
                        with self._lock:
                            create = not slot.attempted
                            slot.attempted = True
                            profile = None if slot.unavailable else slot.profile
                        if create:
                            profile = _new_thread_profile()
                            self._guard_dispatcher(key, slot, profile)
                            with self._lock:
                                slot.profile = profile
                        if profile is not None:
                            profile.simulate_cmd_complete()
                            profile.set_cmd("PROTECTION_FINITE_CPU_" + key)
                            # Same bracket as Profile.runcall, with a fixed label and
                            # no repr(operation) or disabled CPU gap charged to this run.
                            state = cast("_ThreadProfileState", profile)
                            state.t = thread_time_ns()
                            attempted_hook = True
                            sys.setprofile(state.dispatcher)
                except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                    self._fault(key, slot, "prepare", error)
                    profile = None
            original_entered = True
            return operation()
        finally:
            if attempted_hook:
                try:
                    sys.setprofile(previous)
                except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                    if slot is not None:
                        self._fault(key, slot, "restore", error)
            if profile is not None:
                try:
                    profile.simulate_cmd_complete()
                except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                    if slot is not None:
                        self._fault(key, slot, "flush", error)
            if slot is not None:
                release: Profile | None = None
                with self._lock:
                    slot.completed += int(original_entered)
                    slot.profiled += int(attempted_hook)
                    slot.active = False
                    slot.owner_thread = None
                    if self._closed or slot.unavailable:
                        release = slot.profile
                        slot.profile = None
                if release is not None:
                    try:
                        _release_thread_profile(release)
                    except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                        self._fault(key, slot, "release", error)

    def clear(self) -> None:
        detached: list[tuple[str, _ThreadCpuSlot, Profile]] = []
        with self._lock:
            self._closed = True
            for key, slot in self._slots.items():
                if not slot.active and slot.profile is not None:
                    detached.append((key, slot, slot.profile))
                    slot.profile = None
        for key, slot, profile in detached:
            try:
                _release_thread_profile(profile)
            except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                self._fault(key, slot, "clear", error)
        detached.clear()

    def report(self) -> dict[str, _ThreadCpuJSON]:
        detached: list[tuple[str, _ThreadCpuSlot, Profile]] = []
        rows: dict[str, _ThreadCpuJSON] = {}
        try:
            with self._lock:
                self._closed = True
                for key, slot in self._slots.items():
                    rows[key] = {
                        "state": "ACTIVE_UNKNOWN"
                        if slot.active
                        else ("UNREACHED" if slot.calls == 0 else "UNKNOWN"),
                        "call_limit": slot.limit,
                        "admitted_originals": slot.calls,
                        "completed_originals": slot.completed,
                        "profile_attempts": slot.profiled,
                        "dropped_calls": slot.drops,
                        "partial": slot.partial,
                        "top_cumulative_cpu": [],
                        "top_self_cpu": [],
                    }
                    if not slot.active and slot.profile is not None:
                        detached.append((key, slot, slot.profile))
                        slot.profile = None
            for key, slot, profile in detached:
                if slot.unavailable:
                    continue
                try:
                    stats = _thread_profile_rows(profile)
                    cumulative = sorted(
                        stats,
                        key=lambda row: _thread_row_cpu(row, "cumulative_cpu_s"),
                        reverse=True,
                    )
                    own = sorted(
                        stats,
                        key=lambda row: _thread_row_cpu(row, "self_cpu_s"),
                        reverse=True,
                    )
                    item = rows[key]
                    if isinstance(item, dict):
                        item["state"] = "PARTIAL_UNKNOWN" if slot.partial else "COMPLETE"
                        item["top_cumulative_cpu"] = list(cumulative[:_THREAD_CPU_TOP_LIMIT])
                        item["top_self_cpu"] = list(own[:_THREAD_CPU_TOP_LIMIT])
                except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                    self._fault(key, slot, "snapshot", error)
                    item = rows[key]
                    if isinstance(item, dict):
                        item["partial"] = True
            with self._lock:
                return {
                    "schema": "protection-threadlocal-cpu-v1",
                    "profiles": rows,
                    "diagnostic_errors": list(self._faults),
                    "diagnostic_error_drops": self._fault_drops,
                    "unknown_key_drops": self._unknown_key_drops,
                    "closed_drops": self._closed_drops,
                    "cpu_timer": "thread_time_ns",
                    "raw_timer_units": "NANOSECONDS",
                    "reported_cpu_units": "SECONDS_DIVIDED_BY_1E9",
                    "maximum_profiles": 3,
                    "top_rows_per_sort": _THREAD_CPU_TOP_LIMIT,
                    "timings": "INCLUSIVE_NONADDITIVE_CPU_NOT_WALL",
                    "observer_overhead": "NOT_ISOLATED",
                    "active_profile_snapshot": "UNKNOWN_NOT_READ_OR_DISABLED",
                    "existing_profile_hook": "UNKNOWN_AND_FORWARD_UNCHANGED",
                }
        finally:
            for key, slot, profile in detached:
                try:
                    _release_thread_profile(profile)
                except Exception as error:  # noqa: BLE001 -- Optional profiler API only; the original operation is outside this handler.
                    self._fault(key, slot, "snapshot_release", error)
            detached.clear()
            self.clear()


@pytest.fixture
def protection_cause(  # noqa: C901, PLR0912, PLR0915 -- One bounded temporary install/teardown; all original returns/exceptions forwarded unchanged.
    monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> Iterator[list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    plan = plan_protection
    build = plan_module._build_protection
    answer = PaperVenue._venue_answer
    place = protection_module.ProtectionDesk._place_stop_once
    run_job = Guard._run
    run_due = Guard.run_due
    submit = source_module.submit_protection
    now = protection_module.ProtectionDesk._now
    seconds = RetainedJob._seconds
    retained_run = RetainedJob._run
    writer_call = WriterThread.call
    repository_sync = paper_repository_module.PaperRepository._sync
    repository_consume = paper_repository_module.PaperRepository._consume
    journal_capture_source = PaperRiskRepository.capture_source
    journal_publish_pending = PaperRiskRepository.publish_pending
    prepare_system = prepare_native_paper_system
    runtime_observe = NativePaperRuntime._observe
    journal_verify = PaperRiskRepository.verify
    # Preserve cls and data when timing the original classmethod.
    event_decode = cast("MethodType", PaperRiskEvent.from_bytes).__func__
    verify_economic = PaperRiskRepository._economic
    next_machine = risk_repository_module._next_machine
    advance_risk = PaperRiskRepository._advance_risk
    # paper.py binds this exact defining function; patch only its local callsite alias.
    repository_read_events = read_events
    cost_scope = threading.local()
    active_place: dict[int, dict[str, Any]] = {}
    budget_target: Any = None
    budget_place: dict[str, Any] | None = None
    budget_thread: int | None = None
    budget_writer: WriterThread | None = None
    budget_repository: paper_repository_module.PaperRepository | None = None
    watchdog: asyncio.TimerHandle | None = None
    exception_snapshot_emitted = False
    initial_exception_snapshot_emitted = False
    initial_row: dict[str, Any] | None = None
    initial_runtime: NativePaperRuntime | None = None
    initial_key: Any = None
    initial_tx1_seen = initial_tx2_seen = False
    job_slots_used = job_overflow_total = 0
    plan_returns = _PlanReturnProbe(
        (
            (
                plans_module.NativePaperPlans.inputs.__code__,
                "plans.inputs",
                ("now_mono", "deadline_ns"),
            ),
            (
                plans_module._build_planned.__code__,
                "plans.build",
                ("before", "end", "deadline_ns", "cap"),
            ),
            (
                plans_module._prices.__code__,
                "plans.prices",
                ("mono_ns", "now", "mark_at", "top_at", "top_age"),
            ),
        )
    )
    overflow = 0

    # One passive diagnostic scope follows the ORIGINAL traded-fill call/child.
    # It supplies no grant and never calls a product getter or a control Clock.
    prelude_scope: ContextVar[bool] = ContextVar("fill_prelude_diagnostic", default=False)
    prelude_phase: ContextVar[str] = ContextVar("fill_prelude_phase", default="UNKNOWN")
    decode_samples = _DeferredDecodeSamples()
    prelude: dict[str, Any] = {
        "selected": False,
        "primary_commit_called": False,
        "protect_primary_called": False,
        "phase": "UNREACHED",
        "outer_deadline_ns": None,
        "first_fill_ns": None,
        "physical_calls": [],
        "physical_drops": 0,
        "scope_serial": 0,
        "decoder_sample_drops": dict.fromkeys(
            (
                "replay_scope._job_decode",
                "domain.decode_decision_context",
                "domain._decode_decision_context_full",
            ),
            0,
        ),
        "async_spans": {},
        "async_drops": {},
        "_producer": None,
        "_binding": None,
    }
    prelude_budget: dict[str, Any] = {
        "kind": "prelude",
        "diagnostic_role": "TRADED_FILL_PRELUDE",
        "observation_phase": "UNREACHED",
        "_budget_jobs": [],
        "_budget_current": None,
        "_budget_target": None,
        "budget_job_overflow": 0,
    }
    reception = financial_source_module.NativePaperFinancialSource._observe_reception
    commit_observed = native_module.NativePaperRiskRepository.commit_primary_observed_async
    writer_run = WriterThread.run
    job_decode = replay_scope_module._job_decode
    context_decode = risk_replay_module.decode_decision_context
    context_decode_full = risk_replay_module._decode_decision_context_full

    def prelude_snapshot(*, final: bool = False) -> dict[str, Any]:
        # At the existing 30s watchdog, copy scalars only. Bytes/grouping are final-only.
        result = {
            name: value
            for name, value in prelude.items()
            if not name.startswith("_") and name not in {"physical_calls", "async_spans"}
        }
        result.update(
            completeness="FINAL_AFTER_HORIZON" if final else "PARTIAL_NOT_ATOMIC",
            semantics="HIERARCHICAL_INCLUSIVE_NONADDITIVE",
            diagnostic_overhead="NOT_ISOLATED",
            pure_executor_queue_ns="UNKNOWN",
            original_entry_now_ns="UNKNOWN_NO_ADDITIONAL_CLOCK_READ",
            async_spans={name: span.copy() for name, span in prelude["async_spans"].items()},
            physical_calls=[
                {
                    name: value
                    for name, value in physical.items()
                    if name != "performance" and not name.startswith("_")
                }
                | {"performance": _cost_snapshot(physical)}
                for physical in prelude["physical_calls"][:4]
            ],
            retirement_tasks=retirement_snapshot(),
        )
        if final:
            result["retained_jobs"] = _retained_budget_report(prelude_budget["_budget_jobs"])
            result["budget_job_overflow"] = prelude_budget["budget_job_overflow"]
            result["decode_samples"] = decode_samples.report()
        return result

    def retirement_snapshot() -> list[dict[str, Any]]:  # noqa: C901 -- Three owned Tasks, six scalar frames each, only after horizon.
        # Only resources already retained by this actual Runtime/producer/binding.
        # No all_tasks/thread census. No cancel/result/exception/product calls.
        tasks: list[tuple[str, Any]] = []
        runtime = initial_runtime
        if runtime is not None and runtime._retirement is not None:
            tasks.append(("runtime_retirement", runtime._retirement))
        producer, binding = prelude["_producer"], prelude["_binding"]
        if producer is not None:
            for task in producer._owner.pending:
                if len(tasks) == 3:
                    break
                tasks.append(("protection_pending", task))
        if binding is not None:
            for task in binding.economic.operations:
                if len(tasks) == 3:
                    break
                tasks.append(("economic_operation", task))
        report = []
        for role, task in tasks[:3]:
            frames = []
            awaitable: Any = task.get_coro()
            for _ in range(6):
                frame = getattr(awaitable, "cr_frame", None)
                if frame is None:
                    frame = getattr(awaitable, "gi_frame", None)
                if frame is None:
                    break
                frames.append(
                    {
                        "file": frame.f_code.co_filename,
                        "function": frame.f_code.co_name,
                        "line": frame.f_lineno,
                    }
                )
                awaitable = getattr(awaitable, "cr_await", None)
                if awaitable is None:
                    break
            report.append(
                {
                    "role": role,
                    "done": task.done(),
                    "cancelling": task.cancelling(),
                    "await_frames": frames,
                    "truncated_or_unknown_after_six": True,
                }
            )
        return report

    async def observed_reception(source: Any, completed: Any, received: Any) -> None:
        repository = completed.operation.binding.owners.repository
        event = received.event
        if (
            prelude["selected"]
            or initial_runtime is None
            or repository is not initial_runtime.repository
            or not isinstance(event, OrderEvent)
            or event.execution_type != "TRADE"
        ):
            return await reception(source, completed, received)
        # Candidate selection is diagnostic only. Original commit/protect calls below
        # confirm actual PRIMARY routing; no dispatch replay/predicate is repeated.
        prelude.update(
            selected=True,
            phase="TRADE_RECEPTION",
            outer_deadline_ns=completed.deadline_ns,
            received_mono_ns=event.stamp.received_mono_ns,
            event_ordinal=received.ordinal,
        )
        token = prelude_scope.set(True)
        try:
            await measure_prelude_async("trade_reception", reception, source, completed, received)
        finally:
            prelude_scope.reset(token)

    async def measure_prelude_async(
        name: str, original: Callable[..., Any], *args: Any, **kwargs: Any
    ) -> Any:
        if not prelude_scope.get():
            return await original(*args, **kwargs)
        spans = prelude["async_spans"]
        span = spans.setdefault(
            name,
            {
                "started": 0,
                "completed": 0,
                "errors": 0,
                "wall_ns_inclusive": 0,
                "thread_cpu_ns": "UNKNOWN_ASYNC",
            },
        )
        if span["started"] == 2:
            drops = prelude["async_drops"]
            drops[name] = drops.get(name, 0) + 1
            return await original(*args, **kwargs)
        span["started"] += 1
        prelude["phase"] = name + "_entered"
        token = prelude_phase.set(name)
        started = perf_counter_ns()
        failed = True
        try:
            result = await original(*args, **kwargs)
            failed = False
            if name == "read_origin":
                prelude["first_fill_ns"] = result.first_fill_mono_ns
            return result
        finally:
            span["wall_ns_inclusive"] += perf_counter_ns() - started
            span["completed"] += 1
            span["errors"] += int(failed)
            prelude["phase"] = name + ("_raised" if failed else "_returned")
            prelude_phase.reset(token)

    async def observed_commit_observed(repository: Any, received: Any) -> bool:
        if prelude_scope.get():
            prelude["primary_commit_called"] = True
        return cast(
            "bool",
            await measure_prelude_async(
                "commit_primary_observed", commit_observed, repository, received
            ),
        )

    def prelude_async_wrapper(name: str, original: Callable[..., Any]) -> Callable[..., Any]:
        async def forwarded(*args: Any, **kwargs: Any) -> Any:
            if prelude_scope.get():
                if name == "protect_primary":
                    prelude["protect_primary_called"], prelude["_producer"] = True, args[0]
                elif name == "read_origin":
                    prelude["_binding"] = args[0]
            return await measure_prelude_async(name, original, *args, **kwargs)

        return forwarded

    async def observed_writer_run[T](
        owner: WriterThread, operation: Callable[[WriterConnection], T]
    ) -> T:
        runtime = initial_runtime
        if not prelude_scope.get() or runtime is None or owner is not runtime._writer:
            return await writer_run(owner, operation)
        physicals = prelude["physical_calls"]
        if len(physicals) == 4:
            prelude["physical_drops"] += 1
            return await writer_run(owner, operation)
        prelude["scope_serial"] += 1
        current = {
            "scope_id": 100 + prelude["scope_serial"],
            "phase": prelude_phase.get(),
            "performance": _new_cost_aggregates(),
            "_prelude": True,
        }
        physicals.append(current)
        started = perf_counter_ns()

        def measured_operation(writer: WriterConnection) -> T:
            previous = getattr(cost_scope, "current", None)
            previous_depth = getattr(cost_scope, "sync_depth", 0)
            previous_verify_depth = getattr(cost_scope, "verify_depth", 0)
            cost_scope.current = current, owner, runtime._paper
            cost_scope.sync_depth = cost_scope.verify_depth = 0
            body_started = _begin_cost(current, "writer_operation")
            current["admission_queue_require_full_prelude_ns"] = body_started[0] - started
            failed = True
            try:
                result = operation(writer)
                failed = False
                return result
            finally:
                _finish_cost(current, "writer_operation", body_started, failed=failed)
                cost_scope.current, cost_scope.sync_depth, cost_scope.verify_depth = (
                    previous,
                    previous_depth,
                    previous_verify_depth,
                )

        failed = True
        try:
            result = await writer_run(owner, measured_operation)
            failed = False
            return result
        finally:
            current["async_run_wall_ns_inclusive"] = perf_counter_ns() - started
            current["async_run_raised"] = failed

    sampled_decodes = 0

    def measure_decode[T](
        label: str,
        data: bytes,
        original: Callable[[], T],
        *,
        anchors: tuple[str, str, bytes] | None = None,
        context_hash: str | None = None,
    ) -> T:
        nonlocal sampled_decodes
        context = getattr(cost_scope, "current", None)
        if context is None or not context[0].get("_prelude"):
            return original()
        if sampled_decodes == 32:
            prelude["decoder_sample_drops"][label] += 1
            return original()
        sampled_decodes += 1
        started, cpu = perf_counter_ns(), thread_time_ns()
        error_type = None
        try:
            return original()
        except BaseException as error:
            error_type = type(error).__name__
            raise
        finally:
            wall_ns, cpu_ns = perf_counter_ns() - started, thread_time_ns() - cpu
            decode_samples.add(
                label,
                data,
                wall_ns,
                cpu_ns,
                scope_id=context[0]["scope_id"],
                error_type=error_type,
                expected_context_hash=context_hash if anchors is None else anchors[0],
                release_sha256=None if anchors is None else anchors[1],
                expected_record_bytes=None if anchors is None else anchors[2],
            )

    def observed_job_decode(job: Any, data: bytes, original: Any, anchors: Any) -> Any:
        return measure_decode(
            "replay_scope._job_decode",
            data,
            lambda: job_decode(job, data, original, anchors),
            anchors=anchors,
        )

    def observed_context_decode(data: bytes, *, expected_context_hash: str) -> Any:
        return measure_decode(
            "domain.decode_decision_context",
            data,
            lambda: context_decode(data, expected_context_hash=expected_context_hash),
            context_hash=expected_context_hash,
        )

    def observed_context_decode_full(data: bytes, *, expected_context_hash: str) -> Any:
        return measure_decode(
            "domain._decode_decision_context_full",
            data,
            lambda: context_decode_full(data, expected_context_hash=expected_context_hash),
            context_hash=expected_context_hash,
        )

    def physical_read_wrapper(name: str, original: Callable[..., Any]) -> Callable[..., Any]:
        def forwarded(repository: Any, writer: Any, *args: Any, **kwargs: Any) -> Any:
            context = getattr(cost_scope, "current", None)
            if context is None or not context[0].get("_prelude") or repository is not context[2]:
                return original(repository, writer, *args, **kwargs)
            current = context[0]
            current["physical_read_method"] = name
            current["original_read_deadline_ns"] = kwargs.get("deadline_ns")
            started, cpu = perf_counter_ns(), thread_time_ns()
            try:
                return original(repository, writer, *args, **kwargs)
            except BaseException as error:
                current["physical_read_error_type"] = type(error).__name__
                current["_read_error"] = error
                raise
            finally:
                current["physical_read_wall_ns_inclusive"] = perf_counter_ns() - started
                current["physical_read_thread_cpu_ns_inclusive"] = thread_time_ns() - cpu

        return forwarded

    # Exactly these original callsites, no generic profiler or per-row callbacks.
    monkeypatch.setattr(
        financial_source_module.NativePaperFinancialSource, "_observe_reception", observed_reception
    )
    monkeypatch.setattr(
        native_module.NativePaperRiskRepository,
        "commit_primary_observed_async",
        observed_commit_observed,
    )
    monkeypatch.setattr(WriterThread, "run", observed_writer_run)
    monkeypatch.setattr(replay_scope_module, "_job_decode", observed_job_decode)
    monkeypatch.setattr(risk_replay_module, "decode_decision_context", observed_context_decode)
    monkeypatch.setattr(
        risk_replay_module, "_decode_decision_context_full", observed_context_decode_full
    )
    for target, method, label in (
        (protection_service_module.NativePaperProtection, "protect_primary", "protect_primary"),
        (source_module, "read_origin", "read_origin"),
        (source_module, "begin_stage", "begin_stage"),
        (source_module, "retire_stage", "retire_stage"),
    ):
        monkeypatch.setattr(target, method, prelude_async_wrapper(label, getattr(target, method)))
    for method in ("_read_native_protection_origin", "_read_native_protection_checkpoint"):
        monkeypatch.setattr(
            paper_repository_module.PaperRepository,
            method,
            physical_read_wrapper(method, getattr(paper_repository_module.PaperRepository, method)),
        )

    def append(row: dict[str, Any]) -> None:
        nonlocal overflow
        if len(rows) < 16:
            rows.append(row)
        else:
            overflow += 1

    def emit_budget_snapshot(row: dict[str, Any], reason: str) -> None:
        snapshot = _partial_budget_snapshot(row, overflow, reason)
        snapshot["total_job_slots_used"] = job_slots_used
        snapshot["total_job_overflow"] = job_overflow_total
        if reason == "first_place_functional_watchdog":
            snapshot["protection_prelude"] = prelude_snapshot()
            snapshot["step_reconstruction"] = step_report()
        with capfd.disabled():
            print(  # noqa: T201 -- One small partial snapshot must survive outer cleanup hangs.
                "FILL-PROTECTION-BUDGET-PARTIAL " + json.dumps(snapshot, sort_keys=True),
                flush=True,
            )

    def observed_now(desk: Any) -> int:
        value = now(desk)
        row = active_place.get(id(desk))
        if row is not None:
            row.setdefault("actual_first_now_ns", value)
        return value

    def observed_plan(context: Any, fills: Any, capabilities: Any) -> Any:
        result = plan(context, fills, capabilities)
        # Hold the existing immutable planning DATA; decompose only after the horizon.
        append({"kind": "plan", "context": context, "result": result})
        return result

    def observed_build(context: Any, fills: Any, capabilities: Any) -> Any:
        try:
            return build(context, fills, capabilities)
        except (ValueError, TypeError, AttributeError, ArithmeticError) as error:
            append({"kind": "original_build_exception", "original_exception": error})
            raise

    def observed_answer(
        venue: Any, cause: str, snapshot: Any = None, *, code: int | None = None
    ) -> Any:
        if cause == "invalid_request_or_market_state":
            append({"kind": "original_venue_refusal", "original_exception": sys.exception()})
        return answer(venue, cause, snapshot, code=code)

    async def observed_observe(  # noqa: PLR0912, PLR0915 -- Retain existing settings forwarding and share the original four-slot job cap.
        runtime: NativePaperRuntime,
        operation: Callable[[], object],
        *,
        wait_ms: int,
        work: NativePaperWork | NativePaperConfigurationWork | None = None,
    ) -> object:
        nonlocal initial_row, initial_runtime, initial_key, initial_tx1_seen, initial_tx2_seen
        nonlocal initial_exception_snapshot_emitted
        nonlocal budget_target, budget_place, budget_thread, budget_writer, budget_repository
        if prelude_scope.get() and runtime is initial_runtime:
            previous_budget = (
                budget_target,
                budget_place,
                budget_thread,
                budget_writer,
                budget_repository,
            )
            budget_target, budget_place, budget_thread = (
                runtime._job,
                prelude_budget,
                threading.get_ident(),
            )
            budget_writer, budget_repository = runtime._writer, runtime._paper
            prelude_budget["_budget_target"] = budget_target
            prelude_budget["observation_phase"] = "runtime_observe_entered"
            try:
                return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
            finally:
                prelude_budget["observation_phase"] = "runtime_observe_left"
                budget_target, budget_place, budget_thread, budget_writer, budget_repository = (
                    previous_budget
                )
        captured = getattr(getattr(work, "_capture", None), "system", None)
        if captured is None or captured.record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE:
            return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        phase = captured.phase.value
        if phase not in {"TX1", "TX2"}:
            return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        if initial_runtime is None:
            initial_runtime, initial_key = runtime, captured.record.key
            plan_returns.repository = captured.repository
        if (
            runtime is not initial_runtime
            or captured.record.key != initial_key
            or (phase == "TX1" and initial_tx1_seen)
            or (phase == "TX2" and initial_tx2_seen)
        ):
            return await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        if phase == "TX1":
            initial_tx1_seen = True
        else:
            initial_tx2_seen = True
        if initial_row is None:
            initial_row = {
                "kind": "initial_settings",
                "diagnostic_role": "INITIAL_SETTINGS",
                "deadline_ns": captured.deadline_ns,
                "first_fill_ns": None,
                "_budget_jobs": [],
                "_budget_current": None,
                "_budget_target": runtime._job,
                "budget_job_overflow": 0,
                "phase_deadlines_ns": {},
            }
            append(initial_row)
        row = initial_row
        row["observation_phase"] = phase + "_entered"
        row["phase_deadlines_ns"][phase] = captured.deadline_ns
        previous_budget = (
            budget_target,
            budget_place,
            budget_thread,
            budget_writer,
            budget_repository,
        )
        budget_target, budget_place, budget_thread = runtime._job, row, threading.get_ident()
        budget_writer, budget_repository = runtime._writer, runtime._paper
        try:
            result = await runtime_observe(runtime, operation, wait_ms=wait_ms, work=work)
        except BaseException as error:
            row["observation_phase"] = phase + "_raised"
            row["original_exception"] = error
            row["original_exception_type"] = type(error).__name__
            row["budget_at_error"] = _failure_budget_facts(error, runtime._job)
            if not initial_exception_snapshot_emitted:
                initial_exception_snapshot_emitted = True
                emit_budget_snapshot(row, "initial_settings_exception")
            raise
        else:
            row["observation_phase"] = phase + "_returned"
            return result
        finally:
            budget_target, budget_place, budget_thread, budget_writer, budget_repository = (
                previous_budget
            )

    def observed_retained_run[T](
        job: RetainedJob[T], operation: Callable[[], T], deadline_ns: int
    ) -> T:
        place_row = budget_place
        current = None if place_row is None else place_row["_budget_current"]
        if job is not budget_target or current is None:
            return retained_run(job, operation, deadline_ns)
        previous = getattr(cost_scope, "current", None)
        cost_scope.current = current, budget_writer, budget_repository
        started = _begin_cost(current, "retained_worker")
        failed = True
        try:
            result: T = retained_run(job, operation, deadline_ns)
            failed = False
            return result
        finally:
            _finish_cost(current, "retained_worker", started, failed=failed)
            cost_scope.current = previous

    def observed_writer_call[T](
        owner: WriterThread,
        operation: Callable[[WriterConnection], T],
        *,
        wait_timeout_ms: int | None = None,
    ) -> T:
        context = getattr(cost_scope, "current", None)
        if context is None or owner is not context[1]:
            return writer_call(owner, operation, wait_timeout_ms=wait_timeout_ms)
        current = context[0]
        if threading.get_ident() == owner._owner:
            current["performance"]["inline_writer_calls_unmeasured"] += 1
            return writer_call(owner, operation, wait_timeout_ms=wait_timeout_ms)
        started = _begin_cost(current, "writer_call")

        def measured_operation(writer: WriterConnection) -> T:
            previous = getattr(cost_scope, "current", None)
            previous_depth = getattr(cost_scope, "sync_depth", 0)
            previous_verify_depth = getattr(cost_scope, "verify_depth", 0)
            cost_scope.current, cost_scope.sync_depth, cost_scope.verify_depth = context, 0, 0
            body_started = _begin_cost(current, "writer_operation")
            # Original _work invokes this after require_full: this is not pure queue.
            elapsed = body_started[0] - started[0]
            prelude = current["performance"]["spans"]["writer_admission_queue_prelude"]
            prelude["started"] += 1
            prelude["completed"] += 1
            prelude["wall_ns_inclusive"] += elapsed
            prelude["max_wall_ns_inclusive"] = max(prelude["max_wall_ns_inclusive"], elapsed)
            failed = True
            try:
                result = operation(writer)
                failed = False
                return result
            finally:
                _finish_cost(current, "writer_operation", body_started, failed=failed)
                cost_scope.current, cost_scope.sync_depth, cost_scope.verify_depth = (
                    previous,
                    previous_depth,
                    previous_verify_depth,
                )

        failed = True
        try:
            result = writer_call(owner, measured_operation, wait_timeout_ms=wait_timeout_ms)
            failed = False
            return result
        finally:
            _finish_cost(current, "writer_call", started, failed=failed)

    def observed_sync(
        repository: paper_repository_module.PaperRepository,
        writer: WriterConnection,
        scopes: Iterable[VenueScope],
    ) -> None:
        context = getattr(cost_scope, "current", None)
        if context is None or repository is not context[2] or writer is not context[1]._writer:
            return repository_sync(repository, writer, scopes)
        current = context[0]
        depth = getattr(cost_scope, "sync_depth", 0)
        cost_scope.sync_depth = depth + 1
        started = _begin_cost(current, "repository_sync")
        failed = True
        try:
            repository_sync(repository, writer, scopes)
            failed = False
        finally:
            _finish_cost(current, "repository_sync", started, failed=failed)
            cost_scope.sync_depth = depth

    def observed_read_events(
        handle: ReaderConnection | WriterConnection, *, after: int, limit: int
    ) -> tuple[OutboxEvent, ...]:
        context = getattr(cost_scope, "current", None)
        if (
            context is None
            or not getattr(cost_scope, "sync_depth", 0)
            or handle is not context[1]._writer
        ):
            return repository_read_events(handle, after=after, limit=limit)
        current = context[0]
        started = _begin_cost(current, "repository_sync.read_events")
        failed = True
        try:
            result = repository_read_events(handle, after=after, limit=limit)
            failed = False
            return result
        finally:
            _finish_cost(current, "repository_sync.read_events", started, failed=failed)

    def observed_consume(
        repository: paper_repository_module.PaperRepository, writer: WriterConnection
    ) -> None:
        context = getattr(cost_scope, "current", None)
        if context is None or repository is not context[2] or writer is not context[1]._writer:
            return repository_consume(repository, writer)
        current = context[0]
        started = _begin_cost(current, "repository_consume")
        failed = True
        try:
            repository_consume(repository, writer)
            failed = False
        finally:
            _finish_cost(current, "repository_consume", started, failed=failed)

    def observed_capture_source(
        journal: PaperRiskRepository, writer: WriterConnection, cut: PaperFinancialCut
    ) -> NativePaperSourceV2:
        context = getattr(cost_scope, "current", None)
        if context is None or journal is not context[2]._risk or writer is not context[1]._writer:
            return journal_capture_source(journal, writer, cut)
        current = context[0]
        started = _begin_cost(current, "journal_capture_source")
        failed = True
        try:
            result = journal_capture_source(journal, writer, cut)
            failed = False
            return result
        finally:
            _finish_cost(current, "journal_capture_source", started, failed=failed)

    def observed_publish_pending(  # noqa: PLR0913 -- Forward the unchanged original journal signature, including every optional field.
        journal: PaperRiskRepository,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
        *,
        economic_saved: PaperSaved | None = None,
        observed_saved: PaperSaved | None = None,
        query_served: PaperSaved | None = None,
        read_check: Callable[[], None] | None = None,
    ) -> str:
        context = getattr(cost_scope, "current", None)
        current: dict[str, Any] | None = None
        if context is not None and journal is context[2]._risk and writer is context[1]._writer:
            current = context[0]
        started = None if current is None else _begin_cost(current, "journal_publish_pending")
        failed = True
        try:
            result = journal_publish_pending(
                journal,
                writer,
                value,
                cut,
                economic_saved=economic_saved,
                observed_saved=observed_saved,
                query_served=query_served,
                read_check=read_check,
            )
            failed = False
            return result
        finally:
            if current is not None and started is not None:
                _finish_cost(current, "journal_publish_pending", started, failed=failed)

    def observed_prepare_system(
        captured: _NativePaperSystemInput, machine: NativePaperMachineSnapshot, *, parent: str
    ) -> PaperSystemCalculation:
        context = getattr(cost_scope, "current", None)
        current: dict[str, Any] | None = None
        if context is not None and threading.get_ident() == context[1]._owner:
            current = context[0]
        started = None if current is None else _begin_cost(current, "prepare_native_paper_system")
        failed = True
        try:
            result = prepare_system(captured, machine, parent=parent)
            failed = False
            return result
        finally:
            if current is not None and started is not None:
                _finish_cost(current, "prepare_native_paper_system", started, failed=failed)

    def measure_verify_child[T](name: str, operation: Callable[[], T]) -> T:
        context = getattr(cost_scope, "current", None)
        if (
            context is None
            or not getattr(cost_scope, "verify_depth", 0)
            or threading.get_ident() != context[1]._owner
        ):
            return operation()
        current = context[0]
        span = current["performance"]["spans"][name]
        if span["started"] >= 64:
            current["performance"]["verify_sample_drops"][name] += 1
            return operation()
        started = _begin_cost(current, name)
        failed = True
        try:
            result = operation()
            failed = False
            return result
        finally:
            _finish_cost(current, name, started, failed=failed)

    def observed_verify(  # noqa: PLR0913 -- Preserve the unchanged journal verify signature and every optional association.
        journal: PaperRiskRepository,
        writer: WriterConnection,
        event: OutboxEvent,
        cut: PaperFinancialCut,
        previous: PaperRiskPublication | None,
        *,
        economic_saved: PaperSaved | None = None,
        observed_saved: PaperSaved | None = None,
        query_served: PaperSaved | None = None,
    ) -> PaperRiskPublication:
        def original() -> PaperRiskPublication:
            return journal_verify(
                journal,
                writer,
                event,
                cut,
                previous,
                economic_saved=economic_saved,
                observed_saved=observed_saved,
                query_served=query_served,
            )

        context = getattr(cost_scope, "current", None)
        if context is None or journal is not context[2]._risk or writer is not context[1]._writer:
            return original()
        current = context[0]
        if current["performance"]["spans"]["journal_verify"]["started"] >= 16:
            current["performance"]["verify_sample_drops"]["journal_verify"] += 1
            return original()
        depth = getattr(cost_scope, "verify_depth", 0)
        cost_scope.verify_depth = depth + 1
        started = _begin_cost(current, "journal_verify")
        failed = True
        try:
            result = original()
            failed = False
            return result
        finally:
            _finish_cost(current, "journal_verify", started, failed=failed)
            cost_scope.verify_depth = depth

    def observed_event_decode[T: PaperRiskEvent](cls: type[T], data: bytes) -> T:
        def original() -> T:
            # Normal classmethod forwarding preserves its cls and exact input bytes.
            value: T = event_decode(cls, data)
            return value

        return measure_verify_child("journal_verify.from_bytes", original)

    def observed_verify_economic(
        journal: PaperRiskRepository,
        writer: WriterConnection,
        value: PaperRiskEvent,
        cut: PaperFinancialCut,
    ) -> OutboxEvent:
        context = getattr(cost_scope, "current", None)
        if context is None or journal is not context[2]._risk or writer is not context[1]._writer:
            return verify_economic(journal, writer, value, cut)
        return measure_verify_child(
            "journal_verify.economic", lambda: verify_economic(journal, writer, value, cut)
        )

    def observed_next_machine(
        value: PaperRiskEvent, before: _PaperMachineState
    ) -> _PaperMachineState:
        return measure_verify_child(
            "journal_verify.next_machine", lambda: next_machine(value, before)
        )

    def observed_advance_risk(
        journal: PaperRiskRepository,
        value: PaperRiskEvent,
        *,
        query_served: PaperSaved | None = None,
    ) -> None:
        context = getattr(cost_scope, "current", None)
        if context is None or journal is not context[2]._risk:
            return advance_risk(journal, value, query_served=query_served)
        return measure_verify_child(
            "journal_verify.advance_risk",
            lambda: advance_risk(journal, value, query_served=query_served),
        )

    def observed_seconds(job: Any, deadline_ns: int) -> float:
        nonlocal job_slots_used, job_overflow_total
        place_row = budget_place
        loop_thread = budget_thread
        if job is not budget_target or place_row is None:
            return seconds(job, deadline_ns)
        role = (
            "worker"
            if threading.get_ident() != loop_thread
            else "start"
            if job._native is None
            else "collect"
        )
        if role == "start":
            jobs = place_row["_budget_jobs"]
            if job_slots_used == 4:
                place_row["budget_job_overflow"] += 1
                job_overflow_total += 1
                place_row["_budget_current"] = None
            else:
                caller = sys._getframe(1)
                observe = caller.f_back
                current = {
                    "wait_ms": job._wait_ms,
                    "calls": {},
                    "repeated_calls": {},
                    "_work": None if observe is None else observe.f_locals.get("work"),
                    "work_argument_present": observe is not None and "work" in observe.f_locals,
                    "performance": _new_cost_aggregates(),
                    "_prelude": place_row is prelude_budget,
                    "scope_id": job_slots_used,
                }
                jobs.append(current)
                job_slots_used += 1
                place_row["_budget_current"] = current
        current = place_row["_budget_current"]
        if current is not None:
            current["last_phase"] = role
        try:
            value = seconds(job, deadline_ns)
        except BaseException as error:
            if current is not None:
                current.setdefault("_errors", {})[role] = error
            raise
        else:
            if current is not None:
                if role in current["calls"]:
                    repeated = current["repeated_calls"]
                    repeated[role] = repeated.get(role, 0) + 1
                else:
                    current["calls"][role] = {
                        "deadline_ns": deadline_ns,
                        "remaining_s": value,
                    }
            return value

    async def observed_place(desk: Any, cover: Any) -> None:
        nonlocal budget_target, budget_place, budget_thread, watchdog, exception_snapshot_emitted
        nonlocal budget_writer, budget_repository
        row: dict[str, Any] = {
            "kind": "place",
            "diagnostic_role": "PROTECTION",
            "observation_phase": "entered",
            "deadline_ns": cover.deadline_mono_ns,
            "first_fill_ns": cover.trade.first_fill_mono_ns,
            "attempt": cover.attempt,
            "_budget_jobs": [],
            "_budget_current": None,
            "budget_job_overflow": 0,
        }
        append(row)
        if watchdog is None:
            # The fixed 5s subject horizon precedes this existing 30s functional wait.
            # Hold only this first row, even if another place later owns a new horizon.
            watchdog = asyncio.get_running_loop().call_later(
                FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
                emit_budget_snapshot,
                row,
                "first_place_functional_watchdog",
            )
        previous = active_place.get(id(desk))
        active_place[id(desk)] = row
        previous_budget = (
            budget_target,
            budget_place,
            budget_thread,
            budget_writer,
            budget_repository,
        )
        checkpoint = desk._checkpoint_owner
        runtime = None if checkpoint is None else checkpoint._owner.runtime
        budget_target = None if runtime is None else runtime._job
        budget_writer = None if runtime is None else runtime._writer
        budget_repository = None if runtime is None else runtime._paper
        row["_budget_target"] = budget_target
        budget_place, budget_thread = row, threading.get_ident()
        try:
            await place(desk, cover)
        except BaseException as error:
            row["observation_phase"] = "raised"
            row["original_exception"] = error
            row["original_exception_type"] = type(error).__name__
            row["budget_at_error"] = _failure_budget_facts(error, budget_target)
            if not exception_snapshot_emitted:
                exception_snapshot_emitted = True
                emit_budget_snapshot(row, "original_place_exception")
            raise
        else:
            row["observation_phase"] = "returned"
        finally:
            budget_target, budget_place, budget_thread, budget_writer, budget_repository = (
                previous_budget
            )
            row.update(
                status=cover.status,
                incidents=tuple(cover.incidents),
                alarms=tuple(cover.alarms),
            )
            if previous is None:
                del active_place[id(desk)]
            else:
                active_place[id(desk)] = previous

    async def observed_job(guard: Any, job: Any) -> Any:
        try:
            return await run_job(guard, job)
        except BaseException as error:
            append({"kind": "guard_exception", "original_exception": error})
            raise

    async def observed_due(guard: Any) -> Any:
        results = await run_due(guard)
        append({"kind": "guard_results", "results": results})
        return results

    async def observed_submit(
        source: Any, venue: Any, token: Any, request: Any, **kwargs: Any
    ) -> Any:
        task = asyncio.current_task()
        binding = source_module._BINDINGS.get(source, {}).get(venue.scope)
        stage = None if binding is None or task is None else binding.stages.get(task)
        row: dict[str, Any] = {
            "kind": "submit",
            "purpose": request.dispatch_key.purpose,
            "deadline_ns": kwargs["deadline_ns"],
            "_stage": stage,
            "_task": task,
            "_token_key": token.key,
            "_request_key": request.dispatch_key,
            "_request": request,
        }
        if binding is not None:
            runtime = binding.owners.binding
            row.update(
                economic_operations=len(binding.economic.operations),
                economic_issued=len(binding.economic.issued),
                economic_failures=len(binding.economic.failures),
                operating_pending=len(runtime.operating_pending),
                operating_cuts=len(runtime.operating_cuts),
            )
        if stage is not None:
            row.update(
                stage_deadline_ns=stage.deadline_ns,
                _stage_caller=stage.caller,
                _stage_request=stage.request,
                # Retain installed DATA only; strict read/negative controls run after the horizon.
                _machine=stage.binding.records._owner.repository._machine_snapshot,
                _origin=stage.origin,
                stage_revoked=stage.revoked,
            )
        append(row)
        try:
            result = await submit(source, venue, token, request, **kwargs)
        except BaseException as error:
            row["original_exception"] = error
            if binding is not None:
                row["at_error"] = {
                    "economic_operations": len(binding.economic.operations),
                    "economic_issued": len(binding.economic.issued),
                    "economic_failures": len(binding.economic.failures),
                    "operating_pending": len(binding.owners.binding.operating_pending),
                    "operating_cuts": len(binding.owners.binding.operating_cuts),
                }
            raise
        else:
            row["_result"] = result
            return result

    monkeypatch.setattr(protection_module, "plan_protection", observed_plan)
    monkeypatch.setattr(plan_module, "_build_protection", observed_build)
    monkeypatch.setattr(PaperVenue, "_venue_answer", observed_answer)
    monkeypatch.setattr(protection_module.ProtectionDesk, "_place_stop_once", observed_place)
    monkeypatch.setattr(protection_module.ProtectionDesk, "_now", observed_now)
    monkeypatch.setattr(Guard, "_run", observed_job)
    monkeypatch.setattr(Guard, "run_due", observed_due)
    monkeypatch.setattr(source_module, "submit_protection", observed_submit)
    monkeypatch.setattr(RetainedJob, "_seconds", observed_seconds)
    monkeypatch.setattr(RetainedJob, "_run", observed_retained_run)
    monkeypatch.setattr(WriterThread, "call", observed_writer_call)
    monkeypatch.setattr(paper_repository_module.PaperRepository, "_sync", observed_sync)
    monkeypatch.setattr(paper_repository_module, "read_events", observed_read_events)
    monkeypatch.setattr(NativePaperRuntime, "_observe", observed_observe)
    monkeypatch.setattr(paper_repository_module.PaperRepository, "_consume", observed_consume)
    monkeypatch.setattr(PaperRiskRepository, "capture_source", observed_capture_source)
    monkeypatch.setattr(PaperRiskRepository, "publish_pending", observed_publish_pending)
    monkeypatch.setattr(
        paper_repository_module, "prepare_native_paper_system", observed_prepare_system
    )
    monkeypatch.setattr(PaperRiskRepository, "verify", observed_verify)
    monkeypatch.setattr(PaperRiskEvent, "from_bytes", classmethod(observed_event_decode))
    monkeypatch.setattr(PaperRiskRepository, "_economic", observed_verify_economic)
    monkeypatch.setattr(risk_repository_module, "_next_machine", observed_next_machine)
    monkeypatch.setattr(PaperRiskRepository, "_advance_risk", observed_advance_risk)
    # Separate finite post-fill measurement, never a cache or an execution grant.
    step_tls = threading.local()
    step_samples = _StepReconstructionSamples()
    cpu_profiles = _ProtectionCpuProfiles()
    step_jobs: list[dict[str, Any]] = []
    step_seen: set[str] = set()
    step_origin: dict[str, Any] | None = None
    step_unselected: dict[str, int] = {}
    step_labels = (
        "decision.prepare",
        "paper_step.encode",
        "paper_step.decode",
        "paper_step.decode_full",
        "financial_step.decode",
        "financial_step.prepare",
    )

    def new_step_row(scope_id: int, role: str, work: object) -> dict[str, Any]:
        return {
            "scope_id": scope_id,
            "role": role,
            "_work": work,
            "retained_operation_entered": False,
            "retained_operation_completed": False,
            "writer_calls_started": 0,
            "writer_operations_entered": 0,
            "writer_operations_completed": 0,
            "phases": {
                phase: {
                    name: {
                        "started": 0,
                        "completed": 0,
                        "errors": 0,
                        "dropped": 0,
                        "wall_ns_inclusive": 0,
                        "thread_cpu_ns_inclusive": 0,
                    }
                    for name in step_labels
                }
                for phase in ("RETAINED", "WRITER")
            },
        }

    def step_snapshot(*, final: bool = False) -> dict[str, Any]:
        # Scalar snapshot at the SAME existing watchdog; never decompose byte DATA there.
        rows = []
        for row in [*step_jobs, *([] if step_origin is None else [step_origin])]:
            captured = {name: value for name, value in row.items() if name != "_work"}
            captured["phases"] = {
                phase: {name: span.copy() for name, span in spans.items()}
                for phase, spans in row["phases"].items()
            }
            if final:
                work = row["_work"]
                kind = None if work is None else getattr(work, "_kind", None)
                capture = None if work is None else getattr(work, "_capture", None)
                system = None if capture is None else getattr(capture, "system", None)
                journal = None if capture is None else getattr(capture, "journal", None)
                reception = None if journal is None else getattr(journal, "reception", None)
                captured["actual_work"] = {
                    "kind": "UNKNOWN" if kind is None else kind.value,
                    "system_phase": None if system is None else system.phase.value,
                    "purpose": None if system is None else system.record.key.purpose.value,
                    "deadline_ns": None if work is None else getattr(work, "_deadline_ns", None),
                    "reception_ordinal": None if reception is None else reception.ordinal,
                }
            captured["late_or_uncompleted"] = (
                (
                    captured["retained_operation_entered"]
                    and not captured["retained_operation_completed"]
                )
                or captured["writer_operations_entered"] != captured["writer_operations_completed"]
                or any(
                    span["started"] != span["completed"]
                    for spans in captured["phases"].values()
                    for span in spans.values()
                )
            )
            rows.append(captured)
        report = {
            "scope": "DIAGNOSTIC_NOT_QUALIFYING",
            "runtime_jobs_cap": 4,
            "existing_direct_origin_writer_cap": 1,
            "timed_calls_per_label_phase_job_cap": 8,
            "roles_not_selected": step_unselected.copy(),
            "rows": rows,
            "semantics": "HIERARCHICAL_INCLUSIVE_NONADDITIVE",
            "overhead": "NOT_ISOLATED",
            "missing_role_or_cap_tail": "UNKNOWN_NOT_ZERO",
            "zero_completed_span_cost": "UNKNOWN_NOT_OBSERVED",
            "pure_queue_json_cpu": "UNKNOWN",
            "snapshot": "AFTER_HORIZON_STILL_PARTIAL_IF_WORKER_LATE"
            if final
            else "PARTIAL_NOT_ATOMIC",
            "retained_pre_operation_cost": "UNKNOWN_NOT_MEASURED",
        }
        if final:
            report["byte_samples"] = step_samples.report()
        return report

    def step_report(*, final: bool = False) -> dict[str, Any]:
        try:
            return step_snapshot(final=final)
        finally:
            if final:
                step_samples.clear()
                for row in step_jobs:
                    row["_work"] = None
                if step_origin is not None:
                    step_origin["_work"] = None

    async def step_observe(
        runtime: NativePaperRuntime,
        operation: Callable[[], object],
        *,
        wait_ms: int,
        work: NativePaperWork | NativePaperConfigurationWork | None = None,
    ) -> object:
        role = "UNSELECTED"
        if prelude_scope.get() and runtime is initial_runtime:
            kind = None if work is None else getattr(work, "_kind", None)
            if kind is not None:
                role = kind.value
                if role == "SYSTEM":
                    system = getattr(getattr(work, "_capture", None), "system", None)
                    role += ":" + ("UNKNOWN" if system is None else system.phase.value)
        if role not in {"JOURNAL", "DECISION", "SYSTEM:TX1", "SYSTEM:TX2"} or role in step_seen:
            step_unselected[role] = step_unselected.get(role, 0) + 1
            return await observed_observe(runtime, operation, wait_ms=wait_ms, work=work)
        step_seen.add(role)
        row = new_step_row(len(step_jobs) + 1, role, work)
        step_jobs.append(row)  # Exactly four fixed roles; no tail grows after their first job.
        writer_owner, repository = runtime._writer, runtime._paper

        def retained_operation() -> object:
            # Per-invocation closure, not a mutable Runtime/job routing slot.
            # A refused/concurrent _observe never invokes this operation.
            previous = getattr(step_tls, "current", None)
            row["retained_operation_entered"] = True
            step_tls.current = row, writer_owner, repository, "RETAINED"
            try:
                if row["role"] == "JOURNAL":
                    return cpu_profiles.run("JOURNAL_RETAINED", operation)
                return operation()
            finally:
                row["retained_operation_completed"] = True
                step_tls.current = previous

        return await observed_observe(runtime, retained_operation, wait_ms=wait_ms, work=work)

    def step_writer_call[T](
        owner: WriterThread,
        operation: Callable[[WriterConnection], T],
        *,
        wait_timeout_ms: int | None = None,
    ) -> T:
        context = getattr(step_tls, "current", None)
        if context is None or owner is not context[1] or context[3] == "WRITER":
            return observed_writer_call(owner, operation, wait_timeout_ms=wait_timeout_ms)
        context[0]["writer_calls_started"] += 1

        def physical(writer: WriterConnection) -> T:
            previous = getattr(step_tls, "current", None)
            context[0]["writer_operations_entered"] += 1
            step_tls.current = context[0], owner, context[2], "WRITER"
            try:
                if context[0]["role"] == "JOURNAL":
                    return cpu_profiles.run("JOURNAL_WRITER", lambda: operation(writer))
                return operation(writer)
            finally:
                context[0]["writer_operations_completed"] += 1
                step_tls.current = previous

        return observed_writer_call(owner, physical, wait_timeout_ms=wait_timeout_ms)

    origin_read = paper_repository_module.PaperRepository._read_native_protection_origin

    def step_origin_read(repository: Any, writer: Any, *args: Any, **kwargs: Any) -> Any:
        nonlocal step_origin
        context = getattr(cost_scope, "current", None)
        if context is None or not context[0].get("_prelude") or repository is not context[2]:
            return origin_read(repository, writer, *args, **kwargs)
        if step_origin is not None:
            step_unselected["READ_ORIGIN_REPEAT"] = step_unselected.get("READ_ORIGIN_REPEAT", 0) + 1
            return origin_read(repository, writer, *args, **kwargs)
        step_origin = new_step_row(1000, "READ_ORIGIN_WRITER_ONLY", None)
        step_origin["writer_operations_entered"] = 1
        previous = getattr(step_tls, "current", None)
        step_tls.current = step_origin, context[1], repository, "WRITER"
        try:
            return cpu_profiles.run(
                "ORIGIN_WRITER", lambda: origin_read(repository, writer, *args, **kwargs)
            )
        finally:
            step_origin["writer_operations_completed"] = 1
            step_tls.current = previous

    def step_measure(label: str, original: Callable[..., Any]) -> Callable[..., Any]:
        def forwarded(*args: Any, **kwargs: Any) -> Any:
            context = getattr(step_tls, "current", None)
            if context is None:
                return original(*args, **kwargs)
            row, phase = context[0], context[3]
            span = row["phases"][phase][label]
            if span["started"] == 8:
                span["dropped"] += 1
                return original(*args, **kwargs)
            span["started"] += 1
            started, cpu = perf_counter_ns(), thread_time_ns()
            result: object = None
            error_type = None
            try:
                result = original(*args, **kwargs)
            except BaseException as error:
                error_type = type(error).__name__
                raise
            else:
                return result
            finally:
                wall, used_cpu = perf_counter_ns() - started, thread_time_ns() - cpu
                span["completed"] += 1
                span["errors"] += int(error_type is not None)
                span["wall_ns_inclusive"] += wall
                span["thread_cpu_ns_inclusive"] += used_cpu
                # Original immutable references only. Linking/hash/grouping is AFTER horizon.
                raw = (
                    result
                    if label == "paper_step.encode" and error_type is None
                    else (
                        args[0]
                        if label
                        in {"paper_step.decode", "paper_step.decode_full", "financial_step.decode"}
                        and args
                        else None
                    )
                )
                step = (
                    (args[1] if len(args) > 1 else kwargs.get("step"))
                    if label == "financial_step.prepare"
                    else None
                )
                step_samples.add(
                    label,
                    row["scope_id"],
                    phase,
                    wall,
                    used_cpu,
                    raw=raw if isinstance(raw, bytes) else None,
                    returned=result
                    if label.endswith("decode") or label == "paper_step.decode_full"
                    else None,
                    step=step,
                    error_type=error_type,
                )

        return forwarded

    # Actual defining and bound aliases, each forwards its captured original ONCE.
    decision_step = step_measure("decision.prepare", native_module.prepare_native_paper_decision)
    inner_decode = step_measure("financial_step.decode", durable_state_module.decode_step)
    inner_prepare = step_measure("financial_step.prepare", durable_state_module._prepare_book_step)
    monkeypatch.setattr(native_module, "prepare_native_paper_decision", decision_step)
    monkeypatch.setattr(paper_repository_module, "prepare_native_paper_decision", decision_step)
    monkeypatch.setattr(
        native_module,
        "encode_paper_step",
        step_measure("paper_step.encode", native_module.encode_paper_step),
    )
    outer_decode = step_measure("paper_step.decode", native_module.decode_paper_step)
    monkeypatch.setattr(native_module, "decode_paper_step", outer_decode)
    monkeypatch.setattr(risk_repository_module, "decode_paper_step", outer_decode)
    monkeypatch.setattr(
        native_module,
        "_decode_paper_step_full",
        step_measure("paper_step.decode_full", native_module._decode_paper_step_full),
    )
    monkeypatch.setattr(durable_state_module, "decode_step", inner_decode)
    monkeypatch.setattr(native_module, "decode_step", inner_decode)
    monkeypatch.setattr(durable_state_module, "_prepare_book_step", inner_prepare)
    monkeypatch.setattr(native_module, "_prepare_book_step", inner_prepare)
    monkeypatch.setattr(NativePaperRuntime, "_observe", step_observe)
    monkeypatch.setattr(WriterThread, "call", step_writer_call)
    monkeypatch.setattr(
        paper_repository_module.PaperRepository, "_read_native_protection_origin", step_origin_read
    )

    plan_returns.start()
    try:
        yield rows
    finally:
        try:
            plan_returns.stop()
            if watchdog is not None:
                # A TimerHandle owns no Task/thread to join and never calls the product.
                watchdog.cancel()
        finally:
            try:
                # Only after subject/teardown horizon; no profiler stats in business flow.
                cpu_profile_report = cpu_profiles.report()
            finally:
                cpu_profiles.clear()
    report = []
    plan_context = next((row["context"] for row in rows if row["kind"] == "plan"), None)
    for captured in rows:
        row = dict(captured)
        error = row.pop("original_exception", None)
        if error is not None:
            row["exception"] = _error(error)
        if row["kind"] in {"place", "initial_settings"}:
            row["retained_budget_jobs"] = _retained_budget_report(row.pop("_budget_jobs"))
            row.pop("_budget_current")
            row.pop("_budget_target")
            if row["kind"] == "place":
                row["status"] = row["status"].value
                row["alarms"] = [code.value for code in row["alarms"]]
        elif row["kind"] == "plan":
            context, result = row.pop("context"), row.pop("result")
            row.update(
                result_kind=type(result).__name__,
                refusal_code=getattr(getattr(result, "code", None), "value", None),
                now_ns=context.now_mono_ns,
                position_observed_ns=context.position_observed_mono_ns,
                max_position_age_ns=context.max_position_age_ns,
                first_fill_ns=context.trade.first_fill_mono_ns,
                protection_deadline_ns=context.trade.protection_deadline_mono_ns,
                signed_quantity=str(context.position.signed_quantity),
                mark_price=str(context.position.mark_price),
                liquidation_price=str(context.position.liquidation_price),
                liquidation_status=None
                if context.liquidation_status is None
                else context.liquidation_status.value,
                reference_price=str(context.trade.reference_price),
                stop=repr(context.trade.stop),
            )
        elif row["kind"] == "submit":
            stage = row.pop("_stage")
            task = row.pop("_task")
            request = row.pop("_request")
            result = row.pop("_result", None)
            row["returned_outcome"] = None if result is None else result.outcome.outcome_class.value
            row["purpose"] = row["purpose"].value
            row["stage_present"] = stage is not None
            row["token_key_matches"] = row.pop("_token_key") == row.pop("_request_key")
            if stage is not None:
                row["caller_matches"] = task is row.pop("_stage_caller")
                row["request_matches"] = request is row.pop("_stage_request")
                machine = row.pop("_machine")
                origin = row.pop("_origin")
                row["saved_engine_basis"] = _saved_engine_basis(
                    origin, None if plan_context is None else plan_context.position
                )
                row["durable_row_state"] = (
                    None
                    if machine is None
                    else dict(machine.dispatch_states).get(request.dispatch_key)
                )
        elif row["kind"] == "guard_results":
            row["results"] = [
                {
                    "kind": result.job.kind.value,
                    "status": None if result.status is None else result.status.value,
                    "code": None if result.code is None else result.code.value,
                    "error": result.error,
                }
                for result in row["results"]
            ]
        report.append(row)
    with capfd.disabled():
        print(  # noqa: T201 -- Buffered original results/flags, decomposed only after the real horizon.
            "FILL-PROTECTION-FIRST-CAUSE "
            + json.dumps(
                {
                    "events": report,
                    "plan_return_probe": plan_returns.report(),
                    "protection_prelude": prelude_snapshot(final=True),
                    "step_reconstruction": step_report(final=True),
                    "finite_cpu_profiles": cpu_profile_report,
                    "overflow": overflow,
                    "total_job_slots_used": job_slots_used,
                    "total_job_overflow": job_overflow_total,
                },
                sort_keys=True,
            )
        )


def _wrong_money_request(
    request: AlgoRequest | OrderRequest, origin: PaperProtectionOrigin
) -> AlgoRequest | OrderRequest:
    data = dict(request)
    if isinstance(request, OrderRequest):
        data["quantity"] = request.quantity + request.quantity
        return OrderRequest.model_validate(data, strict=True)
    assert request.trigger_price is not None
    data["trigger_price"] = request.trigger_price + origin.spec.tick
    return AlgoRequest.model_validate(data, strict=True)


def _assert_durable_reducing_bindings(rows: list[dict[str, Any]]) -> None:
    checked = 0
    accepted = 0
    for row in rows:
        if row["kind"] != "submit" or not isinstance(row["_request"], (AlgoRequest, OrderRequest)):
            continue
        request = row["_request"]
        machine = row["_machine"]
        origin = row["_origin"]
        assert machine is not None
        assert dict(machine.dispatch_states).get(request.dispatch_key) == "SENT"
        body = dict(machine.dispatches).get(request.dispatch_key)
        assert body is not None
        record = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        result = row.get("_result")
        accepted += int(
            result is not None and result.outcome.outcome_class is OutcomeClass.ACCEPTED
        )
        # This exact real TX2 row permits its actual request, including a rebuilt bound DTO.
        records_module.check_reducing_dispatch(record, request, origin)
        # A valid external request with different money is not the command this FULL stored.
        wrong_money = _wrong_money_request(request, origin)
        with pytest.raises(InvalidCommit, match="PAPER_PROTECTION_IMMUTABLE_WIRE_CHANGED"):
            records_module.check_reducing_dispatch(record, wrong_money, origin)
        # The opening trade's genuine PRIMARY row cannot serve as a reducing SYSTEM row.
        with pytest.raises(
            InvalidCommit, match="PAPER_PROTECTION_ORIGINAL_REDUCING_SCOPE_REQUIRED"
        ):
            records_module.check_reducing_dispatch(origin.dispatch, request, origin)
        checked += 1
    assert checked > 0
    assert accepted > 0, "the real safety write must complete its original paired economic commit"


def _assert_normal_cover(rows: list[dict[str, Any]]) -> None:
    plans = [row for row in rows if row["kind"] == "plan"]
    assert plans
    assert isinstance(plans[0]["result"], ProtectionPlan)
    assert plans[0]["context"].position.liquidation_price is None
    assert plans[0]["context"].liquidation_status is LiquidationStatus.NONE
    assert all(
        row["kind"] != "submit" or row["purpose"] is not DispatchPurpose.EMERGENCY for row in rows
    ), "this normal-cover control must not pass through an emergency flattening"
    assert any(
        row["kind"] == "submit"
        and row["purpose"] is DispatchPurpose.PROTECT_STOP
        and row.get("_result") is not None
        and row["_result"].outcome.outcome_class is OutcomeClass.ACCEPTED
        for row in rows
    )


def test_delayed_fill_reaches_durable_cover_or_flat(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: delivery._CrossingPeer,
    protection_cause: list[dict[str, Any]],
) -> None:
    # Reuse the exact genuine ENTRY/peer crossing/FULL/debt assertions, with no fake state.
    delivery.test_delayed_primary_fill_is_observed_and_protected_before_market_ack(
        initial_inputs, monkeypatch, crossing_peer
    )
    _assert_normal_cover(protection_cause)
    _assert_durable_reducing_bindings(protection_cause)
