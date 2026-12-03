"""The minimal venue fakes of the SI6 guard tests (until MV11 and MV16 land).

Each ``FakeVenue`` keeps one venue's account (balances, positions, open stops, leverage, the key's
permission answer) and answers the guard's own reads with bodies in that venue's documented
shape (the field maps of guard/view.py and consent/permissions.py). Writes the guard tests need
(leverage, a position change) change the account the way the venue would. No socket, no key,
no secret: the guard modules take bodies, so the fake hands them bodies.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING
from urllib.parse import parse_qsl

from trader_safebox.gate.server import Delivered, ProtectedPermit, Undelivered
from trader_safebox.wire import FaultPhase, Venue

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_safebox.guard.shell import ReadAnswer
    from trader_safebox.venues.common import CanonicalRequest

D = Decimal


@dataclass
class FakePosition:
    symbol: str
    qty: Decimal
    """Signed: positive long, negative short."""
    entry: Decimal
    liquidation: Decimal
    margin: Decimal
    leverage: int


@dataclass
class FakeVenue:
    venue: Venue
    balance: Decimal = Decimal(200)
    positions: dict[str, FakePosition] = field(default_factory=dict)
    leverage: dict[str, int] = field(default_factory=dict)
    resting: set[str] = field(default_factory=set)
    permission_status: int | None = 200
    permission_on: bool = False
    permission_body: str | None = None
    unknown_token: bool = False
    ip_list: tuple[str, ...] = ("84.8.101.215",)
    sent: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    unified_balances: bool | None = False
    usdt_usd: Decimal = Decimal(1)
    maker_protected: dict[str, int] = field(default_factory=dict)
    fills: list[dict[str, object]] = field(default_factory=list)
    log: list[dict[str, object]] = field(default_factory=list)
    pnl: dict[str, str] = field(default_factory=dict)
    """Kraken's PnL currency per symbol (absent: the account default, not USD)."""
    open_stops: list[dict[str, object]] = field(default_factory=list)
    """Binance's open algo conditionals (openAlgoOrders rows)."""

    def protect_body(self) -> str:
        return json.dumps(self.open_stops)

    # --- Kraken's own reads and feed (6.D) -----------------------------------------------------

    def balances_frame(self) -> str:
        frame: dict[str, object] = {"feed": "balances", "flex_futures": {"currencies": {}}}
        if self.unified_balances is not None:
            frame["unified_balances"] = self.unified_balances
        return json.dumps(frame)

    def instruments_body(self) -> str:
        rows = [
            {
                "symbol": s,
                "tradeable": True,
                "makerProtectionMillis": self.maker_protected.get(s, 0),
            }
            for s in sorted({*self.leverage, *self.maker_protected})
        ]
        return json.dumps({"result": "success", "instruments": rows})

    def tickers_body(self) -> str:
        rows = [{"symbol": "PF_USDTUSD", "indexPrice": str(self.usdt_usd)}]
        return json.dumps({"result": "success", "tickers": rows})

    def fill(self, client_id: str, fee_rate: str, *, at_ms: int, qty: str = "0.01",
             price: str = "100") -> None:  # fmt: skip
        """One execution of ``client_id`` at ``fee_rate`` (feeCalculationInfo.percentageFee)."""
        fee = str(D(fee_rate) * D(qty) * D(price))
        self.fills.append(
            {
                "uid": f"ex-{len(self.fills)}",
                "timestamp": at_ms,
                "event": {
                    "execution": {
                        "execution": {
                            "uid": f"x-{len(self.fills)}",
                            "timestamp": at_ms,
                            "quantity": qty,
                            "price": price,
                            "fee": fee,
                            "feeCalculationInfo": {"percentageFee": fee_rate},
                            "takerOrder": {"clientId": client_id, "tradeable": "PF_XBTUSD"},
                            "makerOrder": {"clientId": "someone-else"},
                        }
                    }
                },
            }
        )

    def pnl_body(self) -> str:
        rows = [{"symbol": s, "pnlCurrency": c} for s, c in sorted(self.pnl.items())]
        return json.dumps({"result": "success", "preferences": rows})

    def executions_body(self) -> str:
        return json.dumps({"elements": self.fills})

    def account_log_body(self) -> str:
        return json.dumps({"logs": self.log})

    # --- reads -------------------------------------------------------------------------------

    def positions_body(self) -> str:
        rows = list(self.positions.values())
        if self.venue is Venue.BINANCE:
            return json.dumps(
                [
                    {
                        "symbol": p.symbol,
                        "positionSide": "BOTH",
                        "positionAmt": str(p.qty),
                        "entryPrice": str(p.entry),
                        "markPrice": str(p.entry),
                        "liquidationPrice": str(p.liquidation),
                        "isolatedMargin": str(p.margin),
                        "isolatedWallet": str(p.margin),
                        "marginAsset": "USDT",
                        "updateTime": 0,
                    }
                    for p in rows
                ]
            )
        if self.venue is Venue.BYBIT:
            items = [
                {
                    "symbol": p.symbol,
                    "positionIdx": 0,
                    "side": "Buy" if p.qty > 0 else "Sell",
                    "size": str(abs(p.qty)),
                    "avgPrice": str(p.entry),
                    "markPrice": str(p.entry),
                    "liqPrice": str(p.liquidation),
                    "positionIM": str(p.margin),
                    "leverage": str(p.leverage),
                    "tradeMode": 0,
                }
                for p in rows
            ]
            return json.dumps({"retCode": 0, "result": {"list": items, "nextPageCursor": ""}})
        if self.venue is Venue.OKX:
            items = [
                {
                    "instId": p.symbol,
                    "posSide": "net",
                    "pos": str(p.qty),
                    "avgPx": str(p.entry),
                    "markPx": str(p.entry),
                    "liqPx": str(p.liquidation),
                    "margin": str(p.margin),
                    "lever": str(p.leverage),
                    "mgnMode": "isolated",
                }
                for p in rows
            ]
            return json.dumps({"code": "0", "data": items})
        items = [
            {
                "symbol": p.symbol,
                "side": "long" if p.qty > 0 else "short",
                "size": str(abs(p.qty)),
                "price": str(p.entry),
                "unrealizedFunding": "0",
            }
            for p in rows
        ]
        return json.dumps({"result": "success", "openPositions": items})

    def equity_body(self) -> str:
        value = str(self.balance)
        if self.venue is Venue.BINANCE:
            return json.dumps(
                {"assets": [{"asset": "USDT", "walletBalance": value, "marginBalance": value}]}
            )
        if self.venue is Venue.BYBIT:
            coins = [{"coin": "USDT", "walletBalance": value, "equity": value}]
            return json.dumps({"retCode": 0, "result": {"list": [{"coin": coins}]}})
        if self.venue is Venue.OKX:
            return json.dumps(
                {
                    "code": "0",
                    "data": [{"details": [{"ccy": "USDT", "cashBal": value, "eq": value}]}],
                }
            )
        flex = {
            "collateralValue": value,
            "marginEquity": value,
            "portfolioValue": value,
            "balanceValue": value,
            "totalUnrealized": "0",
            "unrealizedFunding": "0",
        }
        return json.dumps({"result": "success", "accounts": {"flex": flex}})

    def leverage_body(self) -> str:
        if self.venue is Venue.BINANCE:  # GET /fapi/v1/symbolConfig (V32)
            return json.dumps(
                [
                    {"symbol": s, "marginType": "ISOLATED", "leverage": v, "isAutoAddMargin": False}
                    for s, v in self.leverage.items()
                ]
            )
        if self.venue is Venue.OKX:
            return json.dumps(
                {
                    "code": "0",
                    "data": [
                        {"instId": s, "lever": str(v), "mgnMode": "isolated"}
                        for s, v in self.leverage.items()
                    ],
                }
            )
        if self.venue is Venue.BYBIT:
            items = [{"symbol": s, "leverage": str(v)} for s, v in self.leverage.items()]
            return json.dumps({"retCode": 0, "result": {"list": items}})
        prefs = [{"symbol": s, "maxLeverage": v} for s, v in self.leverage.items()]
        return json.dumps({"result": "success", "leveragePreferences": prefs})

    def permission(self) -> tuple[int | None, str]:
        """The key-permission read: (HTTP status or None for no answer, body)."""
        if self.permission_body is not None or self.permission_status != 200:
            return self.permission_status, self.permission_body or "{}"
        on = self.permission_on
        if self.venue is Venue.BINANCE:
            body: dict[str, object] = {
                "ipRestrict": True,
                "enableReading": True,
                "enableFutures": True,
                "enableWithdrawals": on,
                "enableInternalTransfer": False,
                "permitsUniversalTransfer": False,
                "enableMargin": False,
                "enableSpotAndMarginTrading": False,
                "enableVanillaOptions": False,
            }
            if self.unknown_token:
                body["enableNewThing"] = True
            return 200, json.dumps(body)
        if self.venue is Venue.BYBIT:
            groups: dict[str, list[str]] = {"ContractTrade": ["Order", "Position"], "Wallet": []}
            if on:
                groups["Wallet"] = ["AccountTransfer", "Withdraw"]
            result = {
                "userID": 12345,
                "readOnly": 0,
                "ips": list(self.ip_list),
                "permissions": groups,
            }
            return 200, json.dumps({"retCode": 0, "result": result})
        if self.venue is Venue.OKX:
            perm = "read_only,trade,withdraw" if on else "read_only,trade"
            row = {"uid": "12345", "mainUid": "12345", "perm": perm, "ip": ",".join(self.ip_list)}
            return 200, json.dumps({"code": "0", "data": [row]})
        return 200, json.dumps(
            {
                "accountUid": "3c90c3cc-0d44-4b50-8888-8dd25736052a",
                "permissions": {
                    "general": "FULL_ACCESS",
                    "transfer": "FULL_ACCESS" if on else "NO_ACCESS",
                },
                "allowedCidrBlock": None,
                "allowedCidrBlocks": [f"{ip}/32" for ip in self.ip_list],
            }
        )

    # --- writes the venue would answer --------------------------------------------------------

    def set_leverage(self, symbol: str, value: int) -> tuple[int, str]:
        """The venue's own answer (QR2-03: Bybit/OKX refuse a decrease that needs margin; the
        guard refuses every leverage write that is not flat before it is sent)."""
        self.sent.append(("LEVERAGE", {"symbol": symbol, "leverage": str(value)}))
        self.leverage[symbol] = value
        return 200, json.dumps({"symbol": symbol, "leverage": value})

    def open(self, symbol: str, qty: str, entry: str, *, leverage: int, liq: str = "0") -> None:
        self.positions[symbol] = FakePosition(
            symbol=symbol,
            qty=D(qty),
            entry=D(entry),
            liquidation=D(liq),
            margin=abs(D(qty)) * D(entry) / leverage,
            leverage=leverage,
        )
        self.leverage[symbol] = leverage


U8_TEST_CODE = -4999
"""The two-stops refusal the tests pin (U8 is open: V20); production pins none until U8."""


def _params(request: CanonicalRequest) -> dict[str, str]:
    text = request.query + "&" + request.body.decode()
    return dict(parse_qsl(text, keep_blank_values=True))


def _answer(status: int, document: object) -> Delivered:
    return Delivered(status, {}, json.dumps(document).encode())


@dataclass
class FakeExchange:
    """FakeBinance's write side for the backstop and replace tests: its open conditionals, the
    U8 uniqueness rule, -4137/-4138 on closePosition, -2021 for a stop through the mark, and
    reduce-only closes. ``before_send`` sees every request before the venue does (journal-
    before-effect and pending-before-signature checks)."""

    account: FakeVenue
    mark: Decimal = Decimal(100)
    two_close_position_stops: bool = False
    quantity_beside_close_position: bool = True
    refuse_close_position: int | None = None
    refuse_all: int | None = None
    entry_status: int = 200
    before_send: Callable[[CanonicalRequest, dict[str, str]], None] | None = None
    seen: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)

    def ready(self, venue: Venue) -> bool:
        return venue is self.account.venue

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
        del venue, sign_basis_ms, protect
        params = _params(request)
        if self.before_send is not None:
            self.before_send(request, params)
        self.seen.append((request.method, request.path, params))
        if self.refuse_all is not None:
            return _answer(400, {"code": self.refuse_all, "msg": "refused"})
        if request.path == "/fapi/v1/algoOrder" and request.method == "POST":
            return self._stop(params)
        if request.path == "/fapi/v1/algoOrder" and request.method == "DELETE":
            return self._cancel(params.get("clientAlgoId", ""))
        if request.path == "/fapi/v1/order" and request.method == "POST":
            return self._order(params)
        return _answer(404, {"code": -1, "msg": "not modelled"})

    def algo_posts(self) -> list[dict[str, str]]:
        return [p for m, path, p in self.seen if (m, path) == ("POST", "/fapi/v1/algoOrder")]

    def steps(self) -> list[str]:
        names = {
            ("POST", "/fapi/v1/algoOrder"): "place",
            ("DELETE", "/fapi/v1/algoOrder"): "cancel",
            ("POST", "/fapi/v1/order"): "order",
        }
        return [names.get((m, p), p) for m, p, _ in self.seen]

    def _stop(self, params: dict[str, str]) -> Delivered:
        whole = params.get("closePosition") == "true"
        side = params.get("side", "")
        if whole and self.refuse_close_position is not None:
            return _answer(400, {"code": self.refuse_close_position, "msg": "closePosition"})
        trigger = Decimal(params.get("triggerPrice", "0"))
        through = trigger >= self.mark if side == "SELL" else trigger <= self.mark
        if through:
            return _answer(400, {"code": -2021, "msg": "Order would immediately trigger."})
        same_side = [s for s in self.account.open_stops if s["side"] == side]
        clash = any(
            (whole and s["closePosition"] and not self.two_close_position_stops)
            or ((whole != s["closePosition"]) and not self.quantity_beside_close_position)
            for s in same_side
        )
        if clash:
            return _answer(400, {"code": U8_TEST_CODE, "msg": "uniqueness"})
        self.account.open_stops.append(
            {
                "algoId": 1000000 + len(self.account.open_stops),
                "clientAlgoId": params.get("clientAlgoId", ""),
                "symbol": params.get("symbol", ""),
                "side": side,
                "orderType": "STOP_MARKET",
                "triggerPrice": params.get("triggerPrice", ""),
                "workingType": params.get("workingType", ""),
                "closePosition": whole,
                "reduceOnly": params.get("reduceOnly") == "true" or whole,
                "quantity": params.get("quantity", "0"),
                "priceProtect": False,
                "positionSide": "BOTH",
                "algoStatus": "NEW",
                "actualOrderId": "",
                "timeInForce": "GTC",
            }
        )
        return _answer(200, {"clientAlgoId": params.get("clientAlgoId"), "algoStatus": "NEW"})

    def _cancel(self, client_id: str) -> Delivered:
        kept = [s for s in self.account.open_stops if s["clientAlgoId"] != client_id]
        if len(kept) == len(self.account.open_stops):
            return _answer(400, {"code": -2011, "msg": "Unknown order sent."})
        self.account.open_stops[:] = kept
        return _answer(200, {"clientAlgoId": client_id, "algoStatus": "CANCELED"})

    def _order(self, params: dict[str, str]) -> Delivered:
        symbol = params.get("symbol", "")
        held = self.account.positions.get(symbol)
        if params.get("reduceOnly") != "true":
            return _answer(self.entry_status, {"code": 0 if self.entry_status == 200 else -1013})
        if held is None:
            return _answer(400, {"code": -2022, "msg": "ReduceOnly Order is rejected."})
        qty = min(abs(held.qty), Decimal(params.get("quantity", "0")))
        held.qty -= qty if held.qty > 0 else -qty
        if held.qty == 0:
            del self.account.positions[symbol]
            self.account.open_stops.clear()
        return _answer(200, {"clientOrderId": params.get("newClientOrderId"), "status": "FILLED"})


@dataclass
class FakeGuardReader:
    """The guard's own signed reads, answered from one ``FakeVenue`` (the GUARD lane's reads)."""

    account: FakeVenue
    paths: list[str] = field(default_factory=list)
    failing: bool = False

    def read(self, venue: Venue, row: object) -> ReadAnswer | None:
        from trader_safebox.guard.shell import ReadAnswer  # noqa: PLC0415 - test double

        path = getattr(row, "path", "")
        params = dict(getattr(row, "params", {}))
        self.paths.append(path)
        if self.failing or venue is not self.account.venue:
            return None
        if path in {"BN-R-API-RESTRICTIONS", "/sapi/v1/account/apiRestrictions"}:
            status, body = self.account.permission()
            return (
                None
                if status is None
                else ReadAnswer(status, body.encode(), signing_fingerprint_sha256="a" * 64)
            )
        if path == "/fapi/v1/exchangeInfo":
            rows = [
                {
                    "symbol": symbol,
                    "pair": symbol,
                    "baseAsset": symbol.removesuffix("USDT"),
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
                        {"filterType": "LOT_SIZE", "minQty": "0.001"},
                    ],
                }
                for symbol in self.account.positions
            ]
            return ReadAnswer(200, json.dumps({"symbols": rows}).encode())
        bodies: dict[str, Callable[[], str]] = {
            "/fapi/v3/account": self.account.equity_body,
            "/fapi/v3/positionRisk": self.account.positions_body,
            "/fapi/v1/openAlgoOrders": self.account.protect_body,
            "/fapi/v1/symbolConfig": self.account.leverage_body,
            "/fapi/v1/income": lambda: "[]",
            "/fapi/v1/leverageBracket": lambda: "[]",
        }
        if path == "/fapi/v1/algoOrder":
            known = any(s["clientAlgoId"] == params.get("clientAlgoId") for s in
                        self.account.open_stops)  # fmt: skip
            return ReadAnswer(200 if known else 400, b'{"code":-2013}')
        if path == "/fapi/v1/order":
            return ReadAnswer(400, b'{"code":-2013,"msg":"Order does not exist."}')
        body_fn = bodies.get(path)
        return None if body_fn is None else ReadAnswer(200, body_fn().encode())


def mark_frame(venue: Venue, symbol: str, mark: str, event_ms: int, rate: str = "0.0001",
               next_ms: int | None = None) -> str:  # fmt: skip
    """One public frame carrying the mark and the funding fields in the venue's own shape."""
    next_funding = next_ms if next_ms is not None else event_ms + 3_600_000
    if venue is Venue.BINANCE:
        return json.dumps(
            {
                "stream": "!markPrice@arr@1s",
                "data": [
                    {
                        "e": "markPriceUpdate",
                        "E": event_ms,
                        "s": symbol,
                        "p": mark,
                        "r": rate,
                        "T": next_funding,
                    }
                ],
            }
        )
    if venue is Venue.BYBIT:
        return json.dumps(
            {
                "topic": f"tickers.{symbol}",
                "type": "snapshot",
                "ts": event_ms,
                "data": {
                    "symbol": symbol,
                    "markPrice": mark,
                    "fundingRate": rate,
                    "nextFundingTime": str(next_funding),
                    "bid1Price": str(D(mark) * D("0.9999")),
                    "ask1Price": str(D(mark) * D("1.0001")),
                    "turnover24h": "1000000000",
                },
            }
        )
    if venue is Venue.OKX:
        return json.dumps(
            {"arg": {"channel": "mark-price", "instId": symbol},
             "data": [{"instId": symbol, "markPx": mark, "ts": str(event_ms)}]}
        )  # fmt: skip
    return json.dumps(
        {
            "feed": "ticker",
            "product_id": symbol,
            "time": event_ms,
            "markPrice": mark,
            "bid": str(D(mark) * D("0.9999")),
            "ask": str(D(mark) * D("1.0001")),
            "funding_rate": "123.45",
            "relative_funding_rate": rate,
            "relative_funding_rate_prediction": rate,
            "next_funding_rate_time": next_funding,
            "volumeQuote": "1000000000",
        }
    )


def okx_extra_frames(symbol: str, mark: str, event_ms: int, rate: str = "0.0001") -> list[str]:
    """OKX carries funding and the book on their own channels."""
    return [
        json.dumps(
            {"arg": {"channel": "funding-rate", "instId": symbol},
             "data": [{"instId": symbol, "fundingRate": rate,
                       "fundingTime": str(event_ms + 3_600_000), "ts": str(event_ms)}]}
        ),
        json.dumps(
            {"arg": {"channel": "tickers", "instId": symbol},
             "data": [{"instId": symbol, "bidPx": str(D(mark) * D("0.9999")),
                       "askPx": str(D(mark) * D("1.0001")), "volCcy24h": "1000000000",
                       "ts": str(event_ms)}]}
        ),
    ]  # fmt: skip


def binance_extra_frames(symbol: str, mark: str, event_ms: int) -> list[str]:
    """Binance's book and 24 h ticker streams."""
    return [
        json.dumps(
            {"e": "bookTicker", "E": event_ms, "s": symbol,
             "b": str(D(mark) * D("0.9999")), "a": str(D(mark) * D("1.0001"))}
        ),
        json.dumps([{"e": "24hrTicker", "E": event_ms, "s": symbol, "q": "1000000000"}]),
    ]  # fmt: skip
