"""Actual Core direct audit and listener cancellation/close, declared unit DATA.

The real journal, exported files, AF_UNIX framing and owned tasks are exercised.
The existing unit peer-stamp/owned-directory seams confer no native UID/mount,
provider or financial authority. No request, nonce, native result or cap is minted
by the recovery path, and no dedicated worker is installed here.
"""

from __future__ import annotations

import asyncio
import os
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.management_builders import management_reply
from tests.unit.brain.test_link_server import read_frame
from tests.unit.brain.test_management_completion_receipt import (
    bracket_clock_data as bracket_clock_data,  # noqa: PLC0414 -- Actual live-read unit clock fixture.
)
from tests.unit.brain.test_management_completion_receipt import (
    pump_checkpoint,
)
from tests.unit.brain.test_management_runtime import WAIT_S, management_owner, management_runtime
from tests.unit.brain.test_management_slot_publication import (
    IdentityData,
    long_job,
    physical_frame,
    retire_unfinished,
)
from tests.unit.brain.test_management_v4_union import actual_rows
from tests.unit.brain.test_runtime import Channel
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing owned-file DATA fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service import server
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader_domain.brain_outputs import Abstain
from trader_domain.brain_records import (
    AiCallRecordV2,
    AiCallRecordV4,
    AiDispatchRecordV2,
    AiInvocationRecordV3,
    SecurityEventKind,
    SecurityEventRecord,
    management_call_export,
    management_completion_time_reason,
)
from trader_domain.brain_wire import (
    BrainReason,
    LinkFrame,
    LinkVerb,
    ManagementCallRequest,
    encode_frame,
)
from trader_domain.canonical_json import canonical_sha256

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.brain.test_management_runtime import ManagementRig
    from trader.agent.brain.runtime import BrainJob
    from trader_domain.brain_invocation import InvocationPublication
    from trader_domain.brain_records import JournalEntry
    from trader_domain.brain_wire import BrainCallResult


def actual_publisher(rig: ManagementRig) -> AccountContextPublisher:
    producer = rig.runtime._invocations
    assert producer is not None
    publisher = producer._publisher
    assert isinstance(publisher, AccountContextPublisher)
    return publisher


async def loop_checkpoint() -> None:
    point: asyncio.Future[None] = asyncio.get_running_loop().create_future()
    asyncio.get_running_loop().call_soon(point.set_result, None)
    await asyncio.wait_for(point, WAIT_S)


async def expired_actual(
    rig: ManagementRig,
) -> tuple[BrainJob, BrainCallResult, tuple[JournalEntry, JournalEntry, JournalEntry]]:
    job, horizon = long_job(rig, 600)
    assert isinstance(job.request, ManagementCallRequest)
    future = rig.runtime.submit_management_review_job(job)
    await physical_frame(rig, future)
    native = rig.answer(job, management_reply(job.request.pack_ref))
    publication = rig.runtime._pending[job.request.request_id].publication
    assert publication is not None
    assert publication.expires_mono_ns < horizon.deadline_mono_ns
    rig.clock.advance_ns(publication.expires_mono_ns - rig.clock.monotonic_ns() + 1)
    await pump_checkpoint(rig.runtime)
    with pytest.raises(RuntimeRefusedError, match="DEADLINE_ELAPSED"):
        await asyncio.wait_for(future, WAIT_S)
    assert job.request.request_id not in rig.runtime._pending
    return job, native, actual_rows(rig.journal, job.request.request_id)


def test_direct_audit_reads_the_original_export_without_republishing_it(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, native, prefix = await expired_actual(rig)
            before = rig.journal.replay()
            publisher = actual_publisher(rig)
            publication = await asyncio.to_thread(publisher.read_original_call_export, *prefix)
            assert publication is not None
            document = management_call_export(*prefix, publication)
            export = rig.context_root / publication.context_ref
            original = export.read_bytes()
            assert document["invocation_record_hash"] == prefix[2].record_hash
            assert rig.journal.replay() == before
            first = await rig.runtime.receive_completion(rig.connected.session, native)
            assert first is not None
            assert isinstance(first.parsed, Abstain)
            assert first.parsed.reason is BrainReason.LATE
            assert await rig.runtime.receive_completion(rig.connected.session, native) is None
            calls = [
                e
                for e in rig.journal.replay()
                if isinstance(e.record, (AiCallRecordV2, AiCallRecordV4))
                and e.record.request_id == job.request.request_id
            ]
            assert len(calls) == 1
            assert calls[0].record_hash == first.journal_hash
            assert export.read_bytes() == original
            assert rig.channel.sent.empty()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["missing", "changed", "symlink"])
def test_original_export_failure_does_not_create_a_result_or_recall(
    tmp_path: Path, owned_status_files: Path, fault: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, native, prefix = await expired_actual(rig)
            invoked = prefix[2].record
            assert isinstance(invoked, AiInvocationRecordV3)
            export = (
                rig.context_root
                / "calls"
                / f"{invoked.context.call_id}.{invoked.call_payload_sha256}.json"
            )
            raw = export.read_bytes()
            export.unlink()
            if fault == "changed":
                export.write_bytes(raw.replace(b'"model":', b'"extra":0,"model":', 1))
                export.chmod(0o444)
            elif fault == "symlink":
                target = tmp_path / "public-export-DATA.json"
                target.write_bytes(raw)
                target.chmod(0o444)
                export.symlink_to(target)
            before = rig.journal.replay()
            if fault == "missing":
                assert await rig.runtime.receive_completion(rig.connected.session, native) is None
            else:
                with pytest.raises((OSError, ValueError, RuntimeError)):
                    await rig.runtime.receive_completion(rig.connected.session, native)
            after = rig.journal.replay()
            if fault == "missing":
                assert after == before
            else:
                assert after[: len(before)] == before
                assert any(
                    isinstance(e.record, SecurityEventRecord)
                    and e.record.event is SecurityEventKind.FRAME_REFUSED
                    for e in after[len(before) :]
                )
            assert not [
                e
                for e in after
                if isinstance(e.record, (AiCallRecordV2, AiCallRecordV4))
                and e.record.request_id == job.request.request_id
            ]
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_restart_without_retained_check_uses_receipt_before_io_and_never_recovers_parsed(  # noqa: PLR0915 -- Keep actual close/reopen/read and cleanup together.
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Retained restart audit lifetime.
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, _horizon = long_job(rig, 600)
            assert isinstance(job.request, ManagementCallRequest)
            future = rig.runtime.submit_management_review_job(job)
            try:
                await physical_frame(rig, future)
                native = rig.answer(job, management_reply(job.request.pack_ref))
                publication = rig.runtime._pending[job.request.request_id].publication
                assert publication is not None
                clock, hello, uid = (
                    rig.clock,
                    rig.connected.session.hello,
                    rig.connected.session.peer_uid,
                )
            finally:
                await retire_unfinished(rig, job, future)
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:
            restored = management_owner(journal, clock)
            publisher = AccountContextPublisher(journal, clock, IdentityData())
            restored.bind_invocations(CoreInvocationProducer(journal, clock, publisher=publisher))
            session = restored.attach(uid, hello, Channel(journal))
            loop = asyncio.get_running_loop()
            entered = asyncio.Event()
            release = threading.Event()
            original_read = publisher.read_original_call_export

            def gated_read(
                original: JournalEntry, dispatched: JournalEntry, invoked: JournalEntry
            ) -> InvocationPublication | None:
                loop.call_soon_threadsafe(entered.set)
                if not release.wait(WAIT_S):
                    raise TimeoutError("functional audit release was not supplied")
                return original_read(original, dispatched, invoked)

            monkeypatch.setattr(publisher, "read_original_call_export", gated_read)
            task = asyncio.create_task(restored.receive_completion(session, native))
            try:
                await asyncio.wait_for(entered.wait(), WAIT_S)
                clock.advance_ns(publication.expires_mono_ns - clock.monotonic_ns() + 1)
                release.set()
                result = await asyncio.wait_for(task, WAIT_S)
                assert result is not None
                assert isinstance(result.parsed, Abstain)
                assert result.parsed.reason is BrainReason.STALE_RESPONSE
                call = next(
                    e.record for e in journal.replay() if e.record_hash == result.journal_hash
                )
                assert isinstance(call, AiCallRecordV2)
                receipt = call.completion_receipt
                assert receipt is not None
                assert receipt.received.monotonic_after_ns < publication.expires_mono_ns
                assert management_completion_time_reason(receipt) is None
                (delivery,) = ManagementReviewResults(journal).pending()
                assert delivery.answer is None
                assert delivery.refusal_reason is BrainReason.STALE_RESPONSE
                assert not restored._canaries
            finally:
                release.set()
                try:
                    await asyncio.wait_for(task, WAIT_S)
                finally:
                    await restored.close()

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["close", "cancel", "io_error"])
def test_real_listener_joins_original_audit_before_session_and_journal_disposal(  # noqa: PLR0915 -- One actual listener lifetime, including its mandatory cleanup.
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Keep the owned server/read/journal cleanup together.
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, native, prefix = await expired_actual(rig)
            publisher = actual_publisher(rig)
            original_read = publisher.read_original_call_export
            loop = asyncio.get_running_loop()
            entered, finished = asyncio.Event(), asyncio.Event()
            release = threading.Event()

            def gated_read(
                original: JournalEntry, dispatched: JournalEntry, invoked: JournalEntry
            ) -> InvocationPublication | None:
                loop.call_soon_threadsafe(entered.set)
                try:
                    if not release.wait(WAIT_S):
                        raise TimeoutError("functional audit release was not supplied")
                    if ending == "io_error":
                        raise OSError("declared original-export read failure")
                    return original_read(original, dispatched, invoked)
                finally:
                    loop.call_soon_threadsafe(finished.set)

            monkeypatch.setattr(publisher, "read_original_call_export", gated_read)
            prior_session = rig.connected.session
            rig.runtime.detach(prior_session)
            endpoint = tmp_path / "brain-endpoint"
            endpoint.mkdir(mode=0o710)
            listener = server.BrainServer(
                rig.runtime, path=endpoint / "brain.sock", socket_gid=os.getegid()
            )
            monkeypatch.setattr(
                server, "_brain_peer", lambda _writer: (0, prior_session.peer_uid, 77, 1, 2)
            )
            await listener.start()
            writer: asyncio.StreamWriter | None = None
            closing: asyncio.Task[None] | None = None
            try:
                reader, writer = await asyncio.open_unix_connection(listener._path)
                hello = encode_frame(LinkFrame(LinkVerb.HELLO, prior_session.hello))
                writer.write(hello)
                await writer.drain()
                assert await read_frame(reader) == hello
                writer.write(encode_frame(LinkFrame(LinkVerb.CALL_RESULT, native)))
                await writer.drain()
                await asyncio.wait_for(entered.wait(), WAIT_S)
                assert not finished.is_set()
                assert not [
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, (AiCallRecordV2, AiCallRecordV4))
                    and e.record.request_id == job.request.request_id
                ]
                if ending == "cancel":
                    (_, _, serve_task) = listener._connections[prior_session.peer_uid]
                    serve_task.cancel()
                # Production ordering closes Runtime before joining its listener.
                await rig.runtime.close()
                assert not rig.runtime._sessions
                closing = asyncio.create_task(listener.close())
                await loop_checkpoint()
                assert not closing.done(), "listener escaped an owned still-running audit"
                release.set()
                await asyncio.wait_for(closing, WAIT_S)
                await asyncio.wait_for(finished.wait(), WAIT_S)
                calls = [
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, (AiCallRecordV2, AiCallRecordV4))
                    and e.record.request_id == job.request.request_id
                ]
                if ending == "io_error":
                    assert calls == []
                    assert any(
                        isinstance(e.record, SecurityEventRecord)
                        and e.record.event is SecurityEventKind.FRAME_REFUSED
                        for e in rig.journal.replay()
                    )
                else:
                    assert len(calls) == 1
                    assert isinstance(calls[0].record, AiCallRecordV2)
                    assert calls[0].record.result == native
                    receipt = calls[0].record.completion_receipt
                    assert receipt is not None
                    assert receipt.native_result_sha256 == canonical_sha256(
                        native.model_dump(mode="python")
                    )
                    assert receipt.publication.invocation_record_hash == prefix[2].record_hash
                    (delivery,) = ManagementReviewResults(rig.journal).pending()
                    assert delivery.answer is None
                    assert delivery.refusal_reason is BrainReason.LATE
                assert [
                    e
                    for e in rig.journal.replay()
                    if isinstance(e.record, AiDispatchRecordV2)
                    and e.record.request_id == job.request.request_id
                ] == [prefix[1]]
                assert not listener._tasks
                assert not listener._connections
                assert not listener._writers
                assert not listener._path.exists()
                assert not rig.runtime._canaries
            finally:
                release.set()
                try:
                    if closing is not None:
                        await asyncio.wait_for(closing, WAIT_S)
                finally:
                    try:
                        await listener.close()
                    finally:
                        if writer is not None:
                            writer.close()
                            with suppress(ConnectionError):
                                await writer.wait_closed()

    asyncio.run(run())
