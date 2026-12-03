"""Original FULL receipts, native gate injection and honest missing first-LIVE producers."""

from __future__ import annotations

import asyncio
import hashlib
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_first_live_evidence import assignment, forward_batch, forward_window
from trader.adapters.paper.first_live import (
    FirstLivePublication,
    OriginalP16Gate,
)
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.writer_thread import WriterClosedError, WriterThread
from trader.sys.service.paper_reports import (
    first_live_evidence_publisher,
    original_first_live_publisher,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.first_live_evidence import (
    FirstLiveEvidenceArtifact,
    FirstLiveEvidenceBatch,
    FirstLiveMode,
    FirstLiveModeInterval,
)
from trader_domain.paper_readiness import ReadinessStatus

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from trader_domain.paper_report import PaperReportWindow
    from trader_domain.promo_criteria import GateEvaluation

DEADLINE = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
WAIT_SECONDS = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


async def bounded[T](operation: Awaitable[T]) -> T:
    async with asyncio.timeout(WAIT_SECONDS):
        return await operation


def request(mode: FirstLiveMode) -> FirstLivePublication:
    return FirstLivePublication(
        "fixture:forward:gate", assignment(mode).version_id, "niche:one", mode, forward_window()
    )


class Source:
    def __init__(self, batch: FirstLiveEvidenceBatch) -> None:
        self.batch = batch
        self.calls: list[tuple[FirstLiveModeInterval, str, int]] = []

    async def first_live_evidence_as_of(
        self,
        *,
        assignment: FirstLiveModeInterval,
        window: PaperReportWindow,
        deadline_ns: int,
    ) -> FirstLiveEvidenceBatch | None:
        self.calls.append((assignment, window.window_ref, deadline_ns))
        return self.batch


class CountedNative(OriginalP16Gate):
    def __init__(self) -> None:
        self.calls = 0

    def evaluate(self, batch: FirstLiveEvidenceBatch) -> GateEvaluation:
        self.calls += 1
        return super().evaluate(batch)


@pytest.mark.parametrize("mode", list(FirstLiveMode))
def test_missing_actual_mode_source_is_durable_unknown_with_real_core_receipt(
    tmp_path: Path,
    mode: FirstLiveMode,
) -> None:
    async def scenario() -> None:
        settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        clock = ManualClock(3000)
        owner = WriterThread(settings, clock)
        try:
            before = owner.call(
                lambda writer: AuditLog(writer, clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            kernel = CountedNative()
            publisher = first_live_evidence_publisher(
                owner, None, kernel, stage_source=None, actor="SYSTEM"
            )
            receipt = await publisher.publish(request(mode), deadline_ns=DEADLINE)
            assert receipt.audit_sequence == before.sequence + 1
            assert kernel.calls == 0
            rows = owner.call(
                lambda writer: writer.query(
                    "SELECT action,book,payload_json,payload_hash FROM audit_log WHERE seq=?",
                    (receipt.audit_sequence,),
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            action, book, payload, digest = rows[0]
            assert action == (
                "OBSERVE_GATE_EVALUATED_V1"
                if mode is FirstLiveMode.OBSERVE
                else "SHADOW_GATE_EVALUATED_V1"
            )
            assert book == (None if mode is FirstLiveMode.OBSERVE else "PAPER")
            assert type(payload) is str
            assert digest == receipt.payload_sha256
            assert hashlib.sha256(payload.encode("ascii")).hexdigest() == digest
            artifact = FirstLiveEvidenceArtifact.from_bytes(payload.encode("ascii"))
            assert artifact.status is ReadinessStatus.UNKNOWN
            assert artifact.batch is None
            assert artifact.evaluation is None
        finally:
            owner.close()
        reopened = WriterThread(settings, clock)
        try:
            actual = reopened.call(
                lambda writer: AuditLog(writer, clock).payload(receipt.audit_sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert (
                FirstLiveEvidenceArtifact.from_bytes(canonical_bytes(actual)).canonical_bytes()
                == artifact.canonical_bytes()
            )
        finally:
            reopened.close()

    asyncio.run(bounded(scenario()))


def test_paper_data_cannot_bypass_missing_original_stage_custody(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            ManualClock(3000),
        )
        try:
            source, kernel = Source(forward_batch(FirstLiveMode.SHADOW)), CountedNative()
            publisher = first_live_evidence_publisher(
                owner, source, kernel, stage_source=None, actor="SYSTEM"
            )
            actual = await publisher.build(request(FirstLiveMode.SHADOW), deadline_ns=DEADLINE)
            assert actual.status is ReadinessStatus.UNKNOWN
            assert actual.stage_assignment is None
            assert actual.batch is None
            assert actual.evaluation is None
            assert kernel.calls == 0
            assert source.calls == []
        finally:
            owner.close()

    asyncio.run(bounded(scenario()))


def test_expired_original_full_transaction_rolls_back_without_a_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actual = AuditLog.append_pending
    clock = ManualClock(3000)

    def expire(
        audit: AuditLog, action: str, payload: object, context: AuditContext, **metadata: str | None
    ) -> AuditHead:
        head = actual(audit, action, payload, context, **metadata)
        if action == "SHADOW_GATE_EVALUATED_V1":
            clock.advance_ns(DEADLINE)
        return head

    monkeypatch.setattr(AuditLog, "append_pending", expire)

    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
        )
        try:
            before = owner.call(
                lambda writer: AuditLog(writer, clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            publisher = first_live_evidence_publisher(
                owner, None, OriginalP16Gate(), stage_source=None, actor="SYSTEM"
            )
            with pytest.raises(TimeoutError, match="original first-LIVE evidence deadline expired"):
                await publisher.publish(request(FirstLiveMode.SHADOW), deadline_ns=DEADLINE)
            assert publisher.receipt is None
            assert not publisher.pending
            assert (
                owner.call(
                    lambda writer: AuditLog(writer, clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                == before
            )
        finally:
            owner.close()

    asyncio.run(bounded(scenario()))


@pytest.mark.parametrize("mode", list(FirstLiveMode))
def test_original_factory_empty_core_stage_cut_is_durable_unknown(
    tmp_path: Path, mode: FirstLiveMode
) -> None:
    async def scenario() -> None:
        clock = ManualClock(3000)
        settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        owner = WriterThread(settings, clock)
        try:
            before = owner.call(
                lambda writer: AuditLog(writer, clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            publisher = original_first_live_publisher(owner, None, actor="SYSTEM")
            artifact = await publisher.build(request(mode), deadline_ns=DEADLINE)
            assert artifact.status is ReadinessStatus.UNKNOWN
            assert artifact.stage_assignment is None
            assert artifact.batch is None
            assert artifact.evaluation is None
            assert (
                owner.call(
                    lambda writer: AuditLog(writer, clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                == before
            )
            receipt = await publisher.publish(request(mode), deadline_ns=DEADLINE)
            assert receipt.audit_sequence == before.sequence + 1
            actual = owner.call(
                lambda writer: AuditLog(writer, clock).payload(receipt.audit_sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            assert (
                FirstLiveEvidenceArtifact.from_bytes(canonical_bytes(actual)).canonical_bytes()
                == artifact.canonical_bytes()
            )
            assert publisher.receipt == receipt
            assert not publisher.pending
        finally:
            owner.close()
        reopened = WriterThread(settings, clock)
        try:
            actual = reopened.call(
                lambda writer: AuditLog(writer, clock).payload(receipt.audit_sequence),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            restored = FirstLiveEvidenceArtifact.from_bytes(canonical_bytes(actual))
            assert restored.canonical_bytes() == artifact.canonical_bytes()
            assert restored.status is ReadinessStatus.UNKNOWN
            assert restored.stage_assignment is None
        finally:
            reopened.close()

    asyncio.run(bounded(scenario()))


def test_original_factory_stage_read_uses_the_physical_core_owner_lifetime(tmp_path: Path) -> None:
    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            ManualClock(3000),
        )
        try:
            publisher = original_first_live_publisher(owner, None, actor="SYSTEM")
        finally:
            owner.close()
        assert owner.closed
        with pytest.raises(WriterClosedError, match="WRITER_CLOSED"):
            await publisher.build(request(FirstLiveMode.SHADOW), deadline_ns=DEADLINE)
        assert publisher.receipt is None
        assert not publisher.pending

    asyncio.run(bounded(scenario()))


def test_original_factory_preserves_the_original_expired_deadline(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(3000)
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
        )
        try:
            publisher = original_first_live_publisher(owner, None, actor="SYSTEM")
            before = owner.call(
                lambda writer: AuditLog(writer, clock).head(),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            clock.advance_ns(DEADLINE)
            with pytest.raises(TimeoutError, match="original first-LIVE evidence deadline expired"):
                await publisher.publish(request(FirstLiveMode.SHADOW), deadline_ns=DEADLINE)
            assert publisher.receipt is None
            assert not publisher.pending
            assert (
                owner.call(
                    lambda writer: AuditLog(writer, clock).verify(),
                    wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
                == before
            )
        finally:
            owner.close()

    asyncio.run(bounded(scenario()))
