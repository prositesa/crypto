"""The operating guard keeps polling through a real competing economic-store writer."""

import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, FakeClock
from tests.safebox.guard.test_shell import world
from trader_safebox.gate.journal import Journal
from trader_safebox.guard.backstops import ConfirmRead
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.facts import Published
from trader_safebox.guard.shell import GuardShell
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Venue


def test_guard_loop_publishes_hold_and_recovers_after_real_writer_releases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    path = tmp_path / "sbox.db"
    gate_dir = tmp_path / "gate"
    gate_dir.mkdir(mode=0o700)
    with (
        closing(Ledger(path, clock=clock)) as ledger,
        closing(Journal(gate_dir, boot_id=BOOT_A, clock=clock)) as journal,
        closing(sqlite3.connect(path, isolation_level=None)) as competitor,
    ):
        # The second real connection holds BEGIN IMMEDIATE until the first refusal
        # was published. Set only this fixture connection's SQLite busy handler.
        ledger._db.execute("PRAGMA busy_timeout=0")
        store = EconomicStore(ledger)
        w = world()
        shell = GuardShell(
            runtime=w.rig.runtime,
            publisher=w.rig.publisher,
            schedule=w.shell.schedule,
            b1=w.b1,
            b2=w.shell.b2,
            reader=w.reader,  # type: ignore[arg-type]
            writer=w.shell.writer,
            ownership=journal,
            events=ledger,
            economic_store=store,
        )
        shell.tick()
        before = store.load(Venue.BINANCE)
        assert before is not None
        item = shell.runtime.venues[Venue.BINANCE]
        assert not item.economic_pending
        blocked = threading.Event()
        restored = threading.Event()
        published = shell.publisher.publish
        poll = shell.b1.poll
        polls: list[int] = []

        def witnessed_poll(now_ns: int) -> tuple[ConfirmRead, ...]:
            result = poll(now_ns)
            polls.append(now_ns)
            return result

        def witnessed_publish(now_ns: int) -> Published:
            packet = published(now_ns)
            if item.economic_pending and packet.facts.venues[Venue.BINANCE].entry_blocked:
                blocked.set()
            elif blocked.is_set() and not item.economic_pending:
                restored.set()
            return packet

        monkeypatch.setattr(shell.b1, "poll", witnessed_poll)
        monkeypatch.setattr(shell.publisher, "publish", witnessed_publish)
        competitor.execute("BEGIN IMMEDIATE")
        shell.start()
        try:
            assert blocked.wait(15)
            polls_during_contention = len(polls)
            assert polls_during_contention > 0
            competitor.execute("ROLLBACK")
            assert restored.wait(15)
            assert len(polls) > polls_during_contention
        finally:
            if competitor.in_transaction:
                competitor.execute("ROLLBACK")
            shell.stop()
        after = store.load(Venue.BINANCE)
        assert after is not None
        assert after.revision >= before.revision
        assert after.control["source_pending"] is False
