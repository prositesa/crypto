"""Declared synthetic relay/lifecycle DATA plus actual Unix framing/UID denial.

Synthetic Core and R7 ports never prove HELLO, HOME, official login or cleanup.
The real InvocationSession object is patched only in these declared unit tests;
production owns its existing authenticated pump. No provider/credential is used.
"""

from __future__ import annotations

import ast
import asyncio
import dataclasses
import json
import os
import socket
import struct
import sys
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Explicit scoped pytest fixture re-export.
from tests.unit.brain.test_invocation_session import session
from tests.unit.brain.test_runner import PINNED
from tests.unit.brain.test_wire import ACCOUNT, SESSION, TREE
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_wire import (
    AccountCheck,
    LinkFrame,
    LinkVerb,
    SignInCancel,
    SignInCode,
    SignInEvent,
    SignInStart,
    SignInState,
    SignOut,
)
from trader_harness.supervisor import attest_client
from trader_harness.supervisor import control_worker as owner
from trader_harness.supervisor.attest_client import ClientHeldError

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

NATIVE = "actual-r7-session-opaque-1"
OTHER_CORE = "sgn_" + "0" * 26
UNIT_CODE = "unit-paste-code-8"
URL = "https://claude.ai/oauth/authorize"


def event_bytes(**changed: object) -> bytes:
    value: dict[str, object] = {
        "type": "signin.event",
        "version": "1",
        "session_id": NATIVE,
        "state": "STARTING",
        "url": None,
        "needs_paste": False,
        "user_code": None,
        "reason": None,
    }
    value.update(changed)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def start(session_id: str = SESSION, account_id: str = ACCOUNT) -> LinkFrame:
    return LinkFrame(
        LinkVerb.SIGNIN_START, SignInStart(session_id=session_id, account_id=account_id)
    )


def cancel(session_id: str = SESSION) -> LinkFrame:
    return LinkFrame(LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=session_id))


def code(session_id: str = SESSION) -> LinkFrame:
    return LinkFrame(LinkVerb.SIGNIN_CODE, SignInCode(session_id=session_id, code=UNIT_CODE))


def relay(frame: LinkFrame) -> SignInEvent:
    assert type(frame.body) is SignInEvent
    return frame.body


def has_pair(worker: owner.ControlWorker) -> bool:
    return worker._pair is not None


def run_unit(operation: Awaitable[None]) -> None:
    async def bounded() -> None:
        async with asyncio.timeout(3):
            await operation

    asyncio.run(bounded())


class SyntheticCore:
    """Unit queues bypass HELLO explicitly; no native authentication is claimed."""

    def __init__(self) -> None:
        self.incoming: asyncio.Queue[LinkFrame] = asyncio.Queue()
        self.outgoing: asyncio.Queue[LinkFrame] = asyncio.Queue()
        self.sent: list[LinkFrame] = []
        self.closed = asyncio.Event()

    async def next_control(self) -> LinkFrame:
        return await self.incoming.get()

    async def send_control(self, frame: LinkFrame) -> None:
        self.sent.append(frame)
        self.outgoing.put_nowait(frame)

    async def aclose(self) -> None:
        self.closed.set()

    async def next(self) -> LinkFrame:
        async with asyncio.timeout(1):
            return await self.outgoing.get()


class SyntheticConnection:
    """Unit only: explicit synthetic terminal ACK, not a helper cleanup receipt."""

    session_id = NATIVE

    def __init__(self) -> None:
        self.events: asyncio.Queue[owner.RelayEvent] = asyncio.Queue()
        self.events.put_nowait(owner.RelayEvent(NATIVE, SignInState.STARTING))
        self.codes: list[str] = []
        self.cancel_calls = 0
        self.cancel_entered, self.cancel_release = asyncio.Event(), asyncio.Event()
        self.cancel_release.set()
        self.closed = asyncio.Event()
        self.reading = asyncio.Event()
        self.reader_cancelled_before_cleanup = False
        self.cleanup_observed = False
        self.cleanup_refused = False
        self.stale_prompt_on_code = False

    async def receive(self) -> owner.RelayEvent:
        self.reading.set()
        try:
            value = await self.events.get()
            if value.state in {SignInState.VERIFYING, SignInState.FAILED, SignInState.CANCELLED}:
                self.cleanup_observed = value.reason is not owner.RelayReason.CLEANUP_REFUSED
        except asyncio.CancelledError:
            self.reader_cancelled_before_cleanup = not self.cleanup_observed
            raise
        else:
            return value

    async def code(self, pasted: str) -> None:
        self.codes.append(pasted)  # Explicit unit DATA only, not production logging.
        if self.stale_prompt_on_code:
            self.events.put_nowait(
                owner.RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True)
            )
        self.events.put_nowait(owner.RelayEvent(NATIVE, SignInState.CODE_SUBMITTED))

    async def cancel(self) -> owner.RelayEvent:
        self.cancel_calls += 1
        self.cancel_entered.set()
        await self.cancel_release.wait()
        self.cleanup_observed = not self.cleanup_refused
        return owner.RelayEvent(
            NATIVE,
            SignInState.FAILED if self.cleanup_refused else SignInState.CANCELLED,
            reason=owner.RelayReason.CLEANUP_REFUSED
            if self.cleanup_refused
            else owner.RelayReason.CANCELLED,
        )

    async def aclose(self) -> None:
        self.closed.set()


class SyntheticTransport:
    def __init__(self) -> None:
        self.connection = SyntheticConnection()
        self.accounts: list[str] = []
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()

    async def start(self, account_id: str) -> owner.SignInConnection:
        if self.accounts:
            self.connection = SyntheticConnection()
        self.accounts.append(account_id)
        self.entered.set()
        await self.release.wait()
        return self.connection


def rig(
    monkeypatch: pytest.MonkeyPatch, *, cancel_timeout_ms: int = 1000
) -> tuple[owner.ControlWorker, SyntheticCore, SyntheticTransport]:
    native, core, transport = session(), SyntheticCore(), SyntheticTransport()
    monkeypatch.setattr(native, "next_control", core.next_control)
    monkeypatch.setattr(native, "send_control", core.send_control)
    monkeypatch.setattr(native, "aclose", core.aclose)
    worker = owner.ControlWorker(
        native,
        dataclasses.replace(PINNED, tree_sha256=TREE),
        frame_timeout_ms=1000,
        cancel_timeout_ms=cancel_timeout_ms,
        transport=transport,
    )
    return worker, core, transport


async def stop(task: asyncio.Task[None]) -> None:
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_exact_r7_request_bytes_keep_core_and_attestd_session_ids_separate() -> None:
    assert owner.encode_start(ACCOUNT) == (
        b'{"account_id":"acc_01JABCDEFGHJKMNPQRSTVWXYZ0","type":"signin.start"}'
    )
    assert SESSION.encode("ascii") not in owner.encode_start(ACCOUNT)
    assert owner.encode_code(NATIVE, UNIT_CODE) == (
        b'{"code":"unit-paste-code-8","session_id":"actual-r7-session-opaque-1","type":"signin.code"}'
    )
    assert owner.encode_cancel(NATIVE) == (
        b'{"session_id":"actual-r7-session-opaque-1","type":"signin.cancel"}'
    )
    assert "unit-paste" not in repr(owner.RelayEvent(NATIVE, SignInState.STARTING))


@pytest.mark.parametrize(
    "changed",
    [
        {"extra": "x"},
        {"version": "2"},
        {"version": 1},
        {"state": "DONE_OK"},
        {"state": "UNKNOWN"},
        {"session_id": ""},
        {"needs_paste": 1},
        {"state": "FAILED"},
        {"reason": "arbitrary text"},
        {"reason": True},
        {"url": URL},
        {"user_code": "AAAA"},
        {"state": "WAITING_USER", "url": URL},
        {"state": "WAITING_USER", "url": "http://claude.ai/x", "needs_paste": True},
        {"state": "WAITING_USER", "url": "https://user@claude.ai/x", "needs_paste": True},
        {"state": "WAITING_USER", "url": URL, "user_code": "ABCD!"},
    ],
)
def test_r7_is_closed_strict_and_can_never_assert_done_or_identity(
    changed: dict[str, object],
) -> None:
    with pytest.raises(owner.ControlWorkerError):
        owner.decode_relay(event_bytes(**changed))


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"x" * 8193,
        b"[]",
        b"{}",
        b"\xef\xbb\xbf" + event_bytes(),
        event_bytes() + b"\n",
        event_bytes().replace(b":", b": "),
        event_bytes().replace(b'"version":', b'"version":"1","version":'),
        event_bytes().replace(b'"needs_paste":false', b'"needs_paste":NaN'),
        event_bytes().replace(b'"state":', b'"st\\u0061te":'),
    ],
)
def test_r7_rejects_duplicate_noncanonical_number_and_oversized_data(data: bytes) -> None:
    with pytest.raises(owner.ControlWorkerError):
        owner.decode_relay(data)


@pytest.mark.parametrize("value", [True, 0, -1, 2**63])
def test_transport_requires_explicit_finite_engineering_budgets(value: int) -> None:
    with pytest.raises(owner.ControlWorkerError):
        owner.AttestSignInClient(ProviderId.CLAUDE_CLI, frame_timeout_ms=value, cancel_timeout_ms=1)
    with pytest.raises(owner.ControlWorkerError):
        owner.AttestSignInClient(ProviderId.CLAUDE_CLI, frame_timeout_ms=1, cancel_timeout_ms=value)


def test_worker_rejects_an_installation_other_than_its_actual_session_snapshot() -> None:
    with pytest.raises(owner.ControlWorkerError, match="installation_binding"):
        owner.ControlWorker(session(), PINNED, frame_timeout_ms=1000, cancel_timeout_ms=1000)


def test_start_needs_no_prior_login_and_preserves_core_account_lineage_through_verify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        connection = transport.connection
        try:
            core.incoming.put_nowait(start())
            first = await core.next()
            assert relay(first).session_id == SESSION
            assert relay(first).account_id == ACCOUNT
            assert relay(first).state is SignInState.STARTING
            assert transport.accounts == [ACCOUNT]
            connection.events.put_nowait(
                owner.RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True)
            )
            assert relay(await core.next()).needs_paste is True
            core.incoming.put_nowait(code())
            assert relay(await core.next()).state is SignInState.CODE_SUBMITTED
            assert connection.codes == [UNIT_CODE]
            connection.events.put_nowait(owner.RelayEvent(NATIVE, SignInState.VERIFYING))
            assert relay(await core.next()).state is SignInState.VERIFYING
            await connection.closed.wait()
            assert worker._pair is not None  # Core still awaits its real STATUS owner.
            assert all(frame.verb is LinkVerb.SIGNIN_EVENT for frame in core.sent)
            assert all(relay(frame).state is not SignInState.DONE_OK for frame in core.sent)
            assert all(relay(frame).expires_utc_ns is None for frame in core.sent)
            core.incoming.put_nowait(cancel())
            await observed_held_control(
                monkeypatch,
                worker,
                core,
                task,
                LinkFrame(LinkVerb.ACCOUNT_CHECK, AccountCheck(account_id=ACCOUNT)),
            )
            assert not has_pair(worker)
            assert (
                connection.cancel_calls == 0
            )  # Already observed actual terminal DATA in this unit.
            assert not task.done()
            assert not core.closed.is_set()
            worker.request_stop()
            await worker.shutdown()
            await task
        finally:
            if not task.done():
                await stop(task)

    run_unit(exercise())


@pytest.mark.parametrize("verb", [LinkVerb.ACCOUNT_CHECK, LinkVerb.SIGNOUT])
def test_legacy_status_and_logout_hold_without_inventing_a_wire_reply(
    verb: LinkVerb,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        body = (
            AccountCheck(account_id=ACCOUNT)
            if verb is LinkVerb.ACCOUNT_CHECK
            else SignOut(account_id=ACCOUNT)
        )
        task = asyncio.create_task(worker.run())
        try:
            await observed_held_control(monkeypatch, worker, core, task, LinkFrame(verb, body))
            assert not task.done()
            assert not core.closed.is_set()
            assert transport.accounts == []
            assert core.sent == []
            assert worker.last_refusal == (
                "status_operation_required"
                if verb is LinkVerb.ACCOUNT_CHECK
                else "logout_producer_held"
            )
            worker.request_stop()
            await worker.shutdown()
            await task
            assert core.closed.is_set()
            assert transport.accounts == []
            assert core.sent == []
        finally:
            if not task.done():
                await stop(task)

    run_unit(exercise())


@pytest.mark.parametrize(
    "bad", ["wrong_core_cancel", "wrong_core_code", "second_start", "code_before_prompt"]
)
def test_bad_core_correlation_never_selects_another_attestd_session(
    bad: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await core.next()
        frames = {
            "wrong_core_cancel": cancel(OTHER_CORE),
            "wrong_core_code": code(OTHER_CORE),
            "second_start": start(OTHER_CORE, "acc_" + "0" * 26),
            "code_before_prompt": code(),
        }
        core.incoming.put_nowait(frames[bad])
        with pytest.raises(owner.ControlWorkerError):
            await task
        assert transport.accounts == [ACCOUNT]
        assert transport.connection.codes == []
        assert all(relay(frame).session_id == SESSION for frame in core.sent)
        assert core.closed.is_set()
        assert transport.connection.cancel_calls == 1  # Shutdown of the OWNED session only.
        assert not transport.connection.reader_cancelled_before_cleanup

    run_unit(exercise())


@pytest.mark.parametrize("bad", ["native_session", "url_host", "done_ok"])
def test_wrong_native_correlation_host_or_success_claim_never_reaches_core(
    bad: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await core.next()
        value = owner.RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True)
        if bad == "native_session":
            value = dataclasses.replace(value, session_id="old-native-session")
        elif bad == "url_host":
            value = dataclasses.replace(value, url="https://foreign.invalid/login")
        else:
            object.__setattr__(value, "state", SignInState.DONE_OK)
        transport.connection.events.put_nowait(value)
        with pytest.raises(owner.ControlWorkerError):
            await task
        assert len(core.sent) == 1
        assert relay(core.sent[0]).state is SignInState.STARTING
        assert transport.connection.cancel_calls == 1

    run_unit(exercise())


def test_completed_core_session_cannot_be_replayed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await core.next()
        transport.connection.events.put_nowait(
            owner.RelayEvent(NATIVE, SignInState.FAILED, reason=owner.RelayReason.PROFILE_HELD)
        )
        assert relay(await core.next()).state is SignInState.FAILED
        await transport.connection.closed.wait()
        core.incoming.put_nowait(start())
        with pytest.raises(owner.ControlWorkerError, match="replayed"):
            await task
        assert transport.accounts == [ACCOUNT]

    run_unit(exercise())


def test_retired_cancel_cannot_evict_a_new_account_session(monkeypatch: pytest.MonkeyPatch) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(start())
            await core.next()
            previous = transport.connection
            previous.events.put_nowait(
                owner.RelayEvent(NATIVE, SignInState.FAILED, reason=owner.RelayReason.PROFILE_HELD)
            )
            await core.next()
            await previous.closed.wait()
            core.incoming.put_nowait(start(OTHER_CORE, "acc_" + "0" * 26))
            assert relay(await core.next()).session_id == OTHER_CORE
            current = transport.connection
            current.events.put_nowait(
                owner.RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True)
            )
            await core.next()
            core.incoming.put_nowait(cancel(SESSION))
            core.incoming.put_nowait(code(OTHER_CORE))
            assert relay(await core.next()).state is SignInState.CODE_SUBMITTED
            assert current.cancel_calls == 0
            assert current.codes == [UNIT_CODE]
            assert previous.cancel_calls == 0
            assert worker.last_refusal == "signin_retired_cancel_ignored"
        finally:
            await stop(task)

    run_unit(exercise())


def test_prompt_queued_before_code_ack_cannot_reopen_the_old_challenge(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        connection = transport.connection
        connection.stale_prompt_on_code = True
        task = asyncio.create_task(worker.run())
        try:
            core.incoming.put_nowait(start())
            await core.next()
            connection.events.put_nowait(
                owner.RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True)
            )
            assert relay(await core.next()).state is SignInState.WAITING_USER
            core.incoming.put_nowait(code())
            assert relay(await core.next()).state is SignInState.CODE_SUBMITTED
            assert [relay(frame).state for frame in core.sent] == [
                SignInState.STARTING,
                SignInState.WAITING_USER,
                SignInState.CODE_SUBMITTED,
            ]
            connection.events.put_nowait(
                owner.RelayEvent(NATIVE, SignInState.WAITING_USER, URL, needs_paste=True)
            )
            assert relay(await core.next()).state is SignInState.WAITING_USER
        finally:
            await stop(task)

    run_unit(exercise())


def test_cancel_waits_for_genuine_terminal_cleanup_before_cancelling_start_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        connection = transport.connection
        connection.cancel_release.clear()
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await core.next()
        core.incoming.put_nowait(cancel())
        await connection.cancel_entered.wait()
        assert worker._pair is not None
        assert worker._pair.event is not None
        reader = worker._pair.event
        assert not reader.done()
        assert not connection.closed.is_set()
        assert not connection.reader_cancelled_before_cleanup
        connection.cancel_release.set()
        await connection.closed.wait()
        await observed_held_control(
            monkeypatch,
            worker,
            core,
            task,
            LinkFrame(LinkVerb.ACCOUNT_CHECK, AccountCheck(account_id=ACCOUNT)),
        )
        assert reader.cancelled()
        assert not connection.reader_cancelled_before_cleanup
        assert [relay(frame).state for frame in core.sent] == [SignInState.STARTING]
        assert not task.done()
        assert not core.closed.is_set()
        worker.request_stop()
        await worker.shutdown()
        await task

    run_unit(exercise())


def test_early_cancel_does_not_discard_the_pending_attestd_session_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        transport.release.clear()
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await transport.entered.wait()
        core.incoming.put_nowait(cancel())
        assert worker._pair is not None
        opening = worker._pair.opening
        assert not opening.cancelled()
        transport.release.set()
        await transport.connection.closed.wait()
        await observed_held_control(
            monkeypatch,
            worker,
            core,
            task,
            LinkFrame(LinkVerb.ACCOUNT_CHECK, AccountCheck(account_id=ACCOUNT)),
        )
        assert not opening.cancelled()
        assert transport.connection.cancel_calls == 1
        assert core.sent == []
        assert not task.done()
        assert not core.closed.is_set()
        worker.request_stop()
        await worker.shutdown()
        await task

    run_unit(exercise())


def test_cleanup_timeout_keeps_original_pending_reader_and_one_cleanup_task(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch, cancel_timeout_ms=10)
        connection = transport.connection
        connection.cancel_release.clear()
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await core.next()
        core.incoming.put_nowait(cancel())
        with pytest.raises(owner.ControlWorkerError, match="cleanup_unconfirmed"):
            await task
        assert core.closed.is_set()
        assert worker._pair is not None
        assert worker._pair.event is not None
        pair, reader = worker._pair, worker._pair.event
        assert not reader.done()
        assert pair.closing is not None
        assert not pair.closing.done()
        assert connection.cancel_calls == 1
        connection.cancel_release.set()  # Complete ONLY the declared synthetic pending operation.
        await pair.closing
        await worker.aclose()
        assert not has_pair(worker)
        assert reader.cancelled()
        assert connection.cancel_calls == 1
        assert not connection.reader_cancelled_before_cleanup

    run_unit(exercise())


def test_cleanup_refusal_keeps_the_pair_and_never_cancels_its_reader_as_if_clean(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        worker, core, transport = rig(monkeypatch)
        connection = transport.connection
        connection.cleanup_refused = True
        task = asyncio.create_task(worker.run())
        core.incoming.put_nowait(start())
        await core.next()
        core.incoming.put_nowait(cancel())
        with pytest.raises(owner.ControlWorkerError, match="cleanup_unconfirmed"):
            await task
        assert core.closed.is_set()
        assert worker._pair is not None
        assert worker._pair.event is not None
        reader = worker._pair.event
        assert not reader.done()
        assert not connection.closed.is_set()
        assert not connection.reader_cancelled_before_cleanup
        assert connection.cancel_calls == 1
        # Finish the declared synthetic reader without certifying cleanup or
        # calling the failed production cleanup a second time.
        connection.events.put_nowait(
            owner.RelayEvent(NATIVE, SignInState.FAILED, reason=owner.RelayReason.CLEANUP_REFUSED)
        )
        observed = await reader
        assert observed.reason is owner.RelayReason.CLEANUP_REFUSED
        await connection.aclose()
        assert has_pair(worker)
        assert connection.cancel_calls == 1

    run_unit(exercise())


@asynccontextmanager
async def unix_peer(
    tmp_path: Path, data: bytes, release: asyncio.Event | None = None
) -> AsyncIterator[tuple[asyncio.StreamReader, asyncio.StreamWriter]]:
    path = tmp_path / "r7-unit.sock"
    done, finished = asyncio.Event(), asyncio.Event()

    async def serve(_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            if release is not None:
                await release.wait()
            writer.write(data)
            await writer.drain()
            await done.wait()
        finally:
            writer.close()
            await writer.wait_closed()
            finished.set()

    server = await asyncio.start_unix_server(serve, str(path))
    reader, writer = await asyncio.open_unix_connection(str(path))
    try:
        yield reader, writer
    finally:
        if release is not None:
            release.set()
        done.set()
        writer.close()
        await writer.wait_closed()
        server.close()
        await server.wait_closed()
        await finished.wait()


def test_actual_unix_idle_before_first_byte_does_not_consume_frame_budget(tmp_path: Path) -> None:
    async def exercise() -> None:
        payload = event_bytes()
        release = asyncio.Event()
        async with unix_peer(tmp_path, len(payload).to_bytes(4, "big") + payload, release) as (
            reader,
            _writer,
        ):
            pending = asyncio.create_task(owner._read(reader, 0.01))
            done, _ = await asyncio.wait({pending}, timeout=0.05)
            assert not done
            release.set()
            assert await pending == payload

    run_unit(exercise())


@pytest.mark.parametrize("data", [b"\x00", (20).to_bytes(4, "big") + b"x"])
def test_actual_unix_partial_prefix_or_body_is_bounded(tmp_path: Path, data: bytes) -> None:
    async def exercise() -> None:
        async with unix_peer(tmp_path, data) as (reader, _writer):
            with pytest.raises(TimeoutError):
                await owner._read(reader, 0.01)

    run_unit(exercise())


def test_actual_unix_wrong_uid_is_refused_by_the_same_kernel_guard(tmp_path: Path) -> None:
    async def exercise() -> None:
        assert os.geteuid() == 1000
        async with unix_peer(tmp_path, b"") as (_reader, writer):
            peer = writer.get_extra_info("socket")
            assert (
                struct.unpack("3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]
                == 1000
            )
            with pytest.raises(ClientHeldError, match="privileged attestd peer"):
                attest_client._peer_stamp(writer)

    run_unit(exercise())


def test_actual_caller_uid_refuses_native_start_without_provider_or_home_access() -> None:
    async def exercise() -> None:
        assert os.geteuid() == 1000
        client = owner.AttestSignInClient(
            ProviderId.CLAUDE_CLI, frame_timeout_ms=100, cancel_timeout_ms=100
        )
        with pytest.raises(owner.ControlWorkerError, match="start_unavailable"):
            await client.start(ACCOUNT)

    run_unit(exercise())


def test_module_imports_no_safebox_core_identity_or_credential_owner() -> None:
    tree = ast.parse(Path(owner.__file__).read_text(encoding="utf-8"))
    modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not any(name.startswith(("trader_safebox", "trader.")) for name in modules)
    assert "trader_domain.brain_identity" not in modules
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"getenv", "read_text", "read_bytes", "open"}
        for node in ast.walk(tree)
    )


def _require_root_peer_fixture() -> None:
    if sys.platform != "linux" or os.getuid() != 0 or os.geteuid() != 0:
        raise owner.ControlWorkerError("actual_linux_root_fixture_required")


def test_ordinary_cohort_cannot_start_the_root_uid_transport_fixture() -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.ControlWorkerError, match="actual_linux_root"):
        _require_root_peer_fixture()


def _drop(uid: int) -> None:
    os.setgroups([1110])
    os.setresgid(uid, uid, uid)
    os.setresuid(uid, uid, uid)
    assert os.getresuid() == (uid, uid, uid)
    assert os.getresgid() == (uid, uid, uid)


def _wrong_peer_server(path: Path, ready: int, report: int) -> None:
    _drop(1000)
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.settimeout(3)
    try:
        listener.bind(str(path))
        path.chmod(0o660)
        listener.listen(1)
        os.write(ready, b"1")
        os.close(ready)
        connection, _address = listener.accept()
        with connection:
            connection.settimeout(3)
            received = connection.recv(1)
            assert received == b""
            os.write(report, b'{"peer_uid":1000,"request_bytes":0}')
    finally:
        listener.close()
        os.close(report)


def _wrong_peer_client(path: Path) -> None:
    _drop(1131)
    with pytest.MonkeyPatch.context() as changes:
        # Test fixture endpoint only. Production has no path/uid override API.
        changes.setattr(owner, "_ENDPOINT", str(path))
        changes.setattr(attest_client, "_ATTESTD_PATH", path)

        async def exercise() -> None:
            client = owner.AttestSignInClient(
                ProviderId.CLAUDE_CLI, frame_timeout_ms=1000, cancel_timeout_ms=1000
            )
            with pytest.raises(owner.ControlWorkerError, match="start_unavailable"):
                await client.start(ACCOUNT)

        run_unit(exercise())


def _fork_fixture(operation: Callable[[], None], close: tuple[int, ...]) -> int:
    child = os.fork()
    if child != 0:
        return child
    for descriptor in close:
        os.close(descriptor)
    try:
        operation()
    except BaseException:  # noqa: BLE001 - fork child must never unwind parent's root cleanup.
        os._exit(1)
    os._exit(0)


def _root_peer_fixture() -> None:
    """Full native client denial only: actual uid1131 -> actual wrong uid1000."""
    _require_root_peer_fixture()
    base = Path(tempfile.mkdtemp(prefix="brain-control-worker-fixture-", dir="/run"))
    os.chown(base, 0, 0, follow_symlinks=False)
    base.chmod(0o711)
    base_info = base.lstat()
    directory = base / "server"
    directory.mkdir(mode=0o710)
    os.chown(directory, 1000, 1110, follow_symlinks=False)
    directory.chmod(0o710)
    path = directory / "attestd.sock"
    ready_read, ready_write = os.pipe()
    report_read, report_write = os.pipe()
    server_pid = _fork_fixture(
        lambda: _wrong_peer_server(path, ready_write, report_write), (ready_read, report_read)
    )
    os.close(ready_write)
    os.close(report_write)
    children = [server_pid]
    endpoint: os.stat_result | None = None
    try:
        assert os.read(ready_read, 1) == b"1"
        endpoint = path.lstat()
        client_pid = _fork_fixture(lambda: _wrong_peer_client(path), (ready_read, report_read))
        children.append(client_pid)
        _, client_status = os.waitpid(client_pid, 0)
        children.remove(client_pid)
        _, server_status = os.waitpid(server_pid, 0)
        children.remove(server_pid)
        assert os.WIFEXITED(client_status)
        assert os.WEXITSTATUS(client_status) == 0
        assert os.WIFEXITED(server_status)
        assert os.WEXITSTATUS(server_status) == 0
        report = json.loads(os.read(report_read, 4096))
        assert report == {"peer_uid": 1000, "request_bytes": 0}
        print(  # noqa: T201 - actual native UID/zero-byte denial receipt only.
            json.dumps(
                {
                    "status": "PASS",
                    "scope": "UID1131_WRONG_PEER_DENIAL_ONLY",
                    "runner_uid": 1131,
                    **report,
                    "no_official_login_home_or_native_positive_claim": True,
                },
                sort_keys=True,
            )
        )
    finally:
        for child_pid in children:
            # Only these owned children, each with finite socket/client bounds.
            os.waitpid(child_pid, 0)
        os.close(ready_read)
        os.close(report_read)
        if endpoint is not None:
            actual = path.lstat()
            assert (actual.st_dev, actual.st_ino, actual.st_uid) == (
                endpoint.st_dev,
                endpoint.st_ino,
                1000,
            )
            path.unlink()
        current = base.lstat()
        assert (current.st_dev, current.st_ino, current.st_uid) == (
            base_info.st_dev,
            base_info.st_ino,
            0,
        )
        directory.rmdir()
        base.rmdir()


async def _ir10_close_owned_fixture(
    pending: asyncio.Task[owner.SignInConnection],
    owned: list[asyncio.StreamWriter],
    server: asyncio.AbstractServer,
    finished: asyncio.Event,
) -> None:
    if not pending.done():
        pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)
    for writer in owned:
        writer.close()
        await writer.wait_closed()
    server.close()
    await server.wait_closed()
    async with asyncio.timeout(1):
        await finished.wait()


def test_real_unix_cancelled_start_closes_owned_writer_before_test_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """IR10 actual stream ownership only, with declared synthetic admission.

    The UID1000 unit fixture bypasses ONLY _open's admission using real streams
    and their ACTUAL kernel metadata. No uid/stat/HELLO/STARTING/cleanup receipt
    is forged. The server receives the real request, sends no R7 response, then
    must observe EOF caused by start() cancellation BEFORE the fixture closes it.
    """

    async def exercise() -> None:
        assert os.geteuid() == 1000
        path = tmp_path / "r7-cancel-start.sock"
        received, peer_eof, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                length = int.from_bytes(await reader.readexactly(4), "big")
                assert await reader.readexactly(length) == owner.encode_start(ACCOUNT)
                received.set()
                assert await reader.read(1) == b""
                peer_eof.set()
            finally:
                try:
                    writer.close()
                    await writer.wait_closed()
                finally:
                    finished.set()

        server = await asyncio.start_unix_server(serve, str(path))
        owned: list[asyncio.StreamWriter] = []

        async def actual_stream_admission() -> tuple[
            asyncio.StreamReader, asyncio.StreamWriter, tuple[int, ...]
        ]:
            reader, writer = await asyncio.open_unix_connection(str(path))
            owned.append(writer)
            peer = writer.get_extra_info("socket")
            pid, uid, gid = struct.unpack(
                "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            )
            metadata = os.fstat(peer.fileno())
            assert uid == 1000
            return reader, writer, (pid, uid, gid, metadata.st_dev, metadata.st_ino)

        client = owner.AttestSignInClient(
            ProviderId.CLAUDE_CLI, frame_timeout_ms=1000, cancel_timeout_ms=1000
        )
        monkeypatch.setattr(client, "_open", actual_stream_admission)
        pending = asyncio.create_task(client.start(ACCOUNT))
        try:
            async with asyncio.timeout(1):
                await received.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert pending.cancelled()
            assert len(owned) == 1
            assert owned[0].is_closing(), "cancelled start leaked its owned real Unix writer"
            async with asyncio.timeout(1):
                await peer_eof.wait()
        finally:
            await _ir10_close_owned_fixture(pending, owned, server, finished)

    run_unit(exercise())


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-control-peer"]:
        raise SystemExit("explicit native root control peer mode required")
    _root_peer_fixture()


async def observed_held_control(
    monkeypatch: pytest.MonkeyPatch,
    worker: owner.ControlWorker,
    core: SyntheticCore,
    task: asyncio.Task[None],
    frame: LinkFrame,
) -> None:
    """Observe real dispatch return; no artificial failure, delay or cleanup."""
    handled = asyncio.Event()
    dispatch = worker._dispatch

    async def observe(value: LinkFrame) -> None:
        await dispatch(value)
        if value is frame:
            handled.set()

    with monkeypatch.context() as change:
        change.setattr(worker, "_dispatch", observe)
        core.incoming.put_nowait(frame)
        witness = asyncio.create_task(handled.wait())
        try:
            done, _ = await asyncio.wait({task, witness}, return_when=asyncio.FIRST_COMPLETED)
            if task in done:
                await task  # Preserve an unexpected real worker failure without translating it.
                raise AssertionError("worker ended before held control was handled")
            await witness
        finally:
            if not witness.done():
                witness.cancel()
            await asyncio.gather(witness, return_exceptions=True)
