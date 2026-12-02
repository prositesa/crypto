"""Actual first witnesses for the two entry-capture review findings.

One original AI/native PAPER PRIMARY supplies immutable event DATA to both
checks. Monitoring observes the actual retained Task, locks and Core calls;
it replaces no Core callback, Risk answer, financial input or execution result.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service import test_default_paper_execution as execution_cases
from tests.unit.service import test_paper_management_origin as origin_cases
from trader.execution.engine import ExecStatus
from trader.execution.settings_writes import SettingsVerdict
from trader.store.audit_db import AuditLog
from trader.store.repos.events import MAX_EVENT_BATCH, read_events
from trader.store.repos.paper_risk import PAPER_RISK_EVENT_KIND, PaperRiskEvent
from trader.store.writer_thread import WriterThread
from trader.sys.service.paper_service import NativePaperService
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_intent import IntentOrigin, RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.risk_intent import TradeIntent


@dataclass(frozen=True)
class _GenerationObservation:
    task_id: int
    retained: bool
    service_lock_owned: bool
    instrument_lock_owned: bool


@dataclass(frozen=True)
class _OriginalEntry:
    event_bytes: bytes
    generation_observations: tuple[_GenerationObservation, ...]


def _target_lock(owner: NativePaperExecution, value: object) -> asyncio.Lock | None:
    if value is owner._lock:
        return owner._lock
    return next((lock for lock in owner._engine._locks.values() if lock is value), None)


@contextmanager
def _observe_generation_lock_owners(
    owner: NativePaperExecution,
) -> Iterator[list[_GenerationObservation]]:
    """Track real lock acquire/release ownership, including unrelated Tasks."""
    origin = owner._plans._owned().source
    generation = origin.store.configuration_generation
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    writer_run = WriterThread.run.__code__
    acquired = asyncio.Lock.acquire.__code__
    released = asyncio.Lock.release.__code__
    codes = (writer_run, acquired, released)
    local = tuple((code, monitor.get_local_events(tool, code)) for code in codes)
    lock_owners: dict[asyncio.Lock, asyncio.Task[object]] = {}
    observations: list[_GenerationObservation] = []

    def starting(actual: object, _offset: int) -> None:
        if actual is not writer_run:
            return
        frame = sys._getframe(1)
        if (
            frame.f_locals.get("self") is not origin.core
            or frame.f_locals.get("operation") != generation
        ):
            return
        task = asyncio.current_task()
        assert task is not None
        observations.append(
            _GenerationObservation(
                id(task),
                task in owner._requests,
                lock_owners.get(owner._lock) is task,
                any(lock_owners.get(lock) is task for lock in owner._engine._locks.values()),
            )
        )

    def returned(actual: object, _offset: int, result: object) -> None:
        if actual is not acquired and actual is not released:
            return
        lock = _target_lock(owner, sys._getframe(1).f_locals.get("self"))
        if lock is None:
            return
        task = asyncio.current_task()
        if task is None:
            return
        if actual is acquired and result is True:
            lock_owners[lock] = task
        elif actual is released and lock_owners.get(lock) is task:
            lock_owners.pop(lock)

    monitor.use_tool_id(tool, "original-entry-generation-lock-owners")
    previous_start = monitor.register_callback(tool, monitor.events.PY_START, starting)
    previous_return = monitor.register_callback(tool, monitor.events.PY_RETURN, returned)
    try:
        monitor.set_local_events(tool, writer_run, monitor.events.PY_START)
        monitor.set_local_events(tool, acquired, monitor.events.PY_RETURN)
        monitor.set_local_events(tool, released, monitor.events.PY_RETURN)
        yield observations
    finally:
        for code, events in local:
            monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_START, previous_start)
        monitor.register_callback(tool, monitor.events.PY_RETURN, previous_return)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _entry_event(owner: NativePaperExecution, intent: TradeIntent) -> bytes:
    paper = owner._runtime._paper
    assert paper is not None

    def read(writer: WriterConnection) -> bytes:
        audit = AuditLog(writer, owner._clock)
        audit.verify()
        for event in read_events(writer, after=0, limit=MAX_EVENT_BATCH):
            if event.kind != PAPER_RISK_EVENT_KIND:
                continue
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            if value.operation != "ENTRY" or value.dispatch_json is None:
                continue
            record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
            if (
                record.key.purpose is DispatchPurpose.PRIMARY
                and record.key.intent_id == intent.intent_id
            ):
                assert audit.payload(event.audit_sequence) == event.payload
                return value.to_bytes()
        raise AssertionError("actual AI PRIMARY ENTRY publication was not found")

    result: object = await paper.owner.run(read)
    assert isinstance(result, bytes)
    return result


async def _original_native_entry(directory: Path, patch: pytest.MonkeyPatch) -> _OriginalEntry:
    script = origin_cases._ScriptedAgent.original()
    retained: list[tuple[origin_cases._ScriptedAgent, BookBrainAuthorities, str]] = []
    with ExitStack() as journals:

        def service_with_original_authority(
            settings: Settings, store: ExecutionStoreRuntime, **kwargs: Any
        ) -> NativePaperService:
            authorities, decision_id, published, _pack = journals.enter_context(
                origin_cases._published_scripted_authorities(
                    directory / "scripted-orders", store.clock, script
                )
            )
            book = authorities.for_book(RiskBook.PAPER)
            retained.append((published, book, decision_id))
            return NativePaperService(settings, store, authorities=book, **kwargs)

        patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
        async with execution_cases._owner_case(
            directory / "native", patch, declared=True, healthy_brain=True
        ) as (service, owner):
            await service.start_execution()
            published, book, decision_id = retained[0]
            intent = published.intent(
                book._owner, decision_id, created_ns=owner._clock.now_utc_ns()
            )
            assert intent.origin is IntentOrigin.AI
            deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            prepared = await service.prepare_settings(intent, deadline_ns=deadline)
            assert prepared.verdict is SettingsVerdict.READY
            with _observe_generation_lock_owners(owner) as observed:
                submitted = await service.submit_tool(intent, deadline_ns=deadline)
            assert submitted.report.status is ExecStatus.RECORDED
            raw = await _entry_event(owner, intent)
            assert not owner._requests
            result = _OriginalEntry(raw, tuple(observed))
    return result


@pytest.fixture(scope="module")
def original_entry(tmp_path_factory: pytest.TempPathFactory) -> _OriginalEntry:
    directory = tmp_path_factory.mktemp("entry-review-p2")
    with pytest.MonkeyPatch.context() as patch:
        return asyncio.run(_original_native_entry(directory, patch))


def test_actual_v2_entry_requires_object_and_preserves_legacy_v1(
    original_entry: _OriginalEntry,
) -> None:
    raw = original_entry.event_bytes
    original = PaperRiskEvent.from_bytes(raw)
    assert original.to_bytes() == raw
    assert original.plan_origin_json is not None
    plan = loads_strict(original.plan_origin_json.encode("ascii"))
    assert isinstance(plan, dict)
    assert plan["format"] == "trader.native-plan-origin.v2"
    opaque = plan["management_entry_json"]
    assert isinstance(opaque, str)
    assert isinstance(loads_strict(opaque.encode("ascii")), dict)
    payload = loads_strict(raw)
    assert isinstance(payload, dict)
    legacy_plan = plan | {"format": "trader.native-plan-origin.v1"}
    del legacy_plan["management_entry_json"]
    legacy_raw = canonical_bytes(
        payload | {"plan_origin_json": canonical_bytes(legacy_plan).decode("ascii")}
    )
    assert PaperRiskEvent.from_bytes(legacy_raw).to_bytes() == legacy_raw
    for non_object in ('"scalar"', "[]", "null"):
        invalid_plan = plan | {"management_entry_json": non_object}
        invalid = canonical_bytes(
            payload | {"plan_origin_json": canonical_bytes(invalid_plan).decode("ascii")}
        )
        with pytest.raises(ValueError, match="MANAGEMENT_ENTRY"):
            PaperRiskEvent.from_bytes(invalid)


def test_actual_core_generation_waits_precede_owned_serialization_locks(
    original_entry: _OriginalEntry,
) -> None:
    observed = original_entry.generation_observations
    assert observed
    assert len({row.task_id for row in observed}) == 1
    assert all(row.retained for row in observed)
    assert all(not row.service_lock_owned for row in observed), observed
    assert all(not row.instrument_lock_owned for row in observed), observed
