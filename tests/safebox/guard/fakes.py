"""The minimal venue fakes of the SI6 guard tests (until MV11 and MV16 land).

Each ``FakeVenue`` keeps one venue's account (balances, positions, open stops, leverage, the key's
permission answer) and answers the guard's own reads with bodies in that venue's documented
shape (the field maps of guard/view.py and consent/permissions.py). Writes the guard tests need
(leverage, a position change) change the account the way the venue would. No socket, no key,
no secret: the guard modules take bodies, so the fake hands them bodies.
"""

import json
from dataclasses import dataclass, field
from decimal import Decimal

from trader_safebox.wire import Venue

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

    # --- Kraken's own reads and feed (6.D) -----------------------------------------------------

    def balances_frame(self) -> str:
        frame: dict[str, object] = {"feed": "balances", "flex_futures": {"currencies": {}}}
        if self.unified_balances is not None:
            frame["unified_balances"] = self.unified_balances
        return json.dumps(frame)

    def instruments_body(self) -> str:
        rows = [
            {"symbol": s, "tradeable": True, "makerProtectionMillis": self.maker_protected.get(s, 0)}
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
                    "side": "Buy" if p.qty > 0 else "Sell",
                    "size": str(abs(p.qty)),
                    "avgPrice": str(p.entry),
                    "liqPrice": str(p.liquidation),
                    "positionIM": str(p.margin),
                    "leverage": str(p.leverage),
                    "tradeMode": 0,
                }
                for p in rows
            ]
            return json.dumps({"retCode": 0, "result": {"list": items}})
        if self.venue is Venue.OKX:
            items = [
                {
                    "instId": p.symbol,
                    "posSide": "net",
                    "pos": str(p.qty),
                    "avgPx": str(p.entry),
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
            result = {"readOnly": 0, "ips": list(self.ip_list), "permissions": groups}
            return 200, json.dumps({"retCode": 0, "result": result})
        if self.venue is Venue.OKX:
            perm = "read_only,trade,withdraw" if on else "read_only,trade"
            row = {"perm": perm, "ip": ",".join(self.ip_list)}
            return 200, json.dumps({"code": "0", "data": [row]})
        return 200, json.dumps(
            {
                "general": "FULL_ACCESS",
                "transfer": "FULL_ACCESS" if on else "NO_ACCESS",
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
