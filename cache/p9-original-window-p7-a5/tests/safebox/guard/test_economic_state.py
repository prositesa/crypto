"""The guard's actual FULL owner retains completed results and loss holds across restart."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, FakeClock, own_id
from tests.safebox.guard import support
from tests.safebox.guard.test_shell import world
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.guard.closed_results import AllocatorState, encode_state
from trader_safebox.guard.economic_state import (
    CashDelta,
    EconomicRevisionChangedError,
    EconomicStateError,
    EconomicStore,
    SourceIdentity,
    control_of,
    restore_control,
)
from trader_safebox.guard.nav import NavLedger
from trader_safebox.guard.shell import GuardShell
from trader_safebox.guard.view import parse_equity, parse_positions
from trader_safebox.ledger import Ledger, LedgerKind, LedgerTransaction
from trader_safebox.wire import Venue

D = Decimal
F = Fraction
BN = Venue.BINANCE
BY = Venue.BYBIT
STAMP = 1_800_000_000_000_000_000
DAY = STAMP // 86_400_000_000_000


def source(name: str, digest: str = "a") -> SourceIdentity:
    return SourceIdentity(stream="native-execution", source_id=name, sha256=digest * 64)


def test_original_declared_stop_and_legacy_entry_survive_reopen(tmp_path: Path) -> None:
    path = tmp_path / "sbox.db"
    legacy = own_id("ent")
    current = own_id("ent", 2)
    segment, symbol = "USD_M", support.SYMBOL
    ledger = Ledger(path, clock=FakeClock())
    try:
        with ledger.transaction() as tx:
            tx.change(
                "CREATE TABLE guard_economic_entry (venue TEXT NOT NULL, segment TEXT NOT NULL, "
                "symbol TEXT NOT NULL, client_id TEXT NOT NULL, arming INTEGER NOT NULL, "
                "ledger_seq INTEGER NOT NULL, PRIMARY KEY (venue,segment,symbol,client_id))"
            )
            seq = tx.record(
                LedgerKind.GUARD_ENTRY,
                {
                    "venue": BN.value,
                    "segment": segment,
                    "symbol": symbol,
                    "client_id": legacy,
                    "arming": False,
                },
            )
            tx.change(
                "INSERT INTO guard_economic_entry VALUES (?,?,?,?,?,?)",
                (BN.value, segment, symbol, legacy, 0, seq),
            )
        store = EconomicStore(ledger)
        store.entry_signing(BN, segment, symbol, current, arming=True, declared_stop=D("91.20"))
    finally:
        ledger.close()
    ledger = Ledger(path, clock=FakeClock())
    try:
        store = EconomicStore(ledger)
        assert store.entry_arming(BN, segment, symbol, legacy) is False
        assert store.entry_stop(BN, segment, symbol, legacy) is None
        assert store.entry_arming(BN, segment, symbol, current) is True
        assert store.entry_stop(BN, segment, symbol, current) == D("91.20")
        before = ledger.head()
        store.entry_signing(BN, segment, symbol, legacy, arming=False)
        store.entry_signing(BN, segment, symbol, current, arming=True, declared_stop=D("91.20"))
        with pytest.raises(EconomicStateError, match="lineage changed"):
            store.entry_signing(BN, segment, symbol, current, arming=True, declared_stop=D("90"))
        with pytest.raises(EconomicStateError, match="lineage changed"):
            store.entry_signing(BN, segment, symbol, legacy, arming=False, declared_stop=D("90"))
        assert ledger.head() == before
    finally:
        ledger.close()


def test_full_commit_retains_exact_result_and_allocator_after_actual_reopen(tmp_path: Path) -> None:
    path = tmp_path / "sbox.db"
    ledger = Ledger(path, clock=FakeClock())
    store = EconomicStore(ledger)
    assert store.load(BN) is None
    with pytest.raises(EconomicStateError, match="missing"):
        store.day_result(BN, DAY)
    committed = store.commit(
        BN,
        expected_revision=0,
        control={"known": True},
        allocator={"open_cost": [1, 3]},
        cursors={"last": "fill1"},
        event=source("fill1"),
        closes=(CashDelta(at_ns=STAMP, amount=F(-2, 3)),),
        fast_cash=(CashDelta(at_ns=STAMP, amount=F(-1, 3)),),
    )
    ledger.close()
    reopened = Ledger(path, clock=FakeClock())
    try:
        restored = EconomicStore(reopened)
        assert restored.load(BN) == committed
        assert restored.day_result(BN, DAY) == (F(-2, 3), F(-1, 3))
        assert restored.seen(BN, source("fill1"))
        assert restored.load(BY) is None
    finally:
        reopened.close()


def test_old_event_replay_keeps_later_completed_results_without_double_cash(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        store = EconomicStore(ledger)
        first = store.commit(
            BN,
            expected_revision=0,
            control={},
            allocator={"event": 1},
            cursors={},
            event=source("fill1"),
            closes=(CashDelta(at_ns=STAMP, amount=F(-2)),),
        )
        second = store.commit(
            BN,
            expected_revision=first.revision,
            control={},
            allocator={"event": 2},
            cursors={},
            event=source("fill2"),
            closes=(CashDelta(at_ns=STAMP, amount=F(3)),),
        )
        duplicate = store.commit(
            BN,
            expected_revision=0,
            control={},
            allocator={"event": 1},
            cursors={},
            event=source("fill1"),
            closes=(CashDelta(at_ns=STAMP, amount=F(-2)),),
        )
        assert duplicate == second
        assert store.day_result(BN, DAY) == (F(1), F(0))
        with pytest.raises(EconomicStateError, match="changed"):
            store.commit(
                BN,
                expected_revision=second.revision,
                control={},
                allocator={},
                cursors={},
                event=source("fill1", "b"),
                closes=(CashDelta(at_ns=STAMP, amount=F(100)),),
            )
        assert store.day_result(BN, DAY) == (F(1), F(0))
    finally:
        ledger.close()


def test_stale_revision_cannot_overwrite_a_completed_other_owner_result(tmp_path: Path) -> None:
    path = tmp_path / "sbox.db"
    ledger = Ledger(path, clock=FakeClock())
    second_ledger = Ledger(path, clock=FakeClock())
    try:
        first, second = EconomicStore(ledger), EconomicStore(second_ledger)
        retained = first.commit(
            BN, expected_revision=0, control={"total": True}, allocator=None, cursors={}
        )
        with pytest.raises(EconomicRevisionChangedError):
            second.commit(
                BN, expected_revision=0, control={"total": False}, allocator=None, cursors={}
            )
        assert second.load(BN) == retained
    finally:
        second_ledger.close()
        ledger.close()


def test_failure_rolls_back_source_cash_checkpoint_and_chain_together(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        store = EconomicStore(ledger)
        before = ledger.head()
        original = LedgerTransaction.change

        def interrupted(
            self: LedgerTransaction, statement: str, parameters: tuple[object, ...] = ()
        ) -> int:
            if statement.startswith("INSERT OR REPLACE INTO guard_economic_state"):
                raise OSError("simulated disk failure before checkpoint commit")
            return original(self, statement, parameters)

        monkeypatch.setattr(LedgerTransaction, "change", interrupted)
        with pytest.raises(OSError, match="disk failure"):
            store.commit(
                BN,
                expected_revision=0,
                control={},
                allocator={},
                cursors={},
                event=source("fill1"),
                closes=(CashDelta(at_ns=STAMP, amount=F(-4)),),
            )
        assert store.load(BN) is None
        assert not store.seen(BN, source("fill1"))
        assert ledger.head() == before
    finally:
        ledger.close()


def test_control_restore_keeps_independent_highs_holds_and_open_fast_costs(tmp_path: Path) -> None:
    rig = support.rig(BN, BY)
    item = rig.runtime.venues[BN]
    item.nav = NavLedger(units=D(100), hwm_nav=D(2), total_hwm_nav=D("1.5"))
    item.economic_start_seq = 19
    item.arming_day = replace(item.arming_day, fees_usd=D(5), funding_usd=D(-2))
    latch = replace(
        rig.runtime.latches.venues[BN],
        total=True,
        drawdown_until_ns=STAMP,
        drawdown_flat_since_ns=STAMP - 1,
    )
    rig.runtime.latches = replace(
        rig.runtime.latches, venues={**rig.runtime.latches.venues, BN: latch}
    )
    control = control_of(item, rig.runtime.latches, rig.runtime.steps)
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        stored = EconomicStore(ledger).commit(
            BN, expected_revision=0, control=control, allocator=None, cursors={}
        )
        new = support.rig(BN, BY)
        restored = new.runtime.venues[BN]
        new.runtime.latches, new.runtime.steps = restore_control(
            restored,
            stored.control,
            new.runtime.latches,
            new.runtime.steps,
            closed_net=F(0),
            fast_cash=F(-7),
        )
        assert restored.nav == item.nav
        assert restored.economic_start_seq == 19
        assert restored.arming_day == item.arming_day
        assert new.runtime.latches.blocks(BN, arming=False)
        assert not new.runtime.latches.blocks(BY, arming=False)
    finally:
        ledger.close()


def test_a_later_human_stop_cancels_an_uncompleted_earlier_start() -> None:
    rig = support.rig(BN, BY)
    runtime = rig.runtime
    runtime.note_user_start(BN, 20)
    runtime.cancel_user_start(BN, 21)
    runtime.note_user_start(BN, 20)  # a delayed earlier notification cannot revive the act
    assert runtime.pending_user_start(BN) == 0
    runtime.note_user_start(BY, 22)
    assert runtime.pending_user_start(BY) == 22
    assert runtime.pending_user_start(BN) == 0


def test_actual_shell_constructor_restores_high_before_first_changed_wallet_read(
    tmp_path: Path,
) -> None:
    original = support.rig(BN)
    item = original.runtime.venues[BN]
    item.nav = NavLedger(units=D(100), hwm_nav=D(2), total_hwm_nav=D("1.5"))
    original.runtime.latches = replace(
        original.runtime.latches,
        venues={BN: replace(original.runtime.latches.venues[BN], total=True)},
    )
    path = tmp_path / "sbox.db"
    ledger = Ledger(path, clock=FakeClock())
    store = EconomicStore(ledger)
    store.commit(
        BN,
        expected_revision=0,
        control=control_of(item, original.runtime.latches, original.runtime.steps),
        allocator=encode_state(AllocatorState(venue=BN, inventory_complete=True)),
        cursors={"complete_ns": original.clock.now_ns},
    )
    ledger.close()
    ledger = Ledger(path, clock=FakeClock())
    try:
        fresh = world()
        GuardShell(
            runtime=fresh.rig.runtime,
            publisher=fresh.rig.publisher,
            schedule=fresh.shell.schedule,
            b1=fresh.b1,
            b2=fresh.shell.b2,
            reader=fresh.reader,  # type: ignore[arg-type]
            writer=fresh.shell.writer,
            economic_store=EconomicStore(ledger),
        )
        restored = fresh.rig.runtime.venues[BN]
        fresh.rig.fakes[BN].balance = D(400)  # a deposit while the old process was down
        restored.equity_read(
            parse_equity(BN, fresh.rig.fakes[BN].equity_body()), fresh.rig.clock.now_ns
        )
        restored.positions_read(
            parse_positions(BN, fresh.rig.fakes[BN].positions_body()), fresh.rig.clock.now_ns
        )
        assert restored.nav == item.nav
        assert restored.economic_source_pending
        assert fresh.rig.publish().facts.venues[BN].total_latch
        assert fresh.rig.publish().facts.venues[BN].entry_blocked
    finally:
        ledger.close()


def test_actual_prior_gate_placement_cannot_boot_with_a_blank_economic_high(tmp_path: Path) -> None:
    (tmp_path / "gate").mkdir(mode=0o700)
    journal = Journal(tmp_path / "gate", boot_id=BOOT_A, clock=FakeClock())
    key = WriteKey(BN.value, "USD_M", support.SYMBOL, own_id("ent"))
    journal.record(key, "r1", WriteState.INTENT, action=WriteAction.PLACE)
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        fresh = world()
        GuardShell(
            runtime=fresh.rig.runtime,
            publisher=fresh.rig.publisher,
            schedule=fresh.shell.schedule,
            b1=fresh.b1,
            b2=fresh.shell.b2,
            reader=fresh.reader,  # type: ignore[arg-type]
            writer=fresh.shell.writer,
            economic_store=EconomicStore(ledger),
            ownership=journal,
        )
        item = fresh.rig.runtime.venues[BN]
        fresh.rig.read_all()
        assert item.nav is None
        assert item.realized_day_net_usd is None
        assert not item.economic_genesis_allowed
        assert fresh.rig.publish().facts.venues[BN].entry_blocked
        assert journal.attempted_instruments(BN.value) == frozenset({("USD_M", support.SYMBOL)})
    finally:
        ledger.close()
        journal.close()


def test_atomic_native_cash_components_do_not_repeat_a_partly_completed_group(
    tmp_path: Path,
) -> None:
    ledger = Ledger(tmp_path / "sbox.db", clock=FakeClock())
    try:
        store = EconomicStore(ledger)
        first = store.commit(
            BN, expected_revision=0, control={}, allocator={}, cursors={}, event=source("native1")
        )
        with pytest.raises(EconomicRevisionChangedError, match="part"):
            store.commit(
                BN,
                expected_revision=first.revision,
                control={},
                allocator={},
                cursors={},
                events=(source("native1"), source("native2")),
                closes=(CashDelta(at_ns=STAMP, amount=F(-10)),),
            )
        assert store.load(BN) == first
        assert not store.seen(BN, source("native2"))
        assert store.day_result(BN, DAY) == (F(0), F(0))
    finally:
        ledger.close()
