"""The actual safe-box outbox owns independent, restart-safe total-loss notices."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from tests.safebox.consent.support import book, build
from tests.safebox.gate.fakes import FakeClock
from trader_safebox.mail.budget import URGENT_REPEAT_NS
from trader_safebox.mail.queue import Outbox
from trader_safebox.mail.risk_notices import queue_total_loss_notice
from trader_safebox.mail.templates import load
from trader_safebox.wire import Venue


def test_total_stop_notices_repeat_per_venue_and_generation_after_six_hours(tmp_path: Path) -> None:
    with book(tmp_path) as current:
        outbox = current.consent.outbox
        for venue in (Venue.BINANCE, Venue.BYBIT):
            assert queue_total_loss_notice(
                current.ledger, outbox, current.clock, venue=venue, generation=10
            )
        assert not queue_total_loss_notice(
            current.ledger, outbox, current.clock, venue=Venue.BINANCE, generation=10
        )
        # A recreated queue over the real database cannot turn the same stop into a new one.
        reopened = Outbox(current.ledger, current.clock, load())
        current.clock.advance(URGENT_REPEAT_NS - 1)
        assert not queue_total_loss_notice(
            current.ledger, reopened, current.clock, venue=Venue.BINANCE, generation=10
        )
        current.clock.advance(1)
        assert queue_total_loss_notice(
            current.ledger, reopened, current.clock, venue=Venue.BINANCE, generation=10
        )
        assert queue_total_loss_notice(
            current.ledger, reopened, current.clock, venue=Venue.BINANCE, generation=11
        )
        rows = reopened.rows()
        assert len(rows) == 4
        assert all(row.urgent for row in rows)
        assert rows[0].condition != rows[1].condition
        assert rows[0].condition != rows[-1].condition


def test_queue_failure_rolls_back_the_repeat_marker(tmp_path: Path) -> None:
    with book(tmp_path) as current:
        with current.ledger.atomic() as tx:
            tx.execute(
                "CREATE TRIGGER refuse_total_notice BEFORE INSERT ON outbox "
                "WHEN NEW.template_id = 'VENUE_TOTAL_LOSS' "
                "BEGIN SELECT RAISE(ABORT, 'notice write failed'); END"
            )
        with pytest.raises(sqlite3.IntegrityError, match="notice write failed"):
            queue_total_loss_notice(
                current.ledger,
                current.consent.outbox,
                current.clock,
                venue=Venue.BINANCE,
                generation=1,
            )
        assert not current.consent.outbox.rows()
        with current.ledger.atomic() as tx:
            tx.execute("DROP TRIGGER refuse_total_notice")
        assert queue_total_loss_notice(
            current.ledger,
            current.consent.outbox,
            current.clock,
            venue=Venue.BINANCE,
            generation=1,
        )


def test_new_connection_after_restart_reuses_the_durable_due_time(tmp_path: Path) -> None:
    clock = FakeClock()
    path = tmp_path / "sbox.db"
    original = build(path, clock)
    try:
        assert queue_total_loss_notice(
            original.ledger, original.consent.outbox, clock, venue=Venue.OKX, generation=20
        )
    finally:
        original.ledger.close()
    restored = build(path, clock)
    try:
        assert not queue_total_loss_notice(
            restored.ledger, restored.consent.outbox, clock, venue=Venue.OKX, generation=20
        )
        assert len(restored.consent.outbox.rows()) == 1
    finally:
        restored.ledger.close()


def test_concurrent_ticks_queue_one_notice(tmp_path: Path) -> None:
    with book(tmp_path) as current:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(
                    queue_total_loss_notice,
                    current.ledger,
                    current.consent.outbox,
                    current.clock,
                    venue=Venue.KRAKEN,
                    generation=30,
                )
                for _ in range(2)
            ]
            assert sorted(future.result() for future in futures) == [False, True]
        assert len(current.consent.outbox.rows()) == 1
