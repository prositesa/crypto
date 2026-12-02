"""Native socket metadata/FD controls with explicit DATA ancestry/RO/role policy."""

from __future__ import annotations

import errno
import os
import socket
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.short_paths import tmp_path as tmp_path  # noqa: PLC0414 -- Native owned short path.
from trader_safebox.attestd import status_core_custody as custody
from trader_safebox.attestd.helper_client import HelperHeldError

if TYPE_CHECKING:
    from collections.abc import Iterator


def custody_data(path: Path, patch: pytest.MonkeyPatch) -> None:
    @contextmanager
    def directory(_name: str) -> Iterator[int]:
        fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
        try:
            yield fd
        finally:
            os.close(fd)

    patch.setattr(custody, "_parent", directory)  # Actual FD; ancestry/RO profile is DATA.
    patch.setattr(custody, "_mount_snapshot", lambda: b"MOUNT-DATA")
    patch.setattr(custody, "_readonly_export", lambda *_a, **_k: None)
    for name in ("_CORE_UID", "_ATTESTD_UID", "_BRAINRUN_GID"):
        patch.setattr(custody, name, os.geteuid())


@pytest.mark.parametrize("fault", ["valid", "regular", "symlink", "mode", "swap", "hardlink"])
def test_fixed_socket_custody_refuses_nonowned_shape_and_retains_native_fd_lifetime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    custody_data(tmp_path, monkeypatch)
    path = tmp_path / "status-current.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        if fault == "regular":
            path.write_bytes(b"FOREIGN")
        elif fault == "symlink":
            path.symlink_to(tmp_path / "never-follow")
        else:
            listener.bind(str(path))
            path.chmod(0o660)
            if fault == "mode":
                path.chmod(0o640)
            elif fault == "hardlink":
                (tmp_path / "alias").hardlink_to(path)
        before = len(tuple(Path("/proc/self/fd").iterdir()))
        if fault in {"regular", "symlink", "mode", "hardlink"}:
            with pytest.raises(HelperHeldError), custody.core_custody():
                pytest.fail("Unsafe socket admitted")
            assert len(tuple(Path("/proc/self/fd").iterdir())) == before
            return
        if fault == "swap":
            with pytest.raises(HelperHeldError), custody.core_custody() as held:  # noqa: PT012 -- Actual mid-lifetime inode replacement.
                path.unlink()
                path.write_bytes(b"REPLACEMENT")
                held.check()
            assert path.read_bytes() == b"REPLACEMENT"
        else:
            with custody.core_custody() as held:
                assert os.fstat(held.directory).st_ino == tmp_path.lstat().st_ino
                held.check()
        assert held.connection.fileno() == -1
        assert len(tuple(Path("/proc/self/fd").iterdir())) == before
        with pytest.raises(OSError, match=rf"\[Errno {errno.EBADF}\]"):
            os.fstat(held.directory)
