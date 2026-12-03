"""Cold production composition protects a signed lost-PRIMARY position before history."""

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from tests.safebox import guard_support as gs
from tests.safebox.gate.fakes import Events, FakeClock, known_clocks, make_gate
from tests.safebox.guard.fakes import FakeExchange, FakeGuardReader, FakeVenue
from trader_safebox import sbx
from trader_safebox.gate.server import Delivered, Undelivered, protect
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.backstops import SqliteStars
from trader_safebox.guard.money import Side
from trader_safebox.guard.shell import (
    GuardProtectSteps,
    GuardShell,
    ReadAnswer,
    ShellParts,
    compose_guard,
    parse_protect,
)
from trader_safebox.ledger import Ledger
from trader_safebox.wire import FaultPhase, Venue


def close_stars(shell: GuardShell) -> None:
    """These compositions own a real stars_path SQLite handle, not a memory-only StarStore."""
    stars = shell.b1.stars()
    assert isinstance(stars, SqliteStars)
    stars.close()


class NativeReads:
    """The existing native reader seam, with keyless venue responses."""

    def __init__(self, account: FakeVenue) -> None:
        self.account = account
        self.guard = FakeGuardReader(account)
        self.paths: list[str] = []

    def ready(self, venue: Venue) -> bool:
        return venue is Venue.BINANCE

    def read(self, venue: Venue, request: object, *, sign_basis_ms: int) -> object:
        del sign_basis_ms
        path = getattr(request, "path", "")
        self.paths.append(path)
        if path == "/fapi/v1/exchangeInfo":
            body = {
                "symbols": [
                    {
                        "symbol": gs.SYMBOL,
                        "pair": gs.SYMBOL,
                        "baseAsset": "BTC",
                        "quoteAsset": "USDT",
                        "marginAsset": "USDT",
                        "status": "TRADING",
                        "contractType": "PERPETUAL",
                        "underlyingType": "COIN",
                        "filters": [
                            {
                                "filterType": "PRICE_FILTER",
                                "tickSize": "0.1",
                                "minPrice": "0.1",
                                "maxPrice": "1000000",
                            },
                            {
                                "filterType": "LOT_SIZE",
                                "stepSize": "0.001",
                                "minQty": "0.001",
                                "maxQty": "1000",
                            },
                        ],
                    }
                ],
            }
            return Delivered(200, {}, json.dumps(body).encode())
        answer = self.guard.read(venue, request)
        if answer is None:
            return Undelivered(FaultPhase.CONNECT)
        assert isinstance(answer, ReadAnswer)
        return Delivered(answer.status, answer.headers, answer.body)


def test_account_stop_with_external_client_is_observed_from_signed_read() -> None:
    body = json.dumps(
        [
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
        ]
    ).encode()
    observed = parse_protect(Venue.BINANCE, body)
    (stop,) = observed[gs.SYMBOL]
    assert stop.client_id == "external-origin"
    assert stop.exchange_id == "87654321"
    assert stop.closes is Side.LONG
    assert stop.quantity == Decimal("0.5")
    assert stop.reduce_only
    assert stop.acknowledged


def test_cold_production_protects_signed_position_without_old_declaration(tmp_path: Path) -> None:
    gate = make_gate(tmp_path / "journal")
    clock = FakeClock()
    ledger = Ledger(tmp_path / "sbox.db", clock=clock)
    account = FakeVenue(venue=Venue.BINANCE, balance=Decimal(200))
    account.open(gs.SYMBOL, "0.5", "100", leverage=10, liq="90")
    exchange = FakeExchange(account=account)
    reader = NativeReads(account)
    config = replace(sbx.production_guard_config(gs.ceilings()), stars_path=tmp_path / "stars.db")
    shell = compose_guard(
        config,
        ShellParts(
            journal=gate.journal,
            dispatcher=exchange,
            reader=reader,  # type: ignore[arg-type]
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
            streams={},
            economic_ledger=ledger,
        ),
    )
    try:
        assert config.meta == {}
        assert shell.b1.stars().known() == ()
        protect(gate.journal, GuardProtectSteps(shell))
        (stop,) = account.open_stops
        assert stop["symbol"] == gs.SYMBOL
        assert stop["side"] == "SELL"
        trigger_price = stop["triggerPrice"]
        assert isinstance(trigger_price, str)
        assert Decimal(0) < Decimal(trigger_price) < Decimal(100)
        assert stop["closePosition"] is True
        assert stop["reduceOnly"] is True
        assert shell.runtime.venues[Venue.BINANCE].economic_pending
        assert "/fapi/v1/userTrades" not in reader.paths
        assert "/fapi/v1/income" not in reader.paths
    finally:
        close_stars(shell)
        gate.journal.close()
        ledger.close()
