"""Genuine Store audit coupling DATA; no native IMAGE, vault or authentication claim."""

import asyncio
import io
import json
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_native_mail import actual_mail
from tests.unit.service.test_production_execution_inputs import VaultStateData
from trader.adapters.base.sbox_verbs import FrameLink, LinkOpener
from trader.admin.audit.audit import Audit, AuditContext
from trader.admin.audit.verification import DAILY_OFFSET_NS, DAY_NS
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.app import JsonLog
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.sbox_channel import NativeReadOpener
from trader_domain.clock import ManualClock

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def _owners(
    directory: Path,
) -> tuple[ProductionExecutionBootstrap, ExecutionStoreRuntime, VaultStateData, Path]:
    settings = settings_at(directory)
    store = ExecutionStoreRuntime(
        ManualClock(DAY_NS + DAILY_OFFSET_NS), journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    )
    bootstrap = ProductionExecutionBootstrap(settings, store)
    vault = VaultStateData()
    anchors = directory / "anchors"
    anchors.mkdir()
    return bootstrap, store, vault, anchors


def _seed(owner: WriterThread) -> None:
    owner.call(
        lambda writer: Audit(writer, owner.clock).append(
            "ONE", {"synthetic": "audit-binding"}, AuditContext("SYSTEM", "test.audit_binding")
        )
    )


def _bind_mail_opener(
    bootstrap: ProductionExecutionBootstrap, opener: LinkOpener, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Original client/dispatcher, controlled frame endpoint DATA; no IMAGE/peer claim."""
    original = NativeReadOpener.open

    async def controlled(current: NativeReadOpener, *, deadline_ns: int) -> FrameLink:
        if current is bootstrap._mail_opener:
            job = bootstrap._audit_anchor_job
            assert job is not None
            assert job.physical_reaped
            assert bootstrap._audit_emitted
            return await opener.open(deadline_ns=deadline_ns)
        return await original(current, deadline_ns=deadline_ns)

    monkeypatch.setattr(NativeReadOpener, "open", controlled)


async def _retire(bootstrap: ProductionExecutionBootstrap, store: ExecutionStoreRuntime) -> None:
    try:
        await bootstrap.reap()
    finally:
        if bootstrap.workers_retired:
            await asyncio.to_thread(store.close)


def test_unconfigured_original_preflight_publishes_no_audit_owner(tmp_path: Path) -> None:
    bootstrap, store, vault, anchors = _owners(tmp_path)
    vault.release.set()

    async def scenario() -> None:
        try:
            assert bootstrap.metadata_audit() is None
            await bootstrap.prepare(vault)
            assert bootstrap.metadata_audit() is None
            bootstrap.audit_tick(JsonLog(io.StringIO()).emit_chain_anchor)
            assert bootstrap._audit_task is None
            with pytest.raises(ValueError, match="AUDIT_RUNTIME_INPUTS_REQUIRED"):
                bootstrap.configure_audit(
                    verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    anchor_directory=anchors,
                    anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                )
        finally:
            await _retire(bootstrap, store)

    asyncio.run(scenario())
    assert vault.calls == 1
    assert list(anchors.iterdir()) == []


def test_publication_waits_for_original_preflight_then_daily_anchor_uses_same_writer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bootstrap, store, vault, anchors = _owners(tmp_path)
    bootstrap.configure_audit(
        verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        anchor_directory=anchors,
        anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    failures: list[BaseException] = []
    bootstrap.bind_runtime_failure(failures.append)
    stream = io.StringIO()
    log = JsonLog(stream)

    async def scenario() -> None:
        preflight = asyncio.create_task(bootstrap.prepare(vault))
        try:
            (tmp_path / "mail").mkdir()
            async with actual_mail(tmp_path / "mail") as served:
                _bind_mail_opener(bootstrap, served.opener, monkeypatch)
                assert await asyncio.to_thread(vault.entered.wait, WAIT_S)
                assert bootstrap.metadata_audit() is None
                vault.release.set()
                await preflight
                verifier = bootstrap.metadata_audit()
                assert verifier is not None
                writer = verifier.core_owner
                assert writer is await asyncio.to_thread(lambda: store.core_writer)
                await asyncio.to_thread(_seed, writer)
                bootstrap.audit_tick(log.emit_chain_anchor)
                task = bootstrap._audit_task
                assert task is not None
                await asyncio.shield(task)
                assert bootstrap._audit_anchored is not None
                assert bootstrap._audit_emitted
                emitted = json.loads(stream.getvalue())
                assert emitted["event"] == "CHAIN_ANCHOR"
                assert emitted["verification_full"] is False
                assert emitted["anchored_sequence"] == bootstrap._audit_anchored.sequence
                assert (anchors / "core.db.audit-anchor.jsonl").is_file()
                bootstrap.audit_tick(log.emit_chain_anchor)
                next_task = bootstrap._audit_task
                assert next_task is not None
                await asyncio.shield(next_task)
                assert len(stream.getvalue().splitlines()) == 1
                assert failures == []
        finally:
            vault.release.set()
            if not preflight.done():
                await asyncio.shield(preflight)
            await _retire(bootstrap, store)

    asyncio.run(scenario())
    assert bootstrap.workers_retired
    assert bootstrap.metadata_audit() is None
    assert vault.calls == 1


class _FailedOutput(io.StringIO):
    def write(self, text: str) -> int:
        del text
        raise OSError("synthetic output failure")


def test_output_failure_keeps_actual_anchor_receipt_and_never_repeats_append(
    tmp_path: Path,
) -> None:
    bootstrap, store, vault, anchors = _owners(tmp_path)
    vault.release.set()
    bootstrap.configure_audit(
        verify_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        anchor_directory=anchors,
        anchor_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
        mail_wait_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    failures: list[BaseException] = []
    bootstrap.bind_runtime_failure(failures.append)
    log = JsonLog(_FailedOutput())

    async def scenario() -> None:
        retired = False
        try:
            await bootstrap.prepare(vault)
            verifier = bootstrap.metadata_audit()
            assert verifier is not None
            writer = verifier.core_owner
            await asyncio.to_thread(_seed, writer)
            bootstrap.audit_tick(log.emit_chain_anchor)
            task = bootstrap._audit_task
            assert task is not None
            with pytest.raises(OSError, match="AUDIT_ANCHOR_OUTPUT_FAILED"):
                await asyncio.shield(task)
            receipt = bootstrap._audit_anchored
            assert receipt is not None
            assert not bootstrap._audit_emitted
            assert failures
            before = (anchors / "core.db.audit-anchor.jsonl").read_bytes()
            with pytest.raises(OSError, match="AUDIT_ANCHOR_OUTPUT_FAILED"):
                bootstrap.audit_tick(log.emit_chain_anchor)
            assert bootstrap._audit_anchored is receipt
            assert (anchors / "core.db.audit-anchor.jsonl").read_bytes() == before
            rows = await asyncio.to_thread(
                writer.call,
                lambda connection: connection.query("SELECT count(*) FROM audit_anchor"),
            )
            assert rows == [(1,)]
            with pytest.raises(BaseExceptionGroup) as observed:
                await _retire(bootstrap, store)
            retired = True
            assert observed.value.subgroup(OSError) is not None
            assert bootstrap.workers_retired
        finally:
            if not retired:
                await _retire(bootstrap, store)

    asyncio.run(scenario())
