"""MV11/MV16 FakeBybit wire facts: citations, switches, synthetic key/account facts, captures.

Every fact here is one of three kinds, and says which:

* DOC: an official Bybit V5 page, cited by URL and section (read 2026-11-04 for this task);
* LIVE: a keyless capture of 2026-10-15 retained under ``tests/unit/adapters/bybit/data`` and
  byte-pinned below (its README states how it was taken);
* SWITCH: an UNVERIFIED behaviour behind a named field of ``BybitSwitches`` with a stated default.
  A switch is a fixture assumption, never a verified vendor fact.

Synthetic balances, keys and per-endpoint limits are scenario data, never product defaults. Money is
exact ``Fraction``; no host clock, no random, no network. Shares no code with ``src`` except L0
types; the shared E6 types of ``wire_facts`` (``WireReply``, ``RequestLog``) are reused read-only.
"""

import hashlib
import hmac
import json
import posixpath
import re
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Final, Literal, cast
from urllib.parse import parse_qsl, quote, unquote

from tests.contract.venue.wire_facts import number

# ---------------------------------------------------------------------------------------------
# Citations
# ---------------------------------------------------------------------------------------------

DOC: Final = "https://bybit-exchange.github.io/docs/v5/"
DOC_GUIDE: Final = DOC + "guide (Authentication: HTTP Headers for Authenticated Endpoints)"
DOC_RATE_IP: Final = DOC + "rate-limit (IP Limit: HTTP IP limit)"
DOC_RATE_API: Final = DOC + "rate-limit (API Rate Limit: API rate limit response headers)"
DOC_ERROR: Final = DOC + "error (UTA / Common Error Codes)"
DOC_ERROR_HTTP: Final = DOC + "error (HTTP Status Codes)"
DOC_ERROR_WS_OE: Final = DOC + "error (WS OE General code)"
DOC_APIKEY: Final = DOC + "user/apikey-info (Response Parameters, Response Example)"
DOC_FAQ: Final = (
    "https://bybit-exchange.github.io/docs/faq (API key validity, 90 days without IP binding; "
    "plan MV-13 VERIFIED)"
)
DOC_WALLET: Final = DOC + "account/wallet-balance (Request Parameters, Response Example)"
DOC_ACCOUNT: Final = DOC + "account/account-info (Response Parameters)"
DOC_POSITION: Final = DOC + "position (Get Position Info: Request Parameters)"
DOC_OPEN_ORDER: Final = DOC + "order/open-order (Get Open & Closed Orders: Request Parameters)"
DOC_ORDER_HISTORY: Final = DOC + "order/order-list (Get Order History: startTime/endTime, limit)"
DOC_EXECUTION: Final = DOC + "order/execution (Get Trade History: startTime/endTime)"
DOC_SYSTEM: Final = DOC + "system-status (Response Example)"
DOC_MARKET: Final = DOC + "market/"
DOC_WS: Final = DOC + "ws/connect"
LIVE: Final = "LIVE 2026-10-15 tests/unit/adapters/bybit/data/"
PLAN_MV11: Final = ".cache/mv-design/PLAN.md task MV11"
# MV16, the write side (read 2026-11-04 for this task).
DOC_CREATE: Final = DOC + "order/create-order"
DOC_CREATE_ASYNC: Final = DOC_CREATE + (
    " (Response Parameters: the acknowledgement means the request was accepted; asynchronous)"
)
DOC_CREATE_LINK: Final = DOC_CREATE + " (orderLinkId: at most 36 characters, unique)"
DOC_CREATE_MARKET: Final = DOC_CREATE + (
    " (info: a market order becomes an IOC limit order; nothing executes outside the slippage"
    " limit; Market always IOC)"
)
DOC_CREATE_POST_ONLY: Final = (
    DOC_CREATE + " (info: a PostOnly that would fill at once is cancelled)"
)
DOC_CREATE_REDUCE: Final = DOC_CREATE + (
    " (reduceOnly: the position can only reduce; no TP/SL with reduceOnly)"
)
DOC_CREATE_CONDITIONAL: Final = DOC_CREATE + (
    " (triggerDirection 1 rise / 2 fall, triggerPrice, triggerBy; info: the conditional order"
    " does not occupy margin and is cancelled at trigger if margin is insufficient; at most 10"
    " active conditional orders per symbol; closeOnTrigger)"
)
DOC_CREATE_TPSL: Final = DOC_CREATE + (
    " (tpslMode Full: entire position, Market only; Partial: tp/sl with the qty actually filled;"
    " limit tp/sl requires Partial)"
)
DOC_CANCEL: Final = DOC + (
    "order/cancel-order (orderId or orderLinkId required, orderId first; only unfilled or"
    " partially filled orders; asynchronous acknowledgement)"
)
DOC_LEVERAGE: Final = DOC + (
    "position/leverage (buyLeverage = sellLeverage in one-way mode; [1, max leverage]; result {})"
)
DOC_TRADING_STOP: Final = DOC + (
    "position/trading-stop (tpslMode, positionIdx required; 0 cancels; trailingStop is a price"
    " distance; activePrice; the system creates and cancels the conditional orders)"
)
DOC_ORDER_RETENTION: Final = DOC + (
    "order/order-list (rule: Cancelled without fills, Rejected and Deactivated only for the last"
    " 24 hours; 7 days by default)"
)
DOC_OPEN_ONLY: Final = DOC + (
    "order/open-order (openOnly 0 open statuses only, 1 the recent 500 closed; ignored for an"
    " orderId or orderLinkId query)"
)
DOC_OPEN_ORDER_PRIORITY: Final = DOC + (
    "order/open-order (tip: several params are processed by the priority orderId > orderLinkId"
    " > symbol > baseCoin; read 2026-11-04)"
)
DOC_ENUM: Final = DOC + "enum (orderStatus, rejectReason, cancelType, stopOrderType)"
DOC_POSITION_FIELDS: Final = DOC + "position (Response Parameters: tradeMode deprecated, always 0)"
DOC_WS_PRIVATE: Final = DOC + "ws/connect (Authentication; private pong; Customise Private)"
DOC_WS_ORDER: Final = DOC + "websocket/private/order"
DOC_WS_EXECUTION: Final = DOC + "websocket/private/execution"
DOC_WS_POSITION: Final = DOC + "websocket/private/position"
DOC_WS_WALLET: Final = DOC + "websocket/private/wallet (no snapshot on subscribe)"
PLAN_MV16: Final = ".cache/mv-design/PLAN.md task MV16"

# ---------------------------------------------------------------------------------------------
# Codes and limits (DOC unless marked)
# ---------------------------------------------------------------------------------------------

RET_OK: Final = 0
SERVER_TIMEOUT: Final = 10000
PARAMS: Final = 10001
TIME_WINDOW: Final = 10002
KEY_INVALID: Final = 10003
SIGN_ERROR: Final = 10004
PERMISSION: Final = 10005
TOO_MANY_VISITS: Final = 10006
REGION: Final = 10009
UNMATCHED_IP: Final = 10010
SERVER_ERROR: Final = 10016
SYMBOL_WHITELIST: Final = 10029
FREQUENCY: Final = 10429
"""DOC v5/error lists 10429 ONLY in the WS OE General code table (WebSocket order entry), not as a
REST code: the REST answer the REFUSE_1008 fault injects with it is SYNTHETIC."""
KEY_EXPIRED: Final = 33004
# MV16 write codes, DOC v5/error (UTA table).
ORDER_NOT_EXISTS: Final = 110001
PRICE_RANGE: Final = 110003
AVAILABLE_LOW: Final = 110007
ORDER_COMPLETED: Final = 110008
STOP_ORDERS_MAX: Final = 110009
ORDER_CANCELLED: Final = 110010
TRUNCATED_ZERO: Final = 110017
LEVERAGE_UNCHANGED: Final = 110043
LINK_ID_DUPLICATE: Final = 110072
PROCESSING: Final = 110079
EXPECT_RISING: Final = 110092
EXPECT_FALLING: Final = 110093
NOTIONAL_LOW: Final = 110094

MESSAGES: Final = {
    SERVER_TIMEOUT: "Server Timeout",
    PARAMS: "Request parameter error",
    TIME_WINDOW: "The request time exceeds the time window range.",
    KEY_INVALID: "API key is invalid. Check whether the key and domain are matched",
    SIGN_ERROR: "Error sign, please check your signature generation algorithm.",
    PERMISSION: "Permission denied, please check your API key permissions.",
    TOO_MANY_VISITS: "Too many visits!",
    REGION: "Service Restricted: Access is currently unavailable for your region.",
    UNMATCHED_IP: "Unmatched IP, please check your API key's bound IP addresses.",
    SERVER_ERROR: "Server error.",
    SYMBOL_WHITELIST: "The requested symbol is invalid, please check symbol whitelist",
    FREQUENCY: "System level frequency protection",
    KEY_EXPIRED: "Your api key has expired",
    ORDER_NOT_EXISTS: "Order does not exist",
    PRICE_RANGE: "Order price exceeds the allowable range.",
    AVAILABLE_LOW: "Available balance is insufficient",
    ORDER_COMPLETED: "The order has been completed or cancelled.",
    STOP_ORDERS_MAX: "The number of stop orders exceeds the maximum allowable limit",
    ORDER_CANCELLED: "The order has been cancelled",
    TRUNCATED_ZERO: "orderQty will be truncated to zero",
    LEVERAGE_UNCHANGED: "Set leverage has not been modified.",
    LINK_ID_DUPLICATE: "OrderLinkedID is duplicate",
    PROCESSING: "The order is processing and can not be operated, please try again later",
    EXPECT_RISING: "expect Rising, but trigger_price <= current",
    EXPECT_FALLING: "expect Falling, but trigger_price >= current",
    NOTIONAL_LOW: "Order notional value below the lower limit",
}
"""DOC v5/error wording (10006: DOC v5/rate-limit "Too many visits!"; 10429: the WS OE General code
table, injected on REST only as a SYNTHETIC fault answer). Untrusted text: the product never reads
retMsg; the fake carries it only so the envelope is complete."""

HTTP_UNAUTHORIZED: Final = 401
HTTP_FORBIDDEN: Final = 403
HTTP_NOT_FOUND: Final = 404
HTTP_TOO_MANY: Final = 429
FORBIDDEN_STATUS: Final = 405
"""SYNTHETIC: the fake's closed answer to a FORBIDDEN_CALLED path (PLAN MV11), not a vendor fact."""

NS_PER_MS: Final = 1_000_000
NS_PER_S: Final = 1_000_000_000
DAY_MS: Final = 86_400_000
IP_POOL_REQUESTS: Final = 600
IP_POOL_WINDOW_NS: Final = 5 * NS_PER_S
IP_BAN_NS: Final = 600 * NS_PER_S
"""DOC v5/rate-limit: 600 requests per 5 s per IP; "403, access too frequent"; wait at least
10 minutes, then the ban is lifted automatically."""
FUTURE_TOLERANCE_MS: Final = 1000
DEFAULT_RECV_WINDOW_MS: Final = 5000
"""DOC v5/guide: server_time - recv_window <= timestamp < server_time + 1000; recv_window 5000."""
UID_WINDOW_NS: Final = NS_PER_S
"""DOC v5/rate-limit: the API rate limit is per UID, per endpoint, per second."""
KEY_VALIDITY_MS: Final = 90 * DAY_MS
"""DOC faq (plan MV-13 VERIFIED): a key without an IP binding is valid for 90 days."""
HISTORY_WINDOW_MS: Final = 7 * DAY_MS
"""DOC order/order-list and order/execution: startTime..endTime at most 7 days."""
IDLE_CUT_NS: Final = 600 * NS_PER_S
"""DOC v5/ws/connect: with no ping-pong and no data sent from the server, the connection is cut
off after 10 minutes."""
ARGS_CHARS_MAX: Final = 21_000
"""DOC v5/ws/connect: the args of one public connection may not exceed 21,000 characters."""
PUBLIC_LINEAR_PATH: Final = "/v5/public/linear"
"""DOC v5/ws/connect: wss://stream.bybit.com/v5/public/linear (LIVE 2026-10-15)."""
PRIVATE_PATH: Final = "/v5/private"
"""DOC v5/ws/connect: wss://stream.bybit.com/v5/private (the sbox StreamSpec path)."""
PRIVATE_TOPICS: Final = ("order", "execution", "position", "wallet")
"""DOC v5/websocket/private/*: the all-in-one topics the product subscribes."""
LINK_ID_MAX: Final = 36
LINK_ID_CHARS: Final = re.compile(r"[A-Za-z0-9_-]+")
"""DOC order/create-order: orderLinkId at most 36 characters of numbers, letters (upper and lower
case), dashes and underscores; unique."""
CONDITIONAL_MAX: Final = 10
"""DOC order/create-order (Perps & Futures): at most 10 active conditional orders per symbol."""
CLOSED_RECENT_MAX: Final = 500
"""DOC order/open-order: openOnly 1 returns at most the most recent 500 closed orders."""
SHORT_RETENTION_MS: Final = DAY_MS
"""DOC order/order-list: Cancelled (no fill), Rejected and Deactivated only for the last 24 h."""
OPEN_STATUSES: Final = frozenset({"New", "PartiallyFilled", "Untriggered"})
"""DOC enum orderStatus: the open statuses (every other status is closed)."""
AUTH_SIGN_PREFIX: Final = "GET/realtime"
"""DOC v5/ws/connect: the private auth signature is HMAC_SHA256(secret, "GET/realtime" + expires),
lower-case hex; expires (ms) must be greater than the current time."""

AUTH_CHECK_ORDER: Final = (
    "IP_BAN",
    "HEADERS",
    "API_KEY",
    "TIMESTAMP_WINDOW",
    "SIGNATURE",
    "KEY_EXPIRY",
    "IP_BINDING",
    "PERMISSION",
    "UID_RATE",
)
"""UNVERIFIED fixture order of the auth checks: the docs give no precedence, so every fidelity row
violates exactly one check, never two at once."""

KLINE_INTERVALS: Final = frozenset(
    {"1", "3", "5", "15", "30", "60", "120", "240", "360", "720", "D", "W", "M"}
)
"""DOC v5/market/kline: the interval values (LIVE: interval 7 is NOT an error, an empty list)."""
OI_INTERVALS: Final = frozenset({"5min", "15min", "30min", "1h", "4h", "1d"})
BOOK_DEPTHS: Final = frozenset({1, 50, 200, 1000})
"""DOC v5/websocket/public/orderbook: linear depths 1, 50, 200 and 1000."""
PERMISSION_GROUPS: Final = (
    "ContractTrade",
    "Spot",
    "Wallet",
    "Options",
    "Derivatives",
    "CopyTrading",
    "BlockTrade",
    "Exchange",
    "NFT",
    "Affiliate",
    "Earn",
    "FiatP2P",
    "FiatConvertBroker",
    "FiatGlobalPay",
    "FiatBitPay",
    "BitCard",
    "ByXPost",
    "Compliance",
)
"""DOC user/apikey-info Response Example: the permission groups, each a list of names."""
EPOCH_TEXT: Final = "1970-01-01T00:00:00Z"
BOUND_DEADLINE_DAY: Final = -2
"""DOC user/apikey-info Response Example: the IP-bound example key shows deadlineDay -2 and
expiredAt at the Unix epoch (deadlineDay/expiredAt apply only to keys with no IP bound)."""

# ---------------------------------------------------------------------------------------------
# Switches (every UNVERIFIED choice, with its default)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BybitSwitches:
    """Named UNVERIFIED behaviours. The defaults are fixture choices, not vendor facts."""

    error_http_status: int = 200
    """SWITCH ERROR_HTTP_STATUS: the HTTP status that carries a non-zero retCode other than 10001
    (LIVE shows 10001 on HTTP 200 only)."""
    sign_type_ignored_for_hmac: bool = True
    """SWITCH SIGN_TYPE_IGNORED_FOR_HMAC: X-BAPI-SIGN-TYPE "2" sent with an HMAC key is accepted
    (the SafeBox SI4 signer and pybit always send it; DOC names no such header for HMAC)."""
    absent_window_in_payload: Literal["EMPTY", "DEFAULT_5000"] = "EMPTY"
    """SWITCH ABSENT_WINDOW_IN_PAYLOAD: what stands for recv_window in the signed payload when the
    X-BAPI-RECV-WINDOW header is absent (the window itself defaults to 5000, DOC)."""
    ip_window: Literal["SLIDING", "FIXED"] = "SLIDING"
    """SWITCH IP_WINDOW: whether the 5 s IP window slides or is fixed (DOC: "5-second window")."""
    query_api_after_flip: bool = True
    """SWITCH QUERY_API_AFTER_FLIP: after a permission flip the key can still read query-api (which
    shows the emptied groups); every other signed read answers 10005."""
    non_unified_account_code: int = PARAMS
    """SWITCH NON_UNIFIED_ACCOUNT_CODE: wallet-balance with an accountType other than UNIFIED."""
    limit_out_of_range_code: int = PARAMS
    """SWITCH LIMIT_OUT_OF_RANGE_CODE: a limit outside the DOC range (the product sends none)."""
    maintenance_reply: Literal["HTTP_503", "RET_10016"] = "HTTP_503"
    """SWITCH MAINTENANCE_REPLY: the answer to a request during a scripted maintenance."""
    cursor_unescaped_accepted: bool = True
    """SWITCH CURSOR_UNESCAPED_ACCEPTED: LIVE proves only the doubly escaped instruments cursor."""
    idle_counts_control_frames: bool = False
    """SWITCH IDLE_COUNTS_CONTROL_FRAMES: whether a subscribe/unsubscribe exchange resets the
    10-minute idle cut (DOC names ping-pong and server data only)."""
    pong_form: Literal["LIVE_LINEAR", "DOC_PRIVATE"] = "LIVE_LINEAR"
    """SWITCH PONG_FORM: the default is the public linear pong of LIVE 2026-10-15 AND of the DOC
    v5/ws/connect Linear/Inverse example (success true, ret_msg "pong", op "ping"). DOC_PRIVATE is
    the DOC v5/ws/connect PRIVATE-channel pong form (req_id, op "pong", args [ms], conn_id), a
    counterfactual on the public linear stream."""
    resubscribe_refused: bool = True
    """SWITCH RESUBSCRIBE_REFUSED: subscribing a topic already subscribed answers success false."""
    args_overflow: Literal["REFUSE", "CLOSE"] = "REFUSE"
    """SWITCH ARGS_OVERFLOW: a subscribe over the 21,000-character args limit is refused (success
    false) or the connection is closed; the limit itself is DOC."""
    # -- MV16, the write side --------------------------------------------------------------------
    closed_link_id_reusable: bool = False
    """SWITCH CLOSED_LINK_ID_REUSABLE: whether the orderLinkId of a CLOSED order may be used again
    (DOC says only "unique"; the default refuses any known id with 110072)."""
    market_slippage: Literal["RATIO_X", "NONE"] = "RATIO_X"
    """SWITCH MARKET_SLIPPAGE: the slippage limit of a market order, as a ratio of the mark (DOC:
    a percentage from the mark price, value not stated). RATIO_X: the captured instrument's
    riskParameters.priceLimitRatioX; NONE: no limit."""
    limit_price_band: Literal["RATIO_Y", "OFF"] = "RATIO_Y"
    """SWITCH LIMIT_PRICE_BAND: a limit price beyond mark x (1 +/- priceLimitRatioY) of the captured
    instrument answers 110003 (the code is DOC; the band's formula is not)."""
    reduce_only_excess: Literal["TRUNCATE", "REJECT_110017"] = "TRUNCATE"
    """SWITCH REDUCE_ONLY_EXCESS: a reduce-only order larger than the position is cut to the
    position (DOC 110017 says the qty is "truncated") or refused with 110017."""
    qty_off_step: Literal["TRUNCATE", "REFUSE_10001"] = "TRUNCATE"
    """SWITCH QTY_OFF_STEP: a qty off the qtyStep is truncated to the step (zero: 110017) or
    refused with 10001."""
    price_off_tick: Literal["REFUSE_10001", "ACCEPT"] = "REFUSE_10001"
    """SWITCH PRICE_OFF_TICK: a price, trigger price or stop price off the tickSize."""
    trailing_off_tick: Literal["ACCEPT", "REFUSE_10001"] = "ACCEPT"
    """SWITCH TRAILING_OFF_TICK: a trailingStop distance off the tickSize (the product keeps the
    tick fit UNVERIFIED until the drill)."""
    trailing_price: Literal["LastPrice", "MarkPrice"] = "LastPrice"
    """SWITCH TRAILING_PRICE: the price a position trailing stop follows (DOC names none)."""
    cancel_finished_code: int = ORDER_NOT_EXISTS
    """SWITCH CANCEL_FINISHED_CODE: the answer to a cancel of a closed order (DOC: only unfilled or
    partially filled orders can be cancelled; 110001, 110008 and 110010 are all DOC codes)."""
    cancel_pending_code: int = PROCESSING
    """SWITCH CANCEL_PENDING_CODE: the answer to a cancel of an order still inside its ACK_LAG
    (DOC 110079 "The order is processing")."""
    json_types_strict: bool = True
    """SWITCH JSON_TYPES_STRICT: a JSON body value of another type than the DOC parameter type
    (positionIdx and triggerDirection integer, reduceOnly and closeOnTrigger boolean, the rest
    string) answers 10001; False coerces the text forms."""
    write_permission_by_name: bool = True
    """SWITCH WRITE_PERMISSION_BY_NAME: an order write needs ContractTrade "Order" and a position
    write ContractTrade "Position" (DOC user/apikey-info names; the per-path map is not DOC)."""
    subscribe_before_auth_refused: bool = True
    """SWITCH SUBSCRIBE_BEFORE_AUTH_REFUSED: a private subscribe before a successful auth answers
    success false (the form is SYNTHETIC)."""
    history_includes_open: bool = False
    """SWITCH HISTORY_INCLUDES_OPEN: order/history also lists open orders (DOC names closed
    statuses only)."""
    conditional_cap_counts_tpsl: bool = False
    """SWITCH CONDITIONAL_CAP_COUNTS_TPSL: the 10-per-symbol cap also counts the position TP/SL
    orders (default: only conditional orders, stopOrderType Stop)."""
    tpsl_side_check: bool = True
    """SWITCH TPSL_SIDE_CHECK: trading-stop refuses (10001) a long's stopLoss at or above, or its
    takeProfit at or below, the trigger price (a short's the other way)."""
    partial_size_required: bool = True
    """SWITCH PARTIAL_SIZE_REQUIRED: trading-stop Partial refuses (10001) a TP or SL without its
    tpSize / slSize (DOC: the sizes are "valid for TP/SL partial mode" and must be equal)."""

    def __post_init__(self) -> None:
        for name in (
            "sign_type_ignored_for_hmac",
            "query_api_after_flip",
            "cursor_unescaped_accepted",
            "idle_counts_control_frames",
            "resubscribe_refused",
            "closed_link_id_reusable",
            "json_types_strict",
            "write_permission_by_name",
            "subscribe_before_auth_refused",
            "history_includes_open",
            "conditional_cap_counts_tpsl",
            "tpsl_side_check",
            "partial_size_required",
        ):
            if type(getattr(self, name)) is not bool:
                raise ValueError("native switch boolean required")
        for name in (
            "error_http_status",
            "non_unified_account_code",
            "limit_out_of_range_code",
            "cancel_finished_code",
            "cancel_pending_code",
        ):
            if type(getattr(self, name)) is not int:
                raise ValueError("native switch integer required")
        if self.cancel_finished_code not in {ORDER_NOT_EXISTS, ORDER_COMPLETED, ORDER_CANCELLED}:
            raise ValueError("DOC cancel code required")
        choices = {
            "absent_window_in_payload": {"EMPTY", "DEFAULT_5000"},
            "ip_window": {"SLIDING", "FIXED"},
            "maintenance_reply": {"HTTP_503", "RET_10016"},
            "pong_form": {"LIVE_LINEAR", "DOC_PRIVATE"},
            "args_overflow": {"REFUSE", "CLOSE"},
            "market_slippage": {"RATIO_X", "NONE"},
            "limit_price_band": {"RATIO_Y", "OFF"},
            "reduce_only_excess": {"TRUNCATE", "REJECT_110017"},
            "qty_off_step": {"TRUNCATE", "REFUSE_10001"},
            "price_off_tick": {"REFUSE_10001", "ACCEPT"},
            "trailing_off_tick": {"ACCEPT", "REFUSE_10001"},
            "trailing_price": {"LastPrice", "MarkPrice"},
        }
        if any(getattr(self, name) not in allowed for name, allowed in choices.items()):
            raise ValueError("closed switch choice required")


# ---------------------------------------------------------------------------------------------
# Synthetic key and account facts
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BybitKey:
    """One SYNTHETIC API key: its HMAC secret, owner and the query-api facts."""

    api_key: str = field(repr=False)
    secret: bytes = field(repr=False)
    uid: int
    created_ms: int
    ips: tuple[str, ...] = ("*",)
    read_only: int = 0
    permissions: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("ContractTrade", ("Order", "Position")),
    )

    def __post_init__(self) -> None:
        if type(self.api_key) is not str or not self.api_key.startswith("SYNTHETIC_"):
            raise ValueError("synthetic fixture key only")
        if type(self.secret) is not bytes or not self.secret.startswith(b"SYNTHETIC_"):
            raise ValueError("synthetic fixture secret only")
        if type(self.uid) is not int or self.uid <= 0 or type(self.created_ms) is not int:
            raise ValueError("native synthetic key owner required")
        if (
            self.read_only not in {0, 1}
            or not self.ips
            or any(type(ip) is not str for ip in self.ips)
        ):
            raise ValueError("closed synthetic key facts required")
        names = [name for name, _ in self.permissions]
        if len(set(names)) != len(names) or not set(names) <= set(PERMISSION_GROUPS):
            raise ValueError("DOC permission groups required")

    @property
    def ip_bound(self) -> bool:
        return "*" not in self.ips


@dataclass(frozen=True, slots=True)
class BybitSettings:
    """SYNTHETIC account scenario; nothing here is a current account fact or a product default."""

    key: BybitKey
    wallet: tuple[tuple[str, str], ...] = (("USDT", "10000"), ("USDC", "0"))
    margin_mode: str = "ISOLATED_MARGIN"
    unified_margin_status: int = 5
    caller_ip: str = "127.0.0.1"
    uid_limits: tuple[tuple[str, int], ...] = (
        ("/v5/user/query-api", 10),
        ("/v5/account/info", 50),
        ("/v5/account/wallet-balance", 50),
        ("/v5/position/list", 50),
        ("/v5/order/realtime", 50),
        ("/v5/order/history", 50),
        ("/v5/execution/list", 50),
        ("/v5/order/create", 10),
        ("/v5/order/cancel", 10),
        ("/v5/position/trading-stop", 10),
        ("/v5/position/set-leverage", 10),
    )
    """Per-UID per-endpoint requests a second as the DOC v5/rate-limit table read 2026-11-04
    (query-api 10/s, the others 50/s); scenario values, the mechanism (headers, 10006) is DOC. The
    write rows are the PLAN MV17 reading (10/s); the table's linear column is not legible in the
    page text, so these four are scenario values only."""
    ip_limit: int = IP_POOL_REQUESTS
    ack_lag_ms: int = 5
    """MV16 ACK_LAG: DOC order/create-order says the request is asynchronous and gives no time; the
    order's state appears this many ms after the acknowledgement (SYNTHETIC scenario value)."""
    default_leverage: int = 5
    """SYNTHETIC: the leverage of a symbol with no position and no set-leverage yet (the MV11
    read side showed 5)."""
    taker_fee: str = "0.00055"
    maker_fee: str = "0.0002"
    """SYNTHETIC fee rates (scenario data, never a product default or an account fact)."""

    def __post_init__(self) -> None:
        if type(self.key) is not BybitKey:
            raise ValueError("native synthetic key required")
        if type(self.ack_lag_ms) is not int or self.ack_lag_ms < 0:
            raise ValueError("native nonnegative ack lag required")
        if type(self.default_leverage) is not int or self.default_leverage < 1:
            raise ValueError("native leverage required")
        if number(self.taker_fee) < 0 or number(self.maker_fee) < 0:
            raise ValueError("nonnegative synthetic fees required")
        if any(number(amount) < 0 for _, amount in self.wallet):
            raise ValueError("nonnegative synthetic wallet required")
        if self.margin_mode not in {"ISOLATED_MARGIN", "REGULAR_MARGIN", "PORTFOLIO_MARGIN"}:
            raise ValueError("DOC margin mode required")
        if type(self.ip_limit) is not int or self.ip_limit <= 0:
            raise ValueError("native IP limit required")
        if any(type(limit) is not int or limit <= 0 for _, limit in self.uid_limits):
            raise ValueError("native UID limits required")


SYNTHETIC_API: Final = "SYNTHETIC_MV11_BYBIT_KEY"
SYNTHETIC_SECRET: Final = b"SYNTHETIC_MV11_BYBIT_SECRET"
SYNTHETIC_UID: Final = 7_700_011
CAPTURE_TIME_MS: Final = 1_792_105_620_057
"""The venue time of the retained captures (2026-10-15 23:07 UTC), the fake's start time."""

# ---------------------------------------------------------------------------------------------
# Byte-pinned public captures (LIVE, retained data)
# ---------------------------------------------------------------------------------------------

DATA: Final = Path(__file__).resolve().parents[2] / "unit/adapters/bybit/data"
CAPTURES: Final = {
    "instruments_linear_all_rules.json": (
        "cbdbe52208e31360ec27e0d4a4e0adc43203f07eeabf0f185e5c5241b9944f89"
    ),
    "instruments_linear_all_selected.json": (
        "77f9484b357cef3cd5b4a54f59b4e003a7332800df04c313bc9084cf40d5b589"
    ),
    "tickers_linear_all_selected.json": (
        "61a70f6e3bbfeb09f977d710ae1fba280c785ec0d358dc41141ef52506f8191a"
    ),
    "orderbook_btcusdt_l50.json": (
        "3d79d92dd2646e25917634ab026369350fa7ff7c6ccab3c3a32ce706f7bccb9f"
    ),
    "kline_btcusdt_1m_l10.json": "8d14363223f03b0b379c7d1b7bef7072abfe7a4c0ef1e38de0c146c4030cc9b1",
    "kline_btcusdt_d_l3.json": "3a6fef78821ec9130e95516d1a1cd4628e537a030dcfd6ab46761e31ea89461d",
    "mark_price_kline_btcusdt_1m_l5.json": (
        "77781cba1790f18823cae06a447f08f4a1085c322ce034e76da214dbca01846c"
    ),
    "index_price_kline_btcusdt_1m_l5.json": (
        "b329cf7e3df7cbe3be31008417d916b2f11d0d9b1283626e89a32894c06d3b66"
    ),
    "funding_history_btcusdt_l10.json": (
        "12abb5708a5d9dfb1d614d3886118a8ca9af9184a5f2cd1b349447b70ad5f90c"
    ),
    "open_interest_btcusdt_5min_l5.json": (
        "cf1deff2be1091edf2e54e99755f58d5a04e42618b336a4c34ec9fbc2ce6c2f5"
    ),
    "risk_limit_btcusdt.json": "b9ab273dfe221132ec8c5e727e24054a5be6c68a9c906cb25927cd3921f221ff",
    "recent_trade_btcusdt_l20.json": (
        "c83813214aeb21d3c66ca7f6e15777e4b5f3994afedfb3fb9f61d23ed70f6fdf"
    ),
    "ws_tickers_btcusdt.json": "f683956e3f9295a658add4a0491d1283668ae6ca7a36ffa6f1eb8ad87db2f61b",
    "ws_control.json": "e8cc67a532431fb4895fa1fdd9cd4bff80498b156e0aaa24938b29be5f55b4bc",
    "time.json": "40db80b402d1989be617673de6b6b7f0eca2e07e3d3cc6dc57604f929aab116a",
    "system_status.json": "502d3f169356f9101de8653a2dbbcdbfec7db96be10f1a820c19996093a88355",
    "instruments_linear_page1_limit3.json": (
        "c93873cf2a69fe87fce1f937c90a4f70fb04d3fd45a971f616cad0ee736c6fa4"
    ),
    "instruments_linear_delivering.json": (
        "032bdd0a799a4052723e5a3c402119e25ac8fb097c1724ef61ec932b2b33ac3d"
    ),
    "error_instruments_bad_category.json": (
        "8355b65935dd0b318e55bf07861b548482c5fb2d5e26c5267efbda8c771aef52"
    ),
    "error_tickers_unknown_symbol.json": (
        "18211cafd99604daa12b8ac3f8dee7362979c4182b201b6296f9e97757f60aae"
    ),
    "error_unknown_path_404.json": (
        "58f03310fe819a1c29e465d630f5a183c14482c743d784bffdcf56e84445a295"
    ),
    "tickers_linear_btcusdt.json": (
        "f1e44d4d7d7add13171e6808aa963ab4451e498fdbfc71c6d655a2e83d7e255e"
    ),
}


def capture(name: str) -> dict[str, object]:
    """One retained LIVE capture, refused when its bytes changed."""
    if name not in CAPTURES:
        raise ValueError("capture is not pinned for MV11")
    data = (DATA / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != CAPTURES[name]:
        raise ValueError("retained Bybit capture changed")
    document = json.loads(data.decode("utf-8"))
    if type(document) is not dict:
        raise ValueError("capture object required")
    return document


def captured_body(name: str) -> dict[str, object]:
    body = capture(name)["body"]
    if type(body) is not dict:
        raise ValueError("captured JSON body required")
    return body


def captured_result(name: str) -> dict[str, object]:
    result = captured_body(name)["result"]
    if type(result) is not dict:
        raise ValueError("captured result object required")
    return result


def captured_symbols() -> frozenset[str]:
    """LIVE: the 906 Trading symbols of the full instruments answer (a projection capture)."""
    rows = capture("instruments_linear_all_rules.json")["rows"]
    if type(rows) is not list:
        raise ValueError("captured projection rows required")
    found = frozenset(str(cast("list[object]", row)[0]) for row in rows)
    if len(found) != len(rows):
        raise ValueError("captured symbols repeat")
    return found


def captured_frames(name: str) -> list[dict[str, object]]:
    """The frames the venue SENT in a WebSocket capture (not ours), in order."""
    frames = capture(name)["frames"]
    if type(frames) is not list:
        raise ValueError("captured frames required")
    return [
        cast("dict[str, object]", entry["msg"])
        for entry in frames
        if type(entry) is dict and entry.get("dir") != "out" and type(entry.get("msg")) is dict
    ]


# ---------------------------------------------------------------------------------------------
# Wire request and helpers
# ---------------------------------------------------------------------------------------------


def wire_json(value: object) -> bytes:
    """Compact JSON in insertion order, UTF-8 (LIVE bodies are compact and keep key order)."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(
        "utf-8"
    )


def plain(value: Fraction) -> str:
    """The exact terminating decimal text of ``value`` with the fewest digits, never float."""
    if type(value) is not Fraction:
        raise ValueError("native Fraction required")
    for scale in range(19):
        scaled = value * 10**scale
        if scaled.denominator == 1:
            digits = str(abs(scaled.numerator)).rjust(scale + 1, "0")
            sign = "-" if value < 0 else ""
            if scale == 0:
                return sign + digits
            return sign + digits[:-scale] + "." + digits[-scale:]
    raise ValueError("synthetic amount needs a terminating decimal")


def query_text(pairs: tuple[tuple[str, str], ...]) -> str:
    """``key=value`` pairs in the given order, every value percent-encoded (no safe characters)."""
    return "&".join(quote(k, safe="") + "=" + quote(v, safe="") for k, v in pairs)


@dataclass(frozen=True, slots=True)
class BybitRequest:
    """One raw request as it reached the venue: the query string and body EXACTLY as sent, because
    the Bybit signature covers them as sent (DOC v5/guide)."""

    method: str
    path: str
    query: str = ""
    body: bytes = b""
    headers: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if type(self.method) is not str or self.method not in {"GET", "POST", "PUT", "DELETE"}:
            raise ValueError("closed raw wire method required")
        if (
            type(self.path) is not str
            or not self.path.startswith("/")
            or any(x in self.path for x in ("..", ":", "?", "#", "\0", "\r", "\n", " "))
        ):
            raise ValueError("closed raw wire path required")
        if (
            type(self.query) is not str
            or not self.query.isascii()
            or (self.query and not self.query.isprintable())
            or "#" in self.query
            or " " in self.query
        ):
            raise ValueError("printable ASCII query required")
        if type(self.body) is not bytes or len(self.body) > 65_536:
            raise ValueError("bounded raw body required")
        names: list[str] = []
        for row in self.headers:
            pair: object = row
            if type(pair) is not tuple or len(pair) != 2 or any(type(x) is not str for x in pair):
                raise ValueError("native header text pairs required")
            names.append(row[0].lower())
        if len(set(names)) != len(names):
            raise ValueError("duplicate wire header refused")
        _ = self.params  # parse once: a malformed query fails at construction

    def __repr__(self) -> str:
        return (
            f"BybitRequest(method={self.method!r},path={self.path!r},query_bytes={len(self.query)})"
        )

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        if not self.query:
            return ()
        return tuple(
            parse_qsl(
                self.query,
                keep_blank_values=True,
                strict_parsing=True,
                encoding="utf-8",
                errors="strict",
                max_num_fields=64,
            )
        )

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)

    @property
    def params_hash(self) -> str:
        return params_digest(self.query, self.body)


def params_digest(query: str, body: bytes = b"") -> str:
    """The request-log digest: the sorted canonical query (a query that does not parse is hashed
    exactly as sent), a newline, then the body."""
    try:
        pairs = parse_qsl(
            query,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=64,
        )
        canonical = query_text(tuple(sorted(pairs))) if query else ""
    except ValueError:
        canonical = query
    return hashlib.sha256(canonical.encode("utf-8", "backslashreplace") + b"\n" + body).hexdigest()


def path_forms(path: str) -> frozenset[str]:
    """The lower-case spellings one raw path may route to: as sent, and percent-decoded (until
    stable) with repeated slashes and dot segments folded. FORBIDDEN_CALLED matches any of them
    (an over-approximation, on purpose)."""
    forms = {path.lower()}
    decoded = path
    for _ in range(4):
        step = unquote(decoded)
        if step == decoded:
            break
        decoded = step
    folded = posixpath.normpath(re.sub("/+", "/", decoded)) if decoded else decoded
    forms.update({decoded.lower(), folded.lower()})
    return frozenset(forms)


def under(path: str, prefix: str) -> bool:
    """``path`` is ``prefix`` itself or below it."""
    return path == prefix or path.startswith(prefix + "/")


def sign_hmac(secret: bytes, payload: str) -> str:
    """DOC v5/guide: HMAC_SHA256 over the payload, as a lower-case hex string."""
    return hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def signed_get(  # noqa: PLR0913 - every auth header is a knob of the fidelity rows
    path: str,
    pairs: tuple[tuple[str, str], ...],
    *,
    timestamp_ms: int,
    window: str | None = "5000",
    api_key: str = SYNTHETIC_API,
    secret: bytes = SYNTHETIC_SECRET,
    sign_type: str | None = None,
    payload_window: str | None = None,
) -> BybitRequest:
    """An independently signed GET (DOC v5/guide: timestamp + API key + recv_window + query)."""
    query = query_text(pairs)
    stamp = str(timestamp_ms)
    signed_window = payload_window if payload_window is not None else (window or "")
    headers = [
        ("X-BAPI-API-KEY", api_key),
        ("X-BAPI-TIMESTAMP", stamp),
        ("X-BAPI-SIGN", sign_hmac(secret, stamp + api_key + signed_window + query)),
    ]
    if window is not None:
        headers.append(("X-BAPI-RECV-WINDOW", window))
    if sign_type is not None:
        headers.append(("X-BAPI-SIGN-TYPE", sign_type))
    return BybitRequest("GET", path, query, b"", tuple(headers))


def public_get(path: str, pairs: tuple[tuple[str, str], ...] = ()) -> BybitRequest:
    return BybitRequest("GET", path, query_text(pairs))


def decimal_text(value: Fraction, places: int = 10) -> str:
    """``plain`` when ``value`` terminates within ``places`` decimals, else truncated toward zero
    at ``places`` (a SYNTHETIC display precision for averages; the exact Fraction stays the
    model's truth)."""
    if type(value) is not Fraction or type(places) is not int or places < 0:
        raise ValueError("native exact formatting inputs required")
    scale = 10**places
    scaled = value * scale
    if scaled.denominator == 1:
        return plain(value)
    truncated = abs(scaled.numerator) // scaled.denominator
    return plain(Fraction(truncated if value >= 0 else -truncated, scale))


def body_json(value: dict[str, object]) -> bytes:
    """A request body as a client writes it here: compact JSON with sorted keys, UTF-8."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def signed_post(
    path: str,
    body: dict[str, object] | bytes,
    *,
    timestamp_ms: int,
    window: str = "5000",
    api_key: str = SYNTHETIC_API,
    secret: bytes = SYNTHETIC_SECRET,
    sign_type: str | None = "2",
) -> BybitRequest:
    """An independently signed POST (DOC v5/guide: timestamp + API key + recv_window + the JSON
    body exactly as sent). ``sign_type`` "2" is what the SafeBox SI4 signer sends."""
    raw = body if type(body) is bytes else body_json(cast("dict[str, object]", body))
    stamp = str(timestamp_ms)
    headers = [
        ("Content-Type", "application/json"),
        ("X-BAPI-API-KEY", api_key),
        ("X-BAPI-TIMESTAMP", stamp),
        ("X-BAPI-RECV-WINDOW", window),
        ("X-BAPI-SIGN", sign_hmac(secret, stamp + api_key + window + raw.decode("utf-8"))),
    ]
    if sign_type is not None:
        headers.append(("X-BAPI-SIGN-TYPE", sign_type))
    return BybitRequest("POST", path, "", raw, tuple(headers))


def private_auth(
    expires_ms: int, *, api_key: str = SYNTHETIC_API, secret: bytes = SYNTHETIC_SECRET
) -> str:
    """DOC v5/ws/connect: {"op": "auth", "args": [api_key, expires, signature]}."""
    signature = sign_hmac(secret, AUTH_SIGN_PREFIX + str(expires_ms))
    return json.dumps({"op": "auth", "args": [api_key, expires_ms, signature]})
