"""Response bodies for the Binance read-adapter tests.

Provenance of every body, because the rule of the project is that an exchange response is never
invented (CODE RULES):

* SYNTHETIC: typed by hand after the response structures of research/binance.md (BX-ORD-05,
  BX-ALG-07, BX-ACC-06 to BX-ACC-11, BX-SEC-05). No value was captured from an exchange and none is
  meant to look like a market price or a real balance. Every builder below is SYNTHETIC unless it
  says CAPTURED.
* CAPTURED: bytes (or a trimmed copy) of a real answer to an UNAUTHENTICATED public GET, recorded in
  docs/evidence/phase-2/public-probes.md (probe 8 for ``exchangeInfo``, probe 7 for ``time``,
  probe 9 for the error body). ``data/exchange_info_captured_2026-10-09.json`` holds five of the
  924 real symbols (a normal perpetual, a TradFi perpetual, a settling one, a pending one, a
  quarterly) and the real top-level keys; nothing in it is account data.

The signed answers (account, positions, orders, algo orders, configuration, key restrictions) have
NEVER been seen from the real exchange: no agent has a key (Phase 2 law). Their parsers are written
from binance.md and are checked only against these SYNTHETIC bodies; the first signed read with the
user's own key is the real check.
"""

import copy
import json
from pathlib import Path
from typing import Any, Final

DATA_DIRECTORY: Final = Path(__file__).resolve().parent / "data"
CAPTURED_EXCHANGE_INFO: Final = DATA_DIRECTORY / "exchange_info_captured_2026-10-09.json"

CAPTURED_TIME_BODY: Final = b'{"serverTime":1791563702511}'
"""CAPTURED, probe 7 (28 bytes)."""
CAPTURED_ERROR_BODY: Final = b'{"code":-1121,"msg":"Invalid symbol."}'
"""CAPTURED, probes 9 and 10: the real shape of a Binance error answer (HTTP 400)."""

SYNTHETIC_TIME_MS: Final = 1_791_504_000_000
"""2026-10-09T00:00:00Z; tests never read the host clock for fixture values."""

# Documented weights (research/binance.md section 4.2), typed here independently of the
# endpoint table of the package so that a wrong row in the table fails a test.
DOCUMENTED_WEIGHTS: Final = {
    "/fapi/v1/time": (1, 1),
    "/fapi/v1/exchangeInfo": (1, 1),
    "/fapi/v1/ticker/bookTicker": (2, 5),
    "/fapi/v3/account": (5, 5),
    "/fapi/v3/balance": (5, 5),
    "/fapi/v3/positionRisk": (5, 5),
    "/fapi/v1/openOrders": (1, 40),
    "/fapi/v1/openAlgoOrders": (1, 40),
    "/fapi/v1/accountConfig": (5, 5),
    "/fapi/v1/symbolConfig": (5, 5),
    "/fapi/v1/apiTradingStatus": (1, 10),
    "/fapi/v1/positionSide/dual": (30, 30),
    "/fapi/v1/multiAssetsMargin": (30, 30),
    "/fapi/v1/commissionRate": (20, 20),
    "/sapi/v1/account/apiRestrictions": (1, 1),
    "/dapi/v1/positionRisk": (5, 5),  # MEASURED 2026-10-10; the connector's docstring says 1
    "/dapi/v1/openOrders": (1, 40),
    # Phase 3 market reads (plan Appendix B) whose weight does not depend on a limit. The weights of
    # depth (2, 5, 10, 20 by limit) and klines (1, 2, 5, 10 by limit) are tables of their own:
    # tests/unit/binance_market/test_market_endpoints.py.
    "/dapi/v1/exchangeInfo": (1, 1),
    "/dapi/v1/ticker/bookTicker": (2, 5),
    "/fapi/v1/premiumIndex": (1, 10),
    "/dapi/v1/premiumIndex": (10, 10),  # DOC 10 flat; LIVE with a symbol 1 (DOC cost charged)
    "/fapi/v1/tradingSchedule": (5, 5),
}
"""path -> (weight with a symbol, weight without one)."""


def captured_exchange_info() -> dict[str, Any]:
    """The trimmed real ``exchangeInfo`` (CAPTURED). A fresh copy on every call."""
    loaded: dict[str, Any] = json.loads(CAPTURED_EXCHANGE_INFO.read_text(encoding="utf-8"))
    return loaded


def encode(payload: object) -> bytes:
    """JSON bytes of a fixture body."""
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def time_body(server_time_ms: int = SYNTHETIC_TIME_MS) -> dict[str, Any]:
    """``GET /fapi/v1/time`` (BX-TIME-03)."""
    return {"serverTime": server_time_ms}


def error_body(code: int, message: str = "SYNTHETIC error text") -> dict[str, Any]:
    """The shape of a Binance error answer (CAPTURED shape, SYNTHETIC text)."""
    return {"code": code, "msg": message}


# --- exchangeInfo (shape CAPTURED, values SYNTHETIC) --------------------------------------------


def symbol_entry(symbol: str = "ABCUSDT", **overrides: Any) -> dict[str, Any]:
    """One ``exchangeInfo`` symbol with the real key set (BX-FLT-01, BX-FLT-02)."""
    base_asset = symbol.removesuffix("USDT")
    entry: dict[str, Any] = {
        "symbol": symbol,
        "pair": symbol,
        "contractType": "PERPETUAL",
        "deliveryDate": 4133404800000,
        "onboardDate": 1567965300000,
        "status": "TRADING",
        "maintMarginPercent": "2.5000",
        "requiredMarginPercent": "5.0000",
        "baseAsset": base_asset,
        "quoteAsset": "USDT",
        "marginAsset": "USDT",
        "pricePrecision": 2,
        "quantityPrecision": 3,
        "baseAssetPrecision": 8,
        "quotePrecision": 8,
        "underlyingType": "COIN",
        "underlyingSubType": ["PoW"],
        "triggerProtect": "0.0500",
        "liquidationFee": "0.012500",
        "marketTakeBound": "0.05",
        "maxMoveOrderLimit": 10000,
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": "0.10", "maxPrice": "9999", "minPrice": "1"},
            {"filterType": "LOT_SIZE", "maxQty": "1000", "minQty": "0.001", "stepSize": "0.001"},
            {
                "filterType": "MARKET_LOT_SIZE",
                "maxQty": "120",
                "minQty": "0.001",
                "stepSize": "0.001",
            },
            {"filterType": "MAX_NUM_ORDERS", "limit": 200},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
            {
                "filterType": "PERCENT_PRICE",
                "multiplierDecimal": "4",
                "multiplierUp": "1.0500",
                "multiplierDown": "0.9500",
            },
            {"filterType": "POSITION_RISK_CONTROL", "positionControlSide": "NONE"},
        ],
        "orderTypes": ["LIMIT", "MARKET", "STOP", "STOP_MARKET"],
        "timeInForce": ["GTC", "IOC", "FOK", "GTX", "GTD"],
        "permissionSets": ["GRID"],
    }
    entry.update(overrides)
    return entry


def without_filter(entry: dict[str, Any], filter_type: str) -> dict[str, Any]:
    """A copy of a symbol entry without the filter ``filter_type``."""
    result = copy.deepcopy(entry)
    result["filters"] = [f for f in result["filters"] if f["filterType"] != filter_type]
    return result


def exchange_info_body(*symbols: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """``GET /fapi/v1/exchangeInfo`` with the real top-level keys (CAPTURED shape)."""
    body: dict[str, Any] = {
        "timezone": "UTC",
        "serverTime": SYNTHETIC_TIME_MS,
        "futuresType": "U_MARGINED",
        "rateLimits": [
            {
                "rateLimitType": "REQUEST_WEIGHT",
                "interval": "MINUTE",
                "intervalNum": 1,
                "limit": 2400,
            },
            {"rateLimitType": "ORDERS", "interval": "MINUTE", "intervalNum": 1, "limit": 1200},
            {"rateLimitType": "ORDERS", "interval": "SECOND", "intervalNum": 10, "limit": 300},
        ],
        "exchangeFilters": [],
        "assets": [{"asset": "USDT", "marginAvailable": True, "autoAssetExchange": "-10000"}],
        "symbols": list(symbols) if symbols else [symbol_entry("ABCUSDT"), symbol_entry("XYZUSDT")],
    }
    body.update(overrides)
    return body


# --- bookTicker (shape from the official OpenAPI schema, values SYNTHETIC) ----------------------


def book_ticker_row(symbol: str = "ABCUSDT", **overrides: Any) -> dict[str, Any]:
    """One row of ``GET /fapi/v1/ticker/bookTicker`` without a symbol (BX section 4.2).

    The keys and types are those of the schema of Binance's own OpenAPI file for the USD-M futures
    REST API (``symbol``, ``bidPrice``, ``bidQty``, ``askPrice``, ``askQty`` as decimal strings,
    ``time`` as an integer in ms). The values are SYNTHETIC round numbers.
    """
    row: dict[str, Any] = {
        "symbol": symbol,
        "bidPrice": "100.10",
        "bidQty": "4.310",
        "askPrice": "100.20",
        "askQty": "9.000",
        "time": SYNTHETIC_TIME_MS,
    }
    row.update(overrides)
    return row


def book_ticker_body(*symbols: str, **overrides: Any) -> list[dict[str, Any]]:
    """The answer without a symbol: an array, one row per symbol (default: the two of the fakes)."""
    names = symbols or ("ABCUSDT", "XYZUSDT")
    return [book_ticker_row(name, **overrides) for name in names]


# --- account (SYNTHETIC) ------------------------------------------------------------------------


def balance_row(asset: str = "USDT", **overrides: Any) -> dict[str, Any]:
    """One row of ``GET /fapi/v3/balance`` (BX-ACC-07)."""
    row: dict[str, Any] = {
        "accountAlias": "SgsR",
        "asset": asset,
        "balance": "1000.50000000",
        "crossWalletBalance": "1000.50000000",
        "crossUnPnl": "0.00000000",
        "availableBalance": "900.25000000",
        "maxWithdrawAmount": "900.25000000",
        "marginAvailable": True,
        "updateTime": SYNTHETIC_TIME_MS,
    }
    row.update(overrides)
    return row


def balance_rows() -> list[dict[str, Any]]:
    """Two assets."""
    return [balance_row("USDT"), balance_row("BNB", balance="2.00000000", availableBalance="2")]


def asset_row(asset: str = "USDT", **overrides: Any) -> dict[str, Any]:
    """One row of the ``assets`` array of ``GET /fapi/v3/account`` (keys RV, see parse_account)."""
    row: dict[str, Any] = {
        "asset": asset,
        "walletBalance": "1000.50000000",
        "unrealizedProfit": "0.00000000",
        "marginBalance": "1000.50000000",
        "maintMargin": "0.00000000",
        "initialMargin": "100.00000000",
        "positionInitialMargin": "100.00000000",
        "openOrderInitialMargin": "0.00000000",
        "crossWalletBalance": "1000.50000000",
        "crossUnPnl": "0.00000000",
        "availableBalance": "900.25000000",
        "maxWithdrawAmount": "900.25000000",
        "marginAvailable": True,
        "updateTime": SYNTHETIC_TIME_MS,
    }
    row.update(overrides)
    return row


def account_body(**overrides: Any) -> dict[str, Any]:
    """``GET /fapi/v3/account`` (BX-ACC-07)."""
    body: dict[str, Any] = {
        "totalInitialMargin": "100.00000000",
        "totalMaintMargin": "0.00000000",
        "totalWalletBalance": "1000.50000000",
        "totalUnrealizedProfit": "-2.50000000",
        "totalMarginBalance": "998.00000000",
        "availableBalance": "900.25000000",
        "maxWithdrawAmount": "900.25000000",
        "assets": [asset_row("USDT"), asset_row("BNB", walletBalance="2", availableBalance="2")],
        "positions": [],
    }
    body.update(overrides)
    return body


def position_row(symbol: str = "ABCUSDT", **overrides: Any) -> dict[str, Any]:
    """One row of ``GET /fapi/v3/positionRisk`` (BX-ACC-06); a short position by default."""
    row: dict[str, Any] = {
        "symbol": symbol,
        "positionSide": "BOTH",
        "positionAmt": "-0.250",
        "entryPrice": "100.10",
        "breakEvenPrice": "100.05",
        "markPrice": "101.00",
        "unRealizedProfit": "-0.22500000",
        "liquidationPrice": "150.30",
        "isolatedMargin": "25.00000000",
        "isolatedWallet": "24.77500000",
        "notional": "-25.25000000",
        "marginAsset": "USDT",
        "initialMargin": "25.25000000",
        "maintMargin": "0.12000000",
        "positionInitialMargin": "25.25000000",
        "openOrderInitialMargin": "0.00000000",
        "adl": 2,
        "updateTime": SYNTHETIC_TIME_MS,
    }
    row.update(overrides)
    return row


def flat_position_row(symbol: str = "XYZUSDT") -> dict[str, Any]:
    """A symbol that has only an open order: zero quantity (BX-ACC-06)."""
    return position_row(
        symbol,
        positionAmt="0.000",
        entryPrice="0.0",
        breakEvenPrice="0.0",
        liquidationPrice="0",
        unRealizedProfit="0.00000000",
        isolatedMargin="0",
        isolatedWallet="0",
        notional="0",
        initialMargin="0",
        maintMargin="0",
        positionInitialMargin="0",
        adl=0,
    )


def order_row(symbol: str = "ABCUSDT", order_id: int = 1001, **overrides: Any) -> dict[str, Any]:
    """One row of ``GET /fapi/v1/openOrders`` (BX-ORD-05, BX-LIF-04)."""
    row: dict[str, Any] = {
        "orderId": order_id,
        "symbol": symbol,
        "status": "PARTIALLY_FILLED",
        "clientOrderId": f"ent-SYNTHETIC{order_id:020d}",
        "price": "99.50",
        "avgPrice": "99.50",
        "origQty": "0.500",
        "executedQty": "0.200",
        "cumQuote": "19.90",
        "timeInForce": "GTD",
        "type": "LIMIT",
        "reduceOnly": False,
        "closePosition": False,
        "side": "BUY",
        "positionSide": "BOTH",
        "stopPrice": "0",
        "workingType": "CONTRACT_PRICE",
        "priceProtect": False,
        "origType": "LIMIT",
        "priceMatch": "NONE",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "goodTillDate": SYNTHETIC_TIME_MS + 900_000,
        "time": SYNTHETIC_TIME_MS,
        "updateTime": SYNTHETIC_TIME_MS + 5,
    }
    row.update(overrides)
    return row


def algo_row(symbol: str = "ABCUSDT", algo_id: int = 2001, **overrides: Any) -> dict[str, Any]:
    """One row of ``GET /fapi/v1/openAlgoOrders`` (BX-ALG-07); a reduce-only stop by default."""
    row: dict[str, Any] = {
        "algoId": algo_id,
        "clientAlgoId": f"stp-SYNTHETIC{algo_id:020d}",
        "algoType": "CONDITIONAL",
        "orderType": "STOP_MARKET",
        "symbol": symbol,
        "side": "BUY",
        "positionSide": "BOTH",
        "timeInForce": "GTC",
        "quantity": "0.250",
        "algoStatus": "NEW",
        "actualOrderId": "",
        "actualPrice": "0.00000",
        "triggerPrice": "104.00",
        "price": "0",
        "workingType": "MARK_PRICE",
        "priceMatch": "NONE",
        "closePosition": False,
        "priceProtect": False,
        "reduceOnly": True,
        "createTime": SYNTHETIC_TIME_MS,
        "updateTime": SYNTHETIC_TIME_MS + 7,
        "triggerTime": 0,
        "goodTillDate": 0,
    }
    row.update(overrides)
    return row


def account_config_body(**overrides: Any) -> dict[str, Any]:
    """``GET /fapi/v1/accountConfig`` (BX-ACC-10)."""
    body: dict[str, Any] = {
        "feeTier": 0,
        "canTrade": True,
        "canDeposit": True,
        "canWithdraw": True,
        "dualSidePosition": False,
        "updateTime": 0,
        "multiAssetsMargin": False,
        "tradeGroupId": -1,
    }
    body.update(overrides)
    return body


def symbol_config_row(symbol: str = "ABCUSDT", **overrides: Any) -> dict[str, Any]:
    """One row of ``GET /fapi/v1/symbolConfig`` (BX-ACC-03)."""
    row: dict[str, Any] = {
        "symbol": symbol,
        "marginType": "ISOLATED",
        "isAutoAddMargin": False,
        "leverage": 3,
        "maxNotionalValue": "1000000",
    }
    row.update(overrides)
    return row


def commission_body(symbol: str = "ABCUSDT", **overrides: Any) -> dict[str, Any]:
    """``GET /fapi/v1/commissionRate`` (keys NOT DOCUMENTED in binance.md; see parse_account)."""
    body: dict[str, Any] = {
        "symbol": symbol,
        "makerCommissionRate": "0.000200",
        "takerCommissionRate": "0.000500",
    }
    body.update(overrides)
    return body


def trading_indicator(indicator: str = "UFR", **overrides: Any) -> dict[str, Any]:
    """One entry of ``apiTradingStatus.indicators``, not locked, no recovery planned.

    SYNTHETIC, with the keys and types of the official page (``indicator`` text, ``value`` and
    ``triggerValue`` numbers, ``plannedRecoverTime`` an integer in ms, ``isLocked`` a boolean).
    That the exchange writes 0 for "no recovery planned" is an assumption (the page gives only
    the locked example); the parser treats 0 and null alike.
    """
    entry: dict[str, Any] = {
        "indicator": indicator,
        "value": 0.05,
        "triggerValue": 0.995,
        "plannedRecoverTime": 0,
        "isLocked": False,
    }
    entry.update(overrides)
    return entry


def trading_status_body(
    indicators: dict[str, list[dict[str, Any]]] | None = None, **overrides: Any
) -> dict[str, Any]:
    """``GET /fapi/v1/apiTradingStatus``: an account with no restriction by default.

    The default is one unlocked entry for a symbol and one for ``ACCOUNT`` (the page's example has
    both kinds of key). Numbers are Python floats and ints here: they are written as JSON numbers
    and read back as ``Decimal`` (``decode_json``), like every answer of the exchange.
    """
    body: dict[str, Any] = {
        "indicators": {
            "ABCUSDT": [trading_indicator("UFR")],
            "ACCOUNT": [trading_indicator("TMV", value=0, triggerValue=1)],
        }
        if indicators is None
        else indicators,
        "updateTime": SYNTHETIC_TIME_MS,
    }
    body.update(overrides)
    return body


# --- COIN-M (SYNTHETIC; keys after the official connector models, values hand-typed) ------------


def coin_m_position_row(
    symbol: str = "BTCUSD_PERP", amount: Any = "0", side: Any = "BOTH", **overrides: Any
) -> dict[str, Any]:
    """One row of ``GET /dapi/v1/positionRisk`` (BX-ACC-01): flat by default.

    The keys are those of Binance's own connector model for the answer (``symbol``, ``positionAmt``,
    ``entryPrice``, ``breakEvenPrice``, ``markPrice``, ``unRealizedProfit``, ``liquidationPrice``,
    ``leverage``, ``maxQty``, ``marginType``, ``isolatedMargin``, ``isAutoAddMargin``,
    ``positionSide``, ``updateTime``); every value is text there, as here. The numbers are
    SYNTHETIC round values.
    """
    row: dict[str, Any] = {
        "symbol": symbol,
        "positionAmt": amount,
        "entryPrice": "0.0",
        "breakEvenPrice": "0.0",
        "markPrice": "100.00000000",
        "unRealizedProfit": "0.00000000",
        "liquidationPrice": "0",
        "leverage": "5",
        "maxQty": "1000",
        "marginType": "cross",
        "isolatedMargin": "0.00000000",
        "isAutoAddMargin": "false",
        "positionSide": side,
        "updateTime": SYNTHETIC_TIME_MS,
    }
    row.update(overrides)
    return row


def coin_m_order_row(
    symbol: str = "BTCUSD_PERP", order_id: int = 3001, **overrides: Any
) -> dict[str, Any]:
    """One row of ``GET /dapi/v1/openOrders`` (BX-ACC-01): a resting limit order.

    The keys are those of Binance's own connector model (``orderId``, ``symbol``, ``pair``,
    ``status``, ``side``, ``positionSide``, ``type``, ``origQty``, ``executedQty``, ...); the
    values are SYNTHETIC.
    """
    row: dict[str, Any] = {
        "orderId": order_id,
        "symbol": symbol,
        "pair": symbol.partition("_")[0],
        "status": "NEW",
        "clientOrderId": f"SYNTHETIC{order_id:010d}",
        "price": "90.5",
        "avgPrice": "0.0",
        "origQty": "1",
        "executedQty": "0",
        "cumBase": "0",
        "timeInForce": "GTC",
        "type": "LIMIT",
        "origType": "LIMIT",
        "side": "BUY",
        "positionSide": "BOTH",
        "reduceOnly": False,
        "closePosition": False,
        "stopPrice": "0",
        "workingType": "CONTRACT_PRICE",
        "priceProtect": False,
        "priceMatch": "NONE",
        "selfTradePreventionMode": "EXPIRE_MAKER",
        "time": SYNTHETIC_TIME_MS,
        "updateTime": SYNTHETIC_TIME_MS + 5,
    }
    row.update(overrides)
    return row


def restrictions_body(**overrides: Any) -> dict[str, Any]:
    """``GET /sapi/v1/account/apiRestrictions`` (BX-SEC-05): a read-only key."""
    body: dict[str, Any] = {
        "ipRestrict": True,
        "createTime": SYNTHETIC_TIME_MS,
        "enableReading": True,
        "enableWithdrawals": False,
        "enableInternalTransfer": False,
        "enableMargin": False,
        "enableFutures": False,
        "permitsUniversalTransfer": False,
        "enableVanillaOptions": False,
        "enableFixApiTrade": False,
        "enableFixReadOnly": True,
        "enableSpotAndMarginTrading": False,
        "enablePortfolioMarginTrading": False,
    }
    body.update(overrides)
    return body
