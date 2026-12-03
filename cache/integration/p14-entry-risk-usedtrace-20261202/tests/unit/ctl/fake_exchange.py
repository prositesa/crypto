"""A loopback stand-in for the three Binance hosts, for the end-to-end tests of the ctl.

Everything the server answers is SYNTHETIC: the bodies follow the response structures of
research/binance.md (BX-TIME-03, BX-FLT-01, BX-ACC-03, BX-ACC-06, BX-ACC-07, BX-ACC-10, BX-ORD-05,
BX-ALG-07, BX-SEC-05) and, for the COIN-M side, of the models of Binance's own connector
(BX-ACC-01), as the adapter's parsers read them, and no byte was captured from an exchange.

The server is strict where the real exchange is, so a wrong request fails here:

* a signed path needs the key header, ``recvWindow``, ``timestamp`` and ``signature`` (last), a
  timestamp inside the receive window and not ahead of the server clock (BX-TIME-01), and a valid
  Ed25519 signature of the query that precedes ``&signature=`` (the rule of the Spot Ed25519
  page, BX-SEC-02/03: base64, percent-encoded);
* an unsigned path must carry no key header and no signature;
* every request is recorded; a method other than GET is recorded and refused.

Three servers run (the futures origin, the spot origin of ``apiRestrictions`` and the COIN-M
origin of the flatness read) and share one request log. All sockets are loopback, every thread is
joined at ``stop``.
"""

import base64
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType
from typing import Final, Self
from urllib.parse import parse_qsl, unquote, urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from trader_domain.clock import NS_PER_MS, Clock

HOST: Final = "127.0.0.1"
JOIN_TIMEOUT_S: Final = 10.0
SERVER_POLL_S: Final = 0.05
KEY_HEADER: Final = "X-MBX-APIKEY"
SIGNATURE_PARAM: Final = "signature"
FUTURES: Final = "futures"
SPOT: Final = "spot"
COIN_M: Final = "coin_m"
WEIGHT_HEADER: Final = "X-MBX-USED-WEIGHT-1M"
HTTP_OK: Final = 200
HTTP_UNAUTHORIZED: Final = 401
HTTP_NOT_FOUND: Final = 404
RECV_AHEAD_MS: Final = 1000
"""BX-TIME-01: a timestamp must be less than 1000 ms ahead of the server clock."""
HTTP_METHOD_NOT_ALLOWED: Final = 405
SIGNED_PATHS: Final = frozenset(
    {
        "/fapi/v3/account",
        "/fapi/v3/balance",
        "/fapi/v3/positionRisk",
        "/fapi/v1/openOrders",
        "/fapi/v1/openAlgoOrders",
        "/fapi/v1/accountConfig",
        "/fapi/v1/symbolConfig",
        "/fapi/v1/apiTradingStatus",
        "/sapi/v1/account/apiRestrictions",
        "/dapi/v1/openOrders",
        "/dapi/v1/positionRisk",
    }
)
PUBLIC_PATHS: Final = frozenset(
    {"/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/ticker/bookTicker"}
)
SYNTHETIC_UPDATE_MS: Final = 1_791_504_000_000


def _symbol_entry(symbol: str, base: str) -> dict[str, object]:
    return {
        "symbol": symbol,
        "pair": symbol,
        "contractType": "PERPETUAL",
        "status": "TRADING",
        "baseAsset": base,
        "quoteAsset": "USDT",
        "marginAsset": "USDT",
        "onboardDate": SYNTHETIC_UPDATE_MS,
        "pricePrecision": 2,
        "quantityPrecision": 3,
        "marketTakeBound": "0.05",
        "triggerProtect": "0.15",
        "liquidationFee": "0.0125",
        "orderTypes": ["LIMIT", "MARKET", "STOP", "STOP_MARKET"],
        "timeInForce": ["GTC", "IOC", "FOK", "GTX"],
        "filters": [
            {
                "filterType": "PRICE_FILTER",
                "tickSize": "0.10",
                "minPrice": "1",
                "maxPrice": "1000000",
            },
            {"filterType": "LOT_SIZE", "stepSize": "0.001", "minQty": "0.001", "maxQty": "1000"},
            {
                "filterType": "MARKET_LOT_SIZE",
                "stepSize": "0.001",
                "minQty": "0.001",
                "maxQty": "100",
            },
            {"filterType": "MAX_NUM_ORDERS", "limit": 200},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
            {
                "filterType": "PERCENT_PRICE",
                "multiplierUp": "1.05",
                "multiplierDown": "0.95",
                "multiplierDecimal": "4",
            },
        ],
    }


def clean_bodies(now_ms: int) -> dict[str, object]:
    """The answers of a clean read-only account (SYNTHETIC), by path."""
    balance_row = {
        "asset": "USDT",
        "availableBalance": "900.50",
        "crossWalletBalance": "1000.50",
        "crossUnPnl": "0",
        "maxWithdrawAmount": "900.50",
        "marginAvailable": True,
        "updateTime": SYNTHETIC_UPDATE_MS,
    }
    return {
        "/fapi/v1/time": {"serverTime": now_ms},
        "/fapi/v1/exchangeInfo": {
            "timezone": "UTC",
            "serverTime": now_ms,
            "futuresType": "U_MARGINED",
            "rateLimits": [
                {
                    "rateLimitType": "REQUEST_WEIGHT",
                    "interval": "MINUTE",
                    "intervalNum": 1,
                    "limit": 2400,
                },
                {"rateLimitType": "ORDERS", "interval": "MINUTE", "intervalNum": 1, "limit": 1200},
            ],
            "exchangeFilters": [],
            "assets": [],
            "symbols": [_symbol_entry("BTCUSDT", "BTC"), _symbol_entry("ETHUSDT", "ETH")],
        },
        "/fapi/v1/ticker/bookTicker": [
            {
                "symbol": symbol,
                "bidPrice": "100.10",
                "bidQty": "4.310",
                "askPrice": "100.20",
                "askQty": "9.000",
                "time": now_ms,
            }
            for symbol in ("BTCUSDT", "ETHUSDT")
        ],
        "/fapi/v1/accountConfig": {
            "feeTier": 0,
            "canTrade": True,
            "canDeposit": True,
            "canWithdraw": True,
            "dualSidePosition": False,
            "updateTime": 0,
            "multiAssetsMargin": False,
            "tradeGroupId": -1,
        },
        "/fapi/v3/balance": [{**balance_row, "balance": "1000.50"}],
        "/fapi/v3/account": {
            "totalWalletBalance": "1000.50",
            "totalMarginBalance": "1000.50",
            "availableBalance": "900.50",
            "totalUnrealizedProfit": "0",
            "assets": [{**balance_row, "walletBalance": "1000.50"}],
            "positions": [],
            "updateTime": SYNTHETIC_UPDATE_MS,
        },
        "/fapi/v3/positionRisk": [],
        "/fapi/v1/openOrders": [],
        "/fapi/v1/openAlgoOrders": [],
        "/dapi/v1/openOrders": [],
        "/dapi/v1/positionRisk": [coin_m_position_row()],
        "/fapi/v1/symbolConfig": [
            {
                "symbol": symbol,
                "marginType": "ISOLATED",
                "isAutoAddMargin": False,
                "leverage": 3,
                "maxNotionalValue": "INF",
            }
            for symbol in ("BTCUSDT", "ETHUSDT")
        ],
        "/fapi/v1/apiTradingStatus": {
            "indicators": {
                "BTCUSDT": [
                    {
                        "indicator": "UFR",
                        "value": 0.05,
                        "triggerValue": 0.995,
                        "plannedRecoverTime": 0,
                        "isLocked": False,
                    }
                ],
                "ACCOUNT": [
                    {
                        "indicator": "TMV",
                        "value": 0,
                        "triggerValue": 1,
                        "plannedRecoverTime": 0,
                        "isLocked": False,
                    }
                ],
            },
            "updateTime": SYNTHETIC_UPDATE_MS,
        },
        "/sapi/v1/account/apiRestrictions": {
            "ipRestrict": True,
            "createTime": SYNTHETIC_UPDATE_MS,
            "enableReading": True,
            "enableWithdrawals": False,
            "enableInternalTransfer": False,
            "permitsUniversalTransfer": False,
            "enableFutures": False,
            "enableMargin": False,
            "enableSpotAndMarginTrading": False,
            "enableVanillaOptions": False,
            "enableFixApiTrade": False,
            "enablePortfolioMarginTrading": False,
        },
    }


def coin_m_position_row(
    symbol: str = "BTCUSD_PERP", amount: str = "0", side: str = "BOTH"
) -> dict[str, object]:
    """One COIN-M ``positionRisk`` row (SYNTHETIC; keys after Binance's connector model): flat."""
    return {
        "symbol": symbol,
        "positionAmt": amount,
        "entryPrice": "0.0",
        "markPrice": "100.0",
        "unRealizedProfit": "0.0",
        "liquidationPrice": "0",
        "leverage": "5",
        "marginType": "cross",
        "positionSide": side,
        "updateTime": SYNTHETIC_UPDATE_MS,
    }


def coin_m_order_row(symbol: str = "BTCUSD_PERP", order_id: int = 3001) -> dict[str, object]:
    """One COIN-M ``openOrders`` row (SYNTHETIC; keys after Binance's connector model)."""
    return {
        "orderId": order_id,
        "symbol": symbol,
        "pair": symbol.partition("_")[0],
        "status": "NEW",
        "side": "BUY",
        "positionSide": "BOTH",
        "type": "LIMIT",
        "origQty": "1",
        "executedQty": "0",
        "price": "90.5",
        "time": SYNTHETIC_UPDATE_MS,
        "updateTime": SYNTHETIC_UPDATE_MS,
    }


def open_position_row(symbol: str = "BTCUSDT", amount: str = "0.010") -> dict[str, object]:
    """One ``positionRisk`` row with an open position (SYNTHETIC)."""
    return {
        "symbol": symbol,
        "positionSide": "BOTH",
        "positionAmt": amount,
        "entryPrice": "100.0",
        "breakEvenPrice": "100.1",
        "markPrice": "101.0",
        "unRealizedProfit": "0.01",
        "liquidationPrice": "50.0",
        "isolatedMargin": "0.5",
        "notional": "1.01",
        "marginAsset": "USDT",
        "isolatedWallet": "0.5",
        "initialMargin": "0.5",
        "maintMargin": "0.01",
        "positionInitialMargin": "0.5",
        "openOrderInitialMargin": "0",
        "adl": 2,
        "updateTime": SYNTHETIC_UPDATE_MS,
    }


def algo_order_row(symbol: str = "BTCUSDT") -> dict[str, object]:
    """One ``openAlgoOrders`` row: a conditional stop (SYNTHETIC)."""
    return {
        "algoId": 2001,
        "clientAlgoId": "stp-SYNTHETIC0000000000000001",
        "algoType": "CONDITIONAL",
        "orderType": "STOP_MARKET",
        "symbol": symbol,
        "side": "SELL",
        "positionSide": "BOTH",
        "timeInForce": "GTC",
        "quantity": "0",
        "algoStatus": "NEW",
        "actualOrderId": "",
        "actualPrice": "0",
        "triggerPrice": "95.25",
        "price": "0",
        "workingType": "MARK_PRICE",
        "reduceOnly": False,
        "closePosition": True,
        "priceProtect": False,
        "createTime": SYNTHETIC_UPDATE_MS,
        "updateTime": SYNTHETIC_UPDATE_MS,
        "triggerTime": 0,
    }


@dataclass(frozen=True)
class Recorded:
    """One request as the server saw it, with the verdict of its checks."""

    host: str
    method: str
    path: str
    query: tuple[tuple[str, str], ...]
    headers: dict[str, str]
    signed: bool
    signature_ok: bool | None
    timestamp_ok: bool | None
    raw_query: str

    @property
    def has_key_header(self) -> bool:
        """True when the request carried ``X-MBX-APIKEY``."""
        return KEY_HEADER.lower() in {name.lower() for name in self.headers}


Responder = Callable[[str, str], tuple[int, object, dict[str, str]] | None]


@dataclass
class FakeExchange:
    """The three loopback hosts. Use as a context manager; ``futures_origin``, ``spot_origin``
    and ``coin_m_origin``."""

    clock: Clock
    public_key: Ed25519PublicKey
    api_key_id: str
    bodies: dict[str, object] = field(default_factory=dict)
    refuse_signed: tuple[int, object] | None = None
    responder: Responder | None = None
    requests: list[Recorded] = field(default_factory=list)
    _servers: dict[str, ThreadingHTTPServer] = field(default_factory=dict)
    _threads: list[threading.Thread] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        """Fill the bodies of a clean account."""
        defaults = clean_bodies(self.now_ms())
        defaults.update(self.bodies)
        self.bodies = defaults

    def now_ms(self) -> int:
        """The server clock: the same clock module the program uses."""
        return self.clock.now_utc_ns() // NS_PER_MS

    @property
    def futures_origin(self) -> str:
        """``http://127.0.0.1:<port>`` of the futures host."""
        return f"http://{HOST}:{self._servers[FUTURES].server_address[1]}"

    @property
    def spot_origin(self) -> str:
        """``http://127.0.0.1:<port>`` of the spot host."""
        return f"http://{HOST}:{self._servers[SPOT].server_address[1]}"

    @property
    def coin_m_origin(self) -> str:
        """``http://127.0.0.1:<port>`` of the COIN-M host."""
        return f"http://{HOST}:{self._servers[COIN_M].server_address[1]}"

    def start(self) -> Self:
        """Start the three servers on free loopback ports."""
        for host in (FUTURES, SPOT, COIN_M):
            server = _Server((HOST, 0), _Handler, self, host)
            thread = threading.Thread(
                target=server.serve_forever, kwargs={"poll_interval": SERVER_POLL_S}, daemon=True
            )
            thread.start()
            self._servers[host] = server
            self._threads.append(thread)
        return self

    def stop(self) -> None:
        """Stop the servers and join their threads."""
        for server in self._servers.values():
            server.shutdown()
        for thread in self._threads:
            thread.join(JOIN_TIMEOUT_S)
        for server in self._servers.values():
            server.server_close()

    def __enter__(self) -> Self:
        """Start the servers."""
        return self.start()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop the servers."""
        self.stop()

    # -- inspection -------------------------------------------------------------------------

    def paths(self, host: str | None = None) -> list[str]:
        """The paths requested, in order, optionally of one host."""
        return [r.path for r in self.requests if host in {None, r.host}]

    def signed_requests(self) -> list[Recorded]:
        """Every request to a signed path."""
        return [r for r in self.requests if r.signed]

    def methods(self) -> set[str]:
        """Every HTTP method seen."""
        return {r.method for r in self.requests}

    # -- the checks the real exchange makes -------------------------------------------------

    def check_signature(self, raw_query: str) -> bool:
        """True when ``signature`` is last and a valid Ed25519 signature of the rest."""
        marker = f"&{SIGNATURE_PARAM}="
        head, found, tail = raw_query.rpartition(marker)
        if not found or "&" in tail or not head:
            return False
        try:
            signature = base64.b64decode(unquote(tail), validate=True)
            self.public_key.verify(signature, head.encode("ascii"))
        except (ValueError, InvalidSignature):
            return False
        return True

    def check_timestamp(self, query: dict[str, str]) -> bool:
        """BX-TIME-01: not 1000 ms ahead of the server, not older than ``recvWindow``."""
        try:
            timestamp = int(query["timestamp"])
            window = int(query["recvWindow"])
        except (KeyError, ValueError):
            return False
        server_ms = self.now_ms()
        return timestamp < server_ms + RECV_AHEAD_MS and server_ms - timestamp <= window

    def _record(self, host: str, method: str, target: str, headers: dict[str, str]) -> Recorded:
        parts = urlsplit(target)
        pairs = tuple(parse_qsl(parts.query, keep_blank_values=True))
        signed = parts.path in SIGNED_PATHS
        sig_ok = tim_ok = None
        if signed:
            sig_ok = (
                self.check_signature(parts.query) and headers.get(KEY_HEADER) == self.api_key_id
            )
            tim_ok = self.check_timestamp(dict(pairs))
        record = Recorded(
            host, method, parts.path, pairs, headers, signed, sig_ok, tim_ok, parts.query
        )
        with self._lock:
            self.requests.append(record)
        return record

    def _decide(self, record: Recorded) -> tuple[int, object, dict[str, str]]:
        if record.method != "GET":
            return HTTP_METHOD_NOT_ALLOWED, {"code": -1000, "msg": "method not allowed"}, {}
        if self.responder is not None:
            custom = self.responder(record.host, record.path)
            if custom is not None:
                return custom
        if record.path in PUBLIC_PATHS:
            return self._decide_public(record)
        if record.signed:
            return self._decide_signed(record)
        return HTTP_NOT_FOUND, {"code": -1000, "msg": "unknown path"}, {}

    def _decide_public(self, record: Recorded) -> tuple[int, object, dict[str, str]]:
        if record.has_key_header:
            return HTTP_UNAUTHORIZED, {"code": -2014, "msg": "a public path carried a key"}, {}
        body = (
            {"serverTime": self.now_ms()}
            if record.path == "/fapi/v1/time"
            else self.bodies[record.path]
        )
        return HTTP_OK, body, {}

    def _decide_signed(self, record: Recorded) -> tuple[int, object, dict[str, str]]:
        if self.refuse_signed is not None:
            return self.refuse_signed[0], self.refuse_signed[1], {}
        if not record.signature_ok:
            return HTTP_UNAUTHORIZED, {"code": -1022, "msg": "Signature is not valid."}, {}
        if not record.timestamp_ok:
            return HTTP_UNAUTHORIZED, {"code": -1021, "msg": "Timestamp outside recvWindow."}, {}
        return HTTP_OK, self.bodies[record.path], {}

    def answer(
        self, host: str, method: str, target: str, headers: dict[str, str]
    ) -> tuple[int, object, dict[str, str]]:
        """Record one request and decide the answer (status, JSON body, extra headers)."""
        record = self._record(host, method, target, headers)
        status, body, more = self._decide(record)
        return status, body, {WEIGHT_HEADER: str(len(self.requests)), **more}


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        exchange: FakeExchange,
        host: str,
    ) -> None:
        super().__init__(address, handler)
        self.exchange = exchange
        self.host = host


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _Server

    def _serve(self) -> None:
        headers = dict(self.headers.items())
        status, body, extra = self.server.exchange.answer(
            self.server.host, self.command, self.path, headers
        )
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        for name, value in extra.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(payload)
        self.close_connection = True

    def do_GET(self) -> None:
        self._serve()

    def do_POST(self) -> None:
        self._serve()

    def do_PUT(self) -> None:
        self._serve()

    def do_DELETE(self) -> None:
        self._serve()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Silence the default request log (it would write to stderr)."""
