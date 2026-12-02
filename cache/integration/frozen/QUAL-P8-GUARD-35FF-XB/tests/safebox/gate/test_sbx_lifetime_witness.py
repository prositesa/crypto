"""Causal controls for the actual sbx runtime and attestation status lifetimes."""

from __future__ import annotations

import threading
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.fakes import BOOT_A
from tests.safebox.gate.test_attest import database, world  # noqa: F401 -- Existing actual SQLite/key fixture.
from trader_safebox import sbx
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.relay import Relay
from trader_safebox.gate.server import Listener
from trader_safebox.gate.venueio import VenueIo
from trader_safebox.gate.verbs import Status
from trader_safebox.gate.web import DeviceError
from trader_safebox.gate.weight import WeightBook

if TYPE_CHECKING:
    from pathlib import Path

    from tests.safebox.gate.test_attest import Database


def test_status_reads_actual_attest_retirement_each_time(database: Database) -> None:  # noqa: F811 -- Reuse the actual imported pytest fixture.
    stops = SimpleNamespace(halted=False, release_suspect=None)
    status = Status(stops, lambda: "KEY_MISSING", attest_store=database.store.retirement_status)  # type: ignore[arg-type]  # The requested status source is the actual store, not a snapshot.
    before = status(None, {})  # type: ignore[arg-type]  # Status does not inspect the lease.
    assert before is not None
    assert before["attest_store"] == {"state": "AVAILABLE", "reason": "STORE_OPEN"}
    database.store.close()
    after = status(None, {})  # type: ignore[arg-type]
    assert after is not None
    assert after["attest_store"] == {"state": "HELD", "reason": "RETIRED"}


def test_guard_stop_failure_still_stops_actual_venue_io_and_web_stores(tmp_path: Path) -> None:
    primary = RuntimeError("guard retirement failure")
    io_stopped = threading.Event()
    with book(tmp_path) as b:
        seams = sbx.default_seams()
        io = VenueIo(
            keys=seams.keys,
            dispatcher=seams.dispatcher,
            probe=seams.probe,
            origins=seams.origins,
            context=seams.context,
            weights=WeightBook(),
            relay=Relay(),
            events=b.ledger,
            clock=b.clock,
        )
        io._stoppers.append(io_stopped.set)
        web = sbx._web_stores(b.path, ledger=b.ledger, clock=b.clock)

        def fail_shell() -> None:
            raise primary

        shell = SimpleNamespace(stop=fail_shell)
        with pytest.raises(RuntimeError, match="guard retirement failure") as caught:
            sbx._stop_run(shell, io, web)  # type: ignore[arg-type]  # Inject one guard cleanup fault.
        assert caught.value is primary
        assert io_stopped.is_set()
        with pytest.raises(DeviceError, match="device store unavailable"):
            web.devices.listing(b.clock.now_utc_ns())


def test_runtime_attempts_each_actual_listener_after_one_stop_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = RuntimeError("one listener retirement failure")
    stopped: list[str] = []
    actual: list[Listener] = []
    original_stop = Listener.stop
    original_listeners = sbx._listeners

    def stop_with_error(listener: Listener) -> None:
        original_stop(listener)
        stopped.append(listener._name)
        if listener._name == "root.sock":
            raise primary

    def capture_listeners(*args: object, **kwargs: object) -> list[Listener]:
        found = original_listeners(*args, **kwargs)  # type: ignore[arg-type]  # Forward the real production composition.
        actual.extend(found)
        return found

    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    stop = threading.Event()
    stop.set()
    layout = sbx.Layout(
        state=tmp_path,
        local_run=tmp_path,
        gate_address=str(tmp_path / "sbox.sock"),
        root_address=str(tmp_path / "root.sock"),
    )
    with book(tmp_path) as b:
        journal = Journal(journal_dir, boot_id=BOOT_A, clock=b.clock)
        monkeypatch.setattr(Listener, "stop", stop_with_error)
        monkeypatch.setattr(sbx, "_listeners", capture_listeners)
        monkeypatch.setattr(sbx, "settle_heap", lambda: None)
        try:
            with pytest.raises(RuntimeError, match="one listener retirement failure") as caught:
                sbx._run(
                    layout,
                    clock=b.clock,
                    stop=stop,
                    seams=sbx.default_seams(),
                    ledger=b.ledger,
                    journal=journal,
                    book=(b.consent, b.mailer),
                )
            assert caught.value is primary
            assert stopped == ["root.sock", "sbox.sock"]
            assert not (tmp_path / "sbox.sock").exists()
        finally:
            for listener in actual:
                original_stop(listener)
            journal.close()


def test_live_listener_failure_does_not_close_its_actual_web_stores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = RuntimeError("web listener retirement unconfirmed")
    actual: list[Listener] = []
    stores: list[sbx._WebStores] = []
    original_stop = Listener.stop
    original_listeners = sbx._listeners
    original_stores = sbx._served_web_stores

    def fail_live_web(listener: Listener) -> None:
        if listener._name == "web.sock":
            raise primary  # Its real accept thread and socket still belong to the listener.
        original_stop(listener)

    def capture_listeners(*args: object, **kwargs: object) -> list[Listener]:
        found = original_listeners(*args, **kwargs)  # type: ignore[arg-type]
        actual.extend(found)
        return found

    def capture_stores(*args: object, **kwargs: object) -> sbx._WebStores | None:
        found = original_stores(*args, **kwargs)  # type: ignore[arg-type]
        if found is not None:
            stores.append(found)
        return found

    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    stop = threading.Event()
    stop.set()
    layout = sbx.Layout(
        state=tmp_path,
        local_run=tmp_path,
        gate_address=str(tmp_path / "sbox.sock"),
        root_address=str(tmp_path / "root.sock"),
        web_address=str(tmp_path / "web.sock"),
    )
    with book(tmp_path) as b:
        journal = Journal(journal_dir, boot_id=BOOT_A, clock=b.clock)
        monkeypatch.setattr(Listener, "stop", fail_live_web)
        monkeypatch.setattr(sbx, "_listeners", capture_listeners)
        monkeypatch.setattr(sbx, "_served_web_stores", capture_stores)
        monkeypatch.setattr(sbx, "settle_heap", lambda: None)
        try:
            with pytest.raises(RuntimeError, match="web listener retirement unconfirmed"):
                sbx._run(
                    layout,
                    clock=b.clock,
                    stop=stop,
                    seams=sbx.default_seams(),
                    ledger=b.ledger,
                    journal=journal,
                    book=(b.consent, b.mailer),
                )
            assert len(stores) == 1
            web = next(listener for listener in actual if listener._name == "web.sock")
            assert web._thread is not None
            assert web._thread.is_alive()
            assert stores[0].devices.listing(b.clock.now_utc_ns()) == []
        finally:
            for listener in reversed(actual):
                original_stop(listener)
            for store in stores:
                store.close()
            journal.close()


def test_runtime_keeps_outer_cause_and_both_listener_cleanup_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = ValueError("runtime primary")
    previous = LookupError("runtime original cause")
    debts = {name: OSError(f"{name} cleanup debt") for name in ("root.sock", "sbox.sock")}
    actual: list[Listener] = []
    original_stop = Listener.stop
    original_listeners = sbx._listeners

    def fail_after_real_stop(listener: Listener) -> None:
        original_stop(listener)
        raise debts[listener._name]

    def capture_listeners(*args: object, **kwargs: object) -> list[Listener]:
        found = original_listeners(*args, **kwargs)  # type: ignore[arg-type]
        actual.extend(found)
        return found

    def fail_status(*_args: object, **_kwargs: object) -> None:
        raise original from previous

    journal_dir = tmp_path / "journal"
    journal_dir.mkdir()
    layout = sbx.Layout(
        state=tmp_path,
        local_run=tmp_path,
        gate_address=str(tmp_path / "sbox.sock"),
        root_address=str(tmp_path / "root.sock"),
    )
    with book(tmp_path) as b:
        journal = Journal(journal_dir, boot_id=BOOT_A, clock=b.clock)
        monkeypatch.setattr(Listener, "stop", fail_after_real_stop)
        monkeypatch.setattr(sbx, "_listeners", capture_listeners)
        monkeypatch.setattr(sbx, "_write_status", fail_status)
        monkeypatch.setattr(sbx, "settle_heap", lambda: None)
        try:
            with pytest.raises(ValueError, match="runtime primary") as caught:
                sbx._run(
                    layout,
                    clock=b.clock,
                    stop=threading.Event(),
                    seams=sbx.default_seams(),
                    ledger=b.ledger,
                    journal=journal,
                    book=(b.consent, b.mailer),
                )
            assert caught.value is original
            assert isinstance(original.__cause__, BaseExceptionGroup)
            assert original.__cause__.exceptions == (
                previous,
                debts["root.sock"],
                debts["sbox.sock"],
            )
        finally:
            for listener in reversed(actual):
                original_stop(listener)
            journal.close()
