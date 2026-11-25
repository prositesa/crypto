"""Actual Linux endpoint/UID-negative mechanics DATA, never1002/1003 acceptance.

No test supplies a fake authenticated flag, peer UID, process getter or custody
method to enter production admission. Positive operator deployment needs real
portal1002/deploy1003 and the future IMAGE/SSH composition.
"""

from __future__ import annotations

import asyncio
import errno
import os
import socket
import struct
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_devices as original
from trader_dash import pairing
from trader_dash.devices import DeviceCustody
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.portal_pairing_wire import PairingWireError, PairRequest, encode_request

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import FrameType

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="native Linux mechanics DATA")


@pytest.fixture
def endpoint(tmp_path: Path) -> Iterator[pairing._Endpoint]:
    parent = tmp_path / "operator-endpoint-DATA"
    parent.mkdir(mode=pairing.DIRECTORY_MODE)
    parent.chmod(pairing.DIRECTORY_MODE)
    owned = pairing._Endpoint(parent / "pair.sock", os.geteuid(), os.getegid())
    try:
        yield owned
    finally:
        owned.close()


def test_owned_endpoint_tracks_distinct_kernel_and_path_identities_and_retires(
    endpoint: pairing._Endpoint,
) -> None:
    endpoint.open()
    endpoint.check()
    assert endpoint.listener is not None
    assert endpoint.listener_identity is not None
    assert endpoint.path_identity is not None
    assert endpoint.listener_identity[:2] != endpoint.path_identity[:2]
    assert endpoint.path.stat().st_mode & 0o777 == pairing.SOCKET_MODE
    endpoint.close()
    assert not endpoint.path.exists()
    assert endpoint.parent_fd is None
    assert endpoint.listener is None


@pytest.mark.parametrize("kind", ["file", "symlink", "socket"])
def test_existing_endpoint_is_never_adopted_or_unlinked(
    endpoint: pairing._Endpoint,
    kind: str,
) -> None:
    foreign: socket.socket | None = None
    if kind == "file":
        endpoint.path.write_bytes(b"FOREIGN_DATA")
    elif kind == "symlink":
        target = endpoint.path.with_name("retained-DATA")
        target.write_bytes(b"FOREIGN_DATA")
        endpoint.path.symlink_to(target)
    else:
        foreign = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        foreign.bind(str(endpoint.path))
        foreign.listen(1)
    before = endpoint.path.lstat()
    try:
        with pytest.raises(pairing.PairingHeldError):
            endpoint.open()
        endpoint.close()
        after = endpoint.path.lstat()
        assert (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino)
    finally:
        if foreign is not None:
            foreign.close()
        endpoint.path.unlink()


def test_real_non_deploy_kernel_peer_is_refused() -> None:
    if os.geteuid() == pairing.DEPLOY_UID:
        pytest.skip("requires an actually non-deploy kernel peer, no UID spoof")
    first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        with pytest.raises(pairing.PairingHeldError):
            pairing._peer_identity(first)
        assert first.fileno() >= 0
    finally:
        first.close()
        second.close()


@pytest.mark.parametrize("ending", ["exact", "extra", "missing_eof", "truncated"])
def test_one_original_frame_requires_eof_with_bounded_socket_io(ending: str) -> None:
    async def run() -> None:
        first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        first.setblocking(False)  # noqa: FBT003 -- Native socketpair mechanics.
        second.setblocking(False)  # noqa: FBT003 -- Native socketpair mechanics.
        frame = encode_request(PairRequest(v=1, verb="pair"))
        try:
            body = frame[:-1] if ending == "truncated" else frame
            await asyncio.get_running_loop().sock_sendall(second, body)
            if ending == "extra":
                await asyncio.get_running_loop().sock_sendall(second, b"x")
            if ending != "missing_eof":
                second.shutdown(socket.SHUT_WR)
            if ending == "exact":
                async with asyncio.timeout(1):
                    assert await pairing._frame(first) == frame
            else:
                expected = TimeoutError if ending == "missing_eof" else PairingWireError
                with pytest.raises(expected):
                    async with asyncio.timeout(0.05):
                        await pairing._frame(first)
        finally:
            first.close()
            second.close()

    asyncio.run(run())


def _custody(tmp_path: Path) -> DeviceCustody:
    root = tmp_path / "custody-DATA"
    root.mkdir(mode=original.PRIVATE_DIRECTORY)
    root.chmod(original.PRIVATE_DIRECTORY)
    clock = ManualClock(original.START_MS * NS_PER_MS)
    return DeviceCustody.create_owned(root, clock, random_bytes=original.RandomData())


def test_production_start_rejects_actual_wrong_identity_before_endpoint_effect(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        if (
            os.getresuid() == (pairing.PORTAL_UID,) * 3
            and os.getresgid() == (pairing.PORTAL_UID,) * 3
        ):
            pytest.skip("actual production identity needs separate native positive qualification")
        with _custody(tmp_path) as custody:
            before = original._dc_files(tmp_path / "custody-DATA")
            server = pairing.PortalPairingServer(custody)
            with pytest.raises(pairing.PairingHeldError):
                await server.start()
            await server.close()
            assert original._dc_files(tmp_path / "custody-DATA") == before
            assert server._acceptor is None
            assert server._endpoint.parent_fd is None

    asyncio.run(run())


def test_actual_failed_worker_is_retained_and_rethrown_at_owned_shutdown(tmp_path: Path) -> None:
    async def run() -> None:
        with _custody(tmp_path) as custody:
            server = pairing.PortalPairingServer(custody)
            error = RuntimeError("ORIGINAL_WORKER_FAILURE_DATA")

            async def fail() -> None:
                raise error

            task = asyncio.create_task(fail())
            task.add_done_callback(server._done)
            with pytest.raises(RuntimeError) as observed:
                await task
            assert observed.value is error
            with pytest.raises(RuntimeError) as waiting:
                await server.wait()
            assert waiting.value is error
            with pytest.raises(RuntimeError) as closing:
                await server.close()
            assert closing.value is error
            assert server._closed
            assert server._endpoint.listener is None

    asyncio.run(run())


def test_replaced_endpoint_refuses_and_foreign_path_survives_close(
    endpoint: pairing._Endpoint,
) -> None:
    endpoint.open()
    listener = endpoint.listener
    assert listener is not None
    retained = endpoint.path.with_name("original-retained-DATA.sock")
    endpoint.path.rename(retained)
    endpoint.path.write_bytes(b"FOREIGN_ENTRY_DATA")
    try:
        with pytest.raises(pairing.PairingHeldError):
            endpoint.check()
        with pytest.raises(pairing.PairingHeldError):
            endpoint.close()
        observed = (endpoint.path.read_bytes(), listener.fileno(), endpoint.parent_fd)
    finally:
        endpoint.path.unlink()
        retained.unlink()
    healthy = pairing._Endpoint(endpoint.path, os.geteuid(), os.getegid())
    try:
        healthy.open()
        healthy.check()
    finally:
        healthy.close()
    assert observed == (b"FOREIGN_ENTRY_DATA", -1, None)


def test_reused_listener_descriptor_is_never_closed_as_owned(
    endpoint: pairing._Endpoint,
) -> None:
    endpoint.open()
    listener = endpoint.listener
    assert listener is not None
    original_descriptor = listener.fileno()
    foreign = endpoint.path.with_name("foreign-descriptor-DATA")
    foreign.write_bytes(b"FOREIGN_DESCRIPTOR_DATA")
    descriptor = os.open(foreign, os.O_RDONLY)
    try:
        os.dup2(descriptor, original_descriptor)
        before = os.fstat(original_descriptor)
        with pytest.raises(pairing.PairingHeldError):
            endpoint.close()
        after = os.fstat(original_descriptor)
        assert (after.st_dev, after.st_ino) == (before.st_dev, before.st_ino)
        assert os.read(original_descriptor, 64) == b"FOREIGN_DESCRIPTOR_DATA"
        assert listener.fileno() == -1
        assert not endpoint.path.exists()
    finally:
        os.close(original_descriptor)
        os.close(descriptor)
        foreign.unlink()


@pytest.mark.parametrize("worker_first", [False, True])
def test_unknown_endpoint_cleanup_failure_preserves_the_actual_original_primary(
    tmp_path: Path,
    worker_first: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        with _custody(tmp_path) as custody:
            server = pairing.PortalPairingServer(custody)
            original_error = RuntimeError("ORIGINAL_WORKER_DATA")
            cleanup_error = RuntimeError("ORIGINAL_CLEANUP_DATA")
            if worker_first:

                async def fail() -> None:
                    raise original_error

                task = asyncio.create_task(fail())
                task.add_done_callback(server._done)
                with pytest.raises(RuntimeError):
                    await task

            def cleanup() -> None:
                raise cleanup_error

            with monkeypatch.context() as changed:
                changed.setattr(server._original_endpoint, "close", cleanup)
                with pytest.raises(RuntimeError) as observed:
                    await server.close()
            expected = original_error if worker_first else cleanup_error
            assert observed.value is expected
            assert server._closed
            assert server._close_task is not None
            assert server._close_task.done()
            if worker_first:
                assert "PAIRING_ENDPOINT_CLEANUP_HELD" in getattr(original_error, "__notes__", ())

    asyncio.run(run())


def test_changed_parent_metadata_holds_but_retires_the_original_directory_fd(
    endpoint: pairing._Endpoint,
) -> None:
    endpoint.open()
    descriptor = endpoint.parent_fd
    listener = endpoint.listener
    assert descriptor is not None
    assert listener is not None
    original_directory = os.fstat(descriptor)
    endpoint.path.parent.chmod(0o700)
    try:
        with pytest.raises(pairing.PairingHeldError):
            endpoint.close()
        try:
            current = os.fstat(descriptor)
        except OSError as error:
            original_retired = error.errno == errno.EBADF
        else:
            # A separately reused descriptor number is not the original owner.
            original_retired = (current.st_dev, current.st_ino) != (
                original_directory.st_dev,
                original_directory.st_ino,
            )
        observed = (listener.fileno(), endpoint.parent_fd, original_retired)
    finally:
        endpoint.path.parent.chmod(pairing.DIRECTORY_MODE)
        endpoint.path.unlink()
    healthy = pairing._Endpoint(endpoint.path, os.geteuid(), os.getegid())
    try:
        healthy.open()
        healthy.check()
    finally:
        healthy.close()
    assert observed == (-1, None, True)


def _resource_only_worker(
    server: pairing.PortalPairingServer,
    peer: socket.socket,
) -> asyncio.Task[None]:
    """Actual resource ownership only; no native admission/UID predicate is bypassed.

    The peer stamp is the real ordinary-uid kernel value. Neither start/admit
    nor the production binding/currentness gate runs in these two controls.
    """
    identity = pairing._socket_identity(peer)
    raw = peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    pid, uid, gid = struct.unpack("3i", raw)
    server._clients[peer] = identity
    task = asyncio.create_task(
        server._serve(peer, (pid, uid, gid), asyncio.get_running_loop().time() + 1)
    )
    server._tasks.add(task)
    task.add_done_callback(server._done)
    return task


def _resource_only_endpoint(
    server: pairing.PortalPairingServer,
    endpoint: pairing._Endpoint,
) -> socket.socket:
    endpoint.open()
    listener = endpoint.listener
    assert listener is not None
    server._endpoint = server._original_endpoint = endpoint
    assert not server._started
    return listener


def test_original_worker_cancelled_before_entry_retires_owned_peer_during_close(
    tmp_path: Path,
    endpoint: pairing._Endpoint,
) -> None:
    async def run() -> None:
        with _custody(tmp_path) as custody:
            server = pairing.PortalPairingServer(custody)
            listener = _resource_only_endpoint(server, endpoint)
            first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            before = original._dc_files(tmp_path / "custody-DATA")
            task = _resource_only_worker(server, first)
            # No await between actual Task creation and its cancellation. Its
            # original coroutine has no chance to install its body/finally.
            task.cancel()
            try:
                with pytest.raises(asyncio.CancelledError):
                    await task
                await server.close()
                observed = (len(server._clients), first.fileno())
                retired = (
                    task.cancelled(),
                    not server._tasks,
                    listener.fileno(),
                    endpoint.parent_fd,
                    endpoint.path.exists(),
                    server._closed,
                )
                after = original._dc_files(tmp_path / "custody-DATA")
            finally:
                # Preserve the pre-repair leak oracle while retiring actual
                # fixture FDs before asserting it; never rely on GC cleanup.
                first.close()
                second.close()
            assert before == after
            assert retired == (True, True, -1, None, False, True)
            assert not server._started
            assert observed == (0, -1)

    asyncio.run(run())


async def _notification_snapshot(
    server: pairing.PortalPairingServer,
    primary: RuntimeError,
    callback_errors: list[object],
) -> tuple[bool, bool, bool, int]:
    observed: RuntimeError | None = None
    try:
        async with asyncio.timeout(0.1):
            await server.wait()
    except TimeoutError:
        pass
    except RuntimeError as error:
        observed = error
    await asyncio.sleep(0)
    acceptor = server._acceptor
    return (
        observed is primary,
        server._stopped.is_set(),
        acceptor is not None and acceptor.done(),
        len(callback_errors),
    )


async def _original_failed_worker_window(
    server: pairing.PortalPairingServer,
    first: socket.socket,
    listener: socket.socket,
    primary: RuntimeError,
    secondary: RuntimeError,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[tuple[bool, bool, bool, int], tuple[int, ...], tuple[str, ...]]:
    loop = asyncio.get_running_loop()
    callback_errors: list[object] = []
    native_closed: list[int] = []
    original_calls: list[str] = []
    original_close = pairing._close_socket
    original_code = pairing._frame.__code__
    previous_profile = sys.getprofile()
    previous_handler = loop.get_exception_handler()

    def capture(_loop: asyncio.AbstractEventLoop, context: dict[str, object]) -> None:
        callback_errors.append(context.get("exception"))

    def close_then_fail(peer: socket.socket, identity: tuple[int, ...]) -> None:
        original_close(peer, identity)
        if peer is listener:
            native_closed.append(listener.fileno())
            raise secondary

    def observe(frame: FrameType, event: str, _argument: object) -> None:
        if (
            event == "call"
            and frame.f_code is original_code
            and frame.f_locals.get("peer") is first
        ):
            original_calls.append("ORIGINAL_FRAME_DATA")
            raise primary

    loop.set_exception_handler(capture)
    try:
        with monkeypatch.context() as changed:
            changed.setattr(pairing, "_close_socket", close_then_fail)
            sys.setprofile(observe)
            try:
                task = _resource_only_worker(server, first)
                with pytest.raises(RuntimeError) as failed:
                    await task
            finally:
                sys.setprofile(previous_profile)
            assert failed.value is primary
            snapshot = await _notification_snapshot(server, primary, callback_errors)
    finally:
        sys.setprofile(previous_profile)
        loop.set_exception_handler(previous_handler)
    assert sys.getprofile() is previous_profile
    assert loop.get_exception_handler() is previous_handler
    # Only fixed DATA identities are retained; no callback context/repr is logged.
    assert all(error is secondary for error in callback_errors)
    return snapshot, tuple(native_closed), tuple(original_calls)


def test_done_listener_secondary_failure_notifies_original_primary_before_cleanup(
    tmp_path: Path,
    endpoint: pairing._Endpoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        with _custody(tmp_path) as custody:
            server = pairing.PortalPairingServer(custody)
            listener = _resource_only_endpoint(server, endpoint)
            first, second = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
            before = original._dc_files(tmp_path / "custody-DATA")
            primary = RuntimeError("ORIGINAL_WORKER_FAILURE_DATA")
            secondary = RuntimeError("ORIGINAL_LISTENER_CLEANUP_FAILURE_DATA")
            server._acceptor = asyncio.create_task(server._accept())
            server._acceptor.add_done_callback(server._done)
            await asyncio.sleep(0)  # Actual original acceptor waits on its real listener.
            acceptor = server._acceptor
            try:
                snapshot, native_closed, original_calls = await _original_failed_worker_window(
                    server,
                    first,
                    listener,
                    primary,
                    secondary,
                    monkeypatch,
                )
                # The helper/fault injection is restored before native original
                # shutdown. Cleanup/accounting precedes the captured gap oracle.
                with pytest.raises(RuntimeError) as closing:
                    await server.close()
                retired = (
                    listener.fileno(),
                    first.fileno(),
                    endpoint.parent_fd,
                    endpoint.path.exists(),
                    len(server._clients),
                    bool(server._tasks),
                )
                after = original._dc_files(tmp_path / "custody-DATA")
            finally:
                first.close()
                second.close()
                if not server._closed:
                    with pytest.raises(RuntimeError):
                        await server.close()
            assert closing.value is primary
            assert acceptor.done()
            assert before == after
            assert retired == (-1, -1, None, False, 0, False)
            assert native_closed == (-1,)
            assert original_calls == ("ORIGINAL_FRAME_DATA",)
            assert not server._started
            assert snapshot == (True, True, True, 0)
            assert "PAIRING_LISTENER_CLEANUP_HELD" in getattr(primary, "__notes__", ())

    asyncio.run(run())


def test_endpoint_listener_unknown_failure_preserves_primary_and_retires_original_parent(
    tmp_path: Path,
    endpoint: pairing._Endpoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _custody(tmp_path):
        before = original._dc_files(tmp_path / "custody-DATA")
        endpoint.open()
        endpoint.check()
        listener = endpoint.listener
        descriptor = endpoint.parent_fd
        assert listener is not None
        assert descriptor is not None
        identity = os.fstat(descriptor)
        assert endpoint.parent_identity is not None
        assert (identity.st_dev, identity.st_ino) == endpoint.parent_identity[:2]
        primary = RuntimeError("ORIGINAL_ENDPOINT_LISTENER_FAILURE_DATA")
        native_close = pairing._close_socket
        native_closed: list[int] = []

        def close_then_fail(peer: socket.socket, expected: tuple[int, ...]) -> None:
            native_close(peer, expected)
            if peer is listener:
                native_closed.append(peer.fileno())
                raise primary

        try:
            with monkeypatch.context() as changed:
                changed.setattr(pairing, "_close_socket", close_then_fail)
                with pytest.raises(RuntimeError) as refused:
                    endpoint.close()
            try:
                os.fstat(descriptor)
            except OSError as error:
                descriptor_closed = error.errno == errno.EBADF
            else:
                descriptor_closed = False
            observed = (endpoint.parent_fd, descriptor_closed)
            retired = (listener.fileno(), endpoint.listener, endpoint.path.exists())
            after = original._dc_files(tmp_path / "custody-DATA")
        finally:
            # Capture the original parent debt first, then retire the ordinary
            # fixture through the restored real endpoint method before oracles.
            endpoint.close()
        assert refused.value is primary
        assert native_closed == [-1]
        assert before == after
        assert retired == (-1, None, False)
        assert endpoint.parent_fd is None
        with pytest.raises(OSError, match="Bad file descriptor") as original_closed:
            os.fstat(descriptor)
        assert original_closed.value.errno == errno.EBADF
        assert observed == (None, True)
