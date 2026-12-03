"""Actual Bootstrap mail ownership; controlled socket DATA is not installed IMAGE proof."""

from __future__ import annotations

import asyncio
import os
import socket
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from tests.unit.service.test_native_mail import actual_mail
from trader.adapters.base.sbox_verbs import SboxGateReader, StreamLink
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service import sbox_channel
from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
from trader.sys.service.native_mail import (
    MailBusyError,
    MailRequestError,
    MailState,
    MailSubmissionError,
    NativeMailClient,
    mail_request_body,
)
from trader.sys.service.sbox_channel import NativeImageChannelProfile, NativeReadOpener
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.adapters.base.sbox_client import ImagePeerPin
    from trader.adapters.base.sbox_verbs import FrameLink
    from trader.sys.service.native_mail import MailResult

_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_BODY = mail_request_body("AUTO_ROLLBACK", {"trigger": "S1", "pause_min": 5})


def test_bootstrap_owns_one_mail_client_and_revokes_borrowed_admission(tmp_path: Path) -> None:
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings_at(tmp_path), store)
    borrowed = owner.mail
    assert type(borrowed) is NativeMailClient
    assert borrowed._opener is owner._mail_opener
    assert owner._mail_opener._source is owner._profile
    assert owner._mail_opener._nonprotective_reader is owner.reads
    assert borrowed._clock is clock
    assert owner._mail_opener._clock is clock
    assert owner._mail_opener._purpose == "mail.send"

    async def scenario() -> None:
        try:
            owner.revoke()
            with pytest.raises(MailRequestError, match="MAIL_OWNER_CLOSED"):
                await borrowed.submit(_BODY, deadline_ns=clock.monotonic_ns() + _WAIT_NS)
            assert borrowed.pending_result is None
            assert not bool(owner.workers_retired)
        finally:
            await owner.reap()
        assert borrowed.release_ready
        assert owner._mail_opener.release_ready
        assert owner._profile.release_ready
        assert owner.workers_retired
        assert owner.disposal_ready

    try:
        asyncio.run(scenario())
    finally:
        store.close()


def test_bootstrap_drains_its_original_mail_before_retiring_the_borrowed_channel(  # noqa: PLR0915 -- One complete observer-loss/queue-ACK/owner-retirement schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the opener's frame result is TESTDATA; Bootstrap, MailSend and Outbox are real."""
    clock = SystemClock()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = ProductionExecutionBootstrap(settings_at(tmp_path), store)
    entered, release = Event(), Event()

    def held() -> None:
        entered.set()
        assert release.wait(_WAIT_S), "original queue ACK was not released"

    async def scenario() -> None:
        async with actual_mail(tmp_path, after_queue=held) as served:
            original_open = NativeReadOpener.open

            async def controlled_open(opener: NativeReadOpener, *, deadline_ns: int) -> FrameLink:
                if opener is owner._mail_opener:
                    return await served.opener.open(deadline_ns=deadline_ns)
                return await original_open(opener, deadline_ns=deadline_ns)

            monkeypatch.setattr(NativeReadOpener, "open", controlled_open)
            close_entered = asyncio.Event()
            original_close = owner.mail.close

            async def observed_close() -> MailResult | None:
                close_entered.set()
                return await original_close()

            monkeypatch.setattr(owner.mail, "close", observed_close)
            pending = asyncio.create_task(
                owner.mail.submit(_BODY, deadline_ns=clock.monotonic_ns() + _WAIT_NS)
            )
            closing: asyncio.Task[None] | None = None
            try:
                assert await asyncio.to_thread(entered.wait, _WAIT_S)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                owner.revoke()
                closing = asyncio.create_task(owner.reap())
                await asyncio.wait_for(close_entered.wait(), timeout=_WAIT_S)
                assert not closing.done()
                assert not bool(owner.mail.release_ready)
                assert not bool(owner._mail_opener.release_ready)
                assert not bool(owner._profile.release_ready)
                assert not bool(owner.workers_retired)
                with pytest.raises(MailRequestError, match="MAIL_OWNER_CLOSED"):
                    await owner.mail.submit(_BODY, deadline_ns=clock.monotonic_ns() + _WAIT_NS)
                assert served.opener.calls == 1
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)
                if closing is None:
                    await owner.reap()
                else:
                    await closing
            rows = served.native.consent.outbox.rows()
            assert len(rows) == 1
            assert owner.mail.pending_result is None
            assert owner.mail.release_ready
            assert owner._mail_opener.release_ready
            assert owner._profile.release_ready
            assert owner.workers_retired
            assert owner.disposal_ready
            assert served.opener.calls == 1
            assert served.native.transport.sent == []
            assert rows[0].template_id == "AUTO_ROLLBACK"
            assert owner.mail_retirement_result is not None
            assert owner.mail_retirement_result.state is MailState.QUEUED
            assert owner.mail_retirement_result.queued_id == rows[0].id

    try:
        asyncio.run(scenario())
    finally:
        release.set()
        store.close()


@pytest.mark.parametrize("cleanup_fails", [False, True])
def test_actual_purpose_link_retains_received_queue_ack_at_h_and_holds_cleanup_debt(  # noqa: C901, PLR0915 -- One native-frame/clock/queue/physical-close schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, cleanup_fails: bool
) -> None:
    """Real PurposeLink/MailSend; protected IMAGE paths and role1010 are not claimed.

    The test observes its actual socketpair peer and FD identity as ordinary DATA.
    It advances H only after the original StreamLink has received the whole frame.
    """

    async def scenario() -> None:  # noqa: PLR0915 -- Keep the actual queue ACK and same resource lease in one causal lifetime.
        async with actual_mail(tmp_path) as served:
            clock = ManualClock(1, 2**80)
            horizon = clock.monotonic_ns() + _WAIT_NS
            metadata = NativeImageChannelProfile(settings_at(tmp_path / "settings"), clock)
            read_opener = NativeReadOpener(clock, profile_source=metadata, purpose="gate.read")
            reader = SboxGateReader(read_opener, clock)
            opener = NativeReadOpener(
                clock, profile_source=metadata, purpose="mail.send", nonprotective_reader=reader
            )
            client = NativeMailClient(opener, clock)
            observed_peer = served.opener.stream.getsockopt(
                socket.SOL_SOCKET, socket.SO_PEERCRED, sbox_channel._PEER.size
            )
            opened: list[str] = []
            peer_after_h: list[bytes] = []
            endpoint_after_h: list[tuple[int, int]] = []
            close_fault = OSError("controlled endpoint close uncertainty")

            class SocketEndpointObservation:
                def __init__(self, pin: ImagePeerPin) -> None:
                    assert pin.uid == 1010
                    self.fd = os.dup(served.opener.stream.fileno())
                    info = os.fstat(self.fd)
                    self.identity = (info.st_dev, info.st_ino)

                def check(self) -> None:
                    info = os.fstat(self.fd)
                    assert (info.st_dev, info.st_ino) == self.identity
                    if clock.monotonic_ns() >= horizon:
                        endpoint_after_h.append(self.identity)

                def close(self) -> None:
                    descriptor, self.fd = self.fd, -1
                    assert descriptor >= 0, "the same endpoint was closed twice"
                    os.close(descriptor)
                    if cleanup_fails:
                        raise close_fault

            def checked_peer(writer: asyncio.StreamWriter, pin: ImagePeerPin) -> None:
                assert pin.uid == 1010  # Expected IMAGE identity DATA, not this test's actual role.
                native = writer.get_extra_info("socket")
                assert native is not None
                current = native.getsockopt(
                    socket.SOL_SOCKET, socket.SO_PEERCRED, sbox_channel._PEER.size
                )
                assert current == observed_peer
                if clock.monotonic_ns() >= horizon:
                    peer_after_h.append(current)

            async def actual_connection(
                path: str,
            ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
                assert path == str(sbox_channel._SOCKET)
                opened.append(path)
                return await asyncio.open_connection(sock=served.opener.stream)

            original_receive = StreamLink.receive

            async def receive_then_advance(frames: StreamLink) -> bytes:
                body = await original_receive(frames)
                clock.advance_ns(horizon - clock.monotonic_ns())
                return body

            monkeypatch.setattr(
                sbox_channel, "_fixed_policy_read", lambda: sbox_channel._MAIL_POLICY
            )
            monkeypatch.setattr(sbox_channel, "_Endpoint", SocketEndpointObservation)
            monkeypatch.setattr(sbox_channel, "_peer", checked_peer)
            monkeypatch.setattr(asyncio, "open_unix_connection", actual_connection)
            monkeypatch.setattr(StreamLink, "receive", receive_then_advance)
            try:
                if cleanup_fails:
                    with pytest.raises(MailSubmissionError) as failed:
                        await client.submit(_BODY, deadline_ns=horizon)
                    result = failed.value.result
                    cause = failed.value.__cause__
                    assert isinstance(cause, BaseExceptionGroup)
                    assert any(error is close_fault for error in cause.exceptions)
                    assert reader.connections == 1
                    assert not bool(client.release_ready)
                    assert not bool(opener.release_ready)
                    with pytest.raises(MailBusyError):
                        await client.submit(_BODY, deadline_ns=horizon)
                else:
                    result = await client.submit(_BODY, deadline_ns=horizon)
                    assert reader.connections == 0
                    with pytest.raises(TimeoutError):
                        await client.submit(_BODY, deadline_ns=horizon)
                rows = served.native.consent.outbox.rows()
                assert result.state is MailState.QUEUED
                assert len(rows) == 1
                assert result.queued_id == rows[0].id
                assert len(opened) == 1
                assert peer_after_h
                assert endpoint_after_h
                assert clock.monotonic_ns() == horizon
                assert served.native.transport.sent == []
            finally:
                retired = await asyncio.gather(
                    client.close(),
                    opener.close(),
                    read_opener.close(),
                    metadata.close(),
                    return_exceptions=True,
                )
                if cleanup_fails:
                    assert isinstance(retired[0], MailSubmissionError)
                    assert isinstance(retired[1], BaseExceptionGroup)
                    assert retired[2] is None
                    assert retired[3] is None
                    assert reader.connections == 1
                else:
                    assert all(value is None for value in retired)
                    assert reader.connections == 0

    asyncio.run(scenario())
