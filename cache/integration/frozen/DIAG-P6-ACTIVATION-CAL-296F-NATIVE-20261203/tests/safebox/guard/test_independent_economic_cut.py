"""Native balance and position reads can land on opposite sides of a transfer."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, FakeClock
from tests.safebox.guard.fakes import FakeGuardReader
from tests.safebox.guard.test_native_economic_feed import NativeReader, run_history_window
from tests.safebox.guard.test_shell import World, world
from trader_safebox.gate.journal import Journal
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.shell import GuardShell, ReadAnswer, ReadRow
from trader_safebox.guard.view import ReadKind
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Venue


class AccountReader:
    def __init__(self, account: FakeGuardReader, history: NativeReader) -> None:
        self.account = account
        self.history = history

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer | None:
        if row.path == "/fapi/v1/income":
            return self.history.read(venue, row)
        answer = self.account.read(venue, row)
        assert answer is None or isinstance(answer, ReadAnswer)
        return answer


@contextmanager
def native_account(
    tmp_path: Path,
) -> Iterator[tuple[World, GuardShell, NativeReader, EconomicStore]]:
    scene = world()
    venue = Venue.BINANCE
    history = NativeReader(venue, {"/fapi/v1/income": []})
    gate = tmp_path / "gate"
    gate.mkdir(mode=0o700)
    journal = Journal(gate, boot_id=BOOT_A, clock=FakeClock())
    ledger = Ledger(tmp_path / "sbx.db", clock=FakeClock())
    try:
        store = EconomicStore(ledger)
        shell = GuardShell(
            runtime=scene.rig.runtime,
            publisher=scene.rig.publisher,
            schedule=scene.shell.schedule,
            b1=scene.b1,
            b2=scene.shell.b2,
            reader=AccountReader(scene.reader, history),
            writer=scene.shell.writer,
            economic_store=store,
            ownership=journal,
        )
        shell._persist_economics()
        yield scene, shell, history, store
    finally:
        ledger.close()
        journal.close()


def deposit(history: NativeReader, amount: int, at_ns: int) -> None:
    rows = history.rows["/fapi/v1/income"]
    rows.append(
        {
            "tranId": 99 + len(rows),
            "symbol": "",
            "asset": "USDT",
            "incomeType": "TRANSFER",
            "income": str(amount),
            "time": at_ns // 1_000_000,
        }
    )


@pytest.mark.parametrize("refresh", [False, True])
def test_native_deposit_after_flat_position_read_is_booked_before_nav(
    tmp_path: Path, *, refresh: bool
) -> None:
    venue = Venue.BINANCE
    with native_account(tmp_path) as (scene, shell, history, store):
        item = shell.runtime.venues[venue]
        assert item.nav is not None
        assert item.nav.units == 200
        assert shell.read_kind(venue, ReadKind.POSITIONS, shell.now_ns())
        scene.rig.clock.advance(1)
        deposit(history, 50, shell.now_ns())
        scene.rig.clock.advance(1)
        changed_at = shell.now_ns()
        scene.reader.account.balance = Decimal(250)
        assert shell.read_kind(venue, ReadKind.EQUITY, changed_at)
        assert shell.runtime.venues[venue].economic_source_pending
        for _ in range(12):
            shell._economic_history()
            if not shell.runtime.venues[venue].economic_source_pending:
                break
            if refresh:
                scene.rig.clock.advance(1)
                assert shell.read_kind(venue, ReadKind.EQUITY, shell.now_ns())
                assert shell.read_kind(venue, ReadKind.POSITIONS, shell.now_ns())
        assert not item.economic_source_pending
        assert item.nav.units == 250
        assert item.nav.hwm_nav == item.nav.total_hwm_nav == 1
        assert item.realized_day_net_usd == 0
        assert item.day_start_usd == item.reference_usd == 250
        saved = store.load(venue)
        assert saved is not None
        assert int(str(saved.cursors["complete_ns"])) >= changed_at
        assert saved.control["nav"] == {"units": "250", "hwm_nav": "1", "total_hwm_nav": "1"}


def test_a_changed_native_wallet_during_history_cannot_release_the_old_cut(tmp_path: Path) -> None:
    venue = Venue.BINANCE
    with native_account(tmp_path) as (scene, shell, history, _store):
        scene.rig.clock.advance(1)
        deposit(history, 50, shell.now_ns())
        scene.reader.account.balance = Decimal(250)
        assert shell.read_kind(venue, ReadKind.EQUITY, shell.now_ns())
        shell._economic_history()
        assert venue in shell._history_work
        scene.rig.clock.advance(1)
        deposit(history, 50, shell.now_ns())
        shell.runtime.binance_event(
            json.dumps({"e": "ACCOUNT_UPDATE", "a": {"B": [{"a": "USDT", "wb": "300"}]}}),
            shell.now_ns(),
        )
        run_history_window(shell, history)
        item = shell.runtime.venues[venue]
        assert item.equity_basis() == 300
        assert item.nav is not None
        assert item.nav.units == 250
        assert shell.runtime.venues[venue].economic_source_pending
        assert item.nav.hwm_nav == item.nav.total_hwm_nav == 1
        run_history_window(shell, history)
        assert not shell.runtime.venues[venue].economic_source_pending
        assert item.nav.units == 300
        assert item.reference_usd == item.day_start_usd == 300


def test_transfer_after_last_equity_read_waits_for_its_actual_balance(tmp_path: Path) -> None:
    venue = Venue.BINANCE
    with native_account(tmp_path) as (scene, shell, history, _store):
        scene.rig.clock.advance(1)
        deposit(history, 50, shell.now_ns())
        scene.reader.account.balance = Decimal(250)
        assert shell.read_kind(venue, ReadKind.EQUITY, shell.now_ns())
        scene.rig.clock.advance(1)
        deposit(history, 50, shell.now_ns())
        scene.rig.clock.advance(1)
        assert shell.read_kind(venue, ReadKind.POSITIONS, shell.now_ns())
        run_history_window(shell, history)
        item = shell.runtime.venues[venue]
        assert shell.runtime.venues[venue].economic_source_pending
        assert item.nav is not None
        assert item.nav.units == 200
        assert item.reference_usd == 200
        scene.reader.account.balance = Decimal(300)
        assert shell.read_kind(venue, ReadKind.EQUITY, shell.now_ns())
        run_history_window(shell, history)
        assert not shell.runtime.venues[venue].economic_source_pending
        assert item.nav.units == 300
        assert item.nav.hwm_nav == item.nav.total_hwm_nav == 1
