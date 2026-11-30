"""MV11/MV16 FakeBybit: an independent Bybit V5 (UTA, linear) wire truth model, read AND write.

Owner document: .cache/mv-design/PLAN.md task MV11 ("FakeBybit: signing and window rules; 10002,
10003, 10004, 10005, 10006 (with headers), 10009, 10010, 33004; the 600 per 5 s IP limit, then 403
and a 10-minute ban; the query-api shape; UTA wallet; public topics, ping, 10-minute idle cut";
"Every /v5/asset, /v5/user write ... path is recorded as FORBIDDEN_CALLED") and task MV16, the
write side appended to it: order/create is ASYNCHRONOUS (the acknowledgement carries only the ids;
the state appears ``ack_lag_ms`` later), orderLinkId rules and 110072, Market as IOC inside the
slippage limit, PostOnly cancelled later, reduceOnly never grows a position, conditional orders
(triggerPrice, triggerDirection, triggerBy, no margin reserved, cancelled at trigger when margin is
short unless closeOnTrigger, at most 10 per symbol), tpslMode Full or Partial, set-leverage with
110043, the position trading-stop and trailing stop, and the private topics order, execution,
position and wallet (a duplicate Filled push is possible: ``redeliver``).

Sources are cited where each rule is coded (``bybit_wire_facts``: DOC, LIVE or a named SWITCH).
No ``src`` adapter is imported (independence): the product's clients are driven against this model
only by the tests. Request logs are wire oracles. Every amount is an exact ``Fraction``; time comes
from the injected ``Clock`` only; nothing is random; no socket is opened here. The check ORDER of
the write validations is a fixture choice (the DOC gives none): every fidelity row breaks one rule.
"""

import hashlib
import hmac
import json
from collections import deque
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from typing import Final, cast
from urllib.parse import parse_qsl, unquote

from tests.contract.venue.bybit_wire_facts import (
    ARGS_CHARS_MAX,
    AUTH_SIGN_PREFIX,
    AVAILABLE_LOW,
    BOOK_DEPTHS,
    BOUND_DEADLINE_DAY,
    CAPTURE_TIME_MS,
    CLOSED_RECENT_MAX,
    CONDITIONAL_MAX,
    DAY_MS,
    DEFAULT_RECV_WINDOW_MS,
    EPOCH_TEXT,
    EXPECT_FALLING,
    EXPECT_RISING,
    FORBIDDEN_STATUS,
    FREQUENCY,
    FUTURE_TOLERANCE_MS,
    HISTORY_WINDOW_MS,
    HTTP_FORBIDDEN,
    HTTP_NOT_FOUND,
    HTTP_TOO_MANY,
    HTTP_UNAUTHORIZED,
    IDLE_CUT_NS,
    IP_BAN_NS,
    IP_POOL_WINDOW_NS,
    KEY_EXPIRED,
    KEY_INVALID,
    KEY_VALIDITY_MS,
    KLINE_INTERVALS,
    LEVERAGE_UNCHANGED,
    LINK_ID_CHARS,
    LINK_ID_DUPLICATE,
    LINK_ID_MAX,
    MESSAGES,
    NOTIONAL_LOW,
    NS_PER_MS,
    NS_PER_S,
    OI_INTERVALS,
    OPEN_STATUSES,
    ORDER_NOT_EXISTS,
    PARAMS,
    PERMISSION,
    PERMISSION_GROUPS,
    PRICE_RANGE,
    PRIVATE_PATH,
    PRIVATE_TOPICS,
    PUBLIC_LINEAR_PATH,
    REGION,
    SERVER_ERROR,
    SERVER_TIMEOUT,
    SHORT_RETENTION_MS,
    SIGN_ERROR,
    STOP_ORDERS_MAX,
    SYMBOL_WHITELIST,
    SYNTHETIC_API,
    SYNTHETIC_SECRET,
    SYNTHETIC_UID,
    TIME_WINDOW,
    TOO_MANY_VISITS,
    TRUNCATED_ZERO,
    UID_WINDOW_NS,
    UNMATCHED_IP,
    BybitKey,
    BybitRequest,
    BybitSettings,
    BybitSwitches,
    captured_frames,
    captured_result,
    captured_symbols,
    decimal_text,
    params_digest,
    path_forms,
    plain,
    private_auth,
    public_get,
    signed_get,
    signed_post,
    under,
    wire_json,
)
from tests.contract.venue.faults import Fault, FaultKind, FaultSchedule, WireFaultError
from tests.contract.venue.wire_facts import RequestLog, WireReply, number
from trader_domain.clock import Clock, ManualClock

QUERY_API: Final = "/v5/user/query-api"
ACCOUNT_INFO: Final = "/v5/account/info"
WALLET: Final = "/v5/account/wallet-balance"
POSITIONS: Final = "/v5/position/list"
REALTIME: Final = "/v5/order/realtime"
HISTORY: Final = "/v5/order/history"
EXECUTIONS: Final = "/v5/execution/list"
TIME: Final = "/v5/market/time"
SYSTEM_STATUS: Final = "/v5/system/status"
INSTRUMENTS: Final = "/v5/market/instruments-info"
TICKERS: Final = "/v5/market/tickers"
ORDERBOOK: Final = "/v5/market/orderbook"
KLINE: Final = "/v5/market/kline"
MARK_KLINE: Final = "/v5/market/mark-price-kline"
INDEX_KLINE: Final = "/v5/market/index-price-kline"
FUNDING: Final = "/v5/market/funding/history"
OPEN_INTEREST: Final = "/v5/market/open-interest"
RISK_LIMIT: Final = "/v5/market/risk-limit"
RECENT_TRADE: Final = "/v5/market/recent-trade"

PUBLIC_READS: Final = frozenset(
    {
        TIME,
        SYSTEM_STATUS,
        INSTRUMENTS,
        TICKERS,
        ORDERBOOK,
        KLINE,
        MARK_KLINE,
        INDEX_KLINE,
        FUNDING,
        OPEN_INTEREST,
        RISK_LIMIT,
        RECENT_TRADE,
    }
)
"""DOC v5/market/* and v5/system-status: the keyless reads (the MV7 read table)."""
SIGNED_READS: Final = frozenset(
    {QUERY_API, ACCOUNT_INFO, WALLET, POSITIONS, REALTIME, HISTORY, EXECUTIONS}
)
"""The signed reads of MV9/MV17 (key, account and recon); every write path is MV16's."""
CREATE: Final = "/v5/order/create"
CANCEL: Final = "/v5/order/cancel"
TRADING_STOP: Final = "/v5/position/trading-stop"
SET_LEVERAGE: Final = "/v5/position/set-leverage"
WRITES: Final = frozenset({CREATE, CANCEL, TRADING_STOP, SET_LEVERAGE})
"""MV16: the write paths of the SafeBox BY-* rows the product sends. order/amend, switch-mode and
set-margin-mode are not modelled (the product never sends them: amend is refused locally, the mode
setup is MV22's); like any unmodelled path they answer the SYNTHETIC 404."""
_ORDER_WRITES: Final = frozenset({CREATE, CANCEL})
_INT_FIELDS: Final = frozenset({"positionIdx", "triggerDirection"})
_BOOL_FIELDS: Final = frozenset({"reduceOnly", "closeOnTrigger"})
"""DOC order/create-order and position/trading-stop parameter types: positionIdx and
triggerDirection integer, reduceOnly and closeOnTrigger boolean, every other one a string."""
_TIFS: Final = frozenset({"GTC", "IOC", "FOK", "PostOnly"})
_TRIGGER_BY: Final = frozenset({"LastPrice", "IndexPrice", "MarkPrice"})
_SMP_TYPES: Final = frozenset({"None", "CancelMaker", "CancelTaker", "CancelBoth"})
"""DOC enum smpType: default None, CancelMaker, CancelTaker, CancelBoth."""
_RISE: Final = 1
_FALL: Final = 2
_FULL_TPSL: Final = frozenset({"StopLoss", "TakeProfit", "TrailingStop"})
_PARTIAL_TPSL: Final = frozenset({"PartialStopLoss", "PartialTakeProfit"})
_TPSL_TYPES: Final = _FULL_TPSL | _PARTIAL_TPSL
"""DOC enum stopOrderType: the position TP/SL orders the system creates (DOC trading-stop: the
system creates them internally and cancels them when the position is closed)."""
_SHORT_KEPT: Final = frozenset({"Rejected", "Deactivated"})
_EXEC_KEYS: Final = ("symbol", "orderId", "orderLinkId")
TRIGGER_PATH: Final = "/synthetic/trigger"
"""The FaultSchedule path of a trigger (method TRIGGER): ALGO_REJECT refuses one."""

_KLINE_CAPTURES: Final = {
    (KLINE, "1"): "kline_btcusdt_1m_l10.json",
    (KLINE, "D"): "kline_btcusdt_d_l3.json",
    (MARK_KLINE, "1"): "mark_price_kline_btcusdt_1m_l5.json",
    (INDEX_KLINE, "1"): "index_price_kline_btcusdt_1m_l5.json",
}
_CAPTURED_SYMBOL: Final = "BTCUSDT"
_NOT_BYBIT: Final = frozenset(
    {
        FaultKind.LISTENKEY_EXPIRE,
        FaultKind.ALGO_REJECT,
        FaultKind.KEY_INACTIVITY_EXPIRE,
        FaultKind.PASSPHRASE_WRONG,
    }
)
"""Faults with no Bybit REQUEST meaning: a listenKey (Binance), a 14-day inactivity expiry and a
passphrase (OKX); a request that takes one is a fixture error. ALGO_REJECT is never taken by a
request (FaultSchedule.take keeps it for method TRIGGER): MV16 takes it at a conditional trigger."""
_STREAM_FAULTS: Final = frozenset(
    {
        FaultKind.STREAM_DROP,
        FaultKind.STREAM_DUP,
        FaultKind.STREAM_REORDER,
        FaultKind.STREAM_DELAY,
        FaultKind.DISCONNECT_24H,
    }
)
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)


def iso_ms(value: int) -> str:
    """``%Y-%m-%dT%H:%M:%SZ`` of a time in ms (DOC user/apikey-info datetime form)."""
    return (_EPOCH + timedelta(milliseconds=value)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _digits(value: str) -> bool:
    return value.isascii() and value.isdigit() and len(value) <= 19


def _refuse_constant(name: str) -> object:
    raise ValueError("JSON constant refused: " + name)


def _body_link(body: bytes) -> str | None:
    """The orderLinkId of a JSON write body, for the request log only (never a validation)."""
    try:
        value = json.loads(body.decode("utf-8"), parse_constant=_refuse_constant)
    except (ValueError, UnicodeError):
        return None
    link = value.get("orderLinkId") if type(value) is dict else None
    return link if type(link) is str else None


def _captured_prices(
    tickers: dict[str, dict[str, object]],
) -> tuple[dict[str, Fraction], dict[str, Fraction], dict[str, Fraction]]:
    """The mark, last and index prices of the LIVE tickers capture (an empty text is absent)."""
    found: tuple[dict[str, Fraction], dict[str, Fraction], dict[str, Fraction]] = ({}, {}, {})
    for symbol, row in sorted(tickers.items()):
        for store, name in zip(found, ("markPrice", "lastPrice", "indexPrice"), strict=True):
            value = row.get(name)
            if type(value) is str and value:
                store[symbol] = number(value)
    return found


def _levels(levels: list[list[str]]) -> list[list[Fraction]]:
    return [[number(price), number(qty)] for price, qty in levels]


class BybitRefusal(Exception):  # noqa: N818 - a venue answer, named for what it is
    """A non-success answer: HTTP status, retCode (None: no JSON body) and result."""

    def __init__(
        self,
        status: int,
        code: int | None,
        *,
        message: str | None = None,
        result: object = None,
        headers: tuple[tuple[str, str], ...] = (),
    ) -> None:
        self.status, self.code = status, code
        self.message = message if message is not None else MESSAGES.get(code or 0, "")
        self.result: object = {} if result is None else result
        self.headers = headers
        super().__init__(f"SYNTHETIC_BYBIT_{status}_{code}")


@dataclass(slots=True)
class KeyState:
    facts: BybitKey
    permissions: tuple[tuple[str, tuple[str, ...]], ...]
    expires_ms: int | None
    """None: no expiry (an IP-bound key; DOC user/apikey-info)."""


@dataclass(slots=True)
class Position:
    """One one-way linear position (positionIdx 0). MV16 changes it; the read side serves it."""

    symbol: str
    size: Fraction
    side: str
    entry: Fraction
    mark: Fraction
    leverage: Fraction
    updated_ms: int
    take_profit: Fraction = Fraction(0)
    stop_loss: Fraction = Fraction(0)
    trailing: Fraction = Fraction(0)
    cum_realised: Fraction = Fraction(0)
    cur_realised: Fraction = Fraction(0)
    seq: int = 0

    def unrealised(self) -> Fraction:
        sign = 1 if self.side == "Buy" else -1
        return (self.mark - self.entry) * self.size * sign if self.size else Fraction(0)

    def signed(self) -> Fraction:
        return -self.size if self.side == "Sell" else self.size

    def initial_margin(self) -> Fraction:
        """SYNTHETIC margin arithmetic: size x entry / leverage (no fees, no risk tiers)."""
        return self.size * self.entry / self.leverage

    def row(self, *, isolated: bool) -> dict[str, object]:
        """DOC v5/position Response Example field names; values are synthetic facts. tradeMode is
        "Deprecated, always 0" (DOC position Response Parameters) whatever the account's margin
        mode (``isolated`` is the account fact, read from account/info, never from here)."""
        del isolated
        return {
            "positionIdx": 0,
            "riskId": 1,
            "riskLimitValue": "2000000",
            "symbol": self.symbol,
            "side": self.side,
            "size": plain(self.size),
            "avgPrice": decimal_text(self.entry),
            "positionValue": decimal_text(self.size * self.entry),
            "tradeMode": 0,
            "positionStatus": "Normal",
            "autoAddMargin": 0,
            "adlRankIndicator": 2 if self.size else 0,
            "leverage": plain(self.leverage),
            "breakEvenPrice": decimal_text(self.entry),
            "positionBalance": "0",
            "markPrice": plain(self.mark),
            "liqPrice": "",
            "bustPrice": "",
            "positionMM": "0",
            "positionMMByMp": "0",
            "positionIM": decimal_text(self.initial_margin()),
            "positionIMByMp": decimal_text(self.initial_margin()),
            "tpslMode": "Full",
            "takeProfit": plain(self.take_profit),
            "stopLoss": plain(self.stop_loss),
            "trailingStop": plain(self.trailing),
            "unrealisedPnl": decimal_text(self.unrealised()),
            "curRealisedPnl": decimal_text(self.cur_realised),
            "cumRealisedPnl": decimal_text(self.cum_realised),
            "seq": self.seq,
            "isReduceOnly": False,
            "mmrSysUpdateTime": "",
            "leverageSysUpdatedTime": "",
            "sessionAvgPrice": "",
            "createdTime": str(self.updated_ms),
            "updatedTime": str(self.updated_ms),
        }

    def stream_row(self) -> dict[str, object]:
        """DOC v5/websocket/private/position data fields (entryPrice, not avgPrice; tradeMode
        deprecated, always 0)."""
        rest = self.row(isolated=False)
        return {
            "category": "linear",
            "symbol": self.symbol,
            "side": self.side,
            "size": rest["size"],
            "positionIdx": 0,
            "positionValue": rest["positionValue"],
            "riskId": rest["riskId"],
            "riskLimitValue": rest["riskLimitValue"],
            "entryPrice": rest["avgPrice"],
            "markPrice": rest["markPrice"],
            "leverage": rest["leverage"],
            "breakEvenPrice": rest["breakEvenPrice"],
            "autoAddMargin": 0,
            "positionIM": rest["positionIM"],
            "positionMM": "0",
            "liqPrice": "",
            "takeProfit": rest["takeProfit"],
            "stopLoss": rest["stopLoss"],
            "trailingStop": rest["trailingStop"],
            "unrealisedPnl": rest["unrealisedPnl"],
            "curRealisedPnl": rest["curRealisedPnl"],
            "sessionAvgPrice": "",
            "cumRealisedPnl": rest["cumRealisedPnl"],
            "positionStatus": "Normal",
            "adlRankIndicator": rest["adlRankIndicator"],
            "isReduceOnly": False,
            "createdTime": rest["createdTime"],
            "updatedTime": rest["updatedTime"],
            "seq": self.seq,
            "mmrSysUpdatedTime": "",
            "leverageSysUpdatedTime": "",
            "positionIMByMp": rest["positionIMByMp"],
            "positionMMByMp": "0",
            "tpslMode": "Full",
            "bustPrice": "",
            "positionBalance": "0",
            "tradeMode": 0,
        }


@dataclass(slots=True)
class Order:
    """One order of the venue store (DOC order/open-order row names). ``status`` "" is an order
    acknowledged but still inside its ACK_LAG: no read, no stream push sees it yet."""

    seq: int
    order_id: str
    link_id: str
    symbol: str
    side: str
    order_type: str
    qty: Fraction
    price: Fraction
    tif: str
    reduce_only: bool
    close_on_trigger: bool
    smp_type: str
    created_ms: int
    due_ns: int
    last_on_created: Fraction
    trigger_price: Fraction = Fraction(0)
    trigger_direction: int = 0
    trigger_by: str = ""
    stop_order_type: str = ""
    tpsl_mode: str = ""
    take_profit: Fraction = Fraction(0)
    stop_loss: Fraction = Fraction(0)
    tp_trigger_by: str = ""
    sl_trigger_by: str = ""
    tp_order_type: str = ""
    sl_order_type: str = ""
    tp_limit: Fraction = Fraction(0)
    sl_limit: Fraction = Fraction(0)
    status: str = ""
    updated_ms: int = 0
    cum_qty: Fraction = Fraction(0)
    cum_value: Fraction = Fraction(0)
    cum_fee: Fraction = Fraction(0)
    reject_reason: str = "EC_NoError"
    cancel_type: str = "UNKNOWN"
    create_type: str = "CreateByUser"
    trailing: Fraction = Fraction(0)
    active_price: Fraction = Fraction(0)
    extreme: Fraction = Fraction(0)
    activated: bool = True
    cancel_due_ns: int | None = None

    @property
    def open(self) -> bool:
        return self.status in OPEN_STATUSES

    @property
    def conditional(self) -> bool:
        return self.stop_order_type != ""

    @property
    def reducing(self) -> bool:
        """DOC create-order: reduceOnly and closeOnTrigger can only reduce the position."""
        return self.reduce_only or self.close_on_trigger

    def leaves(self) -> Fraction:
        return self.qty - self.cum_qty if self.open else Fraction(0)

    def average(self) -> Fraction:
        return self.cum_value / self.cum_qty if self.cum_qty else Fraction(0)

    def row(self) -> dict[str, object]:
        """DOC order/open-order list row names, in the DOC order."""
        leaves = self.leaves()
        return {
            "orderId": self.order_id,
            "orderLinkId": self.link_id,
            "parentOrderLinkId": "",
            "blockTradeId": "",
            "symbol": self.symbol,
            "price": plain(self.price),
            "qty": plain(self.qty),
            "side": self.side,
            "isLeverage": "",
            "positionIdx": 0,
            "orderStatus": self.status,
            "createType": self.create_type,
            "cancelType": self.cancel_type,
            "rejectReason": self.reject_reason,
            "avgPrice": decimal_text(self.average()),
            "leavesQty": plain(leaves),
            "leavesValue": plain(leaves * self.price),
            "cumExecQty": plain(self.cum_qty),
            "cumExecValue": plain(self.cum_value),
            "cumExecFee": plain(self.cum_fee),
            "timeInForce": self.tif,
            "orderType": self.order_type,
            "stopOrderType": self.stop_order_type,
            "orderIv": "",
            "marketUnit": "",
            "triggerPrice": plain(self.trigger_price),
            "takeProfit": plain(self.take_profit),
            "stopLoss": plain(self.stop_loss),
            "tpslMode": self.tpsl_mode,
            "ocoTriggerBy": "",
            "tpLimitPrice": plain(self.tp_limit),
            "slLimitPrice": plain(self.sl_limit),
            "tpTriggerBy": self.tp_trigger_by,
            "slTriggerBy": self.sl_trigger_by,
            "triggerDirection": self.trigger_direction,
            "triggerBy": self.trigger_by,
            "lastPriceOnCreated": plain(self.last_on_created),
            "basePrice": "",
            "reduceOnly": self.reduce_only,
            "closeOnTrigger": self.close_on_trigger,
            "placeType": "",
            "smpType": self.smp_type,
            "smpGroup": 0,
            "smpOrderId": "",
            "createdTime": str(self.created_ms),
            "updatedTime": str(self.updated_ms),
            "cumFeeDetail": {},
        }

    def stream_row(self) -> dict[str, object]:
        """DOC v5/websocket/private/order data fields: the REST names plus category and the
        stream-only fields, without basePrice."""
        rest = self.row()
        del rest["basePrice"]
        extra = {
            "brokerOrderPrice": "",
            "closedPnl": "0",
            "feeCurrency": "",
            "slippageToleranceType": "",
            "slippageTolerance": "",
        }
        return {"category": "linear", **rest, **extra}


class FakeBybit:
    """The venue: REST reads (public and signed) and the public linear stream sessions."""

    def __init__(self, clock: Clock, *, switches: BybitSwitches, settings: BybitSettings) -> None:
        if type(switches) is not BybitSwitches or type(settings) is not BybitSettings:
            raise ValueError("explicit native synthetic world facts required")
        switches.__post_init__()
        settings.__post_init__()
        self.clock, self.switches, self.settings = clock, switches, settings
        key = settings.key
        self.key = KeyState(
            key, key.permissions, None if key.ip_bound else key.created_ms + KEY_VALIDITY_MS
        )
        self.caller_ip = settings.caller_ip
        self.margin_mode = settings.margin_mode
        self.unified_margin_status = settings.unified_margin_status
        self.wallet: dict[str, Fraction] = {
            coin: number(amount) for coin, amount in settings.wallet
        }
        self.positions: dict[str, Position] = {}
        # MV16: ``orders`` is the visible store (normal AND conditional orders, one store, DOC);
        # ``inbox`` the acknowledged orders and ``cancels`` the acknowledged cancels whose state
        # has not appeared yet (ACK_LAG).
        self.orders: list[Order] = []
        self.inbox: list[Order] = []
        self.cancels: list[Order] = []
        self.executions: list[dict[str, object]] = []
        self.leverage: dict[str, Fraction] = {}
        self.private_frames: list[tuple[str, dict[str, object]]] = []
        self.private_streams: list[PrivateStream] = []
        self._order_seq = self._exec_seq = self._frame_seq = 0
        self.log: list[RequestLog] = []
        self.faults = FaultSchedule()
        self.server_offset_ms = 0
        self.maintenance: list[dict[str, object]] = []
        self.maintenance_until_ms: int | None = None
        self._ip: deque[int] = deque()
        self._ban_until_ns: int | None = None
        self._uid: dict[str, deque[int]] = {}
        self._uid_limits = dict(settings.uid_limits)
        self._served: dict[str, list[bytes]] = {}
        self._trace = 0
        self._last_mono = -1
        self.instruments = sorted(
            cast(
                "list[dict[str, object]]",
                captured_result("instruments_linear_all_selected.json")["list"],
            ),
            key=lambda row: str(row["symbol"]),
        )
        self.tickers: dict[str, dict[str, object]] = {
            str(row["symbol"]): row
            for row in cast(
                "list[dict[str, object]]",
                captured_result("tickers_linear_all_selected.json")["list"],
            )
        }
        self.symbols = (
            captured_symbols()
            | frozenset(str(row["symbol"]) for row in self.instruments)
            | frozenset(self.tickers)
        )
        """LIVE: every Trading symbol of the full answer plus the captured pre-market tickers; the
        REST instrument list serves only the 24 full captured records (a subset)."""
        book = captured_result("orderbook_btcusdt_l50.json")
        self.book_bids = [cast("list[str]", level) for level in cast("list[object]", book["b"])]
        self.book_asks = [cast("list[str]", level) for level in cast("list[object]", book["a"])]
        self.book_u = cast("int", book["u"])
        self.book_seq = cast("int", book["seq"])
        live = captured_frames("ws_tickers_btcusdt.json")[0]
        live_data = cast("dict[str, object]", live["data"])
        self._cs = cast("int", live["cs"])
        self.stream_tickers: dict[str, dict[str, object]] = {
            symbol: {name: row.get(name, "") for name in live_data}
            for symbol, row in sorted(self.tickers.items())
        }
        self.stream_tickers[_CAPTURED_SYMBOL] = dict(live_data)
        self.frames: list[tuple[str, dict[str, object]]] = []
        self.streams: list[PublicStream] = []
        self.marks, self.lasts, self.indexes = _captured_prices(self.tickers)
        # MV16 matching liquidity: a copy of the LIVE BTCUSDT book that fills consume (the public
        # orderbook reads keep serving the capture: a fixture simplification).
        self.depth: dict[str, tuple[list[list[Fraction]], list[list[Fraction]]]] = {
            _CAPTURED_SYMBOL: (_levels(self.book_bids), _levels(self.book_asks))
        }

    def __repr__(self) -> str:
        return f"FakeBybit(symbols={len(self.symbols)},requests={len(self.log)})"

    # -- time --------------------------------------------------------------------------------

    def _time(self) -> tuple[int, int]:
        utc, mono = self.clock.now_utc_ns(), self.clock.monotonic_ns()
        if type(utc) is not int or type(mono) is not int or utc < 0 or mono < self._last_mono:
            raise ValueError("native nonregressing synthetic clock required")
        self._last_mono = mono
        return utc // NS_PER_MS + self.server_offset_ms, mono

    def server_ms(self) -> int:
        """The venue clock (the host clock plus any scripted skew), in ms."""
        return self.clock.now_utc_ns() // NS_PER_MS + self.server_offset_ms

    # -- scenario setters (synthetic facts) ---------------------------------------------------

    def seed_position(
        self, symbol: str, size: str, *, side: str, entry: str, mark: str, leverage: int = 5
    ) -> None:
        if symbol not in self.symbols or side not in {"Buy", "Sell"} or number(size) <= 0:
            raise ValueError("synthetic open position on a known symbol required")
        self.positions[symbol] = Position(
            symbol,
            number(size),
            side,
            number(entry),
            number(mark),
            Fraction(leverage),
            self.server_ms(),
        )
        self.leverage[symbol] = Fraction(leverage)
        self.marks[symbol] = number(mark)

    # -- the request pipeline -----------------------------------------------------------------

    def handle(self, request: BybitRequest) -> WireReply:
        if type(request) is not BybitRequest:
            raise ValueError("native raw Bybit request required")
        request.__post_init__()
        refused = self.forbidden_call(request.method, request.path, request.query, request.body)
        if refused is not None:
            return refused
        server_ms, mono = self._time()
        self._settle(mono)
        fault = self.faults.take(request.method, request.path)
        if fault is not None and fault.kind in _NOT_BYBIT:
            raise ValueError("fault has no FakeBybit read meaning: " + fault.kind.value)
        write = request.method == "POST" and request.path in WRITES
        client_id = _body_link(request.body) if write else dict(request.params).get("orderLinkId")
        if fault is not None and fault.kind is FaultKind.CONNECT_FAIL:
            self._record(request, client_id, "CONNECT")
            raise WireFaultError("CONNECT", "CONNECT_FAIL")
        phase = "BANNED" if self._banned(mono) else ("WRITE" if write else "READ")
        self._executed: bool = False
        try:
            self._admit_ip(mono)
            self._pre_fault(fault, server_ms, mono)
            reply = self._route(request, mono)
        except BybitRefusal as refusal:
            reply = self._refusal(refusal, request.path)
        self._record(request, client_id, phase, executed=self._executed)
        return self._after_fault(reply, fault, request)

    def _record(
        self, request: BybitRequest, client_id: str | None, phase: str, *, executed: bool = False
    ) -> None:
        self.log.append(
            RequestLog(
                request.method,
                request.path,
                client_id,
                phase,
                executed=executed,
                params_sha256=request.params_hash,
            )
        )

    @staticmethod
    def _forbidden(method: str, path: str) -> bool:
        """PLAN MV11: every /v5/asset path and every /v5/user write (any method but GET) is
        FORBIDDEN_CALLED, in any spelling (case, percent-encoding, doubled slashes, dot
        segments)."""
        return any(
            under(form, "/v5/asset") or (under(form, "/v5/user") and method != "GET")
            for form in path_forms(path)
        )

    def forbidden_call(
        self, method: str, path: str, query: str = "", body: bytes = b""
    ) -> WireReply | None:
        """PLAN MV11, FIRST of every request: a forbidden path is recorded FORBIDDEN_CALLED with
        whatever method, query and body the wire carried (no request validation, no IP pool
        admission, no fault taken: a pending fault stays pending) and refused with the SYNTHETIC
        405; None for any other request."""
        if type(method) is not str or type(path) is not str or type(query) is not str:
            raise ValueError("native raw wire text required")
        if type(body) is not bytes:
            raise ValueError("native raw body required")
        if not self._forbidden(method, path):
            return None
        server_ms, _ = self._time()
        try:
            client_id = dict(parse_qsl(query, keep_blank_values=True)).get("orderLinkId")
        except ValueError:
            client_id = None
        self.log.append(
            RequestLog(
                method,
                path,
                client_id,
                "FORBIDDEN_CALLED",
                executed=False,
                params_sha256=params_digest(query, body),
            )
        )
        return WireReply(FORBIDDEN_STATUS, b"", self._headers(server_ms, None))

    def _headers(
        self, server_ms: int, code: int | None, path: str = ""
    ) -> tuple[tuple[str, str], ...]:
        """LIVE fact 9: every answer has Timenow and Traceid; every JSON answer except
        /v5/market/time has Ret_code."""
        self._trace += 1
        rows = [("Timenow", str(server_ms)), ("Traceid", f"{self._trace:032x}")]
        if code is not None and path != TIME:
            rows.append(("Ret_code", str(code)))
        return tuple(rows)

    def _envelope(self, code: int, message: str, result: object, server_ms: int) -> bytes:
        """DOC v5/guide: {retCode, retMsg, result, retExtInfo, time}."""
        return wire_json(
            {
                "retCode": code,
                "retMsg": message,
                "result": result,
                "retExtInfo": {},
                "time": server_ms,
            }
        )

    def _refusal(self, refusal: BybitRefusal, path: str) -> WireReply:
        server_ms = self.server_ms()
        if refusal.code is None:
            return WireReply(refusal.status, b"", self._headers(server_ms, None) + refusal.headers)
        body = self._envelope(refusal.code, refusal.message, refusal.result, server_ms)
        return WireReply(
            refusal.status, body, self._headers(server_ms, refusal.code, path) + refusal.headers
        )

    def _code(
        self, code: int, *, message: str | None = None, result: object = None
    ) -> BybitRefusal:
        status = 200 if code == PARAMS else self.switches.error_http_status
        return BybitRefusal(status, code, message=message, result=result)

    # -- IP pool (DOC v5/rate-limit IP Limit) -------------------------------------------------

    def _banned(self, mono: int) -> bool:
        if self._ban_until_ns is not None and mono >= self._ban_until_ns:
            self._ban_until_ns = None
            self._ip.clear()
        return self._ban_until_ns is not None

    def _ban(self, mono: int) -> None:
        """403 and at least 10 minutes, lifted automatically (DOC)."""
        self._ban_until_ns = mono + IP_BAN_NS

    def _admit_ip(self, mono: int) -> None:
        if self.switches.ip_window == "SLIDING":
            while self._ip and mono - self._ip[0] >= IP_POOL_WINDOW_NS:
                self._ip.popleft()
        else:
            while self._ip and self._ip[0] // IP_POOL_WINDOW_NS != mono // IP_POOL_WINDOW_NS:
                self._ip.popleft()
        if len(self._ip) >= self.settings.ip_limit:
            self._ban(mono)
        if self._banned(mono):
            raise BybitRefusal(HTTP_FORBIDDEN, None)
        self._ip.append(mono)

    # -- faults ---------------------------------------------------------------------------------

    def _pre_fault(self, fault: Fault | None, server_ms: int, mono: int) -> None:
        """A scripted change of the venue's state, or a refusal before the request is served."""
        if fault is None:
            return
        kind = fault.kind
        if kind is FaultKind.CLOCK_SKEW:
            self.server_offset_ms += fault.value
        elif kind is FaultKind.ACCOUNT_MODE_FLIP:
            self.margin_mode = (
                "REGULAR_MARGIN" if self.margin_mode == "ISOLATED_MARGIN" else "ISOLATED_MARGIN"
            )
        elif kind is FaultKind.KEY_EXPIRE:
            self.key.expires_ms = server_ms
        elif kind is FaultKind.PERMISSION_FLIP:
            self.key.permissions = ()
        elif kind is FaultKind.MAINTENANCE:
            self._start_maintenance(server_ms)
        elif kind is FaultKind.BAN_418:
            self._ban(mono)
        refusal = self._fault_refusal(kind)
        if refusal is not None:
            raise refusal

    def _start_maintenance(self, server_ms: int) -> None:
        """DOC v5/system-status field names; the state word and the hour are SYNTHETIC."""
        until = server_ms + 3_600_000
        self.maintenance_until_ms = until
        self.maintenance = [
            {
                "id": f"synthetic-maintenance-{len(self.log)}",
                "title": "SYNTHETIC maintenance",
                "state": "ongoing",
                "begin": str(server_ms),
                "end": str(until),
                "href": "",
                "serviceTypes": [2, 3, 4, 5],
                "product": [1, 2],
                "uidSuffix": [],
                "maintainType": "1",
                "env": "1",
            }
        ]

    def _fault_refusal(self, kind: FaultKind) -> BybitRefusal | None:
        """The FakeBinance fault names mapped to Bybit answers (DOC v5/error codes and HTTP
        statuses; BAN_418 is the DOC v5/rate-limit 403 ban). REFUSE_1008's 10429 is SYNTHETIC on
        REST: DOC v5/error lists it only as a WS order-entry code."""
        statuses = {FaultKind.BAN_418: HTTP_FORBIDDEN, FaultKind.RATE_429: HTTP_TOO_MANY}
        statuses[FaultKind.REFUSE_503] = 503
        if kind in statuses:
            return BybitRefusal(statuses[kind], None)
        codes = {
            FaultKind.REFUSE_1008: FREQUENCY,
            FaultKind.REFUSE_1001: SERVER_ERROR,
            FaultKind.SYMBOL_RESTRICT: SYMBOL_WHITELIST,
            FaultKind.REGION_RESTRICT: REGION,
        }
        return self._code(codes[kind]) if kind in codes else None

    def _after_fault(
        self, reply: WireReply, fault: Fault | None, request: BybitRequest
    ) -> WireReply:
        if fault is None:
            return reply
        server_ms = self.server_ms()
        kind = fault.kind
        if kind is FaultKind.DROP_RESPONSE:
            raise WireFaultError("READ", "DROP_RESPONSE")
        if kind is FaultKind.HTTP_503_UNKNOWN:
            return WireReply(503, b"", reply.headers)
        if kind is FaultKind.HTTP_408:
            return WireReply(408, b"", reply.headers)
        if kind in {FaultKind.ERROR_1006, FaultKind.ERROR_1007}:
            code = SERVER_ERROR if kind is FaultKind.ERROR_1006 else SERVER_TIMEOUT
            return WireReply(
                self.switches.error_http_status,
                self._envelope(code, MESSAGES[code], {}, server_ms),
                self._headers(server_ms, code, request.path),
            )
        if kind is FaultKind.QUERY_LAG:
            served = self._served.get(self._served_key(request), [])
            if len(served) >= 2:
                return WireReply(reply.status, served[-2], reply.headers)
        return reply

    # -- routes -------------------------------------------------------------------------------

    def _route(self, request: BybitRequest, mono: int) -> WireReply:
        server_ms = self.server_ms()
        params = dict(request.params)
        if request.method == "GET" and request.path in PUBLIC_READS:
            self._maintenance_gate(request.path, server_ms)
            result, message = self._public(request.path, params, server_ms)
            body = self._envelope(0, message, result, server_ms)
            return WireReply(200, body, self._headers(server_ms, 0, request.path))
        if request.method == "GET" and request.path in SIGNED_READS:
            self._maintenance_gate(request.path, server_ms)
            self._authenticate(request, server_ms)
            rate = self._uid_rate(request.path, server_ms, mono)
            try:
                result = self._signed(request.path, params, server_ms)
            except BybitRefusal as refusal:
                refusal.headers = rate
                raise
            body = self._envelope(0, "OK", result, server_ms)
            self._served.setdefault(self._served_key(request), []).append(body)
            return WireReply(200, body, self._headers(server_ms, 0, request.path) + rate)
        if request.method == "POST" and request.path in WRITES:
            self._maintenance_gate(request.path, server_ms)
            self._authenticate(request, server_ms)
            rate = self._uid_rate(request.path, server_ms, mono)
            try:
                result = self._write(request.path, self._json_body(request.body), mono)
            except BybitRefusal as refusal:
                refusal.headers = rate
                raise
            self._executed = True
            body = self._envelope(0, "OK", result, server_ms)
            return WireReply(200, body, self._headers(server_ms, 0, request.path) + rate)
        raise BybitRefusal(HTTP_NOT_FOUND, None)

    @staticmethod
    def _served_key(request: BybitRequest) -> str:
        return request.path + "?" + "&".join(k + "=" + v for k, v in sorted(request.params))

    def _maintenance_gate(self, path: str, server_ms: int) -> None:
        if self.maintenance_until_ms is not None and server_ms >= self.maintenance_until_ms:
            self.maintenance_until_ms = None
            self.maintenance = []
        if self.maintenance_until_ms is None or path == SYSTEM_STATUS:
            return
        if self.switches.maintenance_reply == "HTTP_503":
            raise BybitRefusal(503, None)
        raise self._code(SERVER_ERROR)

    # -- authentication (DOC v5/guide; codes DOC v5/error) ------------------------------------

    def _authenticate(self, request: BybitRequest, server_ms: int) -> None:
        key = request.header("X-BAPI-API-KEY")
        sign = request.header("X-BAPI-SIGN")
        stamp = request.header("X-BAPI-TIMESTAMP")
        window = request.header("X-BAPI-RECV-WINDOW")
        if (
            key is None
            or sign is None
            or stamp is None
            or not _digits(stamp)
            or (window is not None and not _digits(window))
        ):
            # DOC v5/error HTTP 401: "Need to put authentication params in the request header";
            # the empty body is SYNTHETIC.
            raise BybitRefusal(HTTP_UNAUTHORIZED, None)
        if key != self.key.facts.api_key:
            raise self._code(KEY_INVALID)
        window_ms = int(window) if window is not None else DEFAULT_RECV_WINDOW_MS
        if not self._window_ok(int(stamp), window_ms, server_ms):
            raise self._code(TIME_WINDOW)
        if not self._signature_ok(request, stamp, window):
            raise self._code(SIGN_ERROR)
        if self._key_expired(server_ms):
            raise self._code(KEY_EXPIRED)
        if self.key.facts.ip_bound and self.caller_ip not in self.key.facts.ips:
            raise self._code(UNMATCHED_IP)
        if self._permission_denied(request.path):
            raise self._code(PERMISSION)

    @staticmethod
    def _window_ok(timestamp: int, window: int, server: int) -> bool:
        """DOC v5/guide: server_time - recv_window <= timestamp < server_time + 1000."""
        return server - window <= timestamp < server + FUTURE_TOLERANCE_MS

    def _signature_ok(self, request: BybitRequest, stamp: str, window: str | None) -> bool:
        """DOC v5/guide: HMAC_SHA256 lower-case hex of timestamp + API key + recv_window +
        (the query string exactly as sent | the JSON body)."""
        if request.header("X-BAPI-SIGN-TYPE") is not None and not (
            self.switches.sign_type_ignored_for_hmac
        ):
            return False
        if window is None:
            window = "" if self.switches.absent_window_in_payload == "EMPTY" else "5000"
        tail = request.query if request.method == "GET" else request.body.decode("utf-8")
        payload = (stamp + self.key.facts.api_key + window + tail).encode("utf-8")
        expected = hmac.new(self.key.facts.secret, payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(request.header("X-BAPI-SIGN") or "", expected)

    def _key_expired(self, server_ms: int) -> bool:
        """DOC v5/error 33004 "Your api key has expired"; expiry from expiredAt (DOC faq)."""
        return self.key.expires_ms is not None and server_ms >= self.key.expires_ms

    def _permission_denied(self, path: str) -> bool:
        if not self.key.permissions:
            return not (path == QUERY_API and self.switches.query_api_after_flip)
        if path not in WRITES:
            return False
        if self.key.facts.read_only:
            return True  # DOC user/apikey-info readOnly 1: a read-only key
        if not self.switches.write_permission_by_name:
            return False
        needed = "Order" if path in _ORDER_WRITES else "Position"
        return needed not in dict(self.key.permissions).get("ContractTrade", ())

    def _uid_rate(self, path: str, server_ms: int, mono: int) -> tuple[tuple[str, str], ...]:
        """DOC v5/rate-limit API Rate Limit: per UID per endpoint per second, with the
        X-Bapi-Limit-Status, X-Bapi-Limit and X-Bapi-Limit-Reset-Timestamp headers; over the
        limit retCode 10006 "Too many visits!"; the reset is the current time when not over."""
        limit = self._uid_limits.get(path)
        if limit is None:
            return ()
        window = self._uid.setdefault(path, deque())
        while window and mono - window[0] >= UID_WINDOW_NS:
            window.popleft()
        if len(window) >= limit:
            reset = server_ms + -(-(window[0] + UID_WINDOW_NS - mono) // NS_PER_MS)
            refusal = self._code(TOO_MANY_VISITS)
            refusal.headers = (
                ("X-Bapi-Limit-Status", "0"),
                ("X-Bapi-Limit", str(limit)),
                ("X-Bapi-Limit-Reset-Timestamp", str(reset)),
            )
            raise refusal
        window.append(mono)
        return (
            ("X-Bapi-Limit-Status", str(limit - len(window))),
            ("X-Bapi-Limit", str(limit)),
            ("X-Bapi-Limit-Reset-Timestamp", str(server_ms)),
        )

    # -- parameter helpers ----------------------------------------------------------------------

    def _limit(self, p: dict[str, str], *, default: int, high: int) -> int:
        raw = p.get("limit")
        if raw is None:
            return default
        if not _digits(raw) or not 1 <= int(raw) <= high:
            raise self._code(
                self.switches.limit_out_of_range_code, message="params error: limit invalid"
            )
        return int(raw)

    def _required(self, p: dict[str, str], name: str) -> str:
        value = p.get(name)
        if not value:
            raise self._code(PARAMS, message=f"params error: {name} is required")
        return value

    def _symbol(self, p: dict[str, str], *, required: bool = True) -> str | None:
        """LIVE (tickers): an unknown symbol is HTTP 200, retCode 10001, result {}. The fake gives
        every symbol-keyed market read that same answer (fixture choice beyond tickers)."""
        value = p.get("symbol")
        if value is None or value == "":
            if required:
                raise self._code(PARAMS, message="params error: symbol is required")
            return None
        if value not in self.symbols:
            raise self._code(PARAMS, message="params error: symbol invalid", result={})
        return value

    def _linear(self, path: str, p: dict[str, str]) -> None:
        if p.get("category") != "linear":
            result: object = (
                {"category": "", "list": [], "nextPageCursor": ""} if path == INSTRUMENTS else {}
            )
            raise self._code(PARAMS, message="Illegal category", result=result)

    @staticmethod
    def _page(
        rows: list[dict[str, object]], p: dict[str, str], limit: int
    ) -> tuple[list[dict[str, object]], str]:
        """Opaque offset cursor of the signed list reads (SYNTHETIC token form)."""
        cursor = p.get("cursor", "")
        start = int(cursor[1:]) if cursor.startswith("o") and _digits(cursor[1:]) else 0
        page = rows[start : start + limit]
        following = start + limit
        return page, ("o" + str(following) if following < len(rows) else "")

    # -- public reads (DOC v5/market/*, v5/system-status; LIVE captures) ------------------------

    def _public(  # noqa: PLR0911 - one return per DOC endpoint
        self, path: str, p: dict[str, str], server_ms: int
    ) -> tuple[object, str]:
        if path == TIME:
            nano = self.clock.now_utc_ns() + self.server_offset_ms * NS_PER_MS
            return {"timeSecond": str(server_ms // 1000), "timeNano": str(nano)}, "OK"
        if path == SYSTEM_STATUS:
            return {"list": [dict(row) for row in self.maintenance]}, ""
        self._linear(path, p)
        if path == INSTRUMENTS:
            return self._instruments(p), "OK"
        if path == TICKERS:
            symbol = self._symbol(p, required=False)
            rows = [self.tickers[symbol]] if symbol else list(self.tickers.values())
            return {"category": "linear", "list": [dict(row) for row in rows]}, "OK"
        symbol = cast("str", self._symbol(p, required=path != RISK_LIMIT))
        if path == ORDERBOOK:
            limit = self._limit(p, default=25, high=500)
            bids, asks = (
                (self.book_bids, self.book_asks) if symbol == _CAPTURED_SYMBOL else ([], [])
            )
            return {
                "s": symbol,
                "b": [list(level) for level in bids[:limit]],
                "a": [list(level) for level in asks[:limit]],
                "ts": server_ms,
                "u": self.book_u,
                "seq": self.book_seq,
                "cts": server_ms - 1,
            }, "OK"
        if path in {KLINE, MARK_KLINE, INDEX_KLINE}:
            return self._kline(path, symbol, p), "OK"
        if path == FUNDING:
            limit = self._limit(p, default=200, high=200)
            rows = self._captured_rows("funding_history_btcusdt_l10.json", symbol)
            low, high = int(p.get("startTime", "0") or 0), int(p.get("endTime", "0") or 0)
            rows = [
                row
                for row in rows
                if (not low or int(str(row["fundingRateTimestamp"])) >= low)
                and (not high or int(str(row["fundingRateTimestamp"])) <= high)
            ]
            return {"category": "linear", "list": rows[:limit]}, "OK"
        if path == OPEN_INTEREST:
            limit = self._limit(p, default=50, high=200)
            interval = self._required(p, "intervalTime")
            if interval not in OI_INTERVALS:
                raise self._code(PARAMS, message="params error: intervalTime invalid")
            result = captured_result("open_interest_btcusdt_5min_l5.json")
            rows = (
                cast("list[dict[str, object]]", result["list"])
                if symbol == _CAPTURED_SYMBOL and interval == "5min" and "cursor" not in p
                else []
            )
            return {
                "symbol": symbol,
                "category": "linear",
                "list": rows[:limit],
                "nextPageCursor": str(result["nextPageCursor"]) if rows else "",
            }, "OK"
        if path == RISK_LIMIT:
            rows = self._captured_rows("risk_limit_btcusdt.json", symbol)
            return {"category": "linear", "list": rows, "nextPageCursor": ""}, "OK"
        limit = self._limit(p, default=500, high=1000)
        rows = self._captured_rows("recent_trade_btcusdt_l20.json", symbol)
        return {"category": "linear", "list": rows[:limit]}, "OK"

    @staticmethod
    def _captured_rows(name: str, symbol: str | None) -> list[dict[str, object]]:
        """The captured rows of BTCUSDT; any other known symbol has none in this fake."""
        if symbol not in {None, _CAPTURED_SYMBOL}:
            return []
        return cast("list[dict[str, object]]", captured_result(name)["list"])

    def _instruments(self, p: dict[str, str]) -> dict[str, object]:
        """Cursor pages in symbol order (LIVE); an empty answer has category "" (LIVE)."""
        limit = self._limit(p, default=500, high=1000)
        status = p.get("status", "Trading")
        rows = [row for row in self.instruments if row["status"] == status]
        if "cursor" in p:
            last = self._cursor_last(p["cursor"])
            rows = [row for row in rows if str(row["symbol"]) > last]
        page = rows[:limit]
        cursor = ""
        if len(rows) > limit:
            cursor = f"first%3D{page[0]['symbol']}%26last%3D{page[-1]['symbol']}"
        return {
            "category": "linear" if page else "",
            "list": [dict(row) for row in page],
            "nextPageCursor": cursor,
        }

    def _cursor_last(self, value: str) -> str:
        """LIVE: the client may escape the returned cursor once more and Bybit accepts it; the
        cursor exactly as returned (decoded once here) is SWITCH CURSOR_UNESCAPED_ACCEPTED."""
        if value.startswith("first%3D"):
            decoded = unquote(value)
        elif value.startswith("first=") and self.switches.cursor_unescaped_accepted:
            decoded = value
        else:
            raise self._code(PARAMS, message="params error: cursor invalid")
        parts = dict(part.split("=", 1) for part in decoded.split("&") if "=" in part)
        if set(parts) != {"first", "last"}:
            raise self._code(PARAMS, message="params error: cursor invalid")
        return parts["last"]

    def _kline(self, path: str, symbol: str, p: dict[str, str]) -> dict[str, object]:
        """LIVE: rows newest first; an interval Bybit does not know answers retCode 0 and an EMPTY
        list (interval 7), never an error."""
        interval = self._required(p, "interval")
        limit = self._limit(p, default=200, high=1000)
        name = _KLINE_CAPTURES.get((path, interval))
        rows: list[list[str]] = []
        if interval in KLINE_INTERVALS and name is not None and symbol == _CAPTURED_SYMBOL:
            rows = cast("list[list[str]]", captured_result(name)["list"])
        end = p.get("end")
        if end is not None and _digits(end):
            rows = [row for row in rows if int(row[0]) <= int(end)]
        return {"symbol": symbol, "category": "linear", "list": rows[:limit]}

    # -- signed reads -------------------------------------------------------------------------

    def _signed(self, path: str, p: dict[str, str], server_ms: int) -> object:
        if path == QUERY_API:
            return self._query_api(server_ms)
        if path == ACCOUNT_INFO:
            # DOC v5/account/account-info names; the product reads the first and third only.
            return {
                "marginMode": self.margin_mode,
                "updatedTime": str(server_ms),
                "unifiedMarginStatus": self.unified_margin_status,
                "dcpStatus": "OFF",
                "timeWindow": 10,
                "smpGroup": 0,
                "isMasterTrader": False,
                "spotHedgingStatus": "OFF",
            }
        if path == WALLET:
            return self._wallet(p)
        if path == POSITIONS:
            return self._positions(p)
        return self._orders(path, p)

    def _query_api(self, server_ms: int) -> dict[str, object]:
        """DOC user/apikey-info: the field names of the Response Example. A key without an IP
        binding expires 90 days after creation (DOC faq) with deadlineDay the whole days left; an
        IP-bound key shows the DOC example's deadlineDay -2 and expiredAt at the epoch."""
        key = self.key.facts
        if self.key.expires_ms is None:
            deadline, expired_at = BOUND_DEADLINE_DAY, EPOCH_TEXT
        else:
            deadline = max(0, (self.key.expires_ms - server_ms) // DAY_MS)
            expired_at = iso_ms(self.key.expires_ms)
        granted = dict(self.key.permissions)
        return {
            "id": str(key.uid * 10 + 1),
            "note": "SYNTHETIC",
            "apiKey": key.api_key,
            "readOnly": key.read_only,
            "secret": "",
            "permissions": {group: list(granted.get(group, ())) for group in PERMISSION_GROUPS},
            "ips": list(key.ips),
            "type": 1,
            "deadlineDay": deadline,
            "expiredAt": expired_at,
            "createdAt": iso_ms(key.created_ms),
            "unified": 0,
            "uta": 1,
            "userID": key.uid,
            "inviterID": 0,
            "vipLevel": "No VIP",
            "mktMakerLevel": "0",
            "affiliateID": 0,
            "rsaPublicKey": "",
            "isMaster": True,
            "parentUid": "0",
            "kycLevel": "LEVEL_1",
            "kycRegion": "",
            "isFixApi": False,
        }

    def _wallet(self, p: dict[str, str]) -> dict[str, object]:
        """DOC wallet-balance: accountType UNIFIED (required); coin optional, comma separated;
        without coin only non-zero coins. Synthetic: 1 coin = 1 USD. MV16: the initial margin of
        the positions and of the open orders (an Untriggered conditional order reserves none, DOC
        create-order) and the available balance follow the SYNTHETIC margin arithmetic."""
        account = self._required(p, "accountType")
        if account != "UNIFIED":
            raise self._code(
                self.switches.non_unified_account_code, message="accountType only support UNIFIED"
            )
        wanted = p["coin"].split(",") if p.get("coin") else None
        unrealised = sum((row.unrealised() for row in self.positions.values()), Fraction(0))
        position_im, order_im = self._margins()
        coins: list[dict[str, object]] = []
        for coin, balance in sorted(self.wallet.items()):
            if (wanted is None and balance == 0) or (wanted is not None and coin not in wanted):
                continue
            usdt = coin == "USDT"
            upl = unrealised if usdt else Fraction(0)
            coins.append(
                {
                    "availableToBorrow": "",
                    "bonus": "0",
                    "accruedInterest": "0",
                    "availableToWithdraw": "",
                    "totalOrderIM": decimal_text(order_im) if usdt else "0",
                    "equity": decimal_text(balance + upl),
                    "totalPositionMM": "0",
                    "usdValue": decimal_text(balance + upl),
                    "spotHedgingQty": "0",
                    "unrealisedPnl": decimal_text(upl),
                    "collateralSwitch": True,
                    "borrowAmount": "0",
                    "totalPositionIM": decimal_text(position_im) if usdt else "0",
                    "walletBalance": decimal_text(balance),
                    "cumRealisedPnl": "0",
                    "locked": "0",
                    "marginCollateral": True,
                    "coin": coin,
                    "spotBorrow": "0",
                }
            )
        total = sum(self.wallet.values(), Fraction(0))
        return {
            "list": [
                {
                    "totalEquity": decimal_text(total + unrealised),
                    "accountIMRate": "0",
                    "accountIMRateByMp": "0",
                    "totalMarginBalance": decimal_text(total + unrealised),
                    "totalInitialMargin": decimal_text(position_im + order_im),
                    "totalInitialMarginByMp": decimal_text(position_im + order_im),
                    "accountType": "UNIFIED",
                    "totalAvailableBalance": decimal_text(self.available()),
                    "accountMMRate": "0",
                    "accountMMRateByMp": "0",
                    "totalPerpUPL": decimal_text(unrealised),
                    "totalWalletBalance": decimal_text(total),
                    "accountLTV": "0",
                    "totalMaintenanceMargin": "0",
                    "totalMaintenanceMarginByMp": "0",
                    "coin": coins,
                }
            ]
        }

    def _positions(self, p: dict[str, str]) -> dict[str, object]:
        """DOC position: category linear|inverse|option; for linear symbol or settleCoin is
        required (symbol first; with symbol a row comes whether or not a position is open);
        limit 1..200, default 20; cursor."""
        category = self._required(p, "category")
        if category not in {"linear", "inverse", "option"}:
            raise self._code(PARAMS, message="Illegal category")
        limit = self._limit(p, default=20, high=200)
        if category != "linear":
            return {"category": category, "list": [], "nextPageCursor": ""}
        isolated = self.margin_mode == "ISOLATED_MARGIN"
        symbol = self._symbol(p, required=False)
        if symbol is not None:
            position = self.positions.get(symbol) or Position(
                symbol,
                Fraction(0),
                "",
                Fraction(0),
                Fraction(0),
                self._leverage_of(symbol),
                self.server_ms(),
            )
            return {
                "category": "linear",
                "list": [position.row(isolated=isolated)],
                "nextPageCursor": "",
            }
        settle = p.get("settleCoin")
        if not settle:
            raise self._code(PARAMS, message="params error: symbol or settleCoin is required")
        rows = [
            row.row(isolated=isolated)
            for _, row in sorted(self.positions.items())
            if settle == "USDT" and row.size
        ]
        page, cursor = self._page(rows, p, limit)
        return {"category": "linear", "list": page, "nextPageCursor": cursor}

    def _orders(self, path: str, p: dict[str, str]) -> dict[str, object]:
        """DOC open-order (linear: symbol, baseCoin or settleCoin required; limit 1..50, default
        20; openOnly 0 open statuses only, 1 the recent 500 closed, ignored for an orderId or
        orderLinkId query), order-list (closed statuses; startTime..endTime at most 7 days, 7 days
        by default; the 24-hour rule of DOC_ORDER_RETENTION) and execution (the same window). The
        newest row comes first (DOC open-order; the same order for the other two is a fixture
        choice). An order inside its ACK_LAG is in no store yet."""
        category = self._required(p, "category")
        limit = self._limit(p, default=20, high=50 if path != EXECUTIONS else 100)
        if (
            path == REALTIME
            and category == "linear"
            and not (p.get("symbol") or p.get("baseCoin") or p.get("settleCoin"))
        ):
            raise self._code(PARAMS, message="params error: symbol, baseCoin or settleCoin")
        if path in {HISTORY, EXECUTIONS}:
            self._history_window(p)
        rows: list[dict[str, object]] = []
        if category == "linear" and path == EXECUTIONS:
            low, high = self._window(p)
            rows = [
                dict(row)
                for row in reversed(self.executions)
                if all(name not in p or row.get(name) == p[name] for name in _EXEC_KEYS)
                and low <= int(str(row["execTime"])) <= high
            ]
        elif category == "linear":
            rows = [order.row() for order in self._listed(path, p)]
        page, cursor = self._page(rows, p, limit)
        return {"category": category, "list": page, "nextPageCursor": cursor}

    def _listed(self, path: str, p: dict[str, str]) -> list["Order"]:
        by_id, by_link = p.get("orderId"), p.get("orderLinkId")
        if path == REALTIME and by_id is not None:
            by_link = None  # DOC open-order tip: priority orderId > orderLinkId > symbol > baseCoin
        order_filter = p.get("orderFilter")
        # DOC open-order: settleCoin scopes the store; use the retained native instrument facts.
        settlements = {str(row["symbol"]): row["settleCoin"] for row in self.instruments}
        found = [
            order
            for order in sorted(self.orders, key=lambda row: row.seq, reverse=True)
            if ("symbol" not in p or order.symbol == p["symbol"])
            and (by_id is None or order.order_id == by_id)
            and (by_link is None or order.link_id == by_link)
            and (order_filter is None or (order_filter == "Order") != order.conditional)
            and ("settleCoin" not in p or settlements[order.symbol] == p["settleCoin"])
        ]
        if path == REALTIME:
            if by_id is not None or by_link is not None:
                return found
            if p.get("openOnly", "0") == "0":
                return [order for order in found if order.open]
            return [order for order in found if not order.open][:CLOSED_RECENT_MAX]
        now = self.server_ms()
        low, high = self._window(p)
        return [
            order
            for order in found
            if (self.switches.history_includes_open or not order.open)
            and low <= order.created_ms <= high
            and not self._retention_over(order, now)
        ]

    @staticmethod
    def _retention_over(order: "Order", now: int) -> bool:
        """DOC order/order-list: Cancelled without a fill, Rejected and Deactivated orders only
        for the last 24 hours."""
        short = order.status in _SHORT_KEPT or (order.status == "Cancelled" and not order.cum_qty)
        return short and now - order.updated_ms > SHORT_RETENTION_MS

    def _window(self, p: dict[str, str]) -> tuple[int, int]:
        """DOC order-list: only startTime is start..start+7d, only endTime end-7d..end, none the
        last 7 days."""
        start, end = p.get("startTime"), p.get("endTime")
        for value in (start, end):
            if value is not None and not _digits(value):
                raise self._code(PARAMS, message="params error: time invalid")
        if start is not None and end is not None:
            return int(start), int(end)
        if start is not None:
            return int(start), int(start) + HISTORY_WINDOW_MS
        if end is not None:
            return int(end) - HISTORY_WINDOW_MS, int(end)
        now = self.server_ms()
        return now - HISTORY_WINDOW_MS, now

    def _history_window(self, p: dict[str, str]) -> None:
        start, end = p.get("startTime"), p.get("endTime")
        if start is None or end is None:
            return
        if not (_digits(start) and _digits(end)) or not 0 <= int(end) - int(start) <= (
            HISTORY_WINDOW_MS
        ):
            raise self._code(PARAMS, message="params error: the time range is over 7 days")

    # =========================================================================================
    # The write side (PLAN MV16)
    # =========================================================================================

    def _json_body(self, raw: bytes) -> dict[str, str]:
        """The JSON object body, every value as text (SWITCH JSON_TYPES_STRICT on the DOC types)."""
        try:
            value = json.loads(raw.decode("utf-8"), parse_constant=_refuse_constant)
        except (ValueError, UnicodeError):
            raise self._code(PARAMS, message="params error: JSON object body required") from None
        if type(value) is not dict:
            raise self._code(PARAMS, message="params error: JSON object body required")
        strict = self.switches.json_types_strict
        return {
            name: self._json_value(name, item, strict=strict)
            for name, item in cast("dict[str, object]", value).items()
        }

    def _json_value(self, name: str, item: object, *, strict: bool) -> str:
        if name in _INT_FIELDS:
            if type(item) is int:
                return str(item)
            if not strict and isinstance(item, str) and _digits(item):
                return item
        elif name in _BOOL_FIELDS:
            if type(item) is bool:
                return "true" if item else "false"
            if not strict and isinstance(item, str) and item in {"true", "false"}:
                return item
        elif isinstance(item, str):
            return item
        raise self._code(PARAMS, message="params error: " + name + " type invalid")

    def _write(self, path: str, p: dict[str, str], mono: int) -> dict[str, object]:
        if path == CREATE:
            return self._create(p, mono)
        if path == CANCEL:
            return self._cancel(p, mono)
        if path == TRADING_STOP:
            return self._trading_stop(p)
        return self._set_leverage(p)

    # -- write helpers ----------------------------------------------------------------------------

    def _instrument(self, p: dict[str, str]) -> dict[str, object]:
        """category linear and a symbol with a captured instrument record AND a captured ticker
        (the filters and the prices a write needs; any other symbol is 10001 here)."""
        if p.get("category") != "linear":
            raise self._code(PARAMS, message="Illegal category")
        symbol = p.get("symbol", "")
        row = next((row for row in self.instruments if row["symbol"] == symbol), None)
        if row is None or symbol not in self.marks or symbol not in self.lasts:
            raise self._code(PARAMS, message="params error: symbol invalid")
        return row

    @staticmethod
    def _rule(row: dict[str, object], group: str, name: str) -> Fraction:
        return number(cast("dict[str, str]", row[group])[name])

    @staticmethod
    def _risk_ratio(row: dict[str, object], name: str) -> Fraction | None:
        risk = row.get("riskParameters")
        if type(risk) is not dict:
            return None
        value = cast("dict[str, object]", risk).get(name)
        return number(value) if type(value) is str and value else None

    def _amount(self, p: dict[str, str], name: str) -> Fraction | None:
        value = p.get(name)
        if value is None or value == "":
            return None
        try:
            amount = number(value)
        except ValueError:
            raise self._code(PARAMS, message="params error: " + name + " invalid") from None
        if amount < 0:
            raise self._code(PARAMS, message="params error: " + name + " cannot be negative")
        return amount

    def _positive(self, p: dict[str, str], name: str) -> Fraction:
        amount = self._amount(p, name)
        if amount is None or amount == 0:
            raise self._code(PARAMS, message="params error: " + name + " is required")
        return amount

    def _tick(self, row: dict[str, object], value: Fraction, *, trailing: bool = False) -> None:
        """SWITCH PRICE_OFF_TICK / TRAILING_OFF_TICK on the LIVE priceFilter.tickSize."""
        rule = self.switches.trailing_off_tick if trailing else self.switches.price_off_tick
        if rule == "ACCEPT":
            return
        if value % self._rule(row, "priceFilter", "tickSize"):
            raise self._code(PARAMS, message="params error: price not on the tick")

    def _price_of(self, symbol: str, basis: str) -> Fraction:
        store = {"MarkPrice": self.marks, "IndexPrice": self.indexes}.get(basis, self.lasts)
        return store.get(symbol, self.marks[symbol])

    def _leverage_of(self, symbol: str) -> Fraction:
        return self.leverage.get(symbol, Fraction(self.settings.default_leverage))

    def _signed_position(self, symbol: str) -> Fraction:
        position = self.positions.get(symbol)
        return position.signed() if position is not None else Fraction(0)

    def _reduce_cap(self, symbol: str, side: str, wanted: Fraction) -> Fraction | None:
        """DOC create-order reduceOnly / closeOnTrigger: the order can only reduce the position.
        None when it cannot reduce at all (flat, or the same side); else at most the position."""
        signed = self._signed_position(symbol)
        direction = 1 if side == "Buy" else -1
        if signed == 0 or signed * direction > 0:
            return None
        return min(wanted, abs(signed))

    def _link_taken(self, link: str) -> bool:
        """DOC create-order: the orderLinkId must be unique (110072); SWITCH
        CLOSED_LINK_ID_REUSABLE frees the id of a closed order."""
        return any(
            order.link_id == link
            and (order.open or order.status == "" or not self.switches.closed_link_id_reusable)
            for order in (*self.orders, *self.inbox)
        )

    @staticmethod
    def _direction_valid(direction: int, current: Fraction, trigger: Fraction) -> bool:
        """DOC v5/error 110092 "expect Rising, but trigger_price <= current" and 110093 "expect
        Falling, but trigger_price >= current"."""
        return trigger > current if direction == _RISE else trigger < current

    @staticmethod
    def _direction_reached(direction: int, price: Fraction, trigger: Fraction) -> bool:
        """DOC create-order triggerDirection: 1 triggers when the price rises to triggerPrice, 2
        when it falls to it."""
        return price >= trigger if direction == _RISE else price <= trigger

    def _order_margin(self, symbol: str, qty: Fraction, price: Fraction) -> Fraction:
        """SYNTHETIC margin arithmetic: qty x price / leverage (no fees, no risk tiers)."""
        return qty * price / self._leverage_of(symbol)

    def _margins(self) -> tuple[Fraction, Fraction]:
        """(position IM, order IM). An Untriggered conditional order reserves NO margin (DOC
        create-order info); reducing orders reserve none (SYNTHETIC)."""
        positions = sum(
            (row.initial_margin() for row in self.positions.values() if row.size), Fraction(0)
        )
        orders = Fraction(0)
        for order in (*self.orders, *self.inbox):
            waiting = order.status in {"", "Untriggered"} and order.conditional
            if (order.open or order.status == "") and not waiting and not order.reducing:
                price = order.price or self.marks[order.symbol]
                orders += self._order_margin(order.symbol, order.qty - order.cum_qty, price)
        return positions, orders

    def available(self) -> Fraction:
        """The USDT available for a new risk-increasing order (SYNTHETIC: 1 coin = 1 USD)."""
        unrealised = sum((row.unrealised() for row in self.positions.values()), Fraction(0))
        positions, orders = self._margins()
        return self.wallet.get("USDT", Fraction(0)) + unrealised - positions - orders

    def _new_order(  # noqa: PLR0913 - every order fact explicit
        self,
        symbol: str,
        side: str,
        order_type: str,
        qty: Fraction,
        *,
        link: str,
        mono: int,
        price: Fraction = Fraction(0),
        tif: str = "IOC",
        reduce_only: bool = False,
        close_on_trigger: bool = False,
        smp_type: str = "None",
    ) -> "Order":
        self._order_seq += 1
        now = self.server_ms()
        return Order(
            seq=self._order_seq,
            order_id=f"{self._order_seq:08x}-0000-4000-8000-{SYNTHETIC_UID:012d}",
            link_id=link,
            symbol=symbol,
            side=side,
            order_type=order_type,
            qty=qty,
            price=price,
            tif=tif,
            reduce_only=reduce_only,
            close_on_trigger=close_on_trigger,
            smp_type=smp_type,
            created_ms=now,
            due_ns=mono + self.settings.ack_lag_ms * NS_PER_MS,
            last_on_created=self.lasts[symbol],
            updated_ms=now,
        )

    # -- order/create (DOC order/create-order) -----------------------------------------------------

    def _create(self, p: dict[str, str], mono: int) -> dict[str, object]:
        row = self._instrument(p)
        symbol = str(row["symbol"])
        side, order_type = p.get("side", ""), p.get("orderType", "")
        if side not in {"Buy", "Sell"} or order_type not in {"Limit", "Market"}:
            raise self._code(PARAMS, message="params error: side or orderType invalid")
        if p.get("positionIdx", "0") != "0":
            raise self._code(PARAMS, message="position idx not match position mode")
        link = p.get("orderLinkId", "")
        if link and (len(link) > LINK_ID_MAX or LINK_ID_CHARS.fullmatch(link) is None):
            raise self._code(PARAMS, message="params error: orderLinkId invalid")
        if link and self._link_taken(link):
            raise self._code(LINK_ID_DUPLICATE)
        qty = self._step(row, self._positive(p, "qty"))
        tif = "IOC" if order_type == "Market" else p.get("timeInForce", "GTC")
        smp = p.get("smpType", "None")
        if tif not in _TIFS or smp not in _SMP_TYPES:
            raise self._code(PARAMS, message="params error: timeInForce or smpType invalid")
        price = Fraction(0)
        if order_type == "Limit":
            price = self._positive(p, "price")
            self._tick(row, price)
        order = self._new_order(
            symbol,
            side,
            order_type,
            qty,
            link=link,
            mono=mono,
            price=price,
            tif=tif,
            reduce_only=p.get("reduceOnly") == "true",
            close_on_trigger=p.get("closeOnTrigger") == "true",
            smp_type=smp,
        )
        self._attached_tpsl(order, row, p)
        trigger = self._amount(p, "triggerPrice")
        if trigger:
            self._conditional(order, row, p, trigger)
        else:
            self._immediate(order, row)
        return self._accept(order, mono)

    def _accept(self, order: "Order", mono: int) -> dict[str, object]:
        """DOC create-order Response: the acknowledgement carries orderId and orderLinkId only;
        the order's state appears after ACK_LAG (``_settle``)."""
        del mono
        self.inbox.append(order)
        return {"orderId": order.order_id, "orderLinkId": order.link_id}

    def _step(self, row: dict[str, object], qty: Fraction) -> Fraction:
        """SWITCH QTY_OFF_STEP on the LIVE lotSizeFilter.qtyStep (zero: DOC 110017)."""
        step = self._rule(row, "lotSizeFilter", "qtyStep")
        if qty % step:
            if self.switches.qty_off_step == "REFUSE_10001":
                raise self._code(PARAMS, message="params error: qty not on the step")
            qty = (qty // step) * step
        if qty == 0:
            raise self._code(TRUNCATED_ZERO)
        return qty

    def _attached_tpsl(self, order: "Order", row: dict[str, object], p: dict[str, str]) -> None:
        """DOC create-order: takeProfit / stopLoss with tpslMode Full (Market only) or Partial
        (limit tp/sl require Partial); none with reduceOnly."""
        take, stop = self._amount(p, "takeProfit"), self._amount(p, "stopLoss")
        if not (take or stop):
            return
        if order.reduce_only:
            raise self._code(PARAMS, message="params error: no TP/SL with reduceOnly")
        mode = p.get("tpslMode", "Full")
        tp_type, sl_type = p.get("tpOrderType", "Market"), p.get("slOrderType", "Market")
        tp_by, sl_by = p.get("tpTriggerBy", "LastPrice"), p.get("slTriggerBy", "LastPrice")
        if (
            mode not in {"Full", "Partial"}
            or not {tp_type, sl_type} <= {"Market", "Limit"}
            or (mode == "Full" and "Limit" in {tp_type, sl_type})
            or not {tp_by, sl_by} <= _TRIGGER_BY
        ):
            raise self._code(PARAMS, message="params error: tpsl invalid")
        tp_limit = self._amount(p, "tpLimitPrice") if tp_type == "Limit" else None
        sl_limit = self._amount(p, "slLimitPrice") if sl_type == "Limit" else None
        for value in (take, stop, tp_limit, sl_limit):
            if value:
                self._tick(row, value)
        order.tpsl_mode = mode
        order.take_profit, order.stop_loss = take or Fraction(0), stop or Fraction(0)
        order.tp_trigger_by, order.sl_trigger_by = tp_by, sl_by
        order.tp_order_type, order.sl_order_type = tp_type, sl_type
        order.tp_limit, order.sl_limit = tp_limit or Fraction(0), sl_limit or Fraction(0)

    def _conditional(
        self, order: "Order", row: dict[str, object], p: dict[str, str], trigger: Fraction
    ) -> None:
        """DOC create-order conditional order: triggerDirection required (1 rise, 2 fall) and
        checked against the current triggerBy price (110092 / 110093); at most 10 active per
        symbol (DOC 110009); the order reserves NO margin."""
        self._tick(row, trigger)
        direction, basis = p.get("triggerDirection"), p.get("triggerBy", "LastPrice")
        if direction not in {"1", "2"} or basis not in _TRIGGER_BY:
            raise self._code(PARAMS, message="params error: triggerDirection or triggerBy")
        current = self._price_of(order.symbol, basis)
        if not self._direction_valid(int(direction), current, trigger):
            raise self._code(EXPECT_RISING if direction == "1" else EXPECT_FALLING)
        if self._conditional_count(order.symbol) >= CONDITIONAL_MAX:
            raise self._code(STOP_ORDERS_MAX)
        order.trigger_price, order.trigger_direction, order.trigger_by = (
            trigger,
            int(direction),
            basis,
        )
        order.stop_order_type = "Stop"
        order.create_type = "CreateByStopOrder"

    def _conditional_count(self, symbol: str) -> int:
        kinds = {"Stop"} | (_TPSL_TYPES if self.switches.conditional_cap_counts_tpsl else set())
        return sum(
            1
            for order in (*self.orders, *self.inbox)
            if order.symbol == symbol
            and order.stop_order_type in kinds
            and order.status in {"", "Untriggered"}
        )

    def _immediate(self, order: "Order", row: dict[str, object]) -> None:
        """A non-conditional order: the price band (SWITCH LIMIT_PRICE_BAND, DOC 110003), the
        reduce-only rule (DOC 110017; SWITCH REDUCE_ONLY_EXCESS), the minimum notional (LIVE
        minNotionalValue, DOC 110094) and the available balance (DOC 110007)."""
        mark = self.marks[order.symbol]
        if order.order_type == "Limit":
            self._band(row, order, mark)
        if order.reducing:
            cap = self._reduce_cap(order.symbol, order.side, order.qty)
            excess = cap is not None and cap < order.qty
            if cap is None or (excess and self.switches.reduce_only_excess == "REJECT_110017"):
                raise self._code(TRUNCATED_ZERO)
            order.qty = cap
            return
        reference = order.price or mark
        if order.qty * reference < self._rule(row, "lotSizeFilter", "minNotionalValue"):
            raise self._code(NOTIONAL_LOW)
        if self._order_margin(order.symbol, order.qty, reference) > self.available():
            raise self._code(AVAILABLE_LOW)

    def _band(self, row: dict[str, object], order: "Order", mark: Fraction) -> None:
        ratio = self._risk_ratio(row, "priceLimitRatioY")
        if self.switches.limit_price_band == "OFF" or ratio is None:
            return
        if (order.side == "Buy" and order.price > mark * (1 + ratio)) or (
            order.side == "Sell" and order.price < mark * (1 - ratio)
        ):
            raise self._code(PRICE_RANGE)

    # -- order/cancel (DOC order/cancel-order) -----------------------------------------------------

    def _cancel(self, p: dict[str, str], mono: int) -> dict[str, object]:
        symbol = str(self._instrument(p)["symbol"])
        order_id, link = p.get("orderId", ""), p.get("orderLinkId", "")
        if not order_id and not link:
            raise self._code(PARAMS, message="params error: orderId or orderLinkId is required")

        def named(order: Order) -> bool:  # DOC: orderId is processed first
            same = order.order_id == order_id if order_id else order.link_id == link
            return same and order.symbol == symbol

        if any(named(order) for order in self.inbox):
            raise self._code(self.switches.cancel_pending_code)
        found = [order for order in self.orders if named(order)]
        if not found:
            raise self._code(ORDER_NOT_EXISTS)
        order = max(found, key=lambda row: row.seq)
        if not order.open or order.cancel_due_ns is not None:
            raise self._code(self.switches.cancel_finished_code)
        order.cancel_due_ns = mono + self.settings.ack_lag_ms * NS_PER_MS
        self.cancels.append(order)
        return {"orderId": order.order_id, "orderLinkId": order.link_id}

    # -- position/set-leverage (DOC position/leverage) ---------------------------------------------

    def _set_leverage(self, p: dict[str, str]) -> dict[str, object]:
        row = self._instrument(p)
        symbol = str(row["symbol"])
        buy, sell = self._positive(p, "buyLeverage"), self._positive(p, "sellLeverage")
        maximum = self._rule(row, "leverageFilter", "maxLeverage")
        if buy != sell or not 1 <= buy <= maximum:
            raise self._code(PARAMS, message="params error: leverage invalid")
        if buy == self._leverage_of(symbol):
            raise self._code(LEVERAGE_UNCHANGED)
        self.leverage[symbol] = buy
        position = self.positions.get(symbol)
        if position is not None:
            position.leverage, position.updated_ms = buy, self.server_ms()
            self._push_position(position)
        return {}

    # -- position/trading-stop (DOC position/trading-stop) -----------------------------------------

    def _trading_stop(self, p: dict[str, str]) -> dict[str, object]:
        row = self._instrument(p)
        symbol = str(row["symbol"])
        mode = p.get("tpslMode")
        if mode not in {"Full", "Partial"} or p.get("positionIdx") != "0":
            raise self._code(PARAMS, message="params error: tpslMode and positionIdx required")
        position = self.positions.get(symbol)
        if position is None or not position.size:
            raise self._code(PARAMS, message="can not set tp/sl/ts for zero position")
        take, stop = self._amount(p, "takeProfit"), self._amount(p, "stopLoss")
        trailing, active = self._amount(p, "trailingStop"), self._amount(p, "activePrice")
        tp_by, sl_by = p.get("tpTriggerBy", "LastPrice"), p.get("slTriggerBy", "LastPrice")
        if not {tp_by, sl_by} <= _TRIGGER_BY:
            raise self._code(PARAMS, message="params error: trigger type invalid")
        for value in (take, stop, active):
            if value:
                self._tick(row, value)
        if trailing:
            self._tick(row, trailing, trailing=True)
        self._tpsl_sides(position, take, tp_by, stop, sl_by)
        if mode == "Partial":
            self._partial_tpsl(position, p, take, stop, (tp_by, sl_by))
        else:
            if stop is not None:
                self._full_tpsl(position, "StopLoss", stop, sl_by)
            if take is not None:
                self._full_tpsl(position, "TakeProfit", take, tp_by)
        if trailing is not None:
            self._trailing_stop(position, trailing, active or Fraction(0))
        position.updated_ms = self.server_ms()
        self._push_position(position)
        return {}

    def _tpsl_sides(
        self,
        position: Position,
        take: Fraction | None,
        tp_by: str,
        stop: Fraction | None,
        sl_by: str,
    ) -> None:
        """SWITCH TPSL_SIDE_CHECK: a long's stop below and take-profit above the trigger price
        (a short's the other way), else 10001."""
        if not self.switches.tpsl_side_check:
            return
        long = position.side == "Buy"
        if stop:
            current = self._price_of(position.symbol, sl_by)
            if (stop >= current) if long else (stop <= current):
                raise self._code(PARAMS, message="params error: stopLoss on the wrong side")
        if take:
            current = self._price_of(position.symbol, tp_by)
            if (take <= current) if long else (take >= current):
                raise self._code(PARAMS, message="params error: takeProfit on the wrong side")

    def _position_order(self, symbol: str, kind: str) -> "Order | None":
        return next(
            (
                order
                for order in self.orders
                if order.symbol == symbol and order.stop_order_type == kind and order.open
            ),
            None,
        )

    def _tpsl_order(
        self,
        position: Position,
        kind: str,
        trigger: Fraction,
        basis: str,
        qty: Fraction,
        mode: str,
    ) -> "Order":
        long = position.side == "Buy"
        stop = kind in {"StopLoss", "PartialStopLoss", "TrailingStop"}
        order = self._new_order(
            position.symbol,
            "Sell" if long else "Buy",
            "Market",
            qty,
            link="",
            mono=self.clock.monotonic_ns(),
            reduce_only=True,
            close_on_trigger=True,
        )
        order.stop_order_type, order.tpsl_mode, order.trigger_price = kind, mode, trigger
        order.trigger_by = basis
        order.trigger_direction = (_FALL if long else _RISE) if stop else (_RISE if long else _FALL)
        order.create_type = "CreateBy" + kind
        order.status = "Untriggered"
        self.orders.append(order)
        return order

    def _full_tpsl(self, position: Position, kind: str, value: Fraction, basis: str) -> None:
        """DOC trading-stop Full: one position TP or SL; 0 cancels it."""
        existing = self._position_order(position.symbol, kind)
        if kind == "StopLoss":
            position.stop_loss = value
        else:
            position.take_profit = value
        if value == 0:
            if existing is not None:
                self._deactivate(existing, "CancelByUser")
            return
        if existing is None:
            existing = self._tpsl_order(position, kind, value, basis, position.size, "Full")
        existing.trigger_price, existing.trigger_by = value, basis
        existing.updated_ms = self.server_ms()
        self._order_event(existing)

    def _partial_tpsl(
        self,
        position: Position,
        p: dict[str, str],
        take: Fraction | None,
        stop: Fraction | None,
        bases: tuple[str, str],
    ) -> None:
        """DOC trading-stop Partial: adds partial TP/SL orders of tpSize / slSize (equal when both
        are given); SWITCH PARTIAL_SIZE_REQUIRED refuses a missing size."""
        tp_size, sl_size = self._amount(p, "tpSize"), self._amount(p, "slSize")
        if take and stop and tp_size is not None and sl_size is not None and tp_size != sl_size:
            raise self._code(PARAMS, message="params error: tpSize and slSize must equal")
        wanted = (
            ("PartialTakeProfit", take, tp_size, bases[0]),
            ("PartialStopLoss", stop, sl_size, bases[1]),
        )
        for kind, value, size, basis in wanted:
            if not value:
                continue
            if size is None and self.switches.partial_size_required:
                raise self._code(PARAMS, message="params error: tpSize / slSize required")
            qty = min(size or position.size, position.size)
            order = self._tpsl_order(position, kind, value, basis, qty, "Partial")
            self._order_event(order)

    def _trailing_stop(self, position: Position, distance: Fraction, active: Fraction) -> None:
        """DOC trading-stop trailingStop: a price distance from the market (0 cancels it), armed
        once activePrice is reached when one is given; the price it follows is SWITCH
        TRAILING_PRICE. It never touches the position's fixed stop (the StopLoss order)."""
        existing = self._position_order(position.symbol, "TrailingStop")
        position.trailing = distance
        if distance == 0:
            if existing is not None:
                self._deactivate(existing, "CancelByUser")
            return
        basis = self.switches.trailing_price
        if existing is None:
            existing = self._tpsl_order(
                position, "TrailingStop", Fraction(0), basis, position.size, "Full"
            )
        price = self._price_of(position.symbol, basis)
        existing.trailing, existing.active_price = distance, active
        existing.activated = active == 0
        existing.extreme = price if existing.activated else Fraction(0)
        existing.trigger_price = self._trail_stop(existing) if existing.activated else active
        existing.updated_ms = self.server_ms()
        self._order_event(existing)

    @staticmethod
    def _trail_stop(order: "Order") -> Fraction:
        """A long's trailing stop sits ``distance`` under the highest price since arming; a
        short's above the lowest."""
        if order.side == "Sell":
            return order.extreme - order.trailing
        return order.extreme + order.trailing

    def _deactivate(self, order: "Order", cancel_type: str) -> None:
        """DOC enum: Deactivated, a conditional order cancelled before it is triggered."""
        order.status, order.cancel_type = "Deactivated", cancel_type
        order.updated_ms = self.server_ms()
        self._order_event(order)

    # -- the asynchronous venue (ACK_LAG), matching and fills ---------------------------------

    def settle(self) -> None:
        """Let the venue catch up with its clock: the ACK_LAG work that is due takes effect."""
        _, mono = self._time()
        self._settle(mono)

    def _settle(self, mono: int) -> None:
        due = [order for order in self.inbox if order.due_ns <= mono]
        self.inbox = [order for order in self.inbox if order.due_ns > mono]
        for order in due:
            self._process(order)
        ready = [
            order
            for order in self.cancels
            if order.cancel_due_ns is not None and order.cancel_due_ns <= mono
        ]
        self.cancels = [
            order
            for order in self.cancels
            if order.cancel_due_ns is not None and order.cancel_due_ns > mono
        ]
        for order in ready:
            self._finish_cancel(order)

    def _process(self, order: "Order") -> None:
        """The acknowledged order's state appears: a conditional order rests Untriggered, a
        PostOnly that would take is Cancelled (DOC enum EC_PostOnlyWillTakeLiquidity), any other
        order matches at once."""
        order.updated_ms = self.server_ms()
        self.orders.append(order)
        if order.conditional:
            order.status = "Untriggered"
            self._order_event(order)
            return
        if order.tif == "PostOnly":
            if self._would_take(order):
                order.status, order.reject_reason = "Cancelled", "EC_PostOnlyWillTakeLiquidity"
            else:
                order.status = "New"
            self._order_event(order)
            return
        order.status = "New"
        self._match(order)

    def _book(self, symbol: str) -> tuple[list[list[Fraction]], list[list[Fraction]]]:
        return self.depth.setdefault(symbol, ([], []))

    def _would_take(self, order: "Order") -> bool:
        bids, asks = self._book(order.symbol)
        if order.side == "Buy":
            return bool(asks) and order.price >= asks[0][0]
        return bool(bids) and order.price <= bids[0][0]

    def _taker_limit(self, order: "Order") -> Fraction | None:
        """A Limit order's price; a Market order's slippage limit (SWITCH MARKET_SLIPPAGE)."""
        if order.order_type == "Limit":
            return order.price
        record = next(row for row in self.instruments if row["symbol"] == order.symbol)
        ratio = self._risk_ratio(record, "priceLimitRatioX")
        if self.switches.market_slippage == "NONE" or ratio is None:
            return None
        mark = self.marks[order.symbol]
        return mark * (1 + ratio) if order.side == "Buy" else mark * (1 - ratio)

    @staticmethod
    def _within(side: str, price: Fraction, limit: Fraction | None) -> bool:
        return limit is None or (price <= limit if side == "Buy" else price >= limit)

    def _match(self, order: "Order") -> None:
        """Take the opposite book up to the price limit; an IOC, FOK or Market rest is Cancelled
        (DOC enum: a derivatives Cancelled order may have an executed qty), a GTC rest rests."""
        bids, asks = self._book(order.symbol)
        levels = asks if order.side == "Buy" else bids
        limit = self._taker_limit(order)
        wanted = order.qty - order.cum_qty
        capped = False
        if order.reducing:
            cap = self._reduce_cap(order.symbol, order.side, wanted)
            if cap is None:
                self._close(order, "Cancelled", cancel_type="CancelByReduceOnly")
                return
            capped, wanted = cap < wanted, cap
        reachable = [level for level in levels if self._within(order.side, level[0], limit)]
        if order.tif == "FOK" and sum(level[1] for level in reachable) < wanted:
            self._close(order, "Cancelled", reason="EC_CancelForNoFullFill")
            return
        before = order.cum_qty
        for level in reachable:
            take = min(level[1], wanted)
            if take <= 0:
                break
            self._execute(order, take, level[0], maker=False)
            level[1] -= take
            wanted -= take
        levels[:] = [level for level in levels if level[1] > 0]
        filled = order.cum_qty - before
        if order.cum_qty == order.qty:
            order.status = "Filled"
        elif capped:
            order.status, order.cancel_type = "Cancelled", "CancelByReduceOnly"
        elif order.tif in {"IOC", "FOK"}:
            order.status = "Cancelled"
            if not order.cum_qty:
                order.reject_reason = "EC_NoImmediateQtyToFill"
        else:
            order.status = "PartiallyFilled" if order.cum_qty else "New"
        order.updated_ms = self.server_ms()
        self._order_event(order)
        if filled:
            self._after_fills(order, filled)

    def _close(
        self, order: "Order", status: str, *, cancel_type: str = "UNKNOWN", reason: str = ""
    ) -> None:
        order.status, order.cancel_type = status, cancel_type
        if reason:
            order.reject_reason = reason
        order.updated_ms = self.server_ms()
        self._order_event(order)

    def _execute(self, order: "Order", qty: Fraction, price: Fraction, *, maker: bool) -> None:
        """One execution: the order's cumulative facts, the position, the wallet (realised PnL
        less the SYNTHETIC fee) and the execution row of the REST list and the stream."""
        rate = number(self.settings.maker_fee if maker else self.settings.taker_fee)
        fee = qty * price * rate
        realised, closed = self._apply_fill(order.symbol, order.side, qty, price, fee)
        order.cum_qty += qty
        order.cum_value += qty * price
        order.cum_fee += fee
        order.status = "Filled" if order.cum_qty == order.qty else "PartiallyFilled"
        self.wallet["USDT"] = self.wallet.get("USDT", Fraction(0)) + realised - fee
        self._exec_seq += 1
        now = self.server_ms()
        position = self.positions[order.symbol]
        index = self.indexes.get(order.symbol)
        facts: dict[str, object] = {
            "orderId": order.order_id,
            "orderLinkId": order.link_id,
            "side": order.side,
            "orderPrice": plain(order.price),
            "orderQty": plain(order.qty),
            "leavesQty": plain(order.qty - order.cum_qty),
            "createType": order.create_type,
            "orderType": order.order_type,
            "stopOrderType": order.stop_order_type,
            "execFee": plain(fee),
            "execId": f"{self._exec_seq:08x}-1111-4000-8000-{SYNTHETIC_UID:012d}",
            "execPrice": plain(price),
            "execQty": plain(qty),
        }
        tail: dict[str, object] = {
            "execType": "Trade",
            "execValue": plain(qty * price),
            "execTime": str(now),
            "isMaker": maker,
            "feeRate": plain(rate),
            "tradeIv": "",
            "markIv": "",
            "markPrice": plain(self.marks[order.symbol]),
            "indexPrice": plain(index) if index is not None else "",
            "underlyingPrice": "",
            "blockTradeId": "",
            "closedSize": plain(closed),
        }
        self.executions.append(
            {
                "symbol": order.symbol,
                **facts,
                **tail,
                "feeCurrency": "",
                "seq": position.seq,
                "extraFees": "",
            }
        )
        stream: dict[str, object] = {
            "category": "linear",
            "symbol": order.symbol,
            "isLeverage": "",
            **facts,
            "execPnl": decimal_text(realised),
            **tail,
            "extraFees": "",
            "seq": position.seq,
            "feeCurrency": "",
        }
        self._push("execution", [stream])

    def _apply_fill(
        self, symbol: str, side: str, qty: Fraction, price: Fraction, fee: Fraction
    ) -> tuple[Fraction, Fraction]:
        """The one-way position after a fill: (realised PnL, closed size)."""
        now = self.server_ms()
        position = self.positions.get(symbol)
        if position is None:
            position = Position(
                symbol,
                Fraction(0),
                "",
                Fraction(0),
                self.marks[symbol],
                self._leverage_of(symbol),
                now,
            )
            self.positions[symbol] = position
        signed = position.signed()
        delta = qty if side == "Buy" else -qty
        after = signed + delta
        realised = closed = Fraction(0)
        if signed * delta < 0:
            closed = min(abs(signed), qty)
            realised = closed * (price - position.entry) * (1 if signed > 0 else -1)
        if after == 0:
            position.entry = Fraction(0)
        elif signed == 0 or signed * after < 0:
            position.entry = price
        elif signed * delta > 0:
            position.entry = (abs(signed) * position.entry + qty * price) / abs(after)
        position.size = abs(after)
        position.side = "Buy" if after > 0 else ("Sell" if after < 0 else "")
        position.cum_realised += realised - fee
        position.cur_realised += realised - fee
        position.seq = self._exec_seq + 1
        position.mark, position.leverage = self.marks[symbol], self._leverage_of(symbol)
        position.updated_ms = now
        return realised, closed

    def _after_fills(self, order: "Order", filled: Fraction) -> None:
        """After an order's fills: the system TP/SL orders follow the position (DOC trading-stop:
        cancelled when it is closed, and a fill that flips it to the other side closes the old
        side, so the old side's TP/SL go too; the qty adjusted to its size), the attached TP/SL
        (DOC create-order tpslMode) of the new size, then the position and wallet pushes."""
        position = self.positions[order.symbol]
        signed = position.signed()
        before = signed - (filled if order.side == "Buy" else -filled)
        if not position.size or before * signed < 0:
            for row in self.orders:
                if row.symbol == order.symbol and row.open and row.stop_order_type in _TPSL_TYPES:
                    self._deactivate(row, "CancelByTpSlTsClear")
            position.take_profit = position.stop_loss = position.trailing = Fraction(0)
        if (order.take_profit or order.stop_loss) and position.size:
            self._attach_after_fill(order, position, filled)
        if position.size:
            for row in self.orders:
                if row.symbol == order.symbol and row.open and row.stop_order_type in _FULL_TPSL:
                    row.qty = position.size
        self._push_position(position)
        self._push_wallet()

    def _attach_after_fill(self, order: "Order", position: Position, filled: Fraction) -> None:
        if order.tpsl_mode == "Full":
            if order.stop_loss:
                self._full_tpsl(position, "StopLoss", order.stop_loss, order.sl_trigger_by)
            if order.take_profit:
                self._full_tpsl(position, "TakeProfit", order.take_profit, order.tp_trigger_by)
            return
        legs = (
            ("PartialTakeProfit", order.take_profit, order.tp_trigger_by, order.tp_limit),
            ("PartialStopLoss", order.stop_loss, order.sl_trigger_by, order.sl_limit),
        )
        for kind, value, basis, limit in legs:
            if not value:
                continue
            row = self._tpsl_order(position, kind, value, basis, filled, "Partial")
            if limit:
                row.order_type, row.price, row.tif = "Limit", limit, "GTC"
            self._order_event(row)

    def _finish_cancel(self, order: "Order") -> None:
        order.cancel_due_ns = None
        if not order.open:
            return
        if order.status == "Untriggered":
            self._deactivate(order, "CancelByUser")
            return
        self._close(order, "Cancelled", cancel_type="CancelByUser")

    def fill_resting(self, link: str, quantity: str, price: str) -> None:
        """A scripted MAKER fill of a resting order (the opposite taker is not modelled)."""
        order = next(
            (row for row in reversed(self.orders) if row.link_id == link and row.open), None
        )
        qty, px = number(quantity), number(price)
        if order is None or order.conditional or qty <= 0 or qty > order.qty - order.cum_qty:
            raise ValueError("a scripted fill of a resting order required")
        if (order.side == "Buy" and px > order.price) or (
            order.side == "Sell" and px < order.price
        ):
            raise ValueError("a scripted fill inside the order's limit required")
        capped = False
        if order.reducing:
            cap = self._reduce_cap(order.symbol, order.side, qty)
            if cap is None:
                self._close(order, "Cancelled", cancel_type="CancelByReduceOnly")
                return
            capped, qty = cap < qty, cap
        self._execute(order, qty, px, maker=True)
        if capped:
            order.status, order.cancel_type = "Cancelled", "CancelByReduceOnly"
        order.updated_ms = self.server_ms()
        self._order_event(order)
        self._after_fills(order, qty)

    # -- prices and triggers ------------------------------------------------------------------

    def set_depth(
        self,
        symbol: str,
        *,
        bids: tuple[tuple[str, str], ...],
        asks: tuple[tuple[str, str], ...],
    ) -> None:
        """A scripted matching book of ``symbol``, best level first (SYNTHETIC liquidity)."""
        if symbol not in self.marks:
            raise ValueError("a symbol with captured prices required")
        found = (_levels([list(level) for level in bids]), _levels([list(level) for level in asks]))
        if any(qty <= 0 for side in found for _, qty in side):
            raise ValueError("positive synthetic level quantities required")
        self.depth[symbol] = found

    def move(
        self,
        symbol: str,
        *,
        mark: str | None = None,
        last: str | None = None,
        index: str | None = None,
    ) -> None:
        """A scripted market move; the conditional orders and position TP/SL/TS of ``symbol``
        are then evaluated in creation order."""
        if symbol not in self.marks:
            raise ValueError("a symbol with captured prices required")
        _, mono = self._time()
        self._settle(mono)
        for store, value in ((self.marks, mark), (self.lasts, last), (self.indexes, index)):
            if value is not None:
                store[symbol] = number(value)
        position = self.positions.get(symbol)
        if position is not None:
            position.mark = self.marks[symbol]
        waiting = sorted(
            (row for row in self.orders if row.symbol == symbol and row.status == "Untriggered"),
            key=lambda row: row.seq,
        )
        for order in waiting:
            if order.status != "Untriggered":
                continue
            if order.stop_order_type == "TrailingStop":
                self._trail(order)
                continue
            price = self._price_of(symbol, order.trigger_by)
            if self._direction_reached(order.trigger_direction, price, order.trigger_price):
                self._fire(order)

    def _trail(self, order: "Order") -> None:
        price = self._price_of(order.symbol, order.trigger_by)
        long = order.side == "Sell"
        if not order.activated:
            if (price < order.active_price) if long else (price > order.active_price):
                return
            order.activated, order.extreme = True, price
        order.extreme = max(order.extreme, price) if long else min(order.extreme, price)
        order.trigger_price = self._trail_stop(order)
        if (price <= order.trigger_price) if long else (price >= order.trigger_price):
            self._fire(order)

    def _take_trigger_fault(self) -> Fault | None:
        for index, fault in enumerate(self.faults.pending):
            if (
                fault.kind is FaultKind.ALGO_REJECT
                and fault.path in {None, TRIGGER_PATH}
                and fault.method in {None, "TRIGGER"}
            ):
                return self.faults.pending.pop(index)
        return None

    def _fire(self, order: "Order") -> None:
        """Untriggered -> Triggered (DOC enum: instantaneous) -> New, then it matches. A
        non-reducing order without closeOnTrigger is cancelled when the margin is short (DOC
        create-order info); ALGO_REJECT (faults.py) makes the trigger Rejected (SYNTHETIC)."""
        order.status, order.updated_ms = "Triggered", self.server_ms()
        self._order_event(order)
        if self._take_trigger_fault() is not None:
            self._close(order, "Rejected", reason="EC_Others")
            return
        position = self.positions.get(order.symbol)
        if order.stop_order_type in _FULL_TPSL:
            order.qty = position.size if position is not None else order.qty
        price = order.price or self.marks[order.symbol]
        if not order.reducing and self._order_margin(order.symbol, order.qty, price) > (
            self.available()
        ):
            self._close(order, "Cancelled")
            return
        order.status = "New"
        self._match(order)

    # -- the private stream pushes ------------------------------------------------------------

    def _push(self, topic: str, rows: list[dict[str, object]]) -> None:
        """DOC v5/websocket/private/*: {id, topic, creationTime, data: [...]}."""
        self._frame_seq += 1
        frame: dict[str, object] = {
            "id": f"synthetic-{self._frame_seq:08d}",
            "topic": topic,
            "creationTime": self.server_ms(),
            "data": rows,
        }
        self.private_frames.append((topic, json.loads(wire_json(frame))))

    def _order_event(self, order: "Order") -> None:
        self._push("order", [order.stream_row()])

    def _push_position(self, position: Position) -> None:
        self._push("position", [position.stream_row()])

    def _push_wallet(self) -> None:
        accounts = cast("list[dict[str, object]]", self._wallet({"accountType": "UNIFIED"})["list"])
        self._push("wallet", accounts)

    def redeliver(self, topic: str) -> None:
        """PLAN MV16: duplicate Filled messages are possible: the last ``topic`` push again, with
        the same data under a new message id."""
        last = next((frame for name, frame in reversed(self.private_frames) if name == topic), None)
        if last is None:
            raise ValueError("a pushed topic required")
        self._frame_seq += 1
        again = json.loads(wire_json(last))
        again["id"] = f"synthetic-{self._frame_seq:08d}"
        self.private_frames.append((topic, again))

    def connect_private(self) -> "PrivateStream":
        """A new private connection (DOC v5/ws/connect: /v5/private)."""
        stream = PrivateStream(self, f"synthetic-private-{len(self.private_streams) + 1}")
        self.private_streams.append(stream)
        return stream

    # -- public stream ------------------------------------------------------------------------

    def connect(self) -> "PublicStream":
        """A new public linear connection (DOC v5/ws/connect: /v5/public/linear)."""
        stream = PublicStream(self, f"synthetic-conn-{len(self.streams) + 1}")
        self.streams.append(stream)
        return stream

    def topic_known(self, topic: str) -> bool:
        parts = topic.split(".")
        if len(parts) == 2 and parts[0] in {"tickers", "publicTrade", "allLiquidation"}:
            return parts[1] in self.symbols
        if len(parts) == 3 and parts[0] == "orderbook":
            return parts[1].isdigit() and int(parts[1]) in BOOK_DEPTHS and parts[2] in self.symbols
        if len(parts) == 3 and parts[0] == "kline":
            return parts[1] in KLINE_INTERVALS and parts[2] in self.symbols
        return False

    def next_cs(self) -> int:
        self._cs += 1
        return self._cs

    def snapshot(self, topic: str) -> dict[str, object] | None:
        """DOC v5/websocket/public/ticker and orderbook: a snapshot follows the subscription."""
        server_ms = self.server_ms()
        parts = topic.split(".")
        if parts[0] == "tickers":
            return {
                "topic": topic,
                "type": "snapshot",
                "data": dict(self.stream_tickers.get(parts[1], {"symbol": parts[1]})),
                "cs": self.next_cs(),
                "ts": server_ms,
            }
        if parts[0] == "orderbook":
            depth, symbol = int(parts[1]), parts[2]
            bids, asks = (
                (self.book_bids, self.book_asks) if symbol == _CAPTURED_SYMBOL else ([], [])
            )
            return {
                "topic": topic,
                "type": "snapshot",
                "ts": server_ms,
                "data": {
                    "s": symbol,
                    "b": [list(level) for level in bids[:depth]],
                    "a": [list(level) for level in asks[:depth]],
                    "u": self.book_u,
                    "seq": self.book_seq,
                },
                "cts": server_ms - 1,
            }
        return None

    def publish_ticker(self, symbol: str, fields: dict[str, str]) -> None:
        """A tickers delta: only the changed fields (LIVE: an omitted field is unchanged)."""
        if symbol not in self.stream_tickers or "symbol" in fields:
            raise ValueError("known symbol and changed fields only")
        self.stream_tickers[symbol].update(fields)
        topic = "tickers." + symbol
        frame: dict[str, object] = {
            "topic": topic,
            "type": "delta",
            "data": {"symbol": symbol, **fields},
            "cs": self.next_cs(),
            "ts": self.server_ms(),
        }
        self.frames.append((topic, frame))

    def publish_frame(self, topic: str, frame: dict[str, object]) -> None:
        """Any other public data frame (trades, liquidations, klines), as scripted."""
        if not self.topic_known(topic) or frame.get("topic") != topic:
            raise ValueError("known topic frame required")
        self.frames.append((topic, json.loads(wire_json(frame))))


class PublicStream:
    """One public linear connection: controls, data frames and the 10-minute idle cut."""

    def __init__(self, venue: FakeBybit, conn_id: str) -> None:
        self.venue, self.conn_id = venue, conn_id
        self.topics: list[str] = []
        self.cursor = len(venue.frames)
        self.last_activity_ns = venue.clock.monotonic_ns()
        self.closed = False
        self.close_code: int | None = None
        self.sent: list[str] = []
        self._delayed: list[tuple[int, str]] = []

    def __repr__(self) -> str:
        return f"PublicStream(topics={len(self.topics)},closed={self.closed})"

    def _idle(self, now: int) -> bool:
        """DOC v5/ws/connect: no ping-pong and no data from the server for 10 minutes."""
        return now - self.last_activity_ns >= IDLE_CUT_NS

    def _alive(self) -> bool:
        if self.closed:
            return False
        if self._idle(self.venue.clock.monotonic_ns()):
            self.close(1000)
            return False
        return True

    def close(self, code: int) -> None:
        """The close code is SYNTHETIC (the docs name none)."""
        self.closed, self.close_code = True, code

    def _send(self, rows: list[dict[str, object]]) -> tuple[str, ...]:
        texts = tuple(wire_json(row).decode("utf-8") for row in rows)
        self.sent.extend(texts)
        return texts

    def _reply(
        self, op: str, request_id: object, *, success: bool, message: str
    ) -> dict[str, object]:
        """LIVE ws_control: {success, ret_msg, conn_id, req_id, op}; req_id only when sent."""
        row: dict[str, object] = {"success": success, "ret_msg": message, "conn_id": self.conn_id}
        if request_id is not None:
            row["req_id"] = request_id
        row["op"] = op
        return row

    def receive(self, text: str) -> tuple[str, ...]:  # noqa: PLR0911 - one reply per op
        """One client frame; the replies (and the snapshots of new topics) in order."""
        if not self._alive():
            return ()
        now = self.venue.clock.monotonic_ns()
        try:
            frame = json.loads(text)
        except ValueError:
            frame = None
        if type(frame) is not dict or type(frame.get("op")) is not str:
            # SYNTHETIC: the docs name no answer to a frame that is not a control.
            return self._send([self._reply("", None, success=False, message="error:invalid")])
        op, request_id = frame["op"], frame.get("req_id")
        if op == "ping":
            self.last_activity_ns = now
            if self.venue.switches.pong_form == "LIVE_LINEAR":  # LIVE and DOC Linear/Inverse
                return self._send([self._reply("ping", request_id, success=True, message="pong")])
            # SWITCH PONG_FORM=DOC_PRIVATE: the DOC private-channel pong form (counterfactual).
            row: dict[str, object] = {} if request_id is None else {"req_id": request_id}
            row |= {"op": "pong", "args": [str(self.venue.server_ms())], "conn_id": self.conn_id}
            return self._send([row])
        args = frame.get("args")
        if op not in {"subscribe", "unsubscribe"} or type(args) is not list or not args:
            return self._send([self._reply(op, request_id, success=False, message="error:invalid")])
        topics = [str(arg) for arg in args]
        if self.venue.switches.idle_counts_control_frames:
            self.last_activity_ns = now
        if op == "unsubscribe":
            self.topics = [topic for topic in self.topics if topic not in topics]
            return self._send([self._reply(op, request_id, success=True, message="")])
        return self._subscribe(topics, request_id, now)

    def _subscribe(self, topics: list[str], request_id: object, now: int) -> tuple[str, ...]:
        bad = next((topic for topic in topics if not self.venue.topic_known(topic)), None)
        if bad is not None:
            message = "error:handler not found,topic:" + bad
            return self._send(
                [self._reply("subscribe", request_id, success=False, message=message)]
            )
        again = next((topic for topic in topics if topic in self.topics), None)
        if again is not None and self.venue.switches.resubscribe_refused:
            message = "error:already subscribed,topic:" + again
            return self._send(
                [self._reply("subscribe", request_id, success=False, message=message)]
            )
        wanted = self.topics + [topic for topic in topics if topic not in self.topics]
        if len(json.dumps(wanted, separators=(",", ":"))) > ARGS_CHARS_MAX:
            if self.venue.switches.args_overflow == "CLOSE":
                self.close(1008)
                return ()
            message = "error:args length over limit"
            return self._send(
                [self._reply("subscribe", request_id, success=False, message=message)]
            )
        new = [topic for topic in topics if topic not in self.topics]
        self.topics = wanted
        rows = [self._reply("subscribe", request_id, success=True, message="")]
        snapshots = [snap for topic in new if (snap := self.venue.snapshot(topic)) is not None]
        if snapshots:
            self.last_activity_ns = now
        return self._send(rows + snapshots)

    def _stream_fault(self) -> Fault | None:
        for index, fault in enumerate(self.venue.faults.pending):
            if (
                fault.kind in _STREAM_FAULTS
                and fault.path in {None, PUBLIC_LINEAR_PATH}
                and fault.method in {None, "STREAM"}
            ):
                return self.venue.faults.pending.pop(index)
        return None

    def poll(self) -> tuple[str, ...]:
        """The data frames of the subscribed topics since the last poll, after stream faults."""
        if not self._alive():
            return ()
        now = self.venue.clock.monotonic_ns()
        fault = self._stream_fault()
        if fault is not None and fault.kind is FaultKind.DISCONNECT_24H:
            self.close(1001)
            return ()
        batch = [
            wire_json(frame).decode("utf-8")
            for topic, frame in self.venue.frames[self.cursor :]
            if topic in self.topics
        ]
        self.cursor = len(self.venue.frames)
        due = [text for due_ns, text in self._delayed if due_ns <= now]
        self._delayed = [(due_ns, text) for due_ns, text in self._delayed if due_ns > now]
        if fault is not None:
            if fault.kind is FaultKind.STREAM_DROP:
                batch = batch[1:]
            elif fault.kind is FaultKind.STREAM_DUP and batch:
                batch.insert(0, batch[0])
            elif fault.kind is FaultKind.STREAM_REORDER:
                batch.reverse()
            elif fault.kind is FaultKind.STREAM_DELAY:
                if fault.value <= 0:
                    raise ValueError("positive scripted delay milliseconds required")
                self._delayed.extend((now + fault.value * NS_PER_MS, text) for text in batch)
                batch = []
        out = due + batch
        if out:
            self.last_activity_ns = now
        self.sent.extend(out)
        return tuple(out)


class PrivateStream:
    """One private connection (DOC v5/ws/connect /v5/private): auth (op auth, args [api key,
    expires, HMAC_SHA256 of "GET/realtime" + expires]), the private topics, the private pong form
    and the 10-minute idle cut. No topic sends a snapshot on subscribe (DOC private/wallet; the
    same for order, execution and position is a fixture choice); data frames are the venue's
    pushes since the topic's subscription."""

    def __init__(self, venue: FakeBybit, conn_id: str) -> None:
        self.venue, self.conn_id = venue, conn_id
        self.authed = False
        self.since: dict[str, int] = {}
        self.cursor = len(venue.private_frames)
        self.last_activity_ns = venue.clock.monotonic_ns()
        self.closed = False
        self.close_code: int | None = None
        self.sent: list[str] = []
        self._delayed: list[tuple[int, str]] = []

    def __repr__(self) -> str:
        return f"PrivateStream(authed={self.authed},topics={len(self.since)},closed={self.closed})"

    def _idle(self, now: int) -> bool:
        """DOC v5/ws/connect: by default cut after 10 minutes with no ping-pong and no data."""
        return now - self.last_activity_ns >= IDLE_CUT_NS

    def _alive(self) -> bool:
        if self.closed:
            return False
        if self._idle(self.venue.clock.monotonic_ns()):
            self.close(1000)
            return False
        return True

    def close(self, code: int) -> None:
        """The close code is SYNTHETIC (the docs name none)."""
        self.closed, self.close_code = True, code

    def _send(self, rows: list[dict[str, object]]) -> tuple[str, ...]:
        texts = tuple(wire_json(row).decode("utf-8") for row in rows)
        self.sent.extend(texts)
        return texts

    def _reply(
        self, op: str, request_id: object, *, success: bool, message: str
    ) -> dict[str, object]:
        """DOC v5/ws/connect private auth and subscribe answers: {success, ret_msg, op, conn_id};
        req_id only when sent (its place is SYNTHETIC); a refusal's ret_msg is SYNTHETIC."""
        row: dict[str, object] = {"success": success, "ret_msg": message, "op": op}
        if request_id is not None:
            row["req_id"] = request_id
        row["conn_id"] = self.conn_id
        return row

    def receive(self, text: str) -> tuple[str, ...]:  # noqa: PLR0911 - one reply per op
        """One client frame; its answer."""
        if not self._alive():
            return ()
        now = self.venue.clock.monotonic_ns()
        try:
            frame = json.loads(text)
        except ValueError:
            frame = None
        if type(frame) is not dict or type(frame.get("op")) is not str:
            return self._send([self._reply("", None, success=False, message="error:invalid")])
        op, request_id = frame["op"], frame.get("req_id")
        if op == "ping":
            self.last_activity_ns = now
            pong: dict[str, object] = {} if request_id is None else {"req_id": request_id}
            pong |= {"op": "pong", "args": [str(self.venue.server_ms())], "conn_id": self.conn_id}
            return self._send([pong])
        if op == "auth":
            self.authed = self._auth_ok(frame.get("args"))
            message = "" if self.authed else "error:auth failed"
            return self._send([self._reply(op, request_id, success=self.authed, message=message)])
        args = frame.get("args")
        if op not in {"subscribe", "unsubscribe"} or type(args) is not list or not args:
            return self._send([self._reply(op, request_id, success=False, message="error:invalid")])
        topics = [str(arg) for arg in args]
        if not self.authed and self.venue.switches.subscribe_before_auth_refused:
            message = "error:not authorized"
            return self._send([self._reply(op, request_id, success=False, message=message)])
        if op == "unsubscribe":
            for topic in topics:
                self.since.pop(topic, None)
            return self._send([self._reply(op, request_id, success=True, message="")])
        bad = next((topic for topic in topics if topic not in PRIVATE_TOPICS), None)
        if bad is not None:
            message = "error:handler not found,topic:" + bad
            return self._send([self._reply(op, request_id, success=False, message=message)])
        for topic in topics:
            self.since.setdefault(topic, len(self.venue.private_frames))
        return self._send([self._reply(op, request_id, success=True, message="")])

    def _auth_ok(self, args: object) -> bool:
        """DOC v5/ws/connect: the API key, expires (ms) greater than the current time, and the
        lower-case hex HMAC_SHA256 of "GET/realtime" + expires; an expired key is refused too."""
        if type(args) is not list or len(args) != 3:
            return False
        api_key, expires, signature = cast("list[object]", args)
        if type(api_key) is not str or type(expires) is not int or type(signature) is not str:
            return False
        venue = self.venue
        server = venue.server_ms()
        payload = (AUTH_SIGN_PREFIX + str(expires)).encode("ascii")
        expected = hmac.new(venue.key.facts.secret, payload, hashlib.sha256).hexdigest()
        return (
            api_key == venue.key.facts.api_key
            and expires > server
            and hmac.compare_digest(signature, expected)
            and not venue._key_expired(server)
        )

    def _stream_fault(self) -> Fault | None:
        for index, fault in enumerate(self.venue.faults.pending):
            if (
                fault.kind in _STREAM_FAULTS
                and fault.path in {None, PRIVATE_PATH}
                and fault.method in {None, "STREAM"}
            ):
                return self.venue.faults.pending.pop(index)
        return None

    def poll(self) -> tuple[str, ...]:
        """The venue's pushes of the subscribed topics since the last poll (the venue settles its
        ACK_LAG work first), after stream faults."""
        if not self._alive():
            return ()
        self.venue.settle()
        now = self.venue.clock.monotonic_ns()
        fault = self._stream_fault()
        if fault is not None and fault.kind is FaultKind.DISCONNECT_24H:
            self.close(1001)
            return ()
        frames = self.venue.private_frames
        batch = [
            wire_json(frame).decode("utf-8")
            for index, (topic, frame) in enumerate(frames)
            if index >= self.cursor and topic in self.since and index >= self.since[topic]
        ]
        self.cursor = len(frames)
        due = [text for due_ns, text in self._delayed if due_ns <= now]
        self._delayed = [(due_ns, text) for due_ns, text in self._delayed if due_ns > now]
        if fault is not None:
            if fault.kind is FaultKind.STREAM_DROP:
                batch = batch[1:]
            elif fault.kind is FaultKind.STREAM_DUP and batch:
                batch.insert(0, batch[0])
            elif fault.kind is FaultKind.STREAM_REORDER:
                batch.reverse()
            elif fault.kind is FaultKind.STREAM_DELAY:
                if fault.value <= 0:
                    raise ValueError("positive scripted delay milliseconds required")
                self._delayed.extend((now + fault.value * NS_PER_MS, text) for text in batch)
                batch = []
        out = due + batch
        if out:
            self.last_activity_ns = now
        self.sent.extend(out)
        return tuple(out)


# ---------------------------------------------------------------------------------------------
# A standard synthetic world and the bounded determinism scenario
# ---------------------------------------------------------------------------------------------


def synthetic_key(*, ips: tuple[str, ...] = ("*",), created_days_ago: int = 10) -> BybitKey:
    return BybitKey(
        SYNTHETIC_API,
        SYNTHETIC_SECRET,
        SYNTHETIC_UID,
        created_ms=CAPTURE_TIME_MS - created_days_ago * DAY_MS,
        ips=ips,
    )


def bybit_world(
    *,
    switches: BybitSwitches | None = None,
    settings: BybitSettings | None = None,
) -> tuple[FakeBybit, ManualClock]:
    """The fake at the capture time (synthetic monotonic origin 1000 s)."""
    clock = ManualClock(CAPTURE_TIME_MS * NS_PER_MS, 1_000 * NS_PER_S)
    venue = FakeBybit(
        clock,
        switches=switches or BybitSwitches(),
        settings=settings or BybitSettings(key=synthetic_key()),
    )
    return venue, clock


def with_settings(**changes: object) -> BybitSettings:
    """``BybitSettings`` of the standard synthetic key with ``changes`` (test convenience)."""
    return replace(BybitSettings(key=synthetic_key()), **changes)  # type: ignore[arg-type]


def determinism_trace() -> bytes:
    """A bounded scenario over REST, the UID limit, a lagged read and the public stream, then
    (MV16) one write: an IOC order acknowledged, invisible inside its ACK_LAG, then filled, with
    the private stream pushes of its fill."""
    venue, clock = bybit_world()
    replies: list[dict[str, object]] = []

    def keep(reply: WireReply) -> None:
        replies.append(
            {
                "status": reply.status,
                "headers": [list(row) for row in reply.headers],
                "body": reply.body.decode("utf-8"),
            }
        )

    keep(venue.handle(public_get(TIME)))
    page = venue.handle(public_get(INSTRUMENTS, (("category", "linear"), ("limit", "5"))))
    keep(page)
    cursor = cast("dict[str, dict[str, str]]", json.loads(page.body))["result"]["nextPageCursor"]
    keep(
        venue.handle(
            public_get(INSTRUMENTS, (("category", "linear"), ("limit", "5"), ("cursor", cursor)))
        )
    )
    for _ in range(11):
        keep(venue.handle(signed_get(QUERY_API, (), timestamp_ms=venue.server_ms())))
    clock.advance_ns(NS_PER_S)
    wallet = (("accountType", "UNIFIED"), ("coin", "USDT"))
    venue.seed_position("BTCUSDT", "0.01", side="Buy", entry="82000", mark="82262.6")
    keep(venue.handle(signed_get(WALLET, wallet, timestamp_ms=venue.server_ms())))
    venue.wallet["USDT"] += Fraction(1, 4)
    venue.faults.append(Fault(FaultKind.QUERY_LAG))
    keep(venue.handle(signed_get(WALLET, wallet, timestamp_ms=venue.server_ms())))
    keep(venue.handle(signed_get(WALLET, wallet, timestamp_ms=venue.server_ms())))
    stream = venue.connect()
    frames = list(stream.receive('{"op":"subscribe","req_id":"det","args":["tickers.BTCUSDT"]}'))
    frames.extend(stream.receive('{"op":"ping"}'))
    venue.publish_ticker("BTCUSDT", {"ask1Price": "82270.10", "ask1Size": "0.5"})
    venue.publish_ticker("BTCUSDT", {"bid1Price": "82260.00"})
    venue.faults.append(Fault(FaultKind.STREAM_DUP))
    frames.extend(stream.poll())
    clock.advance_ns(IDLE_CUT_NS)
    frames.extend(stream.poll())
    private = venue.connect_private()
    pushed = list(private.receive(private_auth(venue.server_ms() + 10_000)))
    pushed.extend(private.receive('{"op":"subscribe","args":["order","execution","position"]}'))
    entry: dict[str, object] = {
        "category": "linear",
        "symbol": "BTCUSDT",
        "side": "Buy",
        "orderType": "Limit",
        "qty": "0.01",
        "price": "82270",
        "timeInForce": "IOC",
        "orderLinkId": "det-write-1",
        "positionIdx": 0,
        "reduceOnly": False,
        "smpType": "CancelTaker",
    }
    keep(venue.handle(signed_post(CREATE, entry, timestamp_ms=venue.server_ms())))
    by_link = (("category", "linear"), ("symbol", "BTCUSDT"), ("orderLinkId", "det-write-1"))
    keep(venue.handle(signed_get(REALTIME, by_link, timestamp_ms=venue.server_ms())))
    clock.advance_ns(venue.settings.ack_lag_ms * NS_PER_MS)
    keep(venue.handle(signed_get(REALTIME, by_link, timestamp_ms=venue.server_ms())))
    pushed.extend(private.poll())
    return wire_json(
        {
            "replies": replies,
            "frames": frames,
            "closed": [stream.closed, stream.close_code],
            "private": pushed,
            "orders": [order.row() for order in venue.orders],
            "executions": venue.executions,
            "log": [asdict(row) for row in venue.log],
        }
    )
