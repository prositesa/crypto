"""The actual serve owner must retain shared stores while a listener remains alive."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.fakes import BOOT_A, FakeClock
from trader_safebox import sbx
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.server import Listener
from trader_safebox.ledger import Ledger

if TYPE_CHECKING:
    from pathlib import Path


def test_actual_serve_retains_journal_and_ledger_for_live_listener(  # noqa: C901, PLR0915 -- Own the actual listener and stores on every exit.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primary = RuntimeError("web listener still alive")
    actual: list[Listener] = []
    resources: list[object] = []
    closed_while_live: list[str] = []
    closed: list[str] = []
    original_listeners = sbx._listeners
    original_run = sbx._run
    original_stop = Listener.stop
    original_journal_close = Journal.close
    original_ledger_close = Ledger.close

    def capture_listeners(*args: object, **kwargs: object) -> list[Listener]:
        found = original_listeners(*args, **kwargs)  # type: ignore[arg-type]
        actual.extend(found)
        return found

    def capture_run(*args: object, **kwargs: object) -> int:
        resources.extend((kwargs["journal"], kwargs["ledger"]))
        return original_run(*args, **kwargs)  # type: ignore[arg-type]

    def is_web_alive() -> bool:
        return any(
            item._name == "web.sock" and item._thread is not None and item._thread.is_alive()
            for item in actual
        )

    def fail_web(listener: Listener) -> None:
        if listener._name == "web.sock":
            raise primary
        original_stop(listener)

    def close_journal(journal: Journal) -> None:
        if resources and journal is resources[0]:
            closed.append("journal")
            if is_web_alive():
                closed_while_live.append("journal")
        original_journal_close(journal)

    def close_ledger(ledger: Ledger) -> None:
        if resources and ledger is resources[1]:
            closed.append("ledger")
            if is_web_alive():
                closed_while_live.append("ledger")
        original_ledger_close(ledger)

    with book(tmp_path):
        pass  # Existing synthetic durable consent, never a production binding.
    layout = sbx.Layout(
        state=tmp_path,
        local_run=tmp_path,
        gate_address=str(tmp_path / "sbox.sock"),
        root_address=str(tmp_path / "root.sock"),
        web_address=str(tmp_path / "web.sock"),
    )
    stop = threading.Event()
    stop.set()
    monkeypatch.setattr(sbx, "_listeners", capture_listeners)
    monkeypatch.setattr(sbx, "_run", capture_run)
    monkeypatch.setattr(sbx, "settle_heap", lambda: None)
    monkeypatch.setattr(Listener, "stop", fail_web)
    monkeypatch.setattr(Journal, "close", close_journal)
    monkeypatch.setattr(Ledger, "close", close_ledger)
    try:
        with pytest.raises(RuntimeError, match="web listener still alive") as caught:
            sbx.serve(
                layout, clock=FakeClock(), boot_id=BOOT_A, stop=stop, seams=sbx.default_seams()
            )
        assert caught.value is primary
        assert is_web_alive()
        assert len(resources) == 2
        assert closed_while_live == []
        live_owner = next(item for item in actual if item._name == "web.sock")
        retained = live_owner._sbox_run_retention  # type: ignore[attr-defined]  # The actual worker owner retains its stores.
        assert retained.journal is resources[0]
        assert retained.ledger is resources[1]
    finally:
        for listener in reversed(actual):
            original_stop(listener)
        retired_stores: set[int] = set()
        for listener in actual:
            retained = getattr(listener, "_sbox_run_retention", None)
            if retained is not None:
                for store in retained.stores:
                    if isinstance(store, sbx._WebStores) and id(store) not in retired_stores:
                        retired_stores.add(id(store))
                        store.close()
        if resources:
            if "journal" not in closed:
                original_journal_close(resources[0])  # type: ignore[arg-type]
            if "ledger" not in closed:
                original_ledger_close(resources[1])  # type: ignore[arg-type]
