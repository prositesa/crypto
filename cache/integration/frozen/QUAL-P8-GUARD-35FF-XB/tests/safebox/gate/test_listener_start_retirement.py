"""Actual socket and accept-thread ownership on failed listener start."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import pytest

from tests.safebox.gate.fakes import BOOT_A, Events
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.server import Listener, UnreachableVenues, protect
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("born", [False, True])
def test_failed_start_retires_bound_socket_and_any_born_accept_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, born: bool
) -> None:
    address = tmp_path / "sbox.sock"
    clock = SystemClock()
    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    journal = Journal(journal_dir, boot_id=BOOT_A, clock=clock)
    listener = Listener(
        "sbox.sock", str(address), handler=lambda _lease: None, events=Events(), clock=clock
    )
    original_start = threading.Thread.start
    started: list[threading.Thread] = []

    def interrupted_start(thread: threading.Thread) -> None:
        if thread.name != "sbox-accept-sbox.sock":
            original_start(thread)
            return
        started.append(thread)
        if born:
            original_start(thread)
        raise RuntimeError("actual start interrupted")

    monkeypatch.setattr(threading.Thread, "start", interrupted_start)
    try:
        with pytest.raises(RuntimeError, match="actual start interrupted"):
            listener.start(protect(journal, UnreachableVenues()))
        assert len(started) == 1
        assert not started[0].is_alive()
        assert listener._socket is None or listener._socket.fileno() < 0
        assert not address.exists()
    finally:
        listener._stopping.set()
        if listener._socket is not None:
            listener._socket.close()
        if started and started[0].ident is not None:
            started[0].join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            assert not started[0].is_alive()
        address.unlink(missing_ok=True)
