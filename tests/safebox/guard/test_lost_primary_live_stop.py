"""A platform-observed stop protects the bot's signed position without a client-id prefix."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import Events, FakeClock, known_clocks, make_gate
from tests.safebox.guard.fakes import FakeExchange, FakeVenue
from tests.safebox.guard.test_lost_primary_cold_production import NativeReads
from trader_safebox import sbx
from trader_safebox.gate.server import ProtectError, protect
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.shell import GuardProtectSteps, ShellParts, compose_guard
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    from trader_safebox.guard.backstops import SqliteStars


def test_external_platform_stop_is_adopted_without_another_write(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    account.open_stops.append(
        {
            "algoId": 87654321,
            "clientAlgoId": "external-origin",
            "symbol": gs.SYMBOL,
            "side": "SELL",
            "orderType": "STOP_MARKET",
            "triggerPrice": "99",
            "workingType": "MARK_PRICE",
            "closePosition": False,
            "reduceOnly": True,
            "quantity": "0.5",
            "priceProtect": False,
            "positionSide": "BOTH",
            "algoStatus": "NEW",
            "actualOrderId": "",
            "timeInForce": "GTC",
        }
    )
    exchange = FakeExchange(account=account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal,
            dispatcher=exchange,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    try:
        # An unrelated star must neither trigger a close nor replace the live platform stop.
        shell.b1.stars().declare(Venue.BINANCE, gs.SYMBOL, Decimal(1))
        protect(gate.journal, GuardProtectSteps(shell))
        assert shell.b1.stars().proof(Venue.BINANCE, gs.SYMBOL).price == Decimal(99)
        assert len(account.open_stops) == 1
        assert not exchange.seen
        assert shell.runtime.venues[Venue.BINANCE].economic_pending
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        gate.journal.close()
        ledger.close()


def test_partial_platform_stop_does_not_block_protection_of_remainder(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    account.open_stops.append(
        {
            "algoId": 87654321,
            "clientAlgoId": "external-origin",
            "symbol": gs.SYMBOL,
            "side": "SELL",
            "orderType": "STOP_MARKET",
            "triggerPrice": "99",
            "workingType": "MARK_PRICE",
            "closePosition": False,
            "reduceOnly": True,
            "quantity": "0.2",
            "priceProtect": False,
            "positionSide": "BOTH",
            "algoStatus": "NEW",
            "actualOrderId": "",
            "timeInForce": "GTC",
        }
    )
    exchange = FakeExchange(account=account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal,
            dispatcher=exchange,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    try:
        protect(gate.journal, GuardProtectSteps(shell))
        assert len(account.open_stops) == 2
        assert len(exchange.algo_posts()) == 1
        assert account.open_stops[0]["algoId"] == 87654321
        assert account.open_stops[1]["closePosition"] is True
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        gate.journal.close()
        ledger.close()


def test_unclassifiable_platform_stop_blocks_duplicate_for_its_instrument(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    account.open_stops.append(
        {
            "algoId": 87654321,
            "clientAlgoId": "external-origin",
            "symbol": gs.SYMBOL,
            "side": "SELL",
            "orderType": "STOP_MARKET",
            "triggerPrice": "99",
            "workingType": "MARK_PRICE",
            "closePosition": False,
            "reduceOnly": True,
            "quantity": "0.5",
            "positionSide": "BOTH",
            "algoStatus": "NEW",
            "actualOrderId": "",
            "timeInForce": "GTC",
            # priceProtect was not observed; the order's actual protective form is unknown.
        }
    )
    exchange = FakeExchange(account=account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal,
            dispatcher=exchange,
            reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    try:
        with pytest.raises(ProtectError, match="uncovered"):
            protect(gate.journal, GuardProtectSteps(shell))
        assert not exchange.algo_posts()
        assert shell.runtime.venues[Venue.BINANCE].uncertain_protect == {gs.SYMBOL}
        assert abs(account.positions[gs.SYMBOL].qty) == Decimal("0.5")
    finally:
        cast("SqliteStars", shell.b1.stars()).close()
        gate.journal.close()
        ledger.close()
