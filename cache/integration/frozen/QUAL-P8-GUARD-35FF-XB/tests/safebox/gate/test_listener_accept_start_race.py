"""Actual accept-start and stop race; no UID or external credentials are fabricated."""

from __future__ import annotations

import os
import threading
from typing import TYPE_CHECKING

import pytest

from tests.safebox.gate.fakes import BOOT_A, Events
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.server import Listener, ServerError, UnreachableVenues, protect
from trader_safebox.vault.clock import SystemClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader_safebox.gate.admission import AcceptedConnection

_WAIT = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def contains_error(error: BaseException, expected: type[BaseException]) -> bool:
    if isinstance(error, expected):
        return True
    if isinstance(error, BaseExceptionGroup):
        return any(contains_error(item, expected) for item in error.exceptions)
    return error.__cause__ is not None and contains_error(error.__cause__, expected)


def join(thread: threading.Thread) -> None:
    thread.join(_WAIT)
    assert not thread.is_alive()


@pytest.mark.parametrize("kind", ["ordinary", "maintenance"])
def test_stop_does_not_retire_an_accept_start_still_in_progress(  # noqa: C901, PLR0915 -- Own two actual threads, listener and journal on every path.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    clock = SystemClock()
    entered, release, handled = threading.Event(), threading.Event(), threading.Event()
    starter_result: list[BaseException | None] = []
    stop_result: list[BaseException | None] = []
    accept_threads: list[threading.Thread] = []
    original_start = threading.Thread.start
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    journal = Journal(journal_path, boot_id=BOOT_A, clock=clock)
    listener: Listener | None = None
    starter: threading.Thread | None = None
    stopper: threading.Thread | None = None
    start: Callable[[], None]

    def handler(_lease: AcceptedConnection) -> None:
        handled.set()

    def delay_accept_birth(thread: threading.Thread) -> None:
        if thread.name in {"sbox-accept-attest.sock", "sbox-maintenance-root"}:
            accept_threads.append(thread)
            entered.set()
            assert release.wait(_WAIT)
        original_start(thread)

    try:
        if kind == "maintenance":
            from tests.safebox.test_unrestored_root_runtime import maintenance  # noqa: PLC0415 -- Original bound Root owner fixture.

            path = tmp_path / "root.sock"
            maintenance_listener = maintenance(path)
            listener = maintenance_listener
            start = lambda: maintenance_listener.start_root_maintenance(clock)  # noqa: E731 -- Same actual maintenance entry.
        else:
            path = tmp_path / "attest.sock"
            listener = Listener(
                "attest.sock", str(path), handler=handler, events=Events(), clock=clock, mode=0o600
            )
            protected = protect(journal, UnreachableVenues())
            start = lambda: listener.start(protected)  # noqa: E731 -- Same actual protected entry.

        def own_start() -> None:
            try:
                start()
            except BaseException as error:  # noqa: BLE001 -- Return the actual start failure to the owner.
                starter_result.append(error)
            else:
                starter_result.append(None)

        def own_stop() -> None:
            try:
                listener.stop()
            except BaseException as error:  # noqa: BLE001 -- Return actual stop debt to the owner.
                stop_result.append(error)
            else:
                stop_result.append(None)

        monkeypatch.setattr(threading.Thread, "start", delay_accept_birth)
        starter = threading.Thread(target=own_start, name="listener-test-accept-start")
        starter.start()
        assert entered.wait(_WAIT)
        assert len(accept_threads) == 1
        assert accept_threads[0].ident is None
        inode = path.stat().st_ino
        if kind == "maintenance":
            os_owner = listener._maintenance_owner
            assert os_owner.lock >= 0
            os.fstat(os_owner.lock)
        stopper = threading.Thread(target=own_stop, name="listener-test-accept-stop")
        stopper.start()
        join(stopper)
        assert len(stop_result) == 1
        assert stop_result[0] is not None
        assert contains_error(stop_result[0], ServerError)
        assert not contains_error(stop_result[0], RuntimeError)
        assert path.stat().st_ino == inode
        if kind == "maintenance":
            os.fstat(listener._maintenance_owner.lock)
    finally:
        release.set()
        if starter is not None and starter.ident is not None:
            join(starter)
        if accept_threads and accept_threads[0].ident is not None:
            join(accept_threads[0])
        if stopper is not None and stopper.ident is not None:
            join(stopper)
        try:
            if listener is not None:
                listener.stop()
        finally:
            journal.close()
    assert starter_result
    assert not handled.is_set()
    assert not path.exists()
