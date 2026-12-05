"""Actual AI PRIMARY capture, using the existing original native entry setup.

This test stops at the original resting PRIMARY; it neither relabels a MANUAL
entry nor executes a management close. Source9's existing scripted-brain fixture,
the actual P9 getter, native setting codec and plan V2 consumer must be composed.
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
from trader.sys.service.management_entry import decode_management_entry
from trader.sys.service.management_settings import management_settings
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlanUnavailableError
from trader.sys.service.paper_service import NativePaperService
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.risk_intent import IntentOrigin, RiskBook

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.risk.inputs import AuthoritySource
    from trader.store.connection import WriterConnection
    from trader.store.runtime import ExecutionStoreRuntime
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader.sys.service.paper_execution import NativePaperExecution
    from trader_domain.exec_ids import DispatchKey
    from trader_domain.guard_wire import RegisteredAuthority
    from trader_domain.risk_intent import TradeIntent


@dataclass(frozen=True)
class _LegacyAuthorityRead:
    """The already supported map-only read port, forwarding real P9 authorities."""

    source: AuthoritySource

    def registered_authorities(self) -> Mapping[str, RegisteredAuthority]:
        return self.source.registered_authorities()


@contextmanager
def _before_full_and_tx2(
    owner: NativePaperExecution,
) -> Iterator[list[tuple[str, DispatchKey, bytes]]]:
    """Passive observations of actual calls; no financial callback is replaced."""
    monitor = sys.monitoring
    tools = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index, name in enumerate(tools) if name is None)
    before_full = NativePaperEntryPublication.commit_async.__code__
    before_tx2 = NativePaperOrderRecords.claim_sent_async.__code__
    codes = (before_full, before_tx2)
    local = tuple((code, monitor.get_local_events(tool, code)) for code in codes)
    rows: list[tuple[str, DispatchKey, bytes]] = []

    def observed(actual: object, _offset: int) -> None:
        frame = sys._getframe(1)
        record = frame.f_locals.get("record")
        if (
            not isinstance(record, DispatchRecord)
            or record.key.purpose is not DispatchPurpose.PRIMARY
        ):
            return
        if actual is before_full and frame.f_locals.get("engine") is owner._engine:
            task = asyncio.current_task()
            assert task is not None
            final = owner._plans._owned().state.final[task]
            assert final.record is record
            assert owner._records.record(record.key) is None
            rows.append(("BEFORE_FULL", record.key, final.payload))
        elif actual is before_tx2 and frame.f_locals.get("self") is owner._records:
            assert owner._records.record(record.key) == record
            assert owner._records.dispatch_state(record.key) == "CREATED"
            previous = next(
                image for phase, key, image in rows if phase == "BEFORE_FULL" and key == record.key
            )
            rows.append(("BEFORE_TX2", record.key, previous))

    monitor.use_tool_id(tool, "original-management-entry-capture")
    previous = monitor.register_callback(tool, monitor.events.PY_START, observed)
    try:
        for code in codes:
            monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield rows
    finally:
        for code, events in local:
            monitor.set_local_events(tool, code, events)
        monitor.register_callback(tool, monitor.events.PY_START, previous)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == tools


async def _stored_primary_origin(owner: NativePaperExecution, key: DispatchKey) -> bytes:
    paper = owner._runtime._paper
    assert paper is not None

    def read(writer: WriterConnection) -> bytes:
        audit = AuditLog(writer, owner._clock)
        audit.verify()
        for event in read_events(writer, after=0, limit=MAX_EVENT_BATCH):
            if event.kind != PAPER_RISK_EVENT_KIND:
                continue
            value = PaperRiskEvent.from_bytes(canonical_bytes(event.payload))
            if value.plan_origin_json is None:
                continue
            raw = value.plan_origin_json.encode("ascii")
            origin = loads_strict(raw)
            if (
                not isinstance(origin, dict)
                or origin.get("format") != "trader.native-plan-origin.v2"
            ):
                continue
            record = DispatchRecord.from_body(
                loads_strict(str(origin["record_json"]).encode("ascii"))
            )
            if record.key == key:
                assert audit.payload(event.audit_sequence) == event.payload
                return raw
        raise AssertionError("actual PRIMARY FULL has no management origin")

    result: object = await paper.owner.run(read)
    if not isinstance(result, bytes):
        raise TypeError("actual PRIMARY origin read returned non-bytes")
    return result


async def _assert_saved_capture(
    owner: NativePaperExecution,
    observations: list[tuple[str, DispatchKey, bytes]],
    entry: TradeIntent,
    settings: Settings,
    book: BookBrainAuthorities,
    decision_id: str,
) -> None:
    assert [phase for phase, _key, _image in observations] == ["BEFORE_FULL", "BEFORE_TX2"]
    first, second = observations
    assert first[1:] == second[1:]
    stored = await _stored_primary_origin(owner, first[1])
    assert stored == first[2]
    outer = loads_strict(stored)
    assert isinstance(outer, dict)
    image = outer["management_entry_json"]
    assert isinstance(image, str)
    captured = decode_management_entry(image.encode("ascii"))
    assert captured.intent == entry
    selected = management_settings(settings)
    assert captured.parameter_values == selected.parameter_values
    assert captured.tradfi_weekend_hold is selected.tradfi_weekend_hold
    assert captured.btc_shock_be is selected.btc_shock_be
    accepted = book.accepted_entry(decision_id)
    assert accepted is not None
    assert captured.decision == accepted[0]
    assert captured.decision_record_hash == accepted[1].record_hash
    assert captured.final_call_record_hash == accepted[2].record_hash
    assert not owner._requests


@pytest.mark.parametrize("entry_source", ["ACCEPTED", "MAP_ONLY"])
def test_actual_ai_primary_captures_before_full_and_tx2_or_holds_without_getter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entry_source: str
) -> None:
    async def scenario() -> None:
        script = origin_cases._ScriptedAgent.original()
        retained: list[tuple[origin_cases._ScriptedAgent, BookBrainAuthorities, str, Settings]] = []
        with ExitStack() as journals, monkeypatch.context() as patch:

            def service_with_original_authority(
                settings: Settings, store: ExecutionStoreRuntime, **kwargs: Any
            ) -> NativePaperService:
                authorities, decision_id, published, _pack = journals.enter_context(
                    origin_cases._published_scripted_authorities(
                        tmp_path / "scripted-orders", store.clock, script
                    )
                )
                book = authorities.for_book(RiskBook.PAPER)
                retained.append((published, book, decision_id, settings))
                source: AuthoritySource = (
                    book if entry_source == "ACCEPTED" else _LegacyAuthorityRead(book)
                )
                return NativePaperService(settings, store, authorities=source, **kwargs)

            patch.setattr(execution_cases, "NativePaperService", service_with_original_authority)
            async with execution_cases._owner_case(
                tmp_path / "native", monkeypatch, declared=True, healthy_brain=True
            ) as (service, owner):
                await service.start_execution()
                published, book, decision_id, settings = retained[0]
                entry = published.intent(
                    book._owner, decision_id, created_ns=owner._clock.now_utc_ns()
                )
                assert entry.origin is IntentOrigin.AI
                deadline = owner._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                prepared = await service.prepare_settings(entry, deadline_ns=deadline)
                assert prepared.verdict is SettingsVerdict.READY
                before = owner._repository.machine_snapshot()
                with _before_full_and_tx2(owner) as observations:
                    if entry_source == "MAP_ONLY":
                        with pytest.raises(
                            NativePaperPlanUnavailableError, match="ENTRY_SOURCE_UNAVAILABLE"
                        ):
                            await service.submit_tool(entry, deadline_ns=deadline)
                        assert observations == []
                        assert owner._repository.machine_snapshot().dispatches == before.dispatches
                        return
                    submitted = await service.submit_tool(entry, deadline_ns=deadline)
                assert submitted.report.status is ExecStatus.RECORDED
                await _assert_saved_capture(owner, observations, entry, settings, book, decision_id)

    asyncio.run(scenario())
