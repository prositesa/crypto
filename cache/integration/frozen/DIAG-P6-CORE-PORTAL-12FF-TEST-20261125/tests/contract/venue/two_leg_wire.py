"""MV23 test adapters: the coordinator's LegVenue port spoken over the wire of the three Fakes.

Owner document: .cache/mv-design/PLAN.md task MV23 ("Tests: FakeBinance (SL-C2 perpetual against
quarterly) and FakeBybit plus FakeOKX (SL-C7)"). These are TEST adapters, not the production
VenueBundle of MV21: each turns one LegOrder or LegStop into the venue's own write request
(FakeBinance POST /fapi/v1/order and /fapi/v1/algoOrder; FakeBybit /v5/order/create, signed;
FakeOKX /api/v5/trade/order and /order-algo, signed) and reads the answers back from the venue's
own read endpoints, so a test asserts what each Fake recorded, never what the coordinator
believes. A transport fault (faults.WireFaultError) is the venue being unreachable: CONNECT means
nothing left (NOT_SENT), a lost answer means UNKNOWN; a refusal answer is NOT_SENT. Each stop's
trigger type comes from ``LegStop.working_type`` (MARK_PRICE: the venue's mark), and a CLEANUP
cancel (``LegCancel``) is answered KNOWN once the stop's client id no longer rests (cancelled, or
absent, or already triggered). The Fakes answer at once, so ``deadline_ns`` bounds nothing here.

Liquidity scripts: FakeBinance and FakeOKX match only scripted fills, so a reduce-only close
scripts its own fill of what the position can close at the mark (a liquid book for the SYSTEM
closes); entries fill only what the test scripted. FakeBybit matches its LIVE-captured book.
FakeBinance and FakeOKX keep no matching depth, so their visible depth is the test's
``visible`` fact; FakeBybit's is read from the book it matches against.
"""

import json
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Final, cast

from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.bybit_venue import CANCEL, CREATE, POSITIONS, REALTIME, FakeBybit
from tests.contract.venue.bybit_wire_facts import NS_PER_MS as BYBIT_NS_PER_MS
from tests.contract.venue.bybit_wire_facts import BybitRequest, signed_get, signed_post
from tests.contract.venue.faults import WireFaultError
from tests.contract.venue.fixtures import request
from tests.contract.venue.okx_venue import (
    WRITE_ALGO,
    WRITE_CANCEL_ALGOS,
    WRITE_ORDER,
    FakeOKX,
    ScriptFill,
    world_ms,
)
from tests.contract.venue.okx_wire_facts import OkxKey, OkxRequest, signed_request, signed_write
from tests.contract.venue.wire_facts import ScriptFill as BinanceFill
from tests.contract.venue.wire_facts import WireReply
from trader.execution.two_leg import (
    LegCancel,
    LegFill,
    LegOrder,
    LegOutcome,
    LegPlan,
    LegStop,
    LegView,
    VenueHealth,
)
from trader_domain.exchange_models import Side, WorkingType
from trader_domain.venues import InstrumentKey

HTTP_OK: Final = 200
BINANCE_ABSENT: Final = -2013
"""Binance "Order does not exist"."""
BINANCE_NOT_WORKING: Final = -2011
"""Binance "Unknown order sent" (the algo order is no longer working)."""
_BINANCE_WORKING: Final = {WorkingType.MARK_PRICE: "MARK_PRICE"}
_BYBIT_TRIGGER: Final = {WorkingType.MARK_PRICE: "MarkPrice"}
_OKX_TRIGGER: Final = {WorkingType.MARK_PRICE: "mark"}
OKX_ABSENT: Final = "51603"
"""OKX "Order does not exist."."""


def _text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _decimal(value: object) -> Decimal:
    return Decimal(str(value))


def _exact(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _json(reply: WireReply) -> object:
    return json.loads(reply.body)


def _fault(error: WireFaultError) -> LegOutcome:
    """CONNECT: nothing left the client. Any later loss: the request may have executed."""
    return LegOutcome.NOT_SENT if error.phase == "CONNECT" else LegOutcome.UNKNOWN


def _down() -> LegView:
    return LegView(health=VenueHealth.UNKNOWN)


# -- FakeBinance (USD-M; SL-C2) ------------------------------------------------------------------


@dataclass(slots=True)
class BinanceLegs:
    """Both legs of SL-C2 on the one FakeBinance account (fapi; signatures off in this world)."""

    venue: FakeBinance
    visible: dict[InstrumentKey, Decimal] = field(default_factory=dict[InstrumentKey, Decimal])

    def _send(self, method: str, leaf: str, params: dict[str, str], version: str = "v1") -> object:
        return _json(self.venue.handle(request(method, leaf, params, version=version)))

    async def depth(self, leg: LegPlan, *, deadline_ns: int) -> Decimal | None:
        del deadline_ns
        return self.visible.get(leg.instrument)

    def _answer(self, order: LegOrder, params: dict[str, str]) -> LegFill:
        try:
            reply = self.venue.handle(request("POST", "order", params))
        except WireFaultError as error:
            return LegFill(client_id=order.client_id, outcome=_fault(error))
        if reply.status != HTTP_OK:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        body = cast("dict[str, object]", _json(reply))
        return LegFill(
            client_id=order.client_id,
            outcome=LegOutcome.KNOWN,
            filled=_decimal(body["executedQty"]).normalize(),
        )

    async def enter(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        assert order.cap_price is not None
        return self._answer(
            order,
            {
                "symbol": order.instrument.symbol,
                "side": order.side.value,
                "type": "LIMIT",
                "timeInForce": "IOC",
                "quantity": _text(order.quantity),
                "price": _text(order.cap_price),
                "newClientOrderId": order.client_id,
                "newOrderRespType": "RESULT",
            },
        )

    async def reduce(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        key = ("fapi", order.instrument.symbol)
        closable = min(order.quantity, abs(_exact(self.venue.positions.get(key, Fraction(0)))))
        if closable > 0:
            mark = _text(_exact(self.venue.mark[key]))
            fill = BinanceFill(_text(closable), mark, None, None)
            self.venue.schedule_fills(order.client_id, (fill,))
        return self._answer(
            order,
            {
                "symbol": order.instrument.symbol,
                "side": order.side.value,
                "type": "MARKET",
                "quantity": _text(closable if closable > 0 else order.quantity),
                "reduceOnly": "true",
                "newClientOrderId": order.client_id,
                "newOrderRespType": "RESULT",
            },
        )

    async def protect(self, stop: LegStop, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        params = {
            "algoType": "CONDITIONAL",
            "symbol": stop.instrument.symbol,
            "side": stop.side.value,
            "type": "STOP_MARKET",
            "quantity": _text(stop.quantity),
            "triggerPrice": _text(stop.trigger_price),
            "workingType": _BINANCE_WORKING[stop.working_type],
            "reduceOnly": "true",
            "clientAlgoId": stop.client_id,
        }
        try:
            reply = self.venue.handle(request("POST", "algoOrder", params))
        except WireFaultError as error:
            return LegFill(client_id=stop.client_id, outcome=_fault(error))
        outcome = LegOutcome.KNOWN if reply.status == HTTP_OK else LegOutcome.NOT_SENT
        return LegFill(client_id=stop.client_id, outcome=outcome)

    async def cancel(self, cancel: LegCancel, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        params = {"symbol": cancel.instrument.symbol, "clientAlgoId": cancel.client_id}
        try:
            reply = self.venue.handle(request("DELETE", "algoOrder", params))
        except WireFaultError as error:
            return LegFill(client_id=cancel.client_id, outcome=_fault(error))
        body = cast("dict[str, object]", _json(reply))
        gone = reply.status == HTTP_OK or body.get("code") in {BINANCE_ABSENT, BINANCE_NOT_WORKING}
        outcome = LegOutcome.KNOWN if gone else LegOutcome.UNKNOWN
        return LegFill(client_id=cancel.client_id, outcome=outcome)

    async def resolve(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        params = {"symbol": order.instrument.symbol, "origClientOrderId": order.client_id}
        try:
            reply = self.venue.handle(request("GET", "order", params))
        except WireFaultError:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.UNKNOWN)
        body = cast("dict[str, object]", _json(reply))
        if reply.status != HTTP_OK:
            absent = body.get("code") == BINANCE_ABSENT
            outcome = LegOutcome.NOT_SENT if absent else LegOutcome.UNKNOWN
            return LegFill(client_id=order.client_id, outcome=outcome)
        return LegFill(
            client_id=order.client_id,
            outcome=LegOutcome.KNOWN,
            filled=_decimal(body["executedQty"]).normalize(),
        )

    async def observe(self, leg: LegPlan, stop: LegStop | None, *, deadline_ns: int) -> LegView:
        del deadline_ns
        symbol = leg.instrument.symbol
        try:
            risk = self._send("GET", "positionRisk", {"symbol": symbol}, "v3")
            algos = cast(
                "list[dict[str, object]]", self._send("GET", "openAlgoOrders", {"symbol": symbol})
            )
        except WireFaultError:
            return _down()
        rows = cast("list[dict[str, object]]", risk)
        row = rows[0] if rows else {"positionAmt": "0"}
        return LegView(
            health=VenueHealth.CONNECTED,
            position=_decimal(row["positionAmt"]),
            mark=_decimal(row["markPrice"]) if "markPrice" in row else None,
            stop_live=None
            if stop is None
            else any(algo.get("clientAlgoId") == stop.client_id for algo in algos),
        )


# -- FakeBybit (linear; SL-C7) -------------------------------------------------------------------


@dataclass(slots=True)
class BybitLegs:
    """FakeBybit's linear account. Order/create is asynchronous (the state appears ack_lag_ms
    later), so every write waits the venue's ack lag on its own clock before reading back."""

    venue: FakeBybit

    def _handle(self, built: BybitRequest) -> dict[str, object]:
        return cast("dict[str, object]", _json(self.venue.handle(built)))

    def _settle(self) -> None:
        clock = self.venue.clock
        advance = getattr(clock, "advance_ns")  # noqa: B009 - the Fake's ManualClock
        advance(self.venue.settings.ack_lag_ms * BYBIT_NS_PER_MS)

    def _row(self, symbol: str, link: str) -> dict[str, object] | None:
        pairs = (("category", "linear"), ("symbol", symbol), ("orderLinkId", link))
        body = self._handle(signed_get(REALTIME, pairs, timestamp_ms=self.venue.server_ms()))
        rows = cast("list[dict[str, object]]", cast("dict[str, object]", body["result"])["list"])
        return rows[0] if rows else None

    async def depth(self, leg: LegPlan, *, deadline_ns: int) -> Decimal | None:
        del deadline_ns
        bids, asks = self.venue.depth.get(leg.instrument.symbol, ([], []))
        buy = leg.side is Side.BUY
        cap = Fraction(str(leg.cap_price))
        inside = Fraction(0)
        for price, quantity in asks if buy else bids:
            if (price <= cap) if buy else (price >= cap):
                inside += quantity
        return _exact(inside)

    def _create(self, client_id: str, body: dict[str, object]) -> LegFill:
        try:
            ack = self._handle(signed_post(CREATE, body, timestamp_ms=self.venue.server_ms()))
        except WireFaultError as error:
            return LegFill(client_id=client_id, outcome=_fault(error))
        if ack.get("retCode") != 0:
            return LegFill(client_id=client_id, outcome=LegOutcome.NOT_SENT)
        self._settle()
        return self._known(client_id, str(body["symbol"]))

    def _known(self, client_id: str, symbol: str) -> LegFill:
        row = self._row(symbol, client_id)
        if row is None:
            return LegFill(client_id=client_id, outcome=LegOutcome.UNKNOWN)
        return LegFill(
            client_id=client_id,
            outcome=LegOutcome.KNOWN,
            filled=_decimal(row["cumExecQty"]).normalize(),
        )

    def _order_body(self, order: LegOrder) -> dict[str, object]:
        return {
            "category": "linear",
            "symbol": order.instrument.symbol,
            "side": "Buy" if order.side is Side.BUY else "Sell",
            "qty": _text(order.quantity),
            "orderLinkId": order.client_id,
            "positionIdx": 0,
            "reduceOnly": order.reduce_only,
        }

    async def enter(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        assert order.cap_price is not None
        body = self._order_body(order) | {
            "orderType": "Limit",
            "price": _text(order.cap_price),
            "timeInForce": "IOC",
        }
        return self._create(order.client_id, body)

    async def reduce(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        return self._create(order.client_id, self._order_body(order) | {"orderType": "Market"})

    async def protect(self, stop: LegStop, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        body: dict[str, object] = {
            "category": "linear",
            "symbol": stop.instrument.symbol,
            "side": "Buy" if stop.side is Side.BUY else "Sell",
            "orderType": "Market",
            "qty": _text(stop.quantity),
            "triggerPrice": _text(stop.trigger_price),
            "triggerDirection": 1 if stop.side is Side.BUY else 2,
            "triggerBy": _BYBIT_TRIGGER[stop.working_type],
            "orderLinkId": stop.client_id,
            "positionIdx": 0,
            "reduceOnly": True,
            "closeOnTrigger": True,
        }
        fill = self._create(stop.client_id, body)
        if fill.outcome is LegOutcome.KNOWN:
            return LegFill(client_id=stop.client_id, outcome=LegOutcome.KNOWN)
        return fill

    async def cancel(self, cancel: LegCancel, *, deadline_ns: int) -> LegFill:
        """order/cancel by orderLinkId (asynchronous: read back after the ack lag)."""
        del deadline_ns
        symbol = cancel.instrument.symbol
        body: dict[str, object] = {
            "category": "linear",
            "symbol": symbol,
            "orderLinkId": cancel.client_id,
        }
        try:
            self._handle(signed_post(CANCEL, body, timestamp_ms=self.venue.server_ms()))
            self._settle()
            row = self._row(symbol, cancel.client_id)
        except WireFaultError as error:
            return LegFill(client_id=cancel.client_id, outcome=_fault(error))
        resting = row is not None and row["orderStatus"] == "Untriggered"
        outcome = LegOutcome.UNKNOWN if resting else LegOutcome.KNOWN
        return LegFill(client_id=cancel.client_id, outcome=outcome)

    async def resolve(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        try:
            self._settle()
            fill = self._known(order.client_id, order.instrument.symbol)
        except WireFaultError:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.UNKNOWN)
        if fill.outcome is LegOutcome.UNKNOWN:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        return fill

    async def observe(self, leg: LegPlan, stop: LegStop | None, *, deadline_ns: int) -> LegView:
        del deadline_ns
        symbol = leg.instrument.symbol
        pairs = (("category", "linear"), ("symbol", symbol))
        try:
            body = self._handle(signed_get(POSITIONS, pairs, timestamp_ms=self.venue.server_ms()))
            stop_row = None if stop is None else self._row(symbol, stop.client_id)
        except WireFaultError:
            return _down()
        rows = cast("list[dict[str, object]]", cast("dict[str, object]", body["result"])["list"])
        row = rows[0]
        size = _decimal(row["size"])
        signed = -size if row["side"] == "Sell" else size
        return LegView(
            health=VenueHealth.CONNECTED,
            position=signed,
            mark=_exact(self.venue.marks[symbol]),
            stop_live=None
            if stop is None
            else stop_row is not None and stop_row["orderStatus"] == "Untriggered",
        )


# -- FakeOKX (SWAP, net mode; SL-C7) -------------------------------------------------------------


@dataclass(slots=True)
class OkxLegs:
    """FakeOKX's SWAP account in net mode; sizes are contracts of ctVal coin each."""

    venue: FakeOKX
    key: OkxKey
    visible: dict[InstrumentKey, Decimal] = field(default_factory=dict[InstrumentKey, Decimal])

    def _ct_val(self, instrument: InstrumentKey) -> Decimal:
        return _decimal(self.venue._records[instrument.symbol]["ctVal"])

    def _get(self, path: str, params: tuple[tuple[str, str], ...]) -> dict[str, object]:
        built: OkxRequest = signed_request(
            path, params, key=self.key, timestamp_ms=world_ms(self.venue)
        )
        return cast("dict[str, object]", _json(self.venue.handle(built)))

    def _post(self, path: str, document: dict[str, object]) -> dict[str, object]:
        built = signed_write(path, document, key=self.key, timestamp_ms=world_ms(self.venue))
        return cast("dict[str, object]", _json(self.venue.handle(built)))

    async def depth(self, leg: LegPlan, *, deadline_ns: int) -> Decimal | None:
        del deadline_ns
        return self.visible.get(leg.instrument)

    def _contracts(self, instrument: InstrumentKey, quantity: Decimal) -> str:
        return _text(quantity / self._ct_val(instrument))

    def _place(self, order: LegOrder, document: dict[str, object]) -> LegFill:
        try:
            answer = self._post(WRITE_ORDER, document)
        except WireFaultError as error:
            return LegFill(client_id=order.client_id, outcome=_fault(error))
        rows = cast("list[dict[str, object]]", answer.get("data", []))
        if answer.get("code") != "0" or not rows or rows[0].get("sCode") != "0":
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        return self._known(order)

    def _known(self, order: LegOrder) -> LegFill:
        params = (("instId", order.instrument.symbol), ("clOrdId", order.client_id))
        answer = self._get("/api/v5/trade/order", params)
        rows = cast("list[dict[str, object]]", answer.get("data", []))
        if answer.get("code") == OKX_ABSENT:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.NOT_SENT)
        if answer.get("code") != "0" or not rows:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.UNKNOWN)
        filled = _decimal(rows[0]["accFillSz"]) * self._ct_val(order.instrument)
        return LegFill(
            client_id=order.client_id, outcome=LegOutcome.KNOWN, filled=filled.normalize()
        )

    def _document(self, order: LegOrder) -> dict[str, object]:
        return {
            "clOrdId": order.client_id,
            "instId": order.instrument.symbol,
            "side": "buy" if order.side is Side.BUY else "sell",
            "sz": self._contracts(order.instrument, order.quantity),
            "tdMode": "cross",
        }

    async def enter(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        assert order.cap_price is not None
        document = self._document(order) | {"ordType": "ioc", "px": _text(order.cap_price)}
        return self._place(order, document)

    async def reduce(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        position = self.venue.positions.get(order.instrument.symbol)
        held = abs(position.pos) if position is not None else Fraction(0)
        wanted = Fraction(self._contracts(order.instrument, order.quantity))
        closable = min(held, wanted)
        if closable > 0:
            mark = self.venue.market(order.instrument.symbol).mark
            self.venue.script_fills(order.client_id, (ScriptFill(closable, mark),))
        document = self._document(order) | {"ordType": "market", "reduceOnly": True}
        return self._place(order, document)

    async def protect(self, stop: LegStop, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        document: dict[str, object] = {
            "algoClOrdId": stop.client_id,
            "instId": stop.instrument.symbol,
            "ordType": "conditional",
            "side": "buy" if stop.side is Side.BUY else "sell",
            "sz": self._contracts(stop.instrument, stop.quantity),
            "tdMode": "cross",
            "reduceOnly": True,
            "slTriggerPx": _text(stop.trigger_price),
            "slOrdPx": "-1",
            "slTriggerPxType": _OKX_TRIGGER[stop.working_type],
        }
        try:
            answer = self._post(WRITE_ALGO, document)
        except WireFaultError as error:
            return LegFill(client_id=stop.client_id, outcome=_fault(error))
        rows = cast("list[dict[str, object]]", answer.get("data", []))
        accepted = answer.get("code") == "0" and bool(rows) and rows[0].get("sCode") == "0"
        outcome = LegOutcome.KNOWN if accepted else LegOutcome.NOT_SENT
        return LegFill(client_id=stop.client_id, outcome=outcome)

    async def cancel(self, cancel: LegCancel, *, deadline_ns: int) -> LegFill:
        """cancel-algos by algoClOrdId, then the pending algo list decides."""
        del deadline_ns
        inst = cancel.instrument.symbol
        document = [{"instId": inst, "algoClOrdId": cancel.client_id}]
        try:
            built = signed_write(
                WRITE_CANCEL_ALGOS, document, key=self.key, timestamp_ms=world_ms(self.venue)
            )
            self.venue.handle(built)
            pending = self._get(
                "/api/v5/trade/orders-algo-pending", (("ordType", "conditional"), ("instId", inst))
            )
        except WireFaultError as error:
            return LegFill(client_id=cancel.client_id, outcome=_fault(error))
        algos = cast("list[dict[str, object]]", pending.get("data", []))
        resting = any(algo.get("algoClOrdId") == cancel.client_id for algo in algos)
        outcome = LegOutcome.UNKNOWN if resting else LegOutcome.KNOWN
        return LegFill(client_id=cancel.client_id, outcome=outcome)

    async def resolve(self, order: LegOrder, *, deadline_ns: int) -> LegFill:
        del deadline_ns
        try:
            return self._known(order)
        except WireFaultError:
            return LegFill(client_id=order.client_id, outcome=LegOutcome.UNKNOWN)

    async def observe(self, leg: LegPlan, stop: LegStop | None, *, deadline_ns: int) -> LegView:
        del deadline_ns
        inst = leg.instrument.symbol
        try:
            positions = self._get("/api/v5/account/positions", (("instId", inst),))
            pending = self._get(
                "/api/v5/trade/orders-algo-pending", (("ordType", "conditional"), ("instId", inst))
            )
        except WireFaultError:
            return _down()
        rows = cast("list[dict[str, object]]", positions.get("data", []))
        contracts = _decimal(rows[0]["pos"]) if rows and rows[0].get("pos") else Decimal(0)
        algos = cast("list[dict[str, object]]", pending.get("data", []))
        return LegView(
            health=VenueHealth.CONNECTED,
            position=contracts * self._ct_val(leg.instrument),
            mark=_exact(self.venue.market(inst).mark),
            stop_live=None
            if stop is None
            else any(algo.get("algoClOrdId") == stop.client_id for algo in algos),
        )
