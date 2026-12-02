"""Retirement of an actual pathname socket when binding is only partly complete."""

from __future__ import annotations

import socket
import stat
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, Events
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.server import Listener, UnreachableVenues, protect
from trader_safebox.vault.clock import SystemClock


def _listener(tmp_path: Path) -> tuple[Listener, object, Path]:
    address = tmp_path / "sbox.sock"
    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    clock = SystemClock()
    journal = Journal(journal_dir, boot_id=BOOT_A, clock=clock)
    listener = Listener(
        "sbox.sock",
        str(address),
        handler=lambda _lease: None,
        events=Events(),
        clock=clock,
        mode=0o600,
    )
    return listener, protect(journal, UnreachableVenues()), address


@pytest.mark.parametrize("failure_at", ["chmod", "listen"])
def test_partial_bind_retires_owned_path_and_preserves_primary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure_at: str
) -> None:
    listener, protected, address = _listener(tmp_path)
    primary = OSError("injected post-bind failure")
    owned: list[tuple[int, int]] = []

    def remember_owned() -> None:
        info = address.lstat()
        assert stat.S_ISSOCK(info.st_mode)
        owned.append((info.st_dev, info.st_ino))

    def fail_chmod(path: Path, mode: int, **kwargs: object) -> None:
        del mode, kwargs
        assert path == address
        remember_owned()
        raise primary

    def fail_listen(sock: socket.socket, backlog: int) -> None:
        del backlog
        assert sock.getsockname() == str(address)
        remember_owned()
        raise primary

    if failure_at == "chmod":
        monkeypatch.setattr(Path, "chmod", fail_chmod)
    else:
        monkeypatch.setattr(socket.socket, "listen", fail_listen)
    try:
        with pytest.raises(OSError, match="injected post-bind failure") as raised:
            listener.start(protected)  # type: ignore[arg-type]
        assert raised.value is primary
        assert len(owned) == 1
        assert not address.exists()
    finally:
        if owned and address.exists():
            info = address.lstat()
            if (info.st_dev, info.st_ino) == owned[0]:
                address.unlink()


def test_partial_bind_does_not_remove_a_replacement_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listener, protected, address = _listener(tmp_path)
    primary = OSError("injected replacement failure")
    replacement: list[tuple[int, int]] = []

    def replace_then_fail(path: Path, mode: int, **kwargs: object) -> None:
        del mode, kwargs
        assert path == address
        old = path.lstat()
        assert stat.S_ISSOCK(old.st_mode)
        path.unlink()
        path.write_text("foreign test entry", encoding="utf-8")
        new = path.lstat()
        assert (old.st_dev, old.st_ino) != (new.st_dev, new.st_ino)
        replacement.append((new.st_dev, new.st_ino))
        raise primary

    monkeypatch.setattr(Path, "chmod", replace_then_fail)
    try:
        with pytest.raises(OSError, match="injected replacement failure") as raised:
            listener.start(protected)  # type: ignore[arg-type]
        assert raised.value is primary
        assert len(replacement) == 1
        actual = address.lstat()
        assert (actual.st_dev, actual.st_ino) == replacement[0]
        assert address.read_text(encoding="utf-8") == "foreign test entry"
    finally:
        if replacement and address.exists():
            info = address.lstat()
            if (info.st_dev, info.st_ino) == replacement[0]:
                address.unlink()
