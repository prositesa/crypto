"""UNRUN controls: wire DATA and genuine Writer/socket negatives, never H acceptance."""

from __future__ import annotations

import asyncio
import os
import socket
import threading
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_server import FakePublicHub, health
from tests.unit.store.e4_support import owner as owner  # noqa: PLC0414 -- Real original Core Writer fixture.
from trader.store.audit_db import AuditLog
from trader.store.repos.ollama_settings import _OllamaSettingsPersistence
from trader.sys.service import ollama_settings_session as subject
from trader.sys.service import server
from trader.sys.service.promotion_revocation import PromotionRevocationFence
from trader.sys.service.promotion_session import NativePromotionApproval
from trader_domain.admin_wire import PORTAL_UID
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import FRAME_HEADER_BYTES
from trader_domain.ollama_settings_session import (
    SettingsReply,
    SettingsSessionWireError,
    SettingsStart,
    decode_packet,
    packet_bytes,
)
from trader_domain.ollama_settings_write import OllamaSettingsIntent

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread
    from trader_domain.clock import Clock


def _intent() -> OllamaSettingsIntent:
    """Engineering-bound test DATA, not operating values or accepted HUMAN settings."""
    return OllamaSettingsIntent.model_validate(
        {
            "values": {
                "num_thread": 4,
                "num_ctx": 8192,
                "num_predict": 1024,
                "timeout_s": 120,
                "max_response_bytes": 65536,
            },
            "expected_versions": {
                "num_thread": 0,
                "num_ctx": 0,
                "num_predict": 0,
                "timeout_s": 0,
                "max_response_bytes": 0,
            },
        },
        strict=True,
    )


@pytest.mark.parametrize("group", ["values", "expected_versions"])
@pytest.mark.parametrize(
    "field", ["num_thread", "num_ctx", "num_predict", "timeout_s", "max_response_bytes"]
)
def test_settings_start_binds_each_of_ten_explicit_intent_inputs(group: str, field: str) -> None:
    intent = _intent()
    original = SettingsStart(action="settings.ollama.start", intent=intent)
    decoded = decode_packet(packet_bytes(original))
    assert isinstance(decoded, SettingsStart)
    assert decoded.intent.body_sha256 == intent.body_sha256
    data = intent.model_dump(mode="python")
    data[group][field] += 1
    changed = OllamaSettingsIntent.model_validate(data, strict=True)
    assert changed.body_sha256 != intent.body_sha256


def test_settings_wire_never_accepts_a_promotion_action() -> None:
    data = SettingsStart(action="settings.ollama.start", intent=_intent()).model_dump(mode="json")
    data["action"] = "promo.approve.start"
    raw = canonical_bytes(data)
    frame = len(raw).to_bytes(FRAME_HEADER_BYTES, "big") + raw
    with pytest.raises(SettingsSessionWireError):
        decode_packet(frame)


class _DataOnlySource:
    def recheck(self) -> None:
        raise AssertionError("a DATA callback must not be used as an authenticated source")


@pytest.mark.asyncio
async def test_data_source_cannot_write_human_rows_on_the_real_core_writer(
    owner: WriterThread,
) -> None:
    """The explicit unit fence is not production shared-lineage/H authority."""
    repository = _OllamaSettingsPersistence(owner)
    publisher = subject.AuthenticatedOllamaSettingsPublisher(
        repository, PromotionRevocationFence(owner.clock)
    )
    before = owner.call(
        lambda writer: (
            writer.query("SELECT COUNT(*) FROM config"),
            AuditLog(writer, owner.clock).verify(),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    with pytest.raises(subject.SettingsSessionRefusedError):
        await publisher.publish(_DataOnlySource())
    after = owner.call(
        lambda writer: (
            writer.query("SELECT COUNT(*) FROM config"),
            AuditLog(writer, owner.clock).verify(),
        ),
        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    assert before == after


def test_actual_unix_peer_metadata_is_not_human_settings_admission() -> None:
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        if os.getuid() == PORTAL_UID:
            credentials = subject._credentials(left)
            assert credentials == (os.getpid(), os.getuid(), os.getgid())
        else:
            with pytest.raises(subject.SettingsSessionRefusedError):
                subject._credentials(left)
    finally:
        left.close()
        right.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_original_writer_job_drains_cancel_and_retains_result_or_error_identity(
    owner: WriterThread, fail: bool
) -> None:
    """Read-only Writer operation + synthetic reply DATA; no source/auth/H row is fabricated."""
    entered, release = threading.Event(), threading.Event()
    cause = LookupError("unit-cause")
    failure = ValueError("unit-owned-writer-failure")
    receipt = SettingsReply(
        action="settings.ollama.written", intent_sha256="a" * 64, audit_sequences=(1, 2, 3, 4, 5)
    )

    def operation(writer: WriterConnection) -> SettingsReply:
        assert writer.query("SELECT 1") == [(1,)]
        entered.set()
        if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            raise TimeoutError("unit original Writer coordination ended")
        if fail:
            raise failure from cause
        return receipt

    job = subject._OwnedFullTask(owner, operation)
    caller = asyncio.create_task(job.join())
    try:
        assert await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        caller.cancel("unit caller cancellation")
        release.set()
        if fail:
            with pytest.raises(ValueError, match="unit-owned-writer-failure") as caught:
                await caller
            assert caught.value is failure
            assert caught.value.args == ("unit-owned-writer-failure",)
            assert caught.value.__cause__ is cause
            assert job.error is failure
        else:
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await caller
            assert cancelled.value is job.join_cancel
            assert job.result is receipt
            assert await job.join() is receipt
        assert job.task is not None
        assert job.task.done()
        assert not job.task.cancelled()
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM config")) == [(0,)]
    finally:
        release.set()
        if not caller.done():
            await asyncio.gather(caller, return_exceptions=True)


class _NoPromotionAdmission:
    """Typed DATA publisher: any attempt to publish an approval is a test failure."""

    def __init__(self, clock: Clock) -> None:
        self.clock = clock

    async def publish(self, source: object) -> None:
        del source
        raise AssertionError("these reducing-owner tests admit no HUMAN/promotion effect")


def _core(path: Path) -> server.CoreServer:
    return server.CoreServer(
        FakePublicHub(), health, path=path / "core.sock", socket_gid=os.getgid()
    )


def _promotion(owner: WriterThread, fence: PromotionRevocationFence) -> NativePromotionApproval:
    return NativePromotionApproval(
        _NoPromotionAdmission(owner.clock), pairing=None, revocations=fence
    )


@pytest.mark.asyncio
async def test_independent_settings_reducing_scope_needs_no_promotion_admission(
    owner: WriterThread, tmp_path: Path
) -> None:
    """Real Core socket/shared registration; no SETTINGS request or H acceptance is exercised."""
    service = _core(tmp_path)
    fence = PromotionRevocationFence(owner.clock)
    service.bind_promotion_revocations(fence)
    await service.start()
    try:
        assert service._promotion_approval is None
        service._require_shared_revocations(fence)
        assert service._promotion_revocations is fence
        assert owner.call(lambda writer: writer.query("SELECT COUNT(*) FROM config")) == [(0,)]
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_original_promotion_only_registers_its_same_reducing_owner_once(
    owner: WriterThread, tmp_path: Path
) -> None:
    service = _core(tmp_path)
    fence = PromotionRevocationFence(owner.clock)
    promotion = _promotion(owner, fence)
    service.bind_promotion_approval(promotion)
    assert service._promotion_revocations is fence
    assert service._promotion_approval is promotion
    await service.start()
    try:
        service._require_shared_revocations(fence)
    finally:
        await service.close()


def test_shared_reducing_owner_rejects_distinct_instance_with_the_same_clock(
    owner: WriterThread, tmp_path: Path
) -> None:
    first, other = PromotionRevocationFence(owner.clock), PromotionRevocationFence(owner.clock)
    service = _core(tmp_path)
    service.bind_promotion_revocations(first)
    with pytest.raises(ValueError, match="CORE_PROMOTION_REVOCATION_OWNER_REQUIRED"):
        service.bind_promotion_approval(_promotion(owner, other))
    assert service._promotion_revocations is first
    assert service._promotion_approval is None
    service.bind_promotion_approval(_promotion(owner, first))
    with pytest.raises(ValueError, match="CORE_PROMOTION_REVOCATION_OWNER_REQUIRED"):
        service.bind_promotion_revocations(other)
    assert service._promotion_revocations is first


@pytest.mark.asyncio
async def test_shared_reducing_owner_cannot_bind_after_the_real_core_socket_starts(
    owner: WriterThread, tmp_path: Path
) -> None:
    service = _core(tmp_path)
    await service.start()
    try:
        fence = PromotionRevocationFence(owner.clock)
        with pytest.raises(ValueError, match="CORE_PROMOTION_REVOCATION_OWNER_REQUIRED"):
            service.bind_promotion_revocations(fence)
        with pytest.raises(ValueError, match="already bound or listening"):
            service.bind_promotion_approval(_promotion(owner, fence))
        assert service._promotion_revocations is None
        assert service._promotion_approval is None
    finally:
        await service.close()
