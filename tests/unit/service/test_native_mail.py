"""Original MailSend/Outbox and frame-link controls; never SMTP or installed-role proof.

The socketpair lease names a matrix role as TESTDATA. Native kernel-peer and
purpose publication acceptance remain with the real image-owned opener.
"""

from __future__ import annotations

import asyncio
import sys
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.safebox.consent.support import Book, book
from tests.safebox.gate.fakes import make_gate
from tests.safebox.gate.wirepeer import lease_for
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.base.sbox_verbs import FrameLink, StreamLink, VerbRefusedError
from trader.sys.service.native_mail import (
    MailBusyError,
    MailRequestError,
    MailResult,
    MailState,
    MailSubmissionError,
    NativeMailClient,
    mail_request_body,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS, ManualClock, SystemClock
from trader_safebox.consent.acts import MailSend
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.ledger import LedgerKind

if TYPE_CHECKING:
    import socket
    from collections.abc import AsyncIterator, Callable, Mapping
    from pathlib import Path

    from tests.safebox.gate.fakes import Gate
    from trader_domain.clock import Clock
    from trader_safebox.gate.admission import AcceptedConnection
    from trader_safebox.gate.server import ConnectionHandler

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="actual Unix framed connection")
_WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1_000
_WAIT_NS = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
_BODY = mail_request_body("AUTO_ROLLBACK", {"trigger": "S1", "pause_min": 5})


def deadline(clock: Clock) -> int:
    return clock.monotonic_ns() + _WAIT_NS


class PairOpener:
    """Real StreamLink over one admitted socketpair, ordinary role TESTDATA only."""

    def __init__(
        self, stream: socket.socket, wrap: Callable[[FrameLink], FrameLink] | None
    ) -> None:
        self.stream, self.wrap = stream, wrap
        self.calls = 0
        self.deadlines: list[int] = []
        self.raw_link: StreamLink | None = None

    async def open(self, *, deadline_ns: int) -> FrameLink:
        self.calls += 1
        self.deadlines.append(deadline_ns)
        assert self.calls == 1, "the client retried a submission"
        reader, writer = await asyncio.open_connection(sock=self.stream)
        self.raw_link = StreamLink(reader, writer)
        return self.raw_link if self.wrap is None else self.wrap(self.raw_link)


@dataclass
class _MailServer:
    thread: threading.Thread
    lease: AcceptedConnection
    errors: list[BaseException]
    join: asyncio.Task[None] | None = None
    cleanup: list[BaseException] = field(default_factory=list)
    reply: Mapping[str, object] | None = None


class MailFixtureRetirementPendingError(RuntimeError):
    """Actual server debt retains its Book/Journal owner until explicit finish."""

    def __init__(self, owner: MailFixtureOwner) -> None:
        self.owner = owner
        super().__init__("ORIGINAL_MAIL_FIXTURE_RETIREMENT_PENDING")


class MailFixtureOwner:
    """At most the two original test connections; no background disposer or registry."""

    def __init__(self, tmp_path: Path) -> None:
        self._book_context = book(tmp_path)
        self.native = self._book_context.__enter__()
        try:
            self.gate = make_gate(tmp_path / "gate", clock=self.native.clock)
        except BaseException:
            self._book_context.__exit__(*sys.exc_info())
            raise
        self._servers: tuple[_MailServer, ...] = ()
        self._dispose_attempted = False
        self._dispose_errors: tuple[BaseException, ...] = ()

    @property
    def servers(self) -> tuple[_MailServer, ...]:
        return self._servers

    @property
    def terminal(self) -> bool:
        return all(
            not server.thread.is_alive() and (server.join is None or server.join.done())
            for server in self._servers
        )

    @property
    def resources_disposed(self) -> bool:
        return self._dispose_attempted and not self._dispose_errors and self.terminal

    def register(
        self, thread: threading.Thread, lease: AcceptedConnection, errors: list[BaseException]
    ) -> _MailServer:
        if len(self._servers) >= 2:
            raise RuntimeError("mail fixture owns only its two explicit connections")
        server = _MailServer(thread, lease, errors)
        self._servers += (server,)
        return server

    def serve(
        self, handler: ConnectionHandler, lease: AcceptedConnection, errors: list[BaseException]
    ) -> None:
        # The bound Thread target retains this owner, including the original
        # Book context, even if its observer leaves with retirement debt.
        try:
            handler(lease)
        except BaseException as error:  # noqa: BLE001 -- Actual original server failures remain visible.
            errors.append(error)
        finally:
            if not lease.closed:
                try:
                    lease.close()
                except BaseException as error:  # noqa: BLE001 -- Retain the serving owner's physical close failure.
                    errors.append(error)

    async def join(self, server: _MailServer) -> None:
        if server.thread.ident is None:
            return
        if server.join is None or (server.join.done() and server.thread.is_alive()):
            server.join = asyncio.create_task(asyncio.to_thread(server.thread.join, _WAIT_S))
        await asyncio.shield(server.join)
        if server.thread.is_alive():
            raise MailFixtureRetirementPendingError(self)

    def _dispose(self) -> None:
        if not self.terminal:
            raise MailFixtureRetirementPendingError(self)
        if not self._dispose_attempted:
            self._dispose_attempted = True
            errors: list[BaseException] = []
            try:
                self.gate.journal.close()
            except BaseException as error:  # noqa: BLE001 -- Attempt the independent Book close after genuine terminal.
                errors.append(error)
            try:
                self._book_context.__exit__(None, None, None)
            except BaseException as error:  # noqa: BLE001 -- Never hide a failed original Ledger close.
                errors.append(error)
            self._dispose_errors = tuple(errors)
        if self._dispose_errors:
            raise BaseExceptionGroup(
                "original mail fixture resource retirement failed", list(self._dispose_errors)
            )

    async def finish(self) -> None:
        observed: list[BaseException] = []
        for server in self._servers:
            try:
                await self.join(server)
            except BaseException as error:  # noqa: BLE001 -- Retire both independent owned connections.
                observed.append(error)
        if not self.terminal:
            debt = MailFixtureRetirementPendingError(self)
            if observed:
                raise debt from BaseExceptionGroup("original mail server retirement debt", observed)
            raise debt
        try:
            self._dispose()
        except BaseException as error:  # noqa: BLE001 -- Keep disposal and server failures together after physical terminal.
            observed.append(error)
        observed = [
            error for error in observed if not isinstance(error, MailFixtureRetirementPendingError)
        ]
        for server in self._servers:
            observed.extend(server.errors)
            observed.extend(server.cleanup)
        if observed:
            raise BaseExceptionGroup("original mail test server failures", observed)


@dataclass
class Served:
    native: Book
    opener: PairOpener
    gate: Gate
    owner: MailFixtureOwner


@asynccontextmanager
async def _mail_connection(
    owner: MailFixtureOwner,
    *,
    wrap: Callable[[FrameLink], FrameLink] | None = None,
    after_queue: Callable[[], None] | None = None,
) -> AsyncIterator[PairOpener]:
    native = owner.native
    sender = MailSend(native.consent, native.ledger)
    errors: list[BaseException] = []
    server: _MailServer | None = None

    def send(
        current: AcceptedConnection, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None:
        answer = sender(current, payload)
        assert server is not None
        server.reply = answer
        if after_queue is not None:
            after_queue()
        return answer

    handler = serve_sbox(owner.gate.pipeline, Relay(), native.clock, {"mail.send": send})
    peer, lease = lease_for("sbox.sock", "core")
    opener: PairOpener | None = None
    try:
        opener = PairOpener(peer, wrap)
        thread = threading.Thread(
            target=owner.serve, args=(handler, lease, errors), name="native-mail-test"
        )
        server = owner.register(thread, lease, errors)
        thread.start()
        yield opener
    finally:
        cleanup: list[BaseException] = []
        if opener is not None and opener.raw_link is not None:
            try:
                await opener.raw_link.close()
            except BaseException as error:  # noqa: BLE001 -- Attempt every independently owned cleanup.
                cleanup.append(error)
        try:
            peer.close()
        except BaseException as error:  # noqa: BLE001 -- Preserve peer retirement errors.
            cleanup.append(error)
        if not lease.closed:
            try:
                lease.shutdown()
            except BaseException as error:  # noqa: BLE001 -- Wake the original serving owner before joining it.
                cleanup.append(error)
        if server is not None:
            server.cleanup = cleanup
            await owner.join(server)
        if not lease.closed:
            try:
                lease.close()
            except BaseException as error:  # noqa: BLE001 -- A constructor/start failure has no serving borrower.
                cleanup.append(error)
        if server is None and (errors or cleanup):
            raise BaseExceptionGroup("original mail test server failures", [*errors, *cleanup])


@asynccontextmanager
async def actual_mail(
    tmp_path: Path,
    *,
    wrap: Callable[[FrameLink], FrameLink] | None = None,
    after_queue: Callable[[], None] | None = None,
) -> AsyncIterator[Served]:
    owner = MailFixtureOwner(tmp_path)
    try:
        async with _mail_connection(owner, wrap=wrap, after_queue=after_queue) as opener:
            yield Served(owner.native, opener, owner.gate, owner)
    finally:
        # A bounded join is an observation, not permission to dispose a live
        # server's borrowed SQLite/Journal owners. Its real Thread retains owner.
        if not owner.terminal:
            raise MailFixtureRetirementPendingError(owner)
        await owner.finish()


def test_original_mail_send_queue_ack_is_not_delivery(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with actual_mail(tmp_path) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            horizon = deadline(clock)
            result = await client.submit(_BODY, deadline_ns=horizon)
            rows = served.native.consent.outbox.rows()
            assert result.state is MailState.QUEUED
            assert result.queued_id == rows[0].id
            assert len(rows) == 1
            assert rows[0].template_id == "AUTO_ROLLBACK"
            assert rows[0].fields == {"trigger": "S1", "pause_min": "5"}
            assert served.native.transport.sent == []
            assert served.opener.calls == 1
            assert served.opener.deadlines == [horizon]
            assert client.pending_result is None
            assert await client.close() is None
            assert client.release_ready

    asyncio.run(scenario())


def test_original_schema_refusal_never_claims_a_queue_entry(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with actual_mail(tmp_path) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            body = mail_request_body(
                "AUTO_ROLLBACK",
                {
                    "trigger": "S1",
                    "pause_min": 5,
                    "to": "reserved@example.com",
                    "unknown": "synthetic-mail-canary",
                },
            )
            result = await client.submit(body, deadline_ns=deadline(clock))
            assert result.state is MailState.REFUSED
            assert result.queued_id is None
            assert served.native.consent.outbox.rows() == []
            events = [v for _, v in served.native.ledger.rows(LedgerKind.SECURITY_EVENT)]
            assert events == [{"reason": "MAIL_SCHEMA", "socket": "sbox.sock", "verb": "mail.send"}]
            assert served.native.transport.sent == []
            assert "synthetic-mail-canary" not in repr((result, events))
            assert "reserved@example.com" not in repr((result, events))
            await client.close()

    asyncio.run(scenario())


def test_missing_opener_has_no_delivery_and_no_retry() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        client = NativeMailClient(None, clock)
        result = await client.submit(_BODY, deadline_ns=deadline(clock))
        assert result.state is MailState.UNAVAILABLE
        assert result.queued_id is None
        await client.close()
        assert client.release_ready

    asyncio.run(scenario())


class RefusingOpener:
    def __init__(self, failure: BaseException) -> None:
        self.failure = failure
        self.calls = 0

    async def open(self, *, deadline_ns: int) -> FrameLink:
        assert type(deadline_ns) is int
        self.calls += 1
        raise self.failure


def test_actual_opener_refusal_remains_unavailable_with_original_cause() -> None:
    async def scenario() -> None:
        clock = SystemClock()
        failure = VerbRefusedError("synthetic missing actual purpose publication")
        opener = RefusingOpener(failure)
        client = NativeMailClient(opener, clock)
        with pytest.raises(MailSubmissionError) as refused:
            await client.submit(_BODY, deadline_ns=deadline(clock))
        assert refused.value.result.state is MailState.UNAVAILABLE
        assert refused.value.__cause__ is failure
        assert opener.calls == 1
        await client.close()
        assert client.release_ready

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"x" * (65_536 + 1),
        b"{}",
        b"[]",
        canonical_bytes({"v": True, "verb": "mail.send", "payload": {}}),
        canonical_bytes({"v": 1, "verb": "gate.write", "payload": {}}),
        canonical_bytes({"v": 1, "verb": "mail.send", "payload": {"template_id": "X"}}),
        canonical_bytes(
            {"v": 1, "verb": "mail.send", "payload": {"template_id": "X", "fields": []}}
        ),
        b'{"payload":{"fields":{},"template_id":"X"},"v":1, "verb":"mail.send"}',
    ],
)
def test_bad_envelope_is_refused_before_opening(body: bytes) -> None:
    async def scenario() -> None:
        clock = SystemClock()
        opener = RefusingOpener(AssertionError("an invalid frame opened a connection"))
        client = NativeMailClient(opener, clock)
        with pytest.raises(MailRequestError):
            await client.submit(body, deadline_ns=deadline(clock))
        assert opener.calls == 0
        assert client.pending_result is None
        await client.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("bad", [True, False, -1, 1.0, "1"])
def test_bad_or_expired_horizon_opens_nothing(bad: int) -> None:
    async def scenario() -> None:
        clock = ManualClock(1)
        opener = RefusingOpener(AssertionError("invalid deadline opened a connection"))
        client = NativeMailClient(opener, clock)
        with pytest.raises((MailRequestError, TimeoutError)):
            await client.submit(_BODY, deadline_ns=bad)
        assert opener.calls == 0
        await client.close()

    asyncio.run(scenario())


class WrappedLink:
    def __init__(self, link: FrameLink) -> None:
        self.link = link
        self.closed = 0

    async def send(self, body: bytes) -> None:
        await self.link.send(body)

    async def receive(self) -> bytes:
        return await self.link.receive()

    async def close(self) -> None:
        self.closed += 1
        await self.link.close()


class ChangedAnswer(WrappedLink):
    def __init__(self, link: FrameLink, answer: bytes) -> None:
        super().__init__(link)
        self.answer = answer

    async def receive(self) -> bytes:
        await super().receive()
        return self.answer


@pytest.mark.parametrize(
    "answer",
    [
        b"",
        b"x" * (65_536 + 1),
        canonical_bytes({"v": 1, "verb": "other.verb", "payload": {"queued": 1}}),
        canonical_bytes({"v": 1, "verb": "mail.send", "payload": {"queued": True}}),
        canonical_bytes({"v": 1, "verb": "mail.send", "payload": {"queued": 0}}),
        canonical_bytes({"v": 1, "verb": "mail.send", "payload": {"queued": 1, "sent": True}}),
        canonical_bytes({"v": 1, "verb": "mail.send", "payload": {"refused": "OTHER"}}),
        b'{"payload":{"queued":1},"v":1, "verb":"mail.send"}',
    ],
)
def test_changed_answer_after_real_queue_is_unknown_not_retried(
    tmp_path: Path, answer: bytes
) -> None:
    async def scenario() -> None:
        links: list[ChangedAnswer] = []

        def wrap(link: FrameLink) -> FrameLink:
            result = ChangedAnswer(link, answer)
            links.append(result)
            return result

        async with actual_mail(tmp_path, wrap=wrap) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            with pytest.raises(MailSubmissionError) as failure:
                await client.submit(_BODY, deadline_ns=deadline(clock))
            assert failure.value.result.state is MailState.UNKNOWN
            assert isinstance(failure.value.__cause__, MailRequestError)
            assert len(served.native.consent.outbox.rows()) == 1
            assert served.opener.calls == 1
            assert links[0].closed == 1
            await client.close()

    asyncio.run(scenario())


def test_observer_cancel_after_real_queue_retains_the_exact_ack(tmp_path: Path) -> None:
    async def scenario() -> None:
        entered, release = Event(), Event()

        def held() -> None:
            entered.set()
            assert release.wait(_WAIT_S), "original queue ACK was not released"

        async with actual_mail(tmp_path, after_queue=held) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            pending = asyncio.create_task(client.submit(_BODY, deadline_ns=deadline(clock)))
            try:
                assert await asyncio.to_thread(entered.wait, _WAIT_S)
                assert client.pending_result is not None
                assert client.pending_result.state is MailState.UNKNOWN
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                with pytest.raises(MailBusyError):
                    await client.submit(_BODY, deadline_ns=deadline(clock))
                assert served.opener.calls == 1
                release.set()
                result = await client.collect()
                assert result.state is MailState.QUEUED
                assert result.queued_id == served.native.consent.outbox.rows()[0].id
                assert len(served.native.consent.outbox.rows()) == 1
                await client.close()
                assert client.release_ready
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(scenario())


class HeldClose(WrappedLink):
    def __init__(self, link: FrameLink, entered: asyncio.Event, release: asyncio.Event) -> None:
        super().__init__(link)
        self.entered, self.release = entered, release

    async def close(self) -> None:
        self.closed += 1
        self.entered.set()
        await self.release.wait()
        await self.link.close()


def test_cancel_during_close_cannot_discard_a_completed_ack(tmp_path: Path) -> None:
    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        links: list[HeldClose] = []

        def wrap(link: FrameLink) -> FrameLink:
            result = HeldClose(link, entered, release)
            links.append(result)
            return result

        async with actual_mail(tmp_path, wrap=wrap) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            pending = asyncio.create_task(client.submit(_BODY, deadline_ns=deadline(clock)))
            closing = None
            try:
                async with asyncio.timeout(_WAIT_S):
                    await entered.wait()
                captured = client.pending_result
                assert captured is not None
                assert captured.state is MailState.QUEUED
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                closing = asyncio.create_task(client.close())
                turn = asyncio.Event()
                asyncio.get_running_loop().call_soon(turn.set)
                await turn.wait()
                assert not closing.done()
                assert not client.release_ready
                release.set()
                assert await closing is captured
                assert links[0].closed == 1
                assert served.opener.calls == 1
                assert client.release_ready
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)
                if closing is not None:
                    await closing

    asyncio.run(scenario())


class FailedLink(WrappedLink):
    def __init__(
        self, link: FrameLink, primary: BaseException | None, cleanup: BaseException
    ) -> None:
        super().__init__(link)
        self.primary, self.cleanup = primary, cleanup

    async def receive(self) -> bytes:
        answer = await super().receive()
        if self.primary is not None:
            raise self.primary
        return answer

    async def close(self) -> None:
        await super().close()
        raise self.cleanup


@pytest.mark.parametrize("transport_fails", [False, True])
def test_close_failure_preserves_ack_or_unknown_and_both_original_errors(
    tmp_path: Path, transport_fails: bool
) -> None:
    async def scenario() -> None:
        primary = OSError("synthetic receive uncertainty") if transport_fails else None
        cleanup = LookupError("synthetic original close failure")
        links: list[FailedLink] = []

        def wrap(link: FrameLink) -> FrameLink:
            result = FailedLink(link, primary, cleanup)
            links.append(result)
            return result

        async with actual_mail(tmp_path, wrap=wrap) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            with pytest.raises(MailSubmissionError) as failure:
                await client.submit(_BODY, deadline_ns=deadline(clock))
            result = failure.value.result
            assert result.state is (MailState.UNKNOWN if transport_fails else MailState.QUEUED)
            assert client.pending_result is result
            if primary is None:
                assert failure.value.__cause__ is cleanup
                assert result.queued_id == served.native.consent.outbox.rows()[0].id
            else:
                cause = failure.value.__cause__
                assert isinstance(cause, BaseExceptionGroup)
                assert cause.exceptions == (primary, cleanup)
            with pytest.raises(MailBusyError):
                await client.submit(_BODY, deadline_ns=deadline(clock))
            with pytest.raises(MailSubmissionError) as closing:
                await client.close()
            assert closing.value is failure.value
            assert not client.release_ready
            assert links[0].closed == 1
            assert served.opener.calls == 1

    asyncio.run(scenario())


class AdvancingLink(WrappedLink):
    def __init__(
        self, link: FrameLink, clock: ManualClock, horizon: int, *, on_receive: bool
    ) -> None:
        super().__init__(link)
        self.clock, self.horizon, self.on_receive = clock, horizon, on_receive
        self.receives = 0

    async def send(self, body: bytes) -> None:
        await super().send(body)
        if not self.on_receive:
            self.clock.advance_ns(self.horizon - self.clock.monotonic_ns())

    async def receive(self) -> bytes:
        self.receives += 1
        answer = await super().receive()
        if self.on_receive:
            self.clock.advance_ns(self.horizon - self.clock.monotonic_ns())
        return answer


@pytest.mark.parametrize("on_receive", [False, True])
def test_original_horizon_stops_new_io_but_preserves_an_actual_received_ack(
    tmp_path: Path, on_receive: bool
) -> None:
    async def scenario() -> None:
        clock = ManualClock(1, 2**80)
        horizon = deadline(clock)
        links: list[AdvancingLink] = []

        def wrap(link: FrameLink) -> FrameLink:
            result = AdvancingLink(link, clock, horizon, on_receive=on_receive)
            links.append(result)
            return result

        async with actual_mail(tmp_path, wrap=wrap) as served:
            client = NativeMailClient(served.opener, clock)
            if on_receive:
                result = await client.submit(_BODY, deadline_ns=horizon)
                assert result.state is MailState.QUEUED
                assert result.queued_id == served.native.consent.outbox.rows()[0].id
                assert links[0].receives == 1
            else:
                with pytest.raises(MailSubmissionError) as expired:
                    await client.submit(_BODY, deadline_ns=horizon)
                assert expired.value.result.state is MailState.UNKNOWN
                assert isinstance(expired.value.__cause__, TimeoutError)
                assert links[0].receives == 0
            assert served.opener.deadlines == [horizon]
            assert served.opener.calls == 1
            await client.close()

    asyncio.run(scenario())


class TwoConnections:
    """Two original links, each leased for only one explicit submission."""

    def __init__(self, first: PairOpener, second: PairOpener) -> None:
        self.first, self.second_opener = first, second
        self.calls = 0
        self.second: StreamLink | None = None
        self.deadlines: list[int] = []

    async def open(self, *, deadline_ns: int) -> FrameLink:
        self.calls += 1
        self.deadlines.append(deadline_ns)
        if self.calls == 1:
            return await self.first.open(deadline_ns=deadline_ns)
        assert self.calls == 2, "a submission was automatically retried"
        link = await self.second_opener.open(deadline_ns=deadline_ns)
        self.second = self.second_opener.raw_link
        return link


@asynccontextmanager
async def second_mail_connection(served: Served) -> AsyncIterator[TwoConnections]:
    async with _mail_connection(served.owner) as second:
        yield TwoConnections(served.opener, second)


def test_collected_ack_is_not_donated_to_the_next_explicit_submission(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with actual_mail(tmp_path) as served, second_mail_connection(served) as opener:
            clock = SystemClock()
            client = NativeMailClient(opener, clock)
            try:
                first_horizon = deadline(clock)
                first = await client.submit(_BODY, deadline_ns=first_horizon)
                assert first.state is MailState.QUEUED
                assert client.pending_result is None
                assert len(served.native.consent.outbox.rows()) == 1
                second_horizon = deadline(clock)
                second = await client.submit(_BODY, deadline_ns=second_horizon)
                rows = served.native.consent.outbox.rows()
                assert second.state is MailState.QUEUED
                assert len(rows) == 2
                assert first.queued_id == rows[0].id
                assert second.queued_id == rows[1].id
                assert first.queued_id != second.queued_id
                assert served.opener.raw_link is not None
                assert opener.second is not None
                assert served.opener.raw_link is not opener.second
                assert opener.calls == 2
                assert opener.deadlines == [first_horizon, second_horizon]
                assert served.native.transport.sent == []
                assert client.pending_result is None
            finally:
                await client.close()
            assert client.release_ready

    asyncio.run(scenario())


def test_revoke_blocks_new_mail_synchronously_but_collects_the_original_ack(tmp_path: Path) -> None:
    async def scenario() -> None:
        entered, release = Event(), Event()

        def held() -> None:
            entered.set()
            assert release.wait(_WAIT_S), "original queue ACK was not released"

        async with actual_mail(tmp_path, after_queue=held) as served:
            clock = SystemClock()
            client = NativeMailClient(served.opener, clock)
            pending = asyncio.create_task(client.submit(_BODY, deadline_ns=deadline(clock)))
            try:
                assert await asyncio.to_thread(entered.wait, _WAIT_S)
                client.revoke()
                with pytest.raises(MailRequestError, match="MAIL_OWNER_CLOSED"):
                    await client.submit(_BODY, deadline_ns=deadline(clock))
                assert served.opener.calls == 1
                assert not bool(client.release_ready)
                release.set()
                original = await pending
                assert original.state is MailState.QUEUED
                assert original.queued_id == served.native.consent.outbox.rows()[0].id
                assert len(served.native.consent.outbox.rows()) == 1
                assert await client.close() is None
                assert client.release_ready
                assert served.native.transport.sent == []
            finally:
                release.set()
                await asyncio.gather(pending, return_exceptions=True)
                await client.close()

    asyncio.run(scenario())


def test_blocked_original_queue_retains_book_and_journal_until_real_server_terminal(  # noqa: PLR0915 -- One genuine queue-lock/retirement-debt/explicit-release schedule.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:  # noqa: PLR0915 -- Keep the actual server and both borrowed stores in one causal lifetime.
        context = actual_mail(tmp_path)
        served = await context.__aenter__()
        owner = served.owner
        clock = SystemClock()
        client = NativeMailClient(served.opener, clock)
        locked, entered, release = Event(), Event(), Event()
        locker_errors: list[BaseException] = []
        close_calls: list[tuple[str, bool]] = []
        queued_at_close: list[int] = []
        original_submit = served.native.consent.outbox.submit
        original_ledger_close = served.native.ledger.close
        original_journal_close = served.gate.journal.close

        def observed_submit(template_id: object, fields: object, *, role: str) -> int:
            entered.set()
            # The original method now waits on Ledger.atomic's real SQLite lock.
            return original_submit(template_id, fields, role=role)

        def close_journal() -> None:
            close_calls.append(("journal", owner.servers[0].thread.is_alive()))
            original_journal_close()

        def close_ledger() -> None:
            close_calls.append(("ledger", owner.servers[0].thread.is_alive()))
            queued_at_close.extend(row.id for row in served.native.consent.outbox.rows())
            original_ledger_close()

        def hold_original_transaction() -> None:
            try:
                with served.native.ledger.atomic():
                    locked.set()
                    release.wait()
            except BaseException as error:  # noqa: BLE001 -- The real transaction worker's failure must surface.
                locker_errors.append(error)

        monkeypatch.setattr(served.native.consent.outbox, "submit", observed_submit)
        monkeypatch.setattr(served.native.ledger, "close", close_ledger)
        monkeypatch.setattr(served.gate.journal, "close", close_journal)
        locker = threading.Thread(
            target=hold_original_transaction, name="native-mail-queue-lock-test"
        )
        pending: asyncio.Task[MailResult] | None = None
        exit_attempted = False
        debt_seen = False
        results: list[MailResult | BaseException] = []
        try:
            locker.start()
            assert await asyncio.to_thread(locked.wait, _WAIT_S)
            pending = asyncio.create_task(client.submit(_BODY, deadline_ns=deadline(clock)))
            assert await asyncio.to_thread(entered.wait, _WAIT_S)
            exit_attempted = True
            with pytest.raises(MailFixtureRetirementPendingError) as held:
                await context.__aexit__(None, None, None)
            debt_seen = True
            assert held.value.owner is owner
            assert owner.servers[0].thread.is_alive()
            assert owner.servers[0].join is not None
            assert owner.servers[0].join.done()
            assert not bool(owner.terminal)
            assert not bool(owner.resources_disposed)
            assert close_calls == []
            pending_reply = owner.servers[0].reply
            assert pending_reply is None
        finally:
            # The actual queue I/O is released even if any observation failed.
            release.set()
            if locker.ident is not None:
                await asyncio.to_thread(locker.join, _WAIT_S)
            if not exit_attempted:
                await context.__aexit__(None, None, None)
            if pending is not None:
                results.extend(await asyncio.gather(pending, return_exceptions=True))
            await client.close()
            await owner.finish()
        assert not locker.is_alive()
        assert not locker_errors
        assert owner.terminal
        assert owner.resources_disposed
        assert close_calls == [("journal", False), ("ledger", False)]
        assert len(queued_at_close) == 1
        assert owner.servers[0].reply == {"queued": queued_at_close[0]}
        assert served.opener.calls == 1
        assert served.native.transport.sent == []
        if debt_seen:
            assert len(results) == 1
            assert isinstance(results[0], MailSubmissionError)
            assert results[0].result.state is MailState.UNKNOWN

    asyncio.run(scenario())
