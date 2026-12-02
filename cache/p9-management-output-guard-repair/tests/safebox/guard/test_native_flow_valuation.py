"""A later trading loss must not set the issue price of earlier deposit units."""

from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from tests.safebox.gate.fakes import BOOT_A, FakeClock
from tests.safebox.guard import support
from tests.safebox.guard.fakes import FakePosition, FakeVenue
from tests.safebox.guard.test_native_economic_feed import (
    ENTRY,
    EXIT,
    add_deposit,
    make_shell,
    packets,
    run_history_window,
)
from trader_safebox.gate.journal import Journal, WriteAction, WriteKey, WriteState
from trader_safebox.guard.economic_state import EconomicStore
from trader_safebox.guard.view import parse_positions
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Venue


@pytest.mark.parametrize(
    ("deposit_ms", "dense", "foreign"),
    [
        (500, False, False),
        (1500, False, False),
        (500, True, False),
        (3000, False, False),
        (500, False, True),
    ],
    ids=["flat", "open", "split-before-loss", "same-time-close", "unjoined-position"],
)
def test_earlier_native_transfer_uses_proven_pre_flow_valuation(
    tmp_path: Path, *, deposit_ms: int, dense: bool, foreign: bool
) -> None:
    venue = Venue.BINANCE
    gate = tmp_path / "gate"
    gate.mkdir(mode=0o700)
    journal = Journal(gate, boot_id=BOOT_A, clock=FakeClock())
    ledger = Ledger(tmp_path / "sbx.db", clock=FakeClock())
    try:
        for client in (ENTRY, EXIT):
            key = WriteKey("BINANCE", "USD_M", "BTCUSDT", client)
            journal.record(key, client, WriteState.INTENT, action=WriteAction.PLACE)
            journal.record(
                key, client, WriteState.SENT, action=WriteAction.PLACE, status=200, body="{}"
            )
        store = EconomicStore(ledger)
        store.entry_signing(venue, "USD_M", "BTCUSDT", ENTRY, arming=True)
        start_ms = support.NOW_NS // 1_000_000
        reader = packets(venue, start_ms, Fraction(1))
        if dense:
            for index in range(100):
                add_deposit(reader, start_ms + 200 + 6 * index, Fraction(1))
                reader.rows["/fapi/v1/income"][-1].update(
                    {"tranId": 1000 + index, "income": "0.50"}
                )
        else:
            add_deposit(reader, start_ms + deposit_ms, Fraction(1))
        shell = make_shell(venue, reader, store, journal, Fraction(1), deposit=True)
        if foreign:
            peer = FakeVenue(venue)
            peer.positions["BTCUSDT"] = FakePosition(
                "BTCUSDT", Decimal("0.25"), Decimal(100), Decimal(90), Decimal(5), 5
            )
            shell.runtime.venues[venue].positions_read(
                parse_positions(venue, peer.positions_body()), shell.now_ns()
            )
        run_history_window(shell, reader)
        if dense:
            assert shell.runtime.venues[venue].economic_source_pending
            run_history_window(shell, reader)
        item = shell.runtime.venues[venue]
        assert item.nav is not None
        if deposit_ms == 500 and not foreign:
            assert not item.economic_source_pending
            assert item.nav.units == 250
            assert item.equity_basis() == Decimal("236.5")
            assert item.nav.nav(item.equity_basis()) == Fraction(473, 500)
            assert item.nav.total_hwm_nav == item.nav.hwm_nav == 1
            assert item.reference_usd == item.day_start_usd == 250
        else:
            # Either the open-position valuation or same-time transfer/trade order is unknown.
            assert item.economic_source_pending
            assert item.nav.units == 200
            assert item.realized_day_net_usd is None
            assert item.reference_usd == item.day_start_usd == 200
    finally:
        ledger.close()
        journal.close()
