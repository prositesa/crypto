"""Real Unix path/FD and factory owners; expected role/group/boot leaves are DATA.

No UID/stat is faked. Protected Root mount, actual native1001/1120 group/peer and
cross-container/P0 acceptance remain required; existing paths are never adopted.
"""

from __future__ import annotations

import asyncio
import errno
import os
import socket
import stat
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Native short owned temp directory.
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Full explicit fixture closure.
from tests.unit.service.test_brain_account_production import _factory_inputs, _released
from tests.unit.service.test_brain_account_status import rig
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414 -- Includes actual status category with declared DATA ownership profile.
from tests.unit.service.test_brain_installation_factory import Log
from trader.sys.service import brain
from trader.sys.service import brain_status_listener as owner
from trader.sys.service import brain_status_rpc as rpc

if TYPE_CHECKING:
    from pathlib import Path


def role_data(patch: pytest.MonkeyPatch) -> None:
    patch.setattr(owner, "_group", os.getegid)  # Native group acceptance stays unproved.
    patch.setattr(rpc, "_CORE_UID", os.geteuid())  # Expected-role DATA only.


def test_created_socket_has_real_mode_and_owned_inode_removed_on_close(
    tmp_path: Path,
    status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    role_data(monkeypatch)
    with rig(tmp_path, status_files) as value:
        target = owner.BrainStatusListener(  # guard-ok: socket framing deadline
            value.runtime, value.publisher, timeout_ms=500
        )
        path = status_files / "status" / "status-current.sock"

        async def run() -> None:
            await target.start()
            info = path.lstat()
            assert stat.S_ISSOCK(info.st_mode)
            assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_nlink) == (
                os.geteuid(),
                os.getegid(),
                0o660,
                1,
            )
            assert target._socket is not None
            assert target._socket.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
            await target.close()
            assert target._socket.fileno() == -1
            assert not path.exists()
            assert target._directory is not None
            with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]") as closed:
                os.fstat(target._directory.fd)
            assert closed.value.errno == errno.EBADF
            await target.close()

        asyncio.run(run())


@pytest.mark.parametrize("kind", ["regular", "symlink", "live-socket"])
def test_any_preexisting_path_is_preserved_and_refused(
    tmp_path: Path,
    status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    role_data(monkeypatch)
    path = status_files / "status" / "status-current.sock"
    with (
        rig(tmp_path, status_files) as value,
        socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as live,
    ):
        if kind == "regular":
            path.write_bytes(b"FOREIGN-DATA")
        elif kind == "symlink":
            path.symlink_to(status_files / "never-follow")
        else:
            live.bind(str(path))
            live.listen(1)
        before = path.lstat()
        target = owner.BrainStatusListener(  # guard-ok: socket framing deadline
            value.runtime, value.publisher, timeout_ms=500
        )

        async def run() -> None:
            with pytest.raises((OSError, RuntimeError)):
                await target.start()
            after = path.lstat()
            assert (after.st_dev, after.st_ino, after.st_mode) == (
                before.st_dev,
                before.st_ino,
                before.st_mode,
            )
            assert target._socket is not None
            assert target._socket.fileno() == -1

        asyncio.run(run())
        if kind == "regular":
            assert path.read_bytes() == b"FOREIGN-DATA"


def test_partial_start_after_bind_rolls_back_only_own_socket(
    tmp_path: Path,
    status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    role_data(monkeypatch)
    path = status_files / "status" / "status-current.sock"
    with rig(tmp_path, status_files) as value:
        target = owner.BrainStatusListener(  # guard-ok: socket framing deadline
            value.runtime, value.publisher, timeout_ms=500
        )
        native = rpc.StatusCurrentRpc.start

        async def cut(self: rpc.StatusCurrentRpc, peer: socket.socket) -> None:
            await native(self, peer)
            raise RuntimeError("test-only-start-cut")

        monkeypatch.setattr(rpc.StatusCurrentRpc, "start", cut)

        async def run() -> None:
            with pytest.raises(RuntimeError, match="test-only-start-cut"):
                await target.start()
            assert not path.exists()
            assert target._socket is not None
            assert target._socket.fileno() == -1
            assert target.rpc._acceptor is not None
            assert target.rpc._acceptor.done()

        asyncio.run(run())


@pytest.mark.parametrize("swap", [False, True])
def test_real_production_factory_same_owner_order_and_all_owners_released_even_on_swap(
    tmp_path: Path,
    status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    swap: bool,
) -> None:
    role_data(monkeypatch)
    settings, clock, _measurements = _factory_inputs(tmp_path, monkeypatch)
    service = brain.production_brain(settings, clock, Log())
    target = service._status_listener
    assert type(target) is owner.BrainStatusListener
    assert target.runtime is service.runtime
    assert target.publisher is service.runtime._status_contexts
    assert service.admin is not None
    assert service.admin._contexts is target.publisher
    assert target.producer._runtime is service.runtime
    assert target.rpc._producer is target.producer
    path = status_files / "status" / "status-current.sock"
    original_start, original_close = service.runtime.start, service.runtime.close
    order: list[str] = []
    retained: list[RuntimeError] = []

    async def start() -> None:
        assert path.is_socket()
        order.append("listener-before-runtime")
        await original_start()

    async def close() -> None:
        assert target._socket is not None
        assert target._socket.fileno() == -1
        order.append("listener-before-runtime-close")
        await original_close()

    monkeypatch.setattr(service.runtime, "start", start)
    monkeypatch.setattr(service.runtime, "close", close)

    async def run() -> None:
        await service.start()
        if swap:
            path.unlink()
            path.write_bytes(b"FOREIGN-REPLACEMENT")
            with pytest.raises(
                RuntimeError, match="STATUS_CURRENT_LISTENER_UNAVAILABLE"
            ) as refused:
                await service.close()
            retained.append(refused.value)
            assert path.read_bytes() == b"FOREIGN-REPLACEMENT"
        else:
            await service.close()
            assert not path.exists()
        assert order == ["listener-before-runtime", "listener-before-runtime-close"]

    try:
        asyncio.run(run())
    finally:
        if not retained:
            asyncio.run(service.close())
        else:
            with pytest.raises(
                RuntimeError, match="STATUS_CURRENT_LISTENER_UNAVAILABLE"
            ) as repeated:
                asyncio.run(service.close())
            assert repeated.value is retained[0]
    _released(settings, clock)
