"""Actual Linux endpoint/UID-negative mechanics DATA, never1002/1003 acceptance.

No test supplies a fake authenticated flag, peer UID, process getter or custody
method to enter production admission. Positive operator deployment needs real
portal1002/deploy1003 and the future IMAGE/SSH composition.
"""

from __future__ import annotations

import asyncio
import os
import socket
import sys
from typing import TYPE_CHECKING

import pytest

from tests.unit.dash import test_devices as original
from trader_dash import pairing
from trader_dash.devices import DeviceCustody
from trader_domain.clock import ManualClock, NS_PER_MS
from trader_domain.portal_pairing_wire import PairingWireError, PairRequest, encode_request

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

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
    endpoint: pairing._Endpoint, kind: str,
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
        first.setblocking(False)
        second.setblocking(False)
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


def test_production_start_rejects_actual_wrong_identity_before_endpoint_effect(tmp_path: Path) -> None:
    async def run() -> None:
        if os.getresuid() == (pairing.PORTAL_UID,) * 3 and os.getresgid() == (pairing.PORTAL_UID,) * 3:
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
