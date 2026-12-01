"""A platform-observed stop protects the bot's signed position without a client-id prefix."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import Events, FakeClock, known_clocks, make_gate
from tests.safebox.guard.fakes import FakeExchange, FakeVenue
from tests.safebox.guard.test_lost_primary_cold_production import NativeReads
from trader_safebox import sbx
from trader_safebox.gate.server import protect
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.shell import GuardProtectSteps, ShellParts, compose_guard
from trader_safebox.ledger import Ledger
from trader_safebox.wire import Venue


def test_external_platform_stop_is_adopted_without_another_write(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    account.open_stops.append({
        "algoId": 87654321, "clientAlgoId": "external-origin", "symbol": gs.SYMBOL,
        "side": "SELL", "orderType": "STOP_MARKET", "triggerPrice": "99",
        "workingType": "MARK_PRICE", "closePosition": False, "reduceOnly": True,
        "quantity": "0.5", "priceProtect": False, "positionSide": "BOTH",
    })
    exchange = FakeExchange(account=account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal, dispatcher=exchange, reader=NativeReads(account),  # type: ignore[arg-type]
            clocks=known_clocks(clock), weights=WeightBook(), events=Events(),
            clock=clock, streams={}, economic_ledger=ledger,
        ),
    )
    try:
        # An unrelated star must neither trigger a close nor replace the live platform stop.
        shell.b1.stars().declare(Venue.BINANCE, gs.SYMBOL, Decimal("1"))
        protect(gate.journal, GuardProtectSteps(shell))
        assert shell.b1.stars().proof(Venue.BINANCE, gs.SYMBOL).price == Decimal("99")
        assert len(account.open_stops) == 1
        assert not exchange.seen
        assert shell.runtime.venues[Venue.BINANCE].economic_pending
    finally:
        shell.b1.stars().close()
        gate.journal.close()
        ledger.close()
