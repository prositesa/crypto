"""Known-good parameters for every WRITE and exact READ row of the allow-list (task SI2).

Each sample is the smallest request the row admits in its most common form (an entry, a stop, a
cancel, a setting). The tests change one thing at a time from here. Client ids follow the P5
grammar (role3 + book + attempt2 + 26 Crockford base32): ``cid("ent")``.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from trader_safebox.venues import AllowList, kraken
from trader_safebox.venues.common import read_document
from trader_safebox.wire import Venue

CROCKFORD_TAIL: Final = "0123456789ABCDEFGHJKMNPQRSTV"[:26]


def cid(role: str = "ent", book: str = "L") -> str:
    """A client id of the P5 grammar with ``role`` (32 characters, no dash)."""
    return f"{role}{book}01{CROCKFORD_TAIL}"


KRAKEN_ORDER_ID: Final = "c18f0c17-9971-40e6-8e5b-10df05d422f0"

BINANCE_UM_ENTRY: Final = MappingProxyType({
    "symbol": "BTCUSDT", "side": "BUY", "type": "LIMIT", "timeInForce": "GTC",
    "quantity": "0.010", "price": "60000.5", "newClientOrderId": cid(),
    "selfTradePreventionMode": "EXPIRE_MAKER",
})  # fmt: skip
BINANCE_UM_STOP: Final = MappingProxyType({
    "algoType": "CONDITIONAL", "symbol": "BTCUSDT", "side": "SELL", "type": "STOP_MARKET",
    "triggerPrice": "59000", "workingType": "MARK_PRICE", "priceProtect": "FALSE",
    "closePosition": "true", "clientAlgoId": cid("stp"),
})  # fmt: skip

SAMPLES: Final[Mapping[Venue, Mapping[str, Mapping[str, str]]]] = MappingProxyType({
    Venue.BINANCE: MappingProxyType({
        "BN-UM-ORDER-NEW": BINANCE_UM_ENTRY,
        "BN-UM-ORDER-CANCEL": {"symbol": "BTCUSDT", "origClientOrderId": cid()},
        "BN-UM-ORDER-AMEND": {"symbol": "BTCUSDT", "side": "BUY", "quantity": "0.010",
                              "price": "60001", "origClientOrderId": cid()},
        "BN-UM-ALGO-NEW": BINANCE_UM_STOP,
        "BN-UM-ALGO-CANCEL": {"symbol": "BTCUSDT", "clientAlgoId": cid("stp")},
        "BN-UM-LEVERAGE": {"symbol": "BTCUSDT", "leverage": "10"},
        "BN-UM-MARGIN-TYPE": {"symbol": "BTCUSDT", "marginType": "ISOLATED"},
        "BN-UM-LISTEN-KEY-NEW": {},
        "BN-UM-LISTEN-KEY-KEEP": {},
        "BN-CM-ORDER-NEW": {"symbol": "BTCUSD_PERP", "side": "SELL", "type": "LIMIT",
                            "timeInForce": "GTC", "quantity": "2", "price": "61000",
                            "reduceOnly": "true", "newClientOrderId": cid("red")},
        "BN-CM-ORDER-CANCEL": {"symbol": "BTCUSD_PERP", "origClientOrderId": cid("red")},
        "BN-CM-ORDER-AMEND": {"symbol": "BTCUSD_PERP", "side": "SELL", "quantity": "2",
                              "price": "61001", "origClientOrderId": cid("red")},
        "BN-CM-ALGO-NEW": {"algoType": "CONDITIONAL", "symbol": "BTCUSD_PERP", "side": "SELL",
                           "type": "STOP_MARKET", "triggerPrice": "59000",
                           "workingType": "MARK_PRICE", "closePosition": "true",
                           "clientAlgoId": cid("stp")},
        "BN-CM-ALGO-CANCEL": {"clientAlgoId": cid("stp")},
        "BN-CM-LEVERAGE": {"symbol": "BTCUSD_PERP", "leverage": "5"},
        "BN-CM-MARGIN-TYPE": {"symbol": "BTCUSD_PERP", "marginType": "ISOLATED"},
        "BN-CM-LISTEN-KEY-NEW": {},
        "BN-CM-LISTEN-KEY-KEEP": {},
    }),
    Venue.BYBIT: MappingProxyType({
        "BY-ORDER-CREATE": {"category": "linear", "symbol": "BTCUSDT", "side": "Buy",
                            "orderType": "Limit", "qty": "0.01", "price": "60000",
                            "timeInForce": "IOC", "orderLinkId": cid(), "positionIdx": "0",
                            "smpType": "CancelTaker"},
        "BY-ORDER-AMEND": {"category": "linear", "symbol": "BTCUSDT", "orderLinkId": cid(),
                           "price": "60010"},
        "BY-ORDER-CANCEL": {"category": "linear", "symbol": "BTCUSDT", "orderLinkId": cid()},
        "BY-SET-LEVERAGE": {"category": "linear", "symbol": "BTCUSDT", "buyLeverage": "10",
                            "sellLeverage": "10"},
        "BY-TRADING-STOP": {"category": "linear", "symbol": "BTCUSDT", "tpslMode": "Full",
                            "positionIdx": "0", "stopLoss": "59000", "slTriggerBy": "MarkPrice"},
        "BY-SWITCH-MODE": {"category": "linear", "coin": "USDT", "mode": "0"},
        "BY-SET-MARGIN-MODE": {"setMarginMode": "ISOLATED_MARGIN"},
    }),
    Venue.OKX: MappingProxyType({
        "OK-ORDER": {"instId": "BTC-USDT-SWAP", "tdMode": "isolated", "side": "buy",
                     "ordType": "ioc", "sz": "3", "px": "60000", "clOrdId": cid(),
                     "stpMode": "cancel_taker"},
        "OK-AMEND": {"instId": "BTC-USDT-SWAP", "clOrdId": cid(), "newPx": "60010"},
        "OK-CANCEL": {"instId": "BTC-USDT-SWAP", "clOrdId": cid()},
        "OK-ALGO": {"instId": "BTC-USDT-SWAP", "tdMode": "isolated", "side": "sell",
                    "ordType": "conditional", "sz": "3", "reduceOnly": "true",
                    "algoClOrdId": cid("stp"), "slTriggerPx": "59000", "slOrdPx": "-1",
                    "slTriggerPxType": "mark"},
        "OK-CANCEL-ALGOS": {"instId": "BTC-USDT-SWAP", "algoClOrdId": cid("stp")},
        "OK-SET-LEVERAGE": {"instId": "BTC-USDT-SWAP", "lever": "10", "mgnMode": "isolated"},
        "OK-SET-POSITION-MODE": {"posMode": "net_mode"},
        "OK-SET-ISOLATED-MODE": {"isoMode": "automatic", "type": "CONTRACTS"},
    }),
    Venue.KRAKEN: MappingProxyType({
        "KR-W1": {"orderType": "lmt", "symbol": "PF_XBTUSD", "side": "buy", "size": "0.01",
                  "limitPrice": "60000", "cliOrdId": cid()},
        "KR-W2": {"cliOrdId": cid(), "limitPrice": "60010"},
        "KR-W3": {"cliOrdId": cid()},
        "KR-W4": {"symbol": "PF_XBTUSD", "maxLeverage": "10"},
        "KR-W5": {"symbol": "PF_XBTUSD", "pnlPreference": "USD"},
        "KR-R-ORDERS-STATUS": {"cliOrdId": cid()},
    }),
})  # fmt: skip

SEGMENT_OF_ROW_PREFIX: Final = MappingProxyType(
    {"BN-UM": "USD_M", "BN-CM": "COIN_M", "BY": "BYBIT_LINEAR", "OK": "OKX_SWAP",
     "KR": "KRAKEN_PF"}
)  # fmt: skip


def segment_of(row_id: str) -> str:
    """The segment a sample row is built under."""
    return next(
        segment
        for prefix, segment in SEGMENT_OF_ROW_PREFIX.items()
        if row_id.startswith(f"{prefix}-")
    )


def enabled_kraken() -> AllowList:
    """The shipped Kraken table with every row enabled: the rows KR15 will switch on, so their
    schemas, rules and encodings can be tested before (the shipped table keeps them refused)."""
    document = dict(read_document(Venue.KRAKEN))
    rows = document["rows"]
    assert isinstance(rows, list)
    document["rows"] = [{**row, "enabled": True} for row in rows]
    raw = document["constants"]
    assert isinstance(raw, Mapping)
    return AllowList.from_document(Venue.KRAKEN, document, kraken.encoder_for(raw))
