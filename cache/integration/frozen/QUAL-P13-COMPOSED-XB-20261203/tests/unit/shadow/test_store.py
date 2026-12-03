"""Actual Core FULL shadow DATA, duplicate replay, rollback and owned cancellation."""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import suppress
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, override

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.shadow import DEADLINE, bounded, clock, run_scenario
from tests.unit.sim import core, frame, order
from trader.shadow.ledger import ShadowBatch, ShadowLedger, ShadowResult
from trader.shadow.store import SHADOW_BATCH_RECORDED_V1, AuditShadowSink
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.writer_thread import WriterThread
from trader_domain.paper_results import PaperResultQuality

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.settings import DatabaseSettings
    from trader_domain.clock import Clock

MAX_BYTES = 1_000_000


def original_batch(identity: str = "original-session:0") -> ShadowBatch:
    engine, _ = core()
    engine.observe(frame())
    engine.accept(order(engine.profile))
    # An actual still-open simulation is diagnostic, not an eligible closed result.
    row = ShadowResult(
        "original-study",
        "original-run",
        "original-cost",
        Decimal(0),
        PaperResultQuality.UNKNOWN,
        "original-open-result",
        engine.export_state(),
        None,
    )
    return ShadowBatch(identity, results=(row,))


def sink_for(owner: WriterThread, *, maximum: int = MAX_BYTES) -> AuditShadowSink:
    return AuditShadowSink(owner, actor="SYSTEM", max_payload_bytes=maximum)


def head(owner: WriterThread) -> AuditHead:
    return owner.call(
        lambda writer: AuditLog(writer, owner.clock).head(),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )


def test_actual_full_batch_and_native_snapshot_survive_original_writer_reopen(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        source_clock = clock()
        settings = core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        owner = WriterThread(settings, source_clock)
        original = original_batch()
        try:
            before = head(owner)
            sink = sink_for(owner)
            await sink.append(original, deadline_ns=DEADLINE)
            stored = sink.stored
            assert stored is not None
            assert stored.audit_sequence == before.sequence + 1
            assert stored.batch == original
            rows = owner.call(
                lambda writer: writer.query(
                    "SELECT action,book,input_ref,payload_json,payload_hash "
                    "FROM audit_log WHERE seq=?",
                    (stored.audit_sequence,),
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            action, book, identity, payload, digest = rows[0]
            assert action == SHADOW_BATCH_RECORDED_V1
            assert book == "SIMULATION"
            assert identity == "original-session:0"
            assert type(payload) is str
            assert hashlib.sha256(payload.encode("ascii")).hexdigest() == digest
            assert digest == stored.payload_sha256
            assert await sink.read(after_sequence=0, limit=10, deadline_ns=DEADLINE) == (stored,)
            assert ShadowLedger.project(stored.batch.results).raw == ()
        finally:
            owner.close()
        reopened = WriterThread(settings, source_clock)
        try:
            durable = sink_for(reopened)
            loaded = await durable.read(after_sequence=0, limit=10, deadline_ns=DEADLINE)
            assert loaded == (stored,)
            before_duplicate = head(reopened)
            await durable.append(original, deadline_ns=DEADLINE)
            assert durable.stored == stored
            assert head(reopened) == before_duplicate
            assert (
                await durable.read(
                    after_sequence=stored.audit_sequence,
                    limit=10,
                    deadline_ns=DEADLINE,
                )
                == ()
            )
        finally:
            reopened.close()

    run_scenario(scenario())


def test_changed_duplicate_batch_never_appends_another_audit_row(tmp_path: Path) -> None:
    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            clock(),
        )
        try:
            sink = sink_for(owner)
            original = original_batch()
            await sink.append(original, deadline_ns=DEADLINE)
            before = head(owner)
            changed = replace(original, results=())
            with pytest.raises(ValueError, match="changed its original input/owner"):
                await sink.append(changed, deadline_ns=DEADLINE)
            assert head(owner) == before
            assert isinstance(sink.error, ValueError)
            assert len(await sink.read(after_sequence=0, limit=10, deadline_ns=DEADLINE)) == 1
        finally:
            owner.close()

    run_scenario(scenario())


def test_expired_or_oversize_batch_cannot_enter_original_journal(tmp_path: Path) -> None:
    async def scenario() -> None:
        source_clock = clock()
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            source_clock,
        )
        try:
            before = head(owner)
            with pytest.raises(TimeoutError, match="original shadow Store deadline expired"):
                await sink_for(owner).append(
                    original_batch(), deadline_ns=source_clock.monotonic_ns()
                )
            assert head(owner) == before
            with pytest.raises(ValueError, match="payload byte budget"):
                await sink_for(owner, maximum=1).append(original_batch(), deadline_ns=DEADLINE)
            assert head(owner) == before
        finally:
            owner.close()

    run_scenario(scenario())


def test_original_full_rollback_keeps_retry_identity_and_store_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        owner = WriterThread(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            clock(),
        )
        original_append = AuditLog.append_pending

        def broken(
            audit: AuditLog,
            action: str,
            payload: object,
            context: AuditContext,
            *,
            input_ref: str | None = None,
        ) -> AuditHead:
            original_append(audit, action, payload, context, input_ref=input_ref)
            raise OSError("actual shadow append failure before commit")

        try:
            sink = sink_for(owner)
            original = original_batch()
            before = head(owner)
            with monkeypatch.context() as patch:
                patch.setattr(AuditLog, "append_pending", broken)
                with pytest.raises(OSError, match="before commit") as error:
                    await sink.append(original, deadline_ns=DEADLINE)
            assert sink.error is error.value
            assert head(owner) == before
            await sink.append(original, deadline_ns=DEADLINE)
            stored = sink.stored
            assert stored is not None
            assert stored.audit_sequence == before.sequence + 1
            assert stored.batch.batch_id == "original-session:0"
        finally:
            owner.close()

    run_scenario(scenario())


class HeldWriter(WriterThread):
    def __init__(self, settings: DatabaseSettings, source_clock: Clock) -> None:
        super().__init__(settings, source_clock)
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    @override
    async def run[T](self, operation: Callable[[WriterConnection], T]) -> T:
        self.entered.set()
        await bounded(self.release.wait())
        return await super().run(operation)


def test_cancellation_collects_actual_full_ack_and_retains_completed_batch(tmp_path: Path) -> None:
    async def scenario() -> None:
        owner = HeldWriter(
            core_database_settings(tmp_path, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            clock(),
        )
        pending: asyncio.Task[None] | None = None
        try:
            sink = sink_for(owner)
            pending = asyncio.create_task(sink.append(original_batch(), deadline_ns=DEADLINE))
            await bounded(owner.entered.wait())
            assert bool(sink.pending)
            with pytest.raises(RuntimeError, match="already in flight"):
                await sink.read(after_sequence=0, limit=10, deadline_ns=DEADLINE)
            pending.cancel()
            owner.release.set()
            with pytest.raises(asyncio.CancelledError):
                await bounded(pending)
            stored = sink.stored
            assert stored is not None
            assert not sink.pending
            assert await sink.read(after_sequence=0, limit=10, deadline_ns=DEADLINE) == (stored,)
        finally:
            owner.release.set()
            if pending is not None:
                with suppress(asyncio.CancelledError):
                    await bounded(pending)
            owner.close()

    run_scenario(scenario())
