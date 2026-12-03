"""One retained E6 account shared by the SafeBox and Core recovery witnesses."""

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from urllib.parse import parse_qsl

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.wire_facts import WireRequest
from tests.safebox.gate.fakes import Events, FakeClock, known_clocks
from tests.safebox.guard import support
from tests.safebox.guard.test_shell import world
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.server import Delivered, ProtectedPermit, ProtectError, Undelivered
from trader_safebox.gate.weight import WeightBook
from trader_safebox.guard.backstops import SqliteStars
from trader_safebox.guard.closed_results import AllocatorState, Instrument, encode_state
from trader_safebox.guard.economic_state import EconomicStore, control_of
from trader_safebox.guard.shell import (
    GUARD_READS,
    BackstopWriter,
    GuardProtectSteps,
    GuardShell,
    ReadAnswer,
    ReadRow,
)
from trader_safebox.guard.view import ReadKind, parse_equity, parse_positions
from trader_safebox.ledger import Ledger
from trader_safebox.venues.common import CanonicalRequest
from trader_safebox.wire import Family, FaultPhase, Venue


class GuardExchange:
    """The account model adds separately posted native cash to E6's order/fill books."""

    def __init__(self, venue: FakeBinance) -> None:
        self.venue = venue
        self.cash: list[dict[str, object]] = []
        self.writes: list[WireRequest] = []
        self.reads: list[ReadRow] = []

    def post_commission(self, trade: str, fee: Decimal, at_ms: int) -> None:
        self.venue.wallet -= Fraction(fee)
        self.cash.append(
            {
                "symbol": "BTCUSDT",
                "asset": "USDT",
                "incomeType": "COMMISSION",
                "income": str(-fee),
                "tradeId": trade,
                "tranId": len(self.cash) + 1,
                "time": at_ms,
            }
        )

    def ready(self, venue: Venue) -> bool:
        return venue is Venue("BINANCE")

    def send_protected(
        self,
        venue: Venue,
        request: CanonicalRequest,
        *,
        sign_basis_ms: int,
        permit: ProtectedPermit,
    ) -> Delivered | Undelivered:
        try:
            if not permit.consume(venue, request):
                return Undelivered(FaultPhase.CONNECT)
            return self.send(venue, request, sign_basis_ms=sign_basis_ms, protect=True)
        finally:
            permit.retire()

    def send(
        self, venue: Venue, request: CanonicalRequest, *, sign_basis_ms: int, protect: bool
    ) -> Delivered:
        assert self.ready(venue)
        assert protect
        assert sign_basis_ms >= 0
        assert request.path == "/fapi/v1/algoOrder"
        assert request.method == "POST"
        params = tuple(
            parse_qsl(request.query or request.body.decode("ascii"), keep_blank_values=True)
        )
        wire = WireRequest(request.method, request.path, params)
        self.writes.append(wire)
        reply = self.venue.handle(wire)
        return Delivered(reply.status, dict(reply.headers), reply.body)

    def read(self, venue: Venue, row: ReadRow) -> ReadAnswer:
        assert self.ready(venue)
        self.reads.append(row)
        if row.path == "/fapi/v3/account":
            wallet = str(
                Decimal(self.venue.wallet.numerator) / Decimal(self.venue.wallet.denominator)
            )
            return ReadAnswer(
                200,
                json.dumps(
                    {
                        "assets": [
                            {"asset": "USDT", "walletBalance": wallet, "marginBalance": wallet}
                        ]
                    }
                ).encode("ascii"),
            )
        if row.path == "/fapi/v1/income":
            found = [
                item
                for item in self.cash
                if int(row.params["startTime"])
                <= int(str(item["time"]))
                <= int(row.params["endTime"])
                and all(
                    item[key] == row.params[key]
                    for key in ("symbol", "incomeType")
                    if key in row.params
                )
            ]
            return ReadAnswer(200, json.dumps(found).encode("ascii"))
        reply = self.venue.handle(WireRequest("GET", row.path, tuple(row.params.items())))
        return ReadAnswer(reply.status, reply.body)


def signed_baseline(
    path: Path, client: str, at_ns: int, trigger: Decimal, exchange: GuardExchange
) -> None:
    rig = support.rig(Venue("BINANCE"), unrestored=True)
    ledger = Ledger(path / "sbox.sqlite", clock=FakeClock(at_ns))
    try:
        venue = Venue("BINANCE")
        item = rig.runtime.venues[venue]
        equity = exchange.read(venue, GUARD_READS[venue][ReadKind.EQUITY])
        flat = exchange.read(venue, GUARD_READS[venue][ReadKind.POSITIONS])
        assert equity.status == 200
        assert flat.status == 200
        item.equity_read(parse_equity(venue, equity.body), at_ns)
        item.positions_read(parse_positions(venue, flat.body), at_ns)
        assert not item.positions
        assert item.day_index is not None
        store = EconomicStore(ledger)
        store.commit(
            venue,
            expected_revision=0,
            control=control_of(item, rig.runtime.latches, rig.runtime.steps),
            allocator=encode_state(AllocatorState(venue=venue, inventory_complete=True)),
            cursors={"genesis_ns": at_ns},
        )
        store.entry_signing(venue, "USD_M", "BTCUSDT", client, arming=True, declared_stop=trigger)
    finally:
        ledger.close()


def prelisten(  # noqa: PLR0915 -- One native guard/venue proof and cleanup lifetime.
    path: Path, exchange: GuardExchange, journal: Journal, at_ns: int, trigger: Decimal
) -> str:
    venue = Venue("BINANCE")
    stars = SqliteStars(path / "stars.sqlite")
    clock = FakeClock(at_ns)
    ledger = Ledger(path / "sbox.sqlite", clock=clock)
    try:
        model = world(stars=stars, journal=journal)
        item = model.rig.runtime.venues[venue]
        model.rig.clock.now_ns = at_ns
        symbol = "BTCUSDT"
        instrument = Instrument(
            venue=venue,
            segment="USD_M",
            symbol=symbol,
            settle_asset="USDT",
            quantity_multiplier=Fraction(1),
            family=Family.CRYPTO_PERPETUAL,
        )
        item.meta = {symbol: replace(item.meta[support.SYMBOL], economic=instrument)}
        model.rig.feed_marks("60000")
        writer = BackstopWriter(
            journal=journal,
            dispatcher=exchange,
            clocks=known_clocks(clock),
            weights=WeightBook(),
            events=Events(),
            clock=clock,
        )
        shell = GuardShell(
            runtime=model.rig.runtime,
            publisher=model.rig.publisher,
            schedule=model.shell.schedule,
            b1=model.b1,
            b2=model.shell.b2,
            reader=exchange,
            writer=writer,
            events=model.events,
            economic_store=EconomicStore(ledger),
            ownership=journal,
        )
        steps = GuardProtectSteps(shell)
        try:
            assert steps.restore(venue).value == "RESTORED"
        except ProtectError as error:
            error.add_note(
                f"SafeBox economic history {model.events.rows!r}; native reads {exchange.reads!r}"
            )
            raise
        (entry,) = (
            row
            for row in exchange.venue.orders.values()
            if row.segment == "fapi" and row.symbol == symbol and not row.reduce_only
        )
        assert EconomicStore(ledger).entry_stop(venue, "USD_M", symbol, entry.client_id) == trigger
        initial_writes = len(exchange.writes)
        risk = shell._temporary_risk.get((venue, symbol))
        assert steps.cover(venue)
        (stop,) = exchange.venue.algos.values()
        assert stop.status == "NEW"
        answer = exchange.read(venue, GUARD_READS[venue][ReadKind.PROTECT])
        assert answer.status == 200
        (observed,) = json.loads(answer.body)
        signed_quantity = exchange.venue.positions["fapi", symbol]
        assert observed["algoId"] == stop.identity
        assert observed["clientAlgoId"] == stop.client_id
        assert observed["symbol"] == symbol
        assert observed["side"] == ("SELL" if signed_quantity > 0 else "BUY")
        assert observed["positionSide"] == "BOTH"
        assert observed["algoStatus"] == "NEW"
        assert observed["orderType"] == "STOP_MARKET"
        assert observed["workingType"] == "MARK_PRICE"
        assert observed["priceProtect"] is False
        assert observed["closePosition"] is True or (
            observed["reduceOnly"] is True
            and Fraction(observed["quantity"]) >= abs(signed_quantity)
        )
        actual_stop = Fraction(observed["triggerPrice"])
        mark = exchange.venue.mark["fapi", symbol]
        assert actual_stop < mark if signed_quantity > 0 else actual_stop > mark
        if len(exchange.writes) > initial_writes:
            assert risk is not None
            facts, _chosen = risk
            (fill,) = exchange.venue.fills
            assert facts.entry == Decimal(str(fill["price"]))
            assert Fraction(facts.quantity) == abs(signed_quantity)
            assert facts.canary_step is None
            assert facts.known_budget_usd is None
            entry_price = Fraction(facts.entry)
            fee, slippage = Fraction(facts.fee), Fraction(facts.slippage)
            actual_w = (
                abs(signed_quantity)
                * Fraction(facts.quantity_multiplier)
                * (
                    abs(entry_price - actual_stop)
                    + fee * (entry_price + actual_stop)
                    + slippage * actual_stop
                )
            )
            assert actual_w <= Fraction(facts.equity) * Fraction(facts.risk_fraction)
        return stop.client_id
    finally:
        ledger.close()
        stars.close()
