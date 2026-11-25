"""Native socket/SCM custody and strict v1 decoding; UID1000 unit tests, not root acceptance."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import signal
import socket
import struct
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.attestd.test_account_execution import operation, root_terminal
from tests.safebox.attestd.test_accounts import SyntheticAccounts, bound, decode, row
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd import account_protocol as operation_wire
from trader_safebox.attestd import helper_client as owner
from trader_safebox.attestd.execution import AccountBinding
from trader_safebox.attestd.identity import ContextIdentity
from trader_safebox.attestd.render import render_prompt
from trader_safebox.attestd.status_protocol import StatusNotStartedError
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader_safebox.attestd.protocol import BoundCall
    from trader_safebox.attestd.spawn_profile import LaunchProfile


def frame(value: dict[str, object]) -> bytes:
    data = json.dumps(value, separators=(",", ":")).encode("ascii")
    return len(data).to_bytes(4, "big") + data


def terminal(*, status: int = 0, reason: str = "EXITED") -> dict[str, object]:
    return {
        "type": "helper.exit",
        "version": 1,
        "reason": reason,
        "wait_status": status,
        "peak_rss_bytes": 1,
        "cleanup": "COMPLETE",
    }


def client() -> owner.HelperClient:
    return owner.HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=1000)


@pytest.fixture
def pair() -> Iterator[tuple[socket.socket, socket.socket]]:
    left, right = socket.socketpair()
    left.settimeout(0.0)
    right.settimeout(0.0)
    try:
        yield left, right
    finally:
        left.close()
        right.close()


def send_rights(connection: socket.socket, marker: bytes, descriptors: tuple[int, ...]) -> None:
    raw = struct.pack(f"{len(descriptors)}i", *descriptors)
    assert connection.sendmsg([marker], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, raw)]) == len(
        marker
    )


def fd_count() -> int:
    return len(list(Path("/proc/self/fd").iterdir()))


def test_native_peercred_nonroot_is_refused_without_sending_any_bytes(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    assert os.geteuid() == 1000
    with pytest.raises(owner.HelperHeldError, match="IMAGE root peer required"):
        owner.authenticate_root(pair[0])
    with pytest.raises(BlockingIOError):
        pair[1].recv(1)


def test_real_raw_waitpid_exit_and_signal_are_not_cooked_exit_codes() -> None:
    for signum in (None, signal.SIGTERM):
        child = os.fork()
        if child == 0:
            if signum is not None:
                os.kill(os.getpid(), signum)
            os._exit(7)
        _, raw = os.waitpid(child, 0)
        result = owner.decode_terminal(terminal(status=raw))
        assert result.wait_status == raw
        assert (result.exit_code, result.signal) == (
            (7, None) if signum is None else (None, signum)
        )


@pytest.mark.parametrize("status", [True, -1, 65536, 0x137F, 0xFFFF, 0x0109])
def test_nonterminal_or_invalid_raw_status_is_refused(status: int) -> None:
    with pytest.raises(owner.HelperError):
        owner.decode_terminal(terminal(status=status))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", True),
        ("version", 0),
        ("type", "helper.other"),
        ("cleanup", "FAILED"),
        ("reason", "SUCCESS"),
        ("peak_rss_bytes", True),
        ("peak_rss_bytes", -1),
        ("extra", "ignored"),
    ],
)
def test_terminal_closed_fields_and_types(field: str, value: object) -> None:
    with pytest.raises(owner.HelperError):
        owner.decode_terminal({**terminal(), field: value})


def test_cleanup_failure_remains_typed_and_cannot_be_an_exit() -> None:
    value = {
        "type": "helper.failure",
        "version": 1,
        "code": "CLEANUP_FAILED",
        "cleanup": "FAILED",
        "wait_status": 0,
        "peak_rss_bytes": 1,
    }
    with pytest.raises(owner.HelperFailureError) as caught:
        owner.decode_terminal(value)
    assert caught.value.cleanup == "FAILED"
    assert caught.value.wait_status == 0
    with pytest.raises(owner.HelperError):
        owner.decode_terminal({**value, "cleanup": "COMPLETE"})


def test_real_three_pipe_handoff_is_directional_and_cloexec(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
    stdin_read, stdin_write, stdout_read, stdout_write, stderr_read, stderr_write = descriptors
    send_rights(pair[1], b"R", (stdin_write, stdout_read, stderr_read))

    async def run() -> tuple[int, ...]:
        clock = SystemClock()
        return await owner.receive_handoff(
            pair[0], owner.HandoffKind.CALL, deadline=owner.now(clock) + 1_000_000_000, clock=clock
        )

    received = asyncio.run(run())
    try:
        assert all(not os.get_inheritable(fd) for fd in received)
        os.write(received[0], b"input")
        assert os.read(stdin_read, 5) == b"input"
        os.write(stdout_write, b"out")
        assert os.read(received[1], 3) == b"out"
        os.write(stderr_write, b"err")
        assert os.read(received[2], 3) == b"err"
    finally:
        owner._close((*descriptors, *received))


@pytest.mark.parametrize(
    "fault", ["wrong_direction", "same_inode", "too_few", "too_many", "wrong_marker"]
)
def test_bad_handoff_closes_every_received_descriptor(
    pair: tuple[socket.socket, socket.socket], fault: str
) -> None:
    descriptors = (*os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC), *os.pipe2(os.O_CLOEXEC))
    stdin_read, stdin_write, stdout_read, _, stderr_read, _ = descriptors
    choices = {
        "wrong_direction": (stdin_read, stdout_read, stderr_read),
        "same_inode": (stdin_write, stdin_read, stderr_read),
        "too_few": (stdin_write, stdout_read),
        "too_many": (stdin_write, stdout_read, stderr_read, stdin_read),
        "wrong_marker": (stdin_write, stdout_read, stderr_read),
    }
    before = fd_count()
    send_rights(pair[1], b"P" if fault == "wrong_marker" else b"R", choices[fault])

    async def run() -> None:
        clock = SystemClock()
        with pytest.raises(owner.HelperError):
            await owner.receive_handoff(
                pair[0],
                owner.HandoffKind.CALL,
                deadline=owner.now(clock) + 1_000_000_000,
                clock=clock,
            )

    try:
        asyncio.run(run())
        assert fd_count() == before
    finally:
        owner._close(descriptors)


def test_real_pty_master_accepted_and_slave_refused(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    master, slave = os.openpty()

    async def run() -> None:
        clock = SystemClock()
        for descriptor in (master, slave):
            send_rights(pair[1], b"P", (descriptor,))
            if descriptor == master:
                received = await owner.receive_handoff(
                    pair[0],
                    owner.HandoffKind.PTY,
                    deadline=owner.now(clock) + 1_000_000_000,
                    clock=clock,
                )
                owner._close(received)
            else:
                with pytest.raises((owner.HelperError, OSError)):
                    await owner.receive_handoff(
                        pair[0],
                        owner.HandoffKind.PTY,
                        deadline=owner.now(clock) + 1_000_000_000,
                        clock=clock,
                    )

    try:
        asyncio.run(run())
    finally:
        owner._close((master, slave))


def test_handoff_refusal_is_typed_and_eof_never_succeeds(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    packet = {
        "type": "helper.refusal",
        "version": 1,
        "code": "NOT_SIGNED_IN",
        "cleanup": "COMPLETE",
    }
    pair[1].sendall(b"F" + frame(packet))

    async def run() -> None:
        clock = SystemClock()
        with pytest.raises(owner.HelperRefusalError) as caught:
            await owner.receive_handoff(
                pair[0],
                owner.HandoffKind.CALL,
                deadline=owner.now(clock) + 1_000_000_000,
                clock=clock,
            )
        assert caught.value.code == "NOT_SIGNED_IN"
        pair[1].close()
        with pytest.raises(owner.HelperError):
            await owner.receive_handoff(
                pair[0],
                owner.HandoffKind.CALL,
                deadline=owner.now(clock) + 1_000_000_000,
                clock=clock,
            )

    asyncio.run(run())


def test_session_requires_real_receipt_after_eof_and_latches_unknown_cleanup(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    # Explicit synthetic session seam: ordinary uid1000 is NOT an IMAGE peer.
    native = client()
    session = owner.HelperSession(native, pair[0], (), 1000)
    pair[1].close()

    async def run() -> None:
        with pytest.raises(owner.HelperError):
            await session.wait()
        with pytest.raises(owner.HelperHeldError, match="held"):
            await native._start(b"{}", owner.HandoffKind.CALL, 1000)
        with pytest.raises(owner.HelperHeldError):
            await session.close()

    asyncio.run(run())


def test_cancel_is_one_byte_and_waits_for_complete_cleanup(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    session = owner.HelperSession(client(), pair[0], (), 1000)

    async def root_fixture() -> None:
        assert await asyncio.get_running_loop().sock_recv(pair[1], 1) == b"C"
        await asyncio.get_running_loop().sock_sendall(
            pair[1], frame(terminal(status=signal.SIGTERM, reason="CANCELLED"))
        )
        pair[1].shutdown(socket.SHUT_WR)

    async def run() -> None:
        peer = asyncio.create_task(root_fixture())
        receipt = await session.cancel_and_wait()
        assert receipt.signal == signal.SIGTERM
        await session.close()
        await peer

    asyncio.run(run())


def test_cancel_during_start_finishes_grant_then_waits_for_actual_cleanup(
    pair: tuple[socket.socket, socket.socket], monkeypatch: pytest.MonkeyPatch
) -> None:
    native = client()
    session = owner.HelperSession(native, pair[0], (), 1000)

    async def run() -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def grant(
            data: bytes, kind: owner.HandoffKind, duration_ms: int
        ) -> owner.HelperSession:
            del data, kind, duration_ms
            started.set()
            await release.wait()
            return session

        async def root_fixture() -> None:
            assert await asyncio.get_running_loop().sock_recv(pair[1], 1) == b"C"
            await asyncio.get_running_loop().sock_sendall(
                pair[1], frame(terminal(reason="CANCELLED"))
            )
            pair[1].shutdown(socket.SHUT_WR)

        monkeypatch.setattr(native, "_grant", grant)
        peer = asyncio.create_task(root_fixture())
        task = asyncio.create_task(native._start(b"{}", owner.HandoffKind.CALL, 1000))
        await started.wait()
        task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await peer
        assert session._complete
        assert not native._held
        assert pair[0].fileno() == -1

    asyncio.run(run())


def test_missing_cleanup_receipt_times_out_and_holds_client(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    native = owner.HelperClient(SystemClock(), frame_timeout_ms=1000, cleanup_timeout_ms=10)
    session = owner.HelperSession(native, pair[0], (), 1000)

    async def run() -> None:
        with pytest.raises(owner.HelperHeldError, match="cleanup unconfirmed"):
            await session.cancel_and_wait()
        assert native._held
        with pytest.raises(owner.HelperHeldError):
            await session.close()

    asyncio.run(run())


@pytest.mark.parametrize("payload", [b'{"version":1,"version":1}', b"[]", b"NaN"])
def test_receipt_json_refuses_duplicates_wrong_shape_and_nonfinite(
    pair: tuple[socket.socket, socket.socket], payload: bytes
) -> None:
    pair[1].sendall(len(payload).to_bytes(4, "big") + payload)

    async def run() -> None:
        clock = SystemClock()
        with pytest.raises(owner.HelperError):
            await owner._frame(pair[0], owner.now(clock) + 1_000_000_000, clock)

    asyncio.run(run())


# These socketpair/connection ports are DATA transport seams, not Root admission.
# Production _connect authentication remains unchanged and has its native denial test.
@pytest.mark.parametrize("caller_cancelled", [False, True])
def test_owned_local_no_write_refusal_preserves_error_or_caller_cancel_without_hold(
    pair: tuple[socket.socket, socket.socket],
    monkeypatch: pytest.MonkeyPatch,
    caller_cancelled: bool,
) -> None:
    async def exercise() -> None:
        native = client()
        entered, release = asyncio.Event(), asyncio.Event()
        original = StatusNotStartedError("DATA local fence before any request write")

        async def connect_data(_deadline: int) -> socket.socket:
            return pair[0]

        async def revalidate() -> None:
            entered.set()
            await release.wait()
            raise original

        monkeypatch.setattr(native, "_connect", connect_data)
        pending = asyncio.create_task(
            native._start(b"{}", owner.HandoffKind.CALL, 1000, revalidate)
        )
        try:
            async with asyncio.timeout(3):
                await entered.wait()
                with pytest.raises(BlockingIOError):
                    pair[1].recv(1)
                if caller_cancelled:
                    pending.cancel()
                    await asyncio.sleep(0)  # Let _start hand its real grant to abandonment.
                release.set()
                if caller_cancelled:
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                else:
                    with pytest.raises(StatusNotStartedError) as caught:
                        await pending
                    assert caught.value is original
                assert await asyncio.get_running_loop().sock_recv(pair[1], 1) == b""
            assert pair[0].fileno() == -1
            assert not native._held
            assert not native._pending_starts
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(exercise())


@pytest.mark.parametrize("fault", ["generic", "partial-send", "post-send", "unowned"])
def test_no_start_exception_cannot_bypass_unknown_or_written_request_debt(
    pair: tuple[socket.socket, socket.socket],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    async def exercise() -> None:
        native = client()
        original = StatusNotStartedError("DATA typed error outside owned local fence")

        async def connect_data(_deadline: int) -> socket.socket:
            return pair[0]

        async def revalidate() -> None:
            if fault == "generic":
                raise ValueError("DATA generic local failure is not no-start proof")
            if fault == "unowned":
                raise original

        async def receive_data(*_args: object, **_kwargs: object) -> tuple[int, ...]:
            raise original

        monkeypatch.setattr(native, "_connect", connect_data)
        monkeypatch.setattr(owner, "receive_handoff", receive_data)
        loop = asyncio.get_running_loop()
        actual_send = loop.sock_sendall

        async def partial_send(connection: socket.socket, data: bytes) -> None:
            await actual_send(connection, data[:1])
            raise original

        if fault == "partial-send":
            monkeypatch.setattr(loop, "sock_sendall", partial_send)
        start = native._grant if fault == "unowned" else native._start
        with pytest.raises(ValueError, match="DATA"):
            await start(b"{}", owner.HandoffKind.CALL, 1000, revalidate)
        assert native._held
        assert pair[0].fileno() == -1
        data = await loop.sock_recv(pair[1], 100)
        assert data == (
            b"\x00" if fault == "partial-send" else frame({}) if fault == "post-send" else b""
        )
        assert not native._pending_starts

    asyncio.run(exercise())


def test_abandon_cannot_borrow_unrecorded_typed_no_start_or_clear_existing_hold() -> None:
    async def exercise() -> None:
        native = client()
        original = StatusNotStartedError("DATA unowned pending task")

        async def foreign_pending() -> owner.HelperSession:
            raise original

        pending = asyncio.create_task(foreign_pending())
        await asyncio.gather(pending, return_exceptions=True)
        with pytest.raises(StatusNotStartedError) as caught:
            await native._abandon_start(pending)
        assert caught.value is original
        assert native._held
        called = False

        async def revalidate() -> None:
            nonlocal called
            called = True

        with pytest.raises(owner.HelperHeldError):
            await native._start(b"{}", owner.HandoffKind.CALL, 1000, revalidate)
        assert not called
        assert native._held
        assert not native._pending_starts

    asyncio.run(exercise())


async def _root_authenticated_local_no_start_case(caller_cancelled: bool) -> None:  # noqa: PLR0915 - Keep owned socket, task and directory cleanup together.
    """Actual Root peer/socket custody and zero-write only; no UID1120/CLI approval."""
    if sys.platform != "linux" or os.geteuid() != 0 or os.getegid() != 0:
        raise RuntimeError("native isolated Root fixture required")
    if os.uname().machine != "x86_64" or not Path("/.dockerenv").is_file():  # noqa: ASYNC240 - Explicit isolated Root fixture setup.
        raise RuntimeError("native x86 Docker fixture required")
    root = Path(tempfile.mkdtemp(prefix="helper-no-start-", dir="/run"))
    root.chmod(0o755)  # noqa: ASYNC240 - Synchronous owned Root fixture setup.
    endpoint = root / "helper.sock"
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    patcher = pytest.MonkeyPatch()
    accepted: socket.socket | None = None
    pending: asyncio.Task[owner.HelperSession] | None = None
    release = asyncio.Event()
    try:
        listener.bind(str(endpoint))
        os.chown(endpoint, 0, 1120)
        endpoint.chmod(0o660)
        listener.listen(1)
        listener.settimeout(0.0)
        patcher.setattr(owner, "HELPER_SOCKET", endpoint)
        native = client()
        entered = asyncio.Event()
        original = StatusNotStartedError("actual Root authenticated local fence")

        async def revalidate() -> None:
            entered.set()
            await release.wait()
            raise original

        pending = asyncio.create_task(
            native._start(b"{}", owner.HandoffKind.CALL, 1000, revalidate)
        )
        async with asyncio.timeout(3):
            accepted, _ = await asyncio.get_running_loop().sock_accept(listener)
            accepted.settimeout(0.0)
            await entered.wait()
            with pytest.raises(BlockingIOError):
                accepted.recv(1)
            if caller_cancelled:
                pending.cancel()
                await asyncio.sleep(0)
            release.set()
            if caller_cancelled:
                with pytest.raises(asyncio.CancelledError):
                    await pending
            else:
                with pytest.raises(StatusNotStartedError) as caught:
                    await pending
                assert caught.value is original
            assert await asyncio.get_running_loop().sock_recv(accepted, 1) == b""
        assert not native._held
        assert not native._pending_starts
    finally:
        release.set()
        if pending is not None:
            await asyncio.gather(pending, return_exceptions=True)
        if accepted is not None:
            accepted.close()
        listener.close()
        patcher.undo()
        assert root.parent == Path("/run")
        assert root.name.startswith("helper-no-start-")
        endpoint.unlink(missing_ok=True)
        root.rmdir()  # noqa: ASYNC240 - Retire only this isolated owned fixture.


@pytest.mark.parametrize("mode", ["call", "login"])
@pytest.mark.parametrize("fault", ["mismatch", "plain-held", "os-error"])
@pytest.mark.parametrize("caller_cancelled", [False, True])
def test_public_call_login_local_context_mismatch_is_not_generic_cleanup_proof(
    pair: tuple[socket.socket, socket.socket],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    fault: str,
    caller_cancelled: bool,
) -> None:
    """Old public APIs and real sockets; account/connection ports are declared DATA."""

    async def exercise() -> None:
        native = client()
        call = bound()
        profile = call.profile if mode == "call" else profiles().profiles[0]
        binding = (
            decode(row())
            if mode == "call"
            else AccountBinding(
                "acc_" + "0" * 26,
                profile.provider,
                profile.cli_uid,
                f"/home/ai/{profile.provider.removesuffix('_cli')}/accounts/acc_{'0' * 26}/home",
                f"login/{profile.provider}.json",
                "a" * 64,
            )
        )
        entered, release = asyncio.Event(), asyncio.Event()
        original = owner.HelperHeldError("DATA plain local failure")

        class Accounts(SyntheticAccounts):
            async def for_call(self, _call: BoundCall) -> AccountBinding:
                return binding

            async def revalidate(
                self,
                _binding: AccountBinding,
                _profile: LaunchProfile,
                *,
                call: BoundCall | None = None,
            ) -> AccountBinding:
                del call
                entered.set()
                await release.wait()
                if fault == "plain-held":
                    raise original
                if fault == "os-error":
                    raise OSError("DATA local read failed")
                return replace(binding, context_sha256="0" * 64)

        async def connect_data(_deadline: int) -> socket.socket:
            return pair[0]

        monkeypatch.setattr(native, "_connect", connect_data)
        accounts = Accounts(binding)
        pending = asyncio.create_task(
            native.start_call(
                call, render_prompt(call, "SYNTHETIC charter DATA"), binding, accounts=accounts
            )
            if mode == "call"
            else native.start_login(profile, binding, accounts=accounts)
        )
        try:
            async with asyncio.timeout(3):
                await entered.wait()
                with pytest.raises(BlockingIOError):
                    pair[1].recv(1)
                if caller_cancelled:
                    pending.cancel()
                    await asyncio.sleep(0)
                release.set()
                if caller_cancelled and fault == "mismatch":
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                elif caller_cancelled:
                    with pytest.raises(owner.HelperHeldError, match="cleanup unconfirmed"):
                        await pending
                elif fault == "os-error":
                    with pytest.raises(OSError, match="DATA"):
                        await pending
                else:
                    expected = (
                        f"account {mode} context changed before send"
                        if fault == "mismatch"
                        else "DATA plain local failure"
                    )
                    with pytest.raises(owner.HelperHeldError, match=expected) as caught:
                        await pending
                    assert caught.value is pending.exception()
                    if fault == "plain-held":
                        assert caught.value is original
                assert await asyncio.get_running_loop().sock_recv(pair[1], 1) == b""
            assert native._held == (fault != "mismatch")
            assert pair[0].fileno() == -1
            assert not native._pending_starts
        finally:
            release.set()
            await asyncio.gather(pending, return_exceptions=True)

    asyncio.run(exercise())


if __name__ == "__main__":
    if sys.argv[1:] != ["--root-no-start"]:
        raise SystemExit("explicit isolated Root no-start selector required")
    asyncio.run(_root_authenticated_local_no_start_case(caller_cancelled=False))
    asyncio.run(_root_authenticated_local_no_start_case(caller_cancelled=True))


@pytest.mark.parametrize("held", [False, True])
def test_lookup_native_wrong_uid_remains_refused_without_touching_physical_debt(held: bool) -> None:
    native = client()
    assert os.getresuid() != (1120, 1120, 1120)
    if held:
        native.hold()
    prior = native._held
    with pytest.raises(owner.HelperHeldError, match="actual attestd UID"):
        asyncio.run(native._lookup_clock(owner.now(native.clock) + 1_000_000_000))
    assert native._held is prior
    assert native._clock_cache is None
    assert native._lookup_results == {}
    assert native._account_results == {}


@pytest.mark.parametrize("size", [1025, 8192, 8193])
def test_lookup_actual_socket_frame_has_its_own_closed_8kib_bound(
    size: int,
    pair: tuple[socket.socket, socket.socket],
) -> None:
    async def run() -> None:
        receiver, sender = pair
        clock = SystemClock()
        payload = b"x" * size
        await asyncio.get_running_loop().sock_sendall(
            sender, len(payload).to_bytes(4, "big") + payload
        )
        sender.shutdown(socket.SHUT_WR)
        if size > 8192:
            with pytest.raises(owner.HelperHeldError, match="lookup metadata bound"):
                await owner._lookup_frame(receiver, owner.now(clock) + 1_000_000_000, clock)
        else:
            assert (
                await owner._lookup_frame(receiver, owner.now(clock) + 1_000_000_000, clock)
                == payload
            )

    asyncio.run(run())


def test_lookup_actual_socket_rejects_trailing_data(
    pair: tuple[socket.socket, socket.socket],
) -> None:
    async def run() -> None:
        receiver, sender = pair
        clock = SystemClock()
        await asyncio.get_running_loop().sock_sendall(sender, b"\x00\x00\x00\x01x!")
        sender.shutdown(socket.SHUT_WR)
        with pytest.raises(owner.HelperHeldError, match="without rights or trailing"):
            await owner._lookup_frame(receiver, owner.now(clock) + 1_000_000_000, clock)

    asyncio.run(run())


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("peer_pid", 2),
        ("peer_uid", 0),
        ("peer_start_ticks", 2),
        ("peer_proc_dev", 9),
        ("peer_proc_ino", 9),
        ("peer_ns_dev", 9),
        ("peer_ns_ino", 9),
        ("boot_id", "22222222-2222-2222-2222-222222222222"),
        ("nonce", "b" * 64),
        ("time_namespace", "kernel-global"),
        ("measured_mono_ns", 12),
        ("peer_pid", True),
    ],
)
def test_lookup_reuses_full_clock_reply_data_guards_without_borrowing_a_cached_proof(
    field: str,
    bad_value: object,
) -> None:
    # Native origin is deliberately absent: this validates raw DATA guard parity only.
    snapshot = owner._LocalSnapshot(
        1,
        1,
        "11111111-1111-1111-1111-111111111111",
        (1, 2),
        (3, 4),
        (5, 6),
        ("time:[7]", "time:[7]", "time:[7]"),
    )
    row: dict[str, object] = {
        "helper_reply": "CLOCK",
        "helper_version": 2,
        "nonce": "a" * 64,
        "peer_pid": 1,
        "peer_uid": 1120,
        "peer_start_ticks": 1,
        "boot_id": snapshot.boot_id,
        "time_namespace": "time:[7]",
        "measured_mono_ns": 10,
        "peer_proc_dev": 3,
        "peer_proc_ino": 4,
        "peer_ns_dev": 5,
        "peer_ns_ino": 6,
    }
    assert owner._clock_reply(owner._encode(row), "a" * 64, snapshot, 9, 11) == row
    row[field] = bad_value
    with pytest.raises(owner.HelperHeldError):
        owner._clock_reply(owner._encode(row), "a" * 64, snapshot, 9, 11)
    native = client()
    assert native._clock_cache is None
    assert native._lookup_results == {}


class _HistoricalLookupData:
    """Declared measurement/auth DATA with real bytes; no native Root approval."""

    def __init__(self, pair: tuple[socket.socket, socket.socket], scenario: str) -> None:
        self.receiver, self.sender = pair
        self.scenario = scenario
        self.native = client()
        self.native.hold()
        self.request = operation(expires_mono_ns=2)
        self.deadline = owner.now(self.native.clock) + 1_000_000_000
        self.stamps: list[int] = []
        self.seen: list[dict[str, object]] = []
        self.peer_reads: list[bytes] = []
        self.current_boot = "22222222-2222-2222-2222-222222222222"
        self.root = root_terminal()
        phases = self.root["phases"]
        assert type(phases) is list
        phases[1]["detector_id"] = "CODEX_LOGIN_STATUS_TEXT_V1"
        self.claim = str(self.root["core_dispatch_claim_sha256"])
        self.native_peer = owner._peer_credentials(self.receiver)

    async def clock_data(self, deadline_ns: int) -> ContextIdentity:
        assert deadline_ns == self.deadline
        stamp = owner.now(self.native.clock)
        second = bool(self.stamps)
        if second and self.scenario == "rollback":
            stamp = self.stamps[0] - 1
        self.stamps.append(stamp)
        boot = (
            "33333333-3333-3333-3333-333333333333"
            if second and self.scenario == "current-boot"
            else self.current_boot
        )
        domain = "time:[789]" if second and self.scenario == "current-domain" else "time:[456]"
        return ContextIdentity(boot, domain, stamp)

    async def connect_data(self, deadline_ns: int) -> socket.socket:
        assert deadline_ns == self.deadline
        assert self.native._held is True
        return self.receiver

    def peer_data(self, connection: socket.socket) -> bytes:
        assert connection is self.receiver
        raw = self.native_peer
        if self.peer_reads:
            pid, uid, gid = owner._UCRED.unpack(raw)
            raw = owner._UCRED.pack(pid + 1, uid, gid)
        self.peer_reads.append(raw)
        return raw

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(self.native, "_lookup_clock", self.clock_data)
        monkeypatch.setattr(self.native, "_lookup_connect", self.connect_data)
        if self.scenario != "native-peer":
            monkeypatch.setattr(owner, "authenticate_root", lambda _connection: None)
        else:
            assert os.geteuid() != 0  # Actual kernel Root rejection stays enabled only here.
        if self.scenario == "peer-change":
            monkeypatch.setattr(owner, "_peer_credentials", self.peer_data)

    async def root_data(self) -> None:
        clock = self.native.clock
        size = int.from_bytes(await owner._read_exact(self.sender, 4, self.deadline, clock), "big")
        body = operation_wire.decode(
            await owner._read_exact(self.sender, size, self.deadline, clock)
        )
        assert set(body) == {"format", "nonce", "request", "core_dispatch_claim_sha256"}
        assert body["format"] == "helper.account-operation.lookup.request.v1"
        assert body["request"] == operation_wire.decode(self.request.bytes())
        assert body["core_dispatch_claim_sha256"] == self.claim
        self.seen.append(body)
        encoded = operation_wire.canonical(
            {
                "format": "helper.account-operation.lookup.reply.v1",
                "nonce": body["nonce"],
                "request_sha256": hashlib.sha256(self.request.bytes()).hexdigest(),
                "core_dispatch_claim_sha256": self.claim,
                "state": "FOUND",
                "root_claim_sha256": self.root["root_claim_sha256"],
                "terminal_sha256": hashlib.sha256(operation_wire.canonical(self.root)).hexdigest(),
                "terminal": self.root,
            }
        )
        await asyncio.get_running_loop().sock_sendall(
            self.sender, len(encoded).to_bytes(4, "big") + encoded
        )
        self.sender.shutdown(socket.SHUT_WR)

    def assert_retained_data(self, result: owner.OwnedRetainedAccountOperationResult) -> None:
        assert result.request is self.request
        assert result.request.boot_id != self.current_boot
        assert result.request.time_namespace != "time:[456]"
        assert result.request.bytes() == self.request.bytes()
        assert result.request.expires_mono_ns == 2
        public = operation_wire.decode(self.native.retained_result_bytes(result))
        assert (
            public["root_terminal_sha256"]
            == hashlib.sha256(operation_wire.canonical(self.root)).hexdigest()
        )

    def assert_custody_only(self) -> None:
        if self.scenario != "native-peer":
            assert len(self.seen) == 1
            assert len(self.stamps) == (1 if self.scenario == "peer-change" else 2)
        else:
            assert self.seen == []
            assert len(self.stamps) == 1
        if self.scenario == "peer-change":
            assert len(self.peer_reads) == 2
        assert self.native._held is True
        assert self.native._clock_cache is None
        assert self.native._account_results == {}


@pytest.mark.parametrize(
    "scenario",
    ["historical", "current-domain", "current-boot", "rollback", "peer-change", "native-peer"],
)
def test_lookup_historical_data_uses_fresh_current_domain_without_reviving_effect_authority(
    scenario: str,
    pair: tuple[socket.socket, socket.socket],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real socket bytes + declared Clock/auth DATA, not actual reboot/Root/CLI proof.

    Only native-peer retains actual SO_PEERCRED Root rejection. Other scenarios explicitly
    substitute measurement/authentication to isolate historical/current relationships.
    """

    async def run() -> None:
        data = _HistoricalLookupData(pair, scenario)
        data.install(monkeypatch)
        root_task = asyncio.create_task(data.root_data())
        result: owner.OwnedRetainedAccountOperationResult | None = None
        try:
            async with asyncio.timeout(3):
                if scenario == "historical":
                    result = await data.native.lookup_account_operation(
                        data.request,
                        data.claim,
                        deadline_ns=data.deadline,
                    )
                    data.assert_retained_data(result)
                else:
                    with pytest.raises(
                        (operation_wire.AccountProtocolError, owner.HelperHeldError)
                    ):
                        await data.native.lookup_account_operation(
                            data.request,
                            data.claim,
                            deadline_ns=data.deadline,
                        )
                if scenario != "native-peer":
                    await root_task
                data.assert_custody_only()
        finally:
            root_task.cancel()
            await asyncio.gather(root_task, return_exceptions=True)
            if result is not None:
                data.native.retire_retained_result(result)
            assert data.native._lookup_results == {}

    asyncio.run(run())


class _LookupDeadlineClockData:
    """Declared Clock/loop timeline; not a native clock, namespace or factory proof."""

    def __init__(self) -> None:
        self.value_ns = 1_000_000_000

    def monotonic_ns(self) -> int:
        return self.value_ns

    def now_utc_ns(self) -> int:
        return 1_800_000_000_000_000_000

    def loop_time(self) -> float:
        return self.value_ns / 1_000_000_000


class _LookupDeadlineViewData:
    """No native view is forged into a proof cache; pending send never reaches a reply."""

    def __init__(self) -> None:
        self.closed = asyncio.Event()

    def snapshot(self) -> owner._LocalSnapshot:
        return owner._LocalSnapshot(
            1,
            1,
            "11111111-1111-1111-1111-111111111111",
            (1, 2),
            (3, 4),
            (5, 6),
            ("time:[7]", "time:[7]", "time:[7]"),
        )

    def close(self) -> None:
        self.closed.set()


def _assert_clock_metadata_never_approved(native: owner.HelperClient) -> None:
    assert native._held is True
    assert native._clock_cache is None
    assert native._clock_view is None
    assert native._lookup_results == {}
    assert native._account_results == {}


def _fill_actual_send_buffer(receiver: socket.socket) -> None:
    receiver.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    while True:
        try:
            receiver.send(b"x" * 4096)
        except BlockingIOError:
            break
    with pytest.raises(BlockingIOError):
        receiver.send(b"x")


def test_lookup_clock_spent_connect_keeps_original_timer_during_real_blocked_socket_send(
    pair: tuple[socket.socket, socket.socket],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real full socket + real asyncio timeout under declared loop/Clock DATA, UNRUN.

    No wall-speed bound or actual native clock/Root approval is inferred. The real timer's
    deadline must equal original expiry after the connect barrier consumes its interval.
    """

    async def run() -> None:
        receiver, _sender = pair
        _fill_actual_send_buffer(receiver)
        clock, view = _LookupDeadlineClockData(), _LookupDeadlineViewData()
        native = owner.HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        native.hold()
        deadline = clock.monotonic_ns() + 100_000_000
        loop = asyncio.get_running_loop()
        real_time, real_sendall, real_timeout = loop.time, loop.sock_sendall, asyncio.timeout
        timers: list[asyncio.Timeout] = []
        entered = asyncio.Event()

        async def spent_connect(deadline_ns: int) -> socket.socket:
            assert deadline_ns == deadline
            clock.value_ns += 80_000_000
            return receiver

        async def actual_stalled_send(connection: socket.socket, data: bytes) -> None:
            assert connection is receiver
            assert int.from_bytes(data[:4], "big") == len(data) - 4
            entered.set()
            await real_sendall(connection, data)
            raise AssertionError("full native socket unexpectedly completed CLOCK send")

        def real_timer(delay: float | None) -> asyncio.Timeout:
            timer = real_timeout(delay)
            timers.append(timer)
            return timer

        monkeypatch.setattr(owner, "_LocalClockView", lambda: view)
        monkeypatch.setattr(owner, "authenticate_root", lambda _connection: None)
        monkeypatch.setattr(native, "_lookup_connect", spent_connect)
        monkeypatch.setattr(loop, "time", clock.loop_time)
        monkeypatch.setattr(loop, "sock_sendall", actual_stalled_send)
        monkeypatch.setattr(asyncio, "timeout", real_timer)
        task = asyncio.create_task(native._lookup_clock(deadline))
        try:
            await entered.wait()
            assert not task.done()
            assert len(timers) == 1
            assert timers[0].when() == pytest.approx(deadline / 1_000_000_000)
            clock.value_ns = deadline + 1
            await view.closed.wait()
            with pytest.raises(TimeoutError):
                await task
            assert receiver.fileno() == -1
            _assert_clock_metadata_never_approved(native)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            monkeypatch.setattr(loop, "time", real_time)

    asyncio.run(run())


@pytest.mark.parametrize("after_connect", [1_100_000_001, 999_999_999])
def test_lookup_clock_refuses_expired_or_rolled_back_connect_before_request_write(
    after_connect: int,
    pair: tuple[socket.socket, socket.socket],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        receiver, _sender = pair
        clock, view = _LookupDeadlineClockData(), _LookupDeadlineViewData()
        native = owner.HelperClient(clock, frame_timeout_ms=1000, cleanup_timeout_ms=1000)
        native.hold()
        deadline = clock.monotonic_ns() + 100_000_000
        writes: list[bytes] = []

        async def stale_connect(deadline_ns: int) -> socket.socket:
            assert deadline_ns == deadline
            clock.value_ns = after_connect
            return receiver

        async def forbidden_write(connection: socket.socket, data: bytes) -> None:
            assert connection is receiver
            writes.append(data)
            raise AssertionError("expired or rolled-back metadata request was written")

        monkeypatch.setattr(owner, "_LocalClockView", lambda: view)
        monkeypatch.setattr(owner, "authenticate_root", lambda _connection: None)
        monkeypatch.setattr(native, "_lookup_connect", stale_connect)
        monkeypatch.setattr(asyncio.get_running_loop(), "sock_sendall", forbidden_write)
        with pytest.raises(operation_wire.AccountProtocolError):
            await native._lookup_clock(deadline)
        assert writes == []
        assert view.closed.is_set()
        assert receiver.fileno() == -1
        _assert_clock_metadata_never_approved(native)

    asyncio.run(run())


@pytest.mark.parametrize("purpose", ["LOGOUT", "REMOVE"])
@pytest.mark.parametrize("timing", ["before-ready", "after-ready"])
def test_claimed_not_started_ready_dispatch_data_never_mints_native_custody(
    purpose: str, timing: str
) -> None:
    """Actual ready dispatch with DATA bytes; no fake peer/Clock/factory approval."""

    async def exercise() -> None:
        request = operation(purpose=purpose)
        value = {
            **root_terminal(),
            "purpose": purpose,
            "disposition": "UNKNOWN",
            "effect": "UNKNOWN",
            "cleanup": "NOT_STARTED",
            "reason": "EFFECT_UNKNOWN",
            "phases": [],
            "home_outcome": "UNCHANGED" if purpose == "LOGOUT" else "UNKNOWN",
        }
        ready = {
            "format": "helper.account-operation.ready.v1",
            "operation_id": request.operation_id,
            "start_nonce": request.start_nonce,
        }

        class DispatchData:
            _first: bytes | None = None
            _claim_hash = "4" * 64

            def __init__(self) -> None:
                self.request = request

            async def _body(self) -> bytes:
                return operation_wire.canonical(value if timing == "before-ready" else ready)

        data = DispatchData()
        if timing == "before-ready":
            with pytest.raises(operation_wire.AccountProtocolError):
                await owner.AccountOperationSession.ready(
                    cast("owner.AccountOperationSession", data)
                )
            assert data._first is None
        else:
            await owner.AccountOperationSession.ready(cast("owner.AccountOperationSession", data))
            assert data._first is None
            # _terminal calls this same strict decoder only after the ready stage.
            assert (
                operation_wire.terminal(operation_wire.canonical(value), request, "4" * 64) == value
            )
        public = {
            **value,
            "format": "brain.account-operation.result.v1",
            "root_terminal_sha256": "8" * 64,
        }
        forged = owner.OwnedAccountOperationResult(
            request.provider_id, operation_wire.canonical(public)
        )
        with pytest.raises(owner.HelperHeldError, match="actual account operation result owner"):
            client().account_result_bytes(forged)

    asyncio.run(exercise())
