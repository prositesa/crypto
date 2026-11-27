"""Native path/probe/lock/SIGKILL DATA; actual Core1001/brainrun/target proof remains open."""

from __future__ import annotations

import asyncio
import errno
import os
import select
import signal
import socket
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.service.test_brain_account_status import rig
from tests.unit.service.test_brain_status_listener import files as files  # noqa: PLC0414
from tests.unit.service.test_brain_status_listener import role_data
from tests.unit.service.test_brain_status_listener import status_files as status_files  # noqa: PLC0414
from tests.unit.service.test_brain_status_listener import tmp_path as tmp_path  # noqa: PLC0414
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service import brain_status_listener as owner
from trader.sys.service import brain_status_rpc as rpc

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.unit.service.test_brain_account_status import Rig
    from trader.sys.service import brain_account_context as context


def _fds() -> dict[int, tuple[int, int, int]]:
    opened: dict[int, tuple[int, int, int]] = {}
    for entry in Path("/proc/self/fd").iterdir():
        try:
            info = os.fstat(int(entry.name))
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
            continue  # The descriptor used by listdir itself is already closed.
        opened[int(entry.name)] = info.st_dev, info.st_ino, info.st_mode
    return opened


@pytest.fixture
def native_case(
    tmp_path: Path, status_files: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Rig, Path]]:
    role_data(monkeypatch)  # Expected role/group DATA only; native metadata/probe untouched.
    before = _fds()
    with rig(tmp_path, status_files) as value:
        yield value, status_files / "status" / "status-current.sock"
    assert _fds() == before


def _target(value: Rig) -> owner.BrainStatusListener:
    return owner.BrainStatusListener(  # guard-ok: socket framing deadline
        value.runtime, value.publisher, timeout_ms=500
    )


def _stale(path: Path) -> None:
    with socket.socket(socket.AF_UNIX) as old:
        old.bind(str(path))
        path.chmod(0o660)
        old.listen(1)


def test_live_legacy_socket_is_probed_and_preserved(native_case: tuple[Rig, Path]) -> None:
    value, path = native_case
    with socket.socket(socket.AF_UNIX) as live:
        live.bind(str(path))
        path.chmod(0o660)
        live.listen(1)
        live.settimeout(2)
        before = path.lstat()

        async def run() -> None:
            with pytest.raises(RuntimeRefusedError):
                await _target(value).start()

        asyncio.run(run())
        accepted, _ = live.accept()  # Proves a real successful probe, not metadata-only refusal.
        accepted.close()
        assert owner._stamp(path.lstat()) == owner._stamp(before)
        assert live.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1


@pytest.mark.parametrize("kind", ["mode", "hardlink", "symlink", "regular"])
def test_unsafe_native_entries_are_preserved(native_case: tuple[Rig, Path], kind: str) -> None:
    value, path = native_case
    if kind in {"mode", "hardlink"}:
        _stale(path)
        if kind == "mode":
            path.chmod(0o666)
        else:
            os.link(path, path.with_suffix(".alias"))
    elif kind == "symlink":
        path.symlink_to(path.with_suffix(".missing"))
    else:
        path.write_bytes(b"FOREIGN-DATA")
    before = path.lstat()

    async def run() -> None:
        with pytest.raises(RuntimeRefusedError):
            await _target(value).start()

    asyncio.run(run())
    assert owner._stamp(path.lstat()) == owner._stamp(before)
    if kind == "regular":
        assert path.read_bytes() == b"FOREIGN-DATA"


def test_replacement_after_real_refused_probe_is_not_deleted(
    native_case: tuple[Rig, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value, path = native_case
    _stale(path)
    native = owner._refused
    replacement: list[os.stat_result] = []

    def race(directory: context._Directories) -> None:
        native(directory)  # Actual connect_ex must prove ECONNREFUSED first.
        path.unlink()
        path.write_bytes(b"NEWER-DATA")
        replacement.append(path.lstat())

    monkeypatch.setattr(owner, "_refused", race)

    async def run() -> None:
        with pytest.raises(RuntimeRefusedError):
            await _target(value).start()

    asyncio.run(run())
    assert len(replacement) == 1
    assert owner._stamp(path.lstat()) == owner._stamp(replacement[0])
    assert path.read_bytes() == b"NEWER-DATA"


_CHILD = r"""
import fcntl
import os
import signal
import socket
import sys

fd = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
s = socket.socket(socket.AF_UNIX)
s.bind(sys.argv[1] + "/status-current.sock")
os.chmod(sys.argv[1] + "/status-current.sock", 0o660)
s.listen(1)
os.write(1, b"ready\n")
signal.pause()
"""


def test_actual_sigkill_releases_lifetime_lock_then_stale_socket_recovers(
    native_case: tuple[Rig, Path],
) -> None:
    value, path = native_case
    # Raw predecessor fixture, actual same tester UID/GID; not full-service/UID1001 proof.
    with subprocess.Popen(
        [sys.executable, "-I", "-B", "-c", _CHILD, str(path.parent)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as child:
        try:
            assert child.stdout is not None
            assert select.select([child.stdout], [], [], 2)[0]
            assert child.stdout.read(6) == b"ready\n"
            before = path.lstat()

            async def blocked() -> None:
                with pytest.raises(BlockingIOError):
                    await _target(value).start()

            asyncio.run(blocked())
            assert owner._stamp(path.lstat()) == owner._stamp(before)
            assert child.poll() is None
            child.kill()
            assert child.wait(timeout=2) == -signal.SIGKILL
            assert path.is_socket()

            async def recovered() -> None:
                target = _target(value)
                await target.start()
                try:
                    assert target._socket is not None
                    assert target._socket.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
                    assert target._identity == owner._stamp(path.lstat())
                finally:
                    await target.close()
                assert not path.exists()

            asyncio.run(recovered())
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=2)


def test_actual_start_cancellation_releases_own_inode_and_directory_lock(
    native_case: tuple[Rig, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value, path = native_case
    native = rpc.StatusCurrentRpc.start

    async def run() -> None:
        entered = asyncio.Event()

        async def pause(target: rpc.StatusCurrentRpc, peer: socket.socket) -> None:
            await native(target, peer)
            entered.set()
            await asyncio.Event().wait()

        with monkeypatch.context() as patch:
            patch.setattr(rpc.StatusCurrentRpc, "start", pause)
            target = _target(value)
            task = asyncio.create_task(target.start())
            try:
                async with asyncio.timeout(2):
                    await entered.wait()
            finally:
                task.cancel()
                async with asyncio.timeout(2):
                    await asyncio.gather(task, return_exceptions=True)
            assert task.cancelled()
            assert not path.exists()
        replacement = _target(value)
        await replacement.start()
        await replacement.close()
        assert not path.exists()

    asyncio.run(run())


def test_active_listener_holds_directory_lock_until_owned_close(
    native_case: tuple[Rig, Path],
) -> None:
    value, path = native_case

    async def run() -> None:
        first = _target(value)
        await first.start()
        before = path.lstat()
        try:
            with pytest.raises(BlockingIOError):
                await _target(value).start()
            assert first._socket is not None
            assert first._socket.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
            assert owner._stamp(path.lstat()) == owner._stamp(before)
        finally:
            await first.close()
        after = _target(value)
        await after.start()
        await after.close()
        assert not path.exists()

    asyncio.run(run())
