"""MV11 FakeOKX: an independent OKX V5 (swap) READ-side wire truth model (REST and WebSocket).

Shares no code with src except the L0 clock unit: no adapter, parser or signer is imported. The
model answers the paths, parameters, headers and reply shapes of the product's read side
(src/trader/adapters/okx: endpoints.py public table, key_reads.py account/config, recon_reads.py
signed reads, stream_catalog.py public channels) from three kinds of facts: the saved official
doc (DOC Lnnnn), the byte-pinned LIVE captures (okx_wire_facts.CAPTURED_SHA256) and explicit
synthetic scenario state (seeded orders, algos, fills, positions, balances). What neither source
settles is a named ``OkxSwitches`` choice. Request logs are independent wire oracles; a read never
executes anything. Every /api/v5/asset path is recorded as FORBIDDEN_CALLED before any check.

The order of the authentication checks is a model choice; each fidelity row changes one input.

MV16 appends the WRITE side: POST place order, cancel order, order-algo (conditional, oco, trigger,
move_order_stop), cancel-algos, set-leverage and Cancel All After, as the SafeBox signs and sends
them (a JSON body with sorted keys, reduceOnly a Boolean, the expTime header), against a matching
engine on explicit synthetic facts: ``set_market`` prices (BTC-USDT-SWAP defaults to its LIVE mark
and price band), ``script_fills`` taker liquidity, ``fill`` maker fills, ``move`` for triggers and
``tick`` for the Cancel All After clock. ``sz`` is contracts (DOC L10979). An accepted write
changes state before its reply (sCode 0 is acceptance only, DOC L11404) and pushes the private
orders and positions channels and the business orders-algo channel. What the DOC does not settle
is a named MV16 switch of ``OkxSwitches``; a behaviour this model leaves out raises ValueError.
"""

import copy
import functools
import hmac
import json
import re
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Literal

from tests.contract.venue.faults import Fault, FaultKind, FaultSchedule, WireFaultError
from tests.contract.venue.okx_wire_facts import (
    ALGO_KEYS,
    ALGO_PUSH_KEYS,
    BALANCE_DETAIL_KEYS,
    BALANCE_KEYS,
    CONFIG_BOOLEANS,
    CONFIG_KEYS,
    CONFIG_LISTS,
    DEFAULT_SWITCHES,
    DEMO_HEADER,
    DETAIL_BOOLEANS,
    EXP_TIME_HEADER,
    FILL_KEYS,
    FORBIDDEN_PREFIX,
    HOUR_NS,
    INACTIVITY_MS,
    JSON_CONTENT,
    ORDER_KEYS,
    ORDER_PUSH_KEYS,
    POSITION_KEYS,
    POSITION_PUSH_EXTRA,
    SYNTHETIC_ACCOUNT,
    TOLERANCE_MS,
    WS_ERRORS,
    WS_IDLE_NS,
    WS_LOGIN_PATH,
    WS_LOGIN_TOLERANCE_S,
    WS_OPS_PER_HOUR,
    OkxAccount,
    OkxKey,
    OkxRefusalError,
    OkxRequest,
    OkxSwitches,
    Tamper,
    captured_body,
    captured_swap_rules,
    exact_text,
    ip_allowed,
    params_digest,
    parse_iso_ms,
    path_forms,
    public_request,
    raw_params,
    reply_body,
    rest_signature,
    signed_request,
    signed_write,
    synthetic_key,
    under,
    ws_login_frame,
    ws_op_frame,
)
from tests.contract.venue.wire_facts import RequestLog, WireReply, json_bytes
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock, ManualClock

WORLD_UTC_NS: Final = 1_790_000_000_000 * NS_PER_MS
INST_ID: Final = "BTC-USDT-SWAP"
STATUS_PATH: Final = "/api/v5/system/status"
CONFIG_PATH: Final = "/api/v5/account/config"
PAGE_MAX: Final = 100
"""DOC L12262, L13084, L17398: limit default and maximum 100 on the signed list reads."""
FILLS_WINDOW_MS: Final = 3 * 86_400_000
"""DOC L13030: trade/fills holds the last 3 days."""
INST_TYPES: Final = frozenset({"SPOT", "MARGIN", "SWAP", "FUTURES", "OPTION"})
"""DOC L37924 (instruments instType); anything else is LIVE 400 51000."""
BARS: Final = frozenset(
    {"1m", "3m", "5m", "15m", "30m", "1H", "2H", "4H", "6H", "12H", "1D", "2D", "3D", "1W"}
    | {"1M", "3M", "6Hutc", "12Hutc", "1Dutc", "2Dutc", "3Dutc", "1Wutc", "1Mutc", "3Mutc"}
)
"""DOC L28400 (candles bar values); LIVE error_candles_bad_bar.json answers 7m with 51000."""
_ORDER_TYPES: Final = frozenset({"limit", "post_only", "ioc", "fok", "market", "optimal_limit_ioc"})
_ORDER_STATES: Final = frozenset({"live", "partially_filled", "filled", "canceled", "mmp_canceled"})
_OPEN_STATES: Final = frozenset({"live", "partially_filled"})
_ALGO_TYPES: Final = frozenset({"conditional", "oco", "trigger", "move_order_stop"})
_ALGO_STATES: Final = frozenset(
    {"live", "pause", "partially_effective", "effective", "canceled", "order_failed"}
)
_ALGO_PENDING: Final = frozenset({"live", "pause", "partially_effective"})
_SIDES: Final = frozenset({"buy", "sell"})


def _blank(keys: tuple[str, ...]) -> dict[str, object]:
    return dict.fromkeys(keys, "")


def _opt(value: Fraction | None) -> str:
    return "" if value is None else exact_text(value)


def _shown(value: Fraction | None) -> str:
    """The wire text of a DERIVED amount (an entry price, a PnL, a balance): rounded half-even to
    MONEY_PLACES for display only; the model keeps the exact Fraction (MV16)."""
    return "" if value is None else exact_text(money(value))


def _ids(value: str) -> None:
    if type(value) is not str or not value.isascii() or not value.isdigit():
        raise ValueError("numeric synthetic id required")


# --- seeded truth (MV16 adds placement on top) -------------------------------------------------


@dataclass(slots=True)
class OkxOrder:
    """One order (DOC L12266 row); ``sz`` and ``acc_fill_sz`` are CONTRACTS (DOC trade/order).

    MV16 fields (defaults keep a seeded MV11 row byte-identical): the write facts of a placed
    order, its last fill (DOC L11999 fillPx/fillSz/tradeId/fillTime are the LAST fill), the
    margin it holds frozen while it rests and when the model cancelled it (retention clock).
    """

    ord_id: str
    cl_ord_id: str
    inst_id: str
    side: str
    ord_type: str
    sz: Fraction
    px: Fraction | None
    state: str
    acc_fill_sz: Fraction = Fraction(0)
    avg_px: Fraction | None = None
    reduce_only: bool = False
    c_time_ms: int = 0
    u_time_ms: int = 0
    td_mode: str = "cross"
    tag: str = ""
    stp_mode: str = ""
    pos_side: str = "net"
    lever: str = ""
    fee: Fraction | None = None
    pnl: Fraction | None = None
    algo_id: str = ""
    algo_cl_ord_id: str = ""
    attach: list[dict[str, str]] = field(default_factory=list)
    last_fill: "OkxFill | None" = None
    frozen: Fraction = Fraction(0)
    canceled_ms: int | None = None

    def __post_init__(self) -> None:
        _ids(self.ord_id)
        if (
            self.side not in _SIDES
            or self.ord_type not in _ORDER_TYPES
            or self.state not in _ORDER_STATES
        ):
            raise ValueError("closed synthetic order facts required")
        if self.sz <= 0 or not 0 <= self.acc_fill_sz <= self.sz:
            raise ValueError("synthetic contract quantities required")

    def row(self) -> dict[str, object]:
        row = _blank(ORDER_KEYS)
        fill = self.last_fill
        row.update(
            {
                "accFillSz": exact_text(self.acc_fill_sz),
                "algoClOrdId": self.algo_cl_ord_id,
                "algoId": self.algo_id,
                "attachAlgoOrds": [dict(item) for item in self.attach],
                "avgPx": _opt(self.avg_px),
                "cTime": str(self.c_time_ms),
                "category": "normal",
                "clOrdId": self.cl_ord_id,
                "fee": _opt(self.fee),
                "feeCcy": "" if self.fee is None else "USDT",
                "fillPx": "" if fill is None else exact_text(fill.fill_px),
                "fillSz": "" if fill is None else exact_text(fill.fill_sz),
                "fillTime": "" if fill is None else str(fill.fill_time_ms),
                "instId": self.inst_id,
                "instType": "SWAP",
                "isTpLimit": "false",
                "lever": self.lever,
                "linkedAlgoOrd": {"algoId": ""},
                "ordId": self.ord_id,
                "ordType": self.ord_type,
                "pnl": _shown(self.pnl),
                "posSide": self.pos_side,
                "px": _opt(self.px),
                "reduceOnly": "true" if self.reduce_only else "false",
                "side": self.side,
                "state": self.state,
                "stpMode": self.stp_mode,
                "sz": exact_text(self.sz),
                "tag": self.tag,
                "tdMode": self.td_mode,
                "tradeId": "" if fill is None else fill.trade_id,
                "uTime": str(self.u_time_ms),
            }
        )
        return row

    def push_row(self, fill: "OkxFill | None") -> dict[str, object]:
        """The orders-channel row (DOC L14659-14730): the REST facts on the push keys, and the
        fill fields "for the current update" (DOC L14787-14789) only when ``fill`` is this one."""
        rest = self.row()
        row = _blank(ORDER_PUSH_KEYS)
        row.update({name: value for name, value in rest.items() if name in row})
        row.update({"code": "0", "msg": "", "amendResult": "", "lastPx": ""})
        for name in ("fillPx", "fillSz", "fillTime", "tradeId"):
            row[name] = ""
        if fill is not None:
            row.update(
                {
                    "execType": fill.exec_type,
                    "fillFee": exact_text(fill.fee),
                    "fillFeeCcy": fill.fee_ccy,
                    "fillPnl": _shown(fill.fill_pnl),
                    "fillPx": exact_text(fill.fill_px),
                    "fillSz": exact_text(fill.fill_sz),
                    "fillTime": str(fill.fill_time_ms),
                    "tradeId": fill.trade_id,
                }
            )
        return row


@dataclass(slots=True)
class OkxAlgo:
    """One algo order (DOC L17404 row); conditional, oco, trigger or move_order_stop."""

    algo_id: str
    algo_cl_ord_id: str
    inst_id: str
    ord_type: str
    side: str
    sz: Fraction
    state: str
    sl_trigger_px: Fraction | None = None
    sl_trigger_px_type: str = ""
    tp_trigger_px: Fraction | None = None
    tp_trigger_px_type: str = ""
    close_fraction: str = ""
    callback_ratio: str = ""
    reduce_only: bool = False
    c_time_ms: int = 0
    u_time_ms: int = 0
    td_mode: str = "cross"
    tag: str = ""
    pos_side: str = "net"
    sl_ord_px: str = ""
    tp_ord_px: str = ""
    trigger_px: Fraction | None = None
    trigger_px_type: str = ""
    ord_px: str = ""
    callback_spread: str = ""
    active_px: Fraction | None = None
    move_trigger_px: Fraction | None = None
    ord_id: str = ""
    fail_code: str = ""
    trigger_time_ms: int | None = None
    actual_px: Fraction | None = None
    actual_sz: Fraction | None = None
    actual_side: str = ""
    placed_position: Fraction | None = None
    activated: bool = True
    extreme: Fraction | None = None
    above: bool = False

    def __post_init__(self) -> None:
        _ids(self.algo_id)
        if (
            self.side not in _SIDES
            or self.ord_type not in _ALGO_TYPES
            or self.state not in _ALGO_STATES
            or (self.sz <= 0 and self.close_fraction != "1")
        ):
            raise ValueError("closed synthetic algo facts required")

    def row(self) -> dict[str, object]:
        row = _blank(ALGO_KEYS)
        row.update(
            {
                "activePx": _opt(self.active_px),
                "actualPx": _opt(self.actual_px),
                "actualSide": self.actual_side,
                "actualSz": _opt(self.actual_sz),
                "algoClOrdId": self.algo_cl_ord_id,
                "algoId": self.algo_id,
                "attachAlgoOrds": [],
                "cTime": str(self.c_time_ms),
                "callbackRatio": self.callback_ratio,
                "callbackSpread": self.callback_spread,
                "closeFraction": self.close_fraction,
                "failCode": self.fail_code,
                "instId": self.inst_id,
                "instType": "SWAP",
                "linkedOrd": {"ordId": ""},
                "moveTriggerPx": _opt(self.move_trigger_px),
                "ordId": self.ord_id,
                "ordIdList": [self.ord_id] if self.ord_id else [],
                "ordPx": self.ord_px,
                "ordType": self.ord_type,
                "posSide": self.pos_side,
                "reduceOnly": "true" if self.reduce_only else "false",
                "side": self.side,
                "slOrdPx": self.sl_ord_px,
                "slTriggerPx": _opt(self.sl_trigger_px),
                "slTriggerPxType": self.sl_trigger_px_type,
                "state": self.state,
                "sz": "" if self.close_fraction == "1" else exact_text(self.sz),
                "tag": self.tag,
                "tdMode": self.td_mode,
                "tpOrdPx": self.tp_ord_px,
                "tpTriggerPx": _opt(self.tp_trigger_px),
                "tpTriggerPxType": self.tp_trigger_px_type,
                "triggerPx": _opt(self.trigger_px),
                "triggerPxType": self.trigger_px_type,
                "triggerTime": "" if self.trigger_time_ms is None else str(self.trigger_time_ms),
                "uTime": str(self.u_time_ms),
            }
        )
        return row

    def push_row(self) -> dict[str, object]:
        """The orders-algo row (DOC L18135-18180): the REST facts on the push keys."""
        rest = self.row()
        row = _blank(ALGO_PUSH_KEYS)
        row.update({name: value for name, value in rest.items() if name in row})
        row.update({"amendResult": "", "amendPxOnTriggerType": "0", "isTradeBorrowMode": ""})
        return row


@dataclass(frozen=True, slots=True)
class OkxFill:
    """One fill (DOC L13087 row); ``fee`` keeps OKX's sign, ``ts`` differs from ``fillTime``."""

    bill_id: str
    trade_id: str
    ord_id: str
    cl_ord_id: str
    inst_id: str
    side: str
    fill_sz: Fraction
    fill_px: Fraction
    fee: Fraction
    fee_ccy: str
    fill_pnl: Fraction
    fill_time_ms: int
    ts_ms: int
    exec_type: str = "T"

    def __post_init__(self) -> None:
        _ids(self.bill_id)
        if self.side not in _SIDES or self.fill_sz <= 0 or self.fill_px <= 0:
            raise ValueError("closed synthetic fill facts required")

    def row(self) -> dict[str, object]:
        row = _blank(FILL_KEYS)
        row.update(
            {
                "billId": self.bill_id,
                "clOrdId": self.cl_ord_id,
                "execType": self.exec_type,
                "fee": exact_text(self.fee),
                "feeCcy": self.fee_ccy,
                "fillPnl": _shown(self.fill_pnl),
                "fillPx": exact_text(self.fill_px),
                "fillSz": exact_text(self.fill_sz),
                "fillTime": str(self.fill_time_ms),
                "instId": self.inst_id,
                "instType": "SWAP",
                "ordId": self.ord_id,
                "posSide": "net",
                "side": self.side,
                "tradeId": self.trade_id,
                "ts": str(self.ts_ms),
            }
        )
        return row


@dataclass(slots=True)
class OkxPosition:
    """One net-mode swap position (DOC L3341 row); ``pos`` is signed CONTRACTS."""

    inst_id: str
    pos: Fraction
    avg_px: Fraction | None
    mark_px: Fraction
    lever: int
    mgn_mode: Literal["cross", "isolated"]
    upl: Fraction = Fraction(0)
    liq_px: Fraction | None = None
    u_time_ms: int = 0
    pos_side: str = "net"
    realized_pnl: Fraction | None = None
    margin: Fraction | None = None

    def row(self, pos_id: str) -> dict[str, object]:
        row = _blank(POSITION_KEYS)
        row.update(
            {
                "avgPx": _shown(self.avg_px),
                "ccy": "USDT",
                "closeOrderAlgo": [],
                "instId": self.inst_id,
                "instType": "SWAP",
                "lever": str(self.lever),
                "liqPx": _opt(self.liq_px),
                "margin": _opt(self.margin),
                "markPx": exact_text(self.mark_px),
                "mgnMode": self.mgn_mode,
                "pos": exact_text(self.pos),
                "posCcy": "",
                "posId": pos_id,
                "posSide": self.pos_side,
                "realizedPnl": _shown(self.realized_pnl),
                "uTime": str(self.u_time_ms),
                "upl": _shown(self.upl),
            }
        )
        return row


@dataclass(slots=True)
class OkxBalance:
    """One trading-account currency (DOC L2941 ``details`` row)."""

    ccy: str
    cash_bal: Fraction
    avail_bal: Fraction
    upl: Fraction = Fraction(0)
    u_time_ms: int = 0

    def row(self) -> dict[str, object]:
        row = _blank(BALANCE_DETAIL_KEYS)
        row.update(dict.fromkeys(DETAIL_BOOLEANS, False))
        row.update(
            {
                "availBal": _shown(self.avail_bal),
                "cashBal": _shown(self.cash_bal),
                "ccy": self.ccy,
                "eq": _shown(self.cash_bal + self.upl),
                "uTime": str(self.u_time_ms),
                "upl": _shown(self.upl),
            }
        )
        return row


@dataclass(slots=True)
class KeyState:
    """The venue's view of one key: current passphrase and permissions, last use, life."""

    key: OkxKey
    passphrase: str = field(repr=False)
    perm: str
    last_use_ms: int
    expired: bool = False
    deleted: bool = False


@dataclass(frozen=True, slots=True)
class Route:
    """One read path: DOC rate limit (requests per window, extra scope params), signed or not."""

    limit: int
    window_s: int
    scope: tuple[str, ...]
    private: bool


ROUTES: Final[Mapping[str, Route]] = MappingProxyType(
    {
        "/api/v5/public/time": Route(10, 2, (), private=False),  # DOC L39191
        "/api/v5/public/instruments": Route(20, 2, ("instType",), private=False),  # L37924
        "/api/v5/public/funding-rate": Route(10, 2, ("instId",), private=False),  # L38636
        "/api/v5/public/funding-rate-history": Route(10, 2, ("instId",), private=False),  # L38735
        "/api/v5/public/open-interest": Route(20, 2, ("instId",), private=False),  # L38822
        "/api/v5/public/mark-price": Route(10, 2, ("instId",), private=False),  # L39237
        "/api/v5/public/price-limit": Route(20, 2, (), private=False),  # L38893
        "/api/v5/public/position-tiers": Route(10, 2, (), private=False),  # L39302
        "/api/v5/market/tickers": Route(20, 2, (), private=False),  # L27918
        "/api/v5/market/books": Route(40, 2, (), private=False),  # L28134
        "/api/v5/market/candles": Route(40, 2, (), private=False),  # L28400
        "/api/v5/market/history-candles": Route(20, 2, (), private=False),  # L28505
        "/api/v5/market/trades": Route(100, 2, (), private=False),  # L28608
        STATUS_PATH: Route(1, 5, (), private=False),  # DOC L53722
        CONFIG_PATH: Route(5, 2, (), private=True),  # DOC L4422 (5 per 2 s), L4428
        "/api/v5/account/balance": Route(10, 2, (), private=True),  # DOC L2908
        "/api/v5/account/positions": Route(10, 2, (), private=True),  # DOC L3301
        "/api/v5/trade/orders-pending": Route(60, 2, (), private=True),  # DOC L12220
        "/api/v5/trade/orders-algo-pending": Route(20, 2, (), private=True),  # DOC L17361
        "/api/v5/trade/fills": Route(60, 2, (), private=True),  # DOC L13040
        "/api/v5/trade/order": Route(60, 2, ("instId",), private=True),  # DOC L11963
        "/api/v5/trade/order-algo": Route(20, 2, (), private=True),  # DOC L17115
    }
)
"""The closed read inventory: the product's MV8 public table plus its signed reads."""

# --- the instrument world (LIVE records; SYNTHETIC records named as such) ----------------------

LIVE_RECORDS: Final = "instruments_swap_all_selected.json"
"""LIVE: 16 full SWAP records of the full instruments answer (BTC-USDT-SWAP's is byte-equal to
instruments_swap_btc.json)."""
SERVED_LISTS: Final = (
    "tickers_swap_all_selected.json",
    "mark_price_swap_all_selected.json",
    "open_interest_swap_all_selected.json",
    "funding_rate_any_selected.json",
)
"""The LIVE multi-instrument answers this fake serves: every instId in them is a served
instrument, so no per-instrument read may answer it 51001."""
SYNTHETIC_CODE_BASE: Final = 900_000_000
"""SYNTHETIC instIdCode origin of a synthetic record (the LIVE codes run 10458..509901)."""


@dataclass(frozen=True, slots=True)
class InstrumentWorld:
    """The instruments of this fake: the SWAP records the instruments read serves (vendor order of
    the LIVE full answer), which of them are SYNTHETIC, and every instId any read serves."""

    records: tuple[Mapping[str, object], ...]
    synthetic: frozenset[str]
    known: frozenset[str]


def _synthetic_record(
    template: Mapping[str, object], rules: Mapping[str, object], code: int
) -> dict[str, object]:
    """SYNTHETIC: a served SWAP with no LIVE full record. The 13 LIVE rule columns are its own
    (instruments_swap_all_rules.json); instFamily and uly come from its id; instIdCode is a
    synthetic number; EVERY other value is copied from the LIVE BTC-USDT-SWAP record."""
    record = dict(copy.deepcopy(template))
    record.update(copy.deepcopy(dict(rules)))
    family = str(rules["instId"]).removesuffix("-SWAP")
    record.update({"instFamily": family, "uly": family, "instIdCode": code})
    return record


def capture_objects(name: str) -> list[dict[str, object]]:
    """The data rows of one pinned LIVE capture, each a JSON object (shared: copy before use)."""
    rows = captured_body(name)["data"]
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise TypeError("captured data objects required")
    return rows


@functools.cache
def instrument_world() -> InstrumentWorld:
    """Every instrument the fake serves from its pinned captures, read once per process."""
    live = {str(row["instId"]): row for row in capture_objects(LIVE_RECORDS)}
    known: set[str] = set(live)
    swaps: set[str] = set(live)
    for name in SERVED_LISTS:
        for row in capture_objects(name):
            known.add(str(row["instId"]))
            if row.get("instType") == "SWAP":
                swaps.add(str(row["instId"]))
    rules = captured_swap_rules()
    if not swaps <= set(rules):
        raise ValueError("a served SWAP is missing from the LIVE full answer")
    order = [inst_id for inst_id in rules if inst_id in swaps]
    synthetic = sorted(swaps - set(live))
    made = {
        inst_id: _synthetic_record(live[INST_ID], rules[inst_id], SYNTHETIC_CODE_BASE + index)
        for index, inst_id in enumerate(synthetic, start=1)
    }
    records = tuple(
        MappingProxyType(dict(live[inst_id]))
        if inst_id in live
        else MappingProxyType(made[inst_id])
        for inst_id in order
    )
    return InstrumentWorld(records, frozenset(synthetic), frozenset(known))


_UNMODELLED: Final = frozenset(
    {
        FaultKind.BAN_418,
        FaultKind.REFUSE_1008,
        FaultKind.REFUSE_1001,
        FaultKind.ERROR_1006,
        FaultKind.ERROR_1007,
        FaultKind.LISTENKEY_EXPIRE,
        FaultKind.DISCONNECT_24H,
        FaultKind.QUERY_LAG,
    }
)
"""FakeBinance fault names with no OKX meaning: scheduling one is a test error (MV16 models
ALGO_REJECT: the next algo to trigger fails)."""
STREAM_FAULTS: Final = frozenset(
    {
        FaultKind.STREAM_DROP,
        FaultKind.STREAM_DUP,
        FaultKind.STREAM_REORDER,
        FaultKind.STREAM_DELAY,
    }
)
_REFUSING_FAULTS: Final[Mapping[FaultKind, int]] = MappingProxyType(
    {
        FaultKind.RATE_429: 50011,  # DOC L54127
        FaultKind.REFUSE_503: 50001,  # DOC L54107
        FaultKind.SYMBOL_RESTRICT: 50033,  # DOC L54169
        FaultKind.REGION_RESTRICT: 50051,  # DOC L54201
    }
)
_AFTER_FAULTS: Final[Mapping[FaultKind, int]] = MappingProxyType(
    {
        FaultKind.HTTP_503_UNKNOWN: 50001,  # DOC L54107, answered after the read was served
        FaultKind.HTTP_408: 50004,  # DOC L54111: "does not mean ... successful or failed"
    }
)
_WRITE_AFTER_FAULTS: Final[Mapping[FaultKind, int]] = MappingProxyType(
    {
        FaultKind.HTTP_503_UNKNOWN: 51149,  # DOC L54693, answered after the write executed
        FaultKind.HTTP_408: 50004,  # DOC L54111
    }
)

# --- MV16: the write side's routes, rules and synthetic market facts ----------------------------

WRITE_ORDER: Final = "/api/v5/trade/order"
WRITE_CANCEL: Final = "/api/v5/trade/cancel-order"
WRITE_ALGO: Final = "/api/v5/trade/order-algo"
WRITE_CANCEL_ALGOS: Final = "/api/v5/trade/cancel-algos"
WRITE_LEVERAGE: Final = "/api/v5/account/set-leverage"
WRITE_CAA: Final = "/api/v5/trade/cancel-all-after"


@dataclass(frozen=True, slots=True)
class WriteRoute:
    """One write path: its DOC rate limit (requests per window, and what the window counts by)
    and whether the expTime header applies (DOC L2397-2403: place and amend orders only)."""

    limit: int
    window_s: int
    scope: Literal["INST", "UID", "TAG"]
    exp_time: bool


WRITE_ROUTES: Final[Mapping[str, WriteRoute]] = MappingProxyType(
    {
        WRITE_ORDER: WriteRoute(60, 2, "INST", exp_time=True),  # DOC L10715-10719, L2399
        WRITE_CANCEL: WriteRoute(60, 2, "INST", exp_time=False),  # DOC L11318-11320
        WRITE_ALGO: WriteRoute(20, 2, "INST", exp_time=False),  # DOC L16531-16535
        WRITE_CANCEL_ALGOS: WriteRoute(20, 2, "INST", exp_time=False),  # DOC L16895-16897
        WRITE_LEVERAGE: WriteRoute(20, 2, "UID", exp_time=False),  # DOC L4648-4650
        WRITE_CAA: WriteRoute(1, 1, "TAG", exp_time=False),  # DOC L14189-14191
    }
)
"""The closed write inventory: the product's five MV18 rows plus Cancel All After."""

SWAP_ORDER_TYPES: Final = frozenset(
    {"market", "limit", "post_only", "fok", "ioc", "optimal_limit_ioc"}
)
"""DOC L10785 (the SWAP order types this model executes)."""
_PRICED: Final = frozenset({"limit", "post_only", "fok", "ioc"})
"""DOC L10789: px is required for these."""
_IMMEDIATE: Final = frozenset({"ioc", "fok", "optimal_limit_ioc"})
"""DOC L10961-10965: the unfilled rest is cancelled at once."""
_WRITE_ALGO_TYPES: Final = frozenset({"conditional", "oco", "trigger", "move_order_stop"})
"""DOC L16670: the algo types this model places (chase, twap, smart_iceberg are not modelled)."""
_TRIGGER_TYPES: Final = frozenset({"last", "index", "mark"})
"""DOC L16695, L16703, L16760: the trigger price types (the default is last)."""
_STP_MODES: Final = frozenset({"cancel_maker", "cancel_taker", "cancel_both"})
"""DOC L10809 (the account default is cancel_maker)."""
_CLIENT_ID: Final = re.compile(r"[A-Za-z0-9]{1,32}")
"""DOC L10777, L16678: case-sensitive alphanumerics, up to 32 characters."""
_TAG_TEXT: Final = re.compile(r"[A-Za-z0-9]{1,16}")
"""DOC L10779, L16674, L14228: alphanumerics, up to 16 characters."""
_PLAIN: Final = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_ATTACH_KEYS: Final = frozenset(
    {
        "attachAlgoClOrdId",
        "tpTriggerPx",
        "tpOrdPx",
        "tpTriggerPxType",
        "slTriggerPx",
        "slOrdPx",
        "slTriggerPxType",
    }
)
"""DOC L10815-10835: the attachAlgoOrds fields this model keeps (TP/SL only)."""
MARKET_PRICE: Final = "-1"
"""DOC L16697, L16705: an ordPx of -1 executes at market when it triggers."""
DEFAULT_LEVER: Final = 5
"""SYNTHETIC account setting until a set-leverage write names one."""
CANCEL_ALGOS_MAX: Final = 10
"""DOC L16893: at most 10 algo orders per cancel-algos request (51406, DOC L55023)."""
RETENTION_MS: Final = 2 * 3_600_000
"""DOC L12481 (GET /api/v5/trade/orders-history, L12489) and L35237 (GET
/api/v5/sprd/orders-history, L35245): an unfilled canceled order is kept 2 hours in the history
reads; the order details read applies it per UNFILLED_CANCEL_RETENTION (UNVERIFIED)."""
CAA_SECONDS: Final = (10, 120)
"""DOC L14226: timeOut is 0 (off) or 10 to 120 seconds."""
ID_BASE: Final = 10_000_000
"""SYNTHETIC origin of the ordId, algoId, billId and tradeId counter of the write side."""


@dataclass(slots=True)
class OkxMarket:
    """The synthetic prices one instrument's write side matches and triggers against."""

    mark: Fraction
    last: Fraction
    index: Fraction
    buy_lmt: Fraction
    sell_lmt: Fraction

    def __post_init__(self) -> None:
        values = (self.mark, self.last, self.index, self.buy_lmt, self.sell_lmt)
        if any(type(value) is not Fraction or value <= 0 for value in values):
            raise ValueError("positive exact synthetic prices required")
        if self.sell_lmt > self.buy_lmt:
            raise ValueError("a price band with sellLmt <= buyLmt required")

    def feed(self, kind: str) -> Fraction:
        """The price of one trigger price type (DOC L16760: last, index or mark)."""
        return {"mark": self.mark, "last": self.last, "index": self.index}[kind]

    def edge(self, side: str) -> Fraction:
        """DOC L10965: the band edge (buyLmt for a buy, sellLmt for a sell)."""
        return self.buy_lmt if side == "buy" else self.sell_lmt


@functools.cache
def _live_btc_market() -> tuple[Fraction, Fraction, Fraction]:
    """LIVE mark_price_btc.json markPx and price_limit_btc.json buyLmt/sellLmt."""
    mark = capture_objects("mark_price_btc.json")[0]["markPx"]
    band = capture_objects("price_limit_btc.json")[0]
    return Fraction(str(mark)), Fraction(str(band["buyLmt"])), Fraction(str(band["sellLmt"]))


def market_default(inst_id: str) -> OkxMarket:
    """BTC-USDT-SWAP's write prices: the LIVE mark and price band its reads serve, with last and
    index SYNTHETIC copies of the mark; any other instrument needs ``set_market`` first."""
    if inst_id != INST_ID:
        raise ValueError("synthetic market facts required for " + inst_id)
    mark, buy, sell = _live_btc_market()
    return OkxMarket(mark, mark, mark, buy, sell)


@dataclass(frozen=True, slots=True)
class ScriptFill:
    """One scripted taker fill a placement meets: contracts, price and the fee (OKX's sign)."""

    sz: Fraction
    px: Fraction
    fee: Fraction = Fraction(0)

    def __post_init__(self) -> None:
        if any(type(value) is not Fraction for value in (self.sz, self.px, self.fee)):
            raise ValueError("exact scripted fill required")
        if self.sz <= 0 or self.px <= 0:
            raise ValueError("positive scripted fill required")


@dataclass(frozen=True, slots=True)
class OrderSpec:
    """One validated order the matching engine admits (a REST placement or a triggered child)."""

    inst_id: str
    td_mode: str
    side: str
    ord_type: str
    sz: Fraction
    px: Fraction | None
    cl_ord_id: str
    tag: str
    reduce_only: bool
    pos_side: str
    stp_mode: str
    amend_px: bool = False
    attach: tuple[dict[str, str], ...] = ()
    algo_id: str = ""
    algo_cl_ord_id: str = ""


def _rule(record: Mapping[str, object], name: str) -> Fraction:
    return Fraction(str(record[name]))


MONEY_PLACES: Final = 10
"""SYNTHETIC precision of the model's derived numbers (averages, margins): half-even rounding to
10 decimal places keeps every wire number an exact terminating decimal."""


def money(value: Fraction) -> Fraction:
    """``value`` rounded half-even to MONEY_PLACES decimal places (exact, never float)."""
    scale = 10**MONEY_PLACES
    return Fraction(round(value * scale), scale)


def _refuse_constant(_: str) -> object:
    raise ValueError("nonfinite JSON constant")


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {}
    for name, value in pairs:
        if name in found:
            raise ValueError("repeated JSON name")
        found[name] = value
    return found


def _echo(body: Mapping[str, object], name: str) -> str:
    value = body.get(name)
    return value if type(value) is str else ""


def _body_client(body: bytes) -> str | None:
    """The clOrdId or algoClOrdId a raw write body names (best effort, for the request log)."""
    try:
        document: object = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if isinstance(document, list) and document:
        document = document[0]
    if not isinstance(document, dict):
        return None
    for name in ("clOrdId", "algoClOrdId"):
        value = document.get(name)
        if type(value) is str and value:
            return value
    return None


type Handler = Callable[[dict[str, str]], list[object]]


class FakeOKX:
    """One synthetic OKX account behind loopback REST/WS; time only from the injected Clock."""

    def __init__(
        self,
        clock: Clock,
        *,
        switches: OkxSwitches,
        keys: tuple[OkxKey, ...],
        account: OkxAccount,
    ) -> None:
        if (
            type(switches) is not OkxSwitches
            or type(account) is not OkxAccount
            or not keys
            or any(type(key) is not OkxKey for key in keys)
        ):
            raise ValueError("explicit native synthetic OKX world facts required")
        switches.__post_init__()
        self.clock, self.switches, self.account = clock, switches, account
        self._last_mono = -1
        self.server_offset_ms = 0
        start_ms, _ = self.now()
        self.keys: dict[str, KeyState] = {}
        for key in keys:
            key.__post_init__()
            if key.api_key in self.keys:
                raise ValueError("duplicate synthetic key")
            self.keys[key.api_key] = KeyState(key, key.passphrase, key.perm, start_ms)
        self.pos_mode: str = account.pos_mode
        self.orders: dict[str, OkxOrder] = {}
        self.algos: dict[str, OkxAlgo] = {}
        self.fills: list[OkxFill] = []
        self.positions: dict[str, OkxPosition] = {}
        self.balances: dict[str, OkxBalance] = {}
        self.maintenance: list[tuple[int, int]] = []
        self.log: list[RequestLog] = []
        self.forbidden: list[tuple[str, str]] = []
        self.faults = FaultSchedule()
        self.sessions: list[OkxWsSession] = []
        self.world = instrument_world()
        self._windows: dict[tuple[str, ...], deque[int]] = {}
        self._captured: dict[str, dict[str, object]] = {}
        self.markets: dict[str, OkxMarket] = {}
        self.leverage: dict[tuple[str, str], int] = {}
        self.hedged: dict[tuple[str, str], OkxPosition] = {}
        self.scripted: dict[str, list[ScriptFill]] = {}
        self.caa: dict[str, int] = {}
        self._seq = ID_BASE
        self._records: dict[str, Mapping[str, object]] = {
            str(record["instId"]): record for record in self.world.records
        }
        self._handlers: Mapping[str, Handler] = MappingProxyType(
            {
                "/api/v5/public/time": self._time,
                "/api/v5/public/instruments": self._instruments,
                "/api/v5/public/funding-rate": self._funding,
                "/api/v5/public/funding-rate-history": self._funding_history,
                "/api/v5/public/open-interest": self._open_interest,
                "/api/v5/public/mark-price": self._mark_price,
                "/api/v5/public/price-limit": self._price_limit,
                "/api/v5/public/position-tiers": self._position_tiers,
                "/api/v5/market/tickers": self._tickers,
                "/api/v5/market/books": self._books,
                "/api/v5/market/candles": self._candles,
                "/api/v5/market/history-candles": self._history_candles,
                "/api/v5/market/trades": self._trades,
                STATUS_PATH: self._status,
                "/api/v5/account/balance": self._balance,
                "/api/v5/account/positions": self._positions,
                "/api/v5/trade/orders-pending": self._orders_pending,
                "/api/v5/trade/orders-algo-pending": self._algos_pending,
                "/api/v5/trade/fills": self._fills,
                "/api/v5/trade/order": self._order,
                "/api/v5/trade/order-algo": self._order_algo,
            }
        )

    def __repr__(self) -> str:
        return (
            f"FakeOKX(keys={len(self.keys)},orders={len(self.orders)},algos={len(self.algos)},"
            f"sessions={len(self.sessions)})"
        )

    # --- time and state ------------------------------------------------------------------------

    def now(self) -> tuple[int, int]:
        """(server UTC milliseconds, monotonic ns) from the injected clock, never regressing."""
        utc, mono = self.clock.now_utc_ns(), self.clock.monotonic_ns()
        if type(utc) is not int or utc < 0 or type(mono) is not int or mono < self._last_mono:
            raise ValueError("native nonregressing synthetic clock required")
        self._last_mono = mono
        return utc // NS_PER_MS + self.server_offset_ms, mono

    def seed_order(self, order: OkxOrder) -> None:
        order.__post_init__()
        self.orders[order.ord_id] = order

    def seed_algo(self, algo: OkxAlgo) -> None:
        algo.__post_init__()
        self.algos[algo.algo_id] = algo

    def seed_fill(self, fill: OkxFill) -> None:
        fill.__post_init__()
        self.fills.append(fill)

    def seed_position(self, position: OkxPosition) -> None:
        self.positions[position.inst_id] = position

    def set_balance(self, balance: OkxBalance) -> None:
        self.balances[balance.ccy] = balance

    def delete_key(self, api_key: str) -> None:
        self.keys[api_key].deleted = True

    # --- REST ----------------------------------------------------------------------------------

    @staticmethod
    def _forbidden(path: str) -> bool:
        """PLAN MV11: any /api/v5/asset path, any method, any spelling (case, percent-encoding,
        doubled slashes, dot segments)."""
        return any(under(form, FORBIDDEN_PREFIX) for form in path_forms(path))

    def forbidden_call(
        self, method: str, path: str, query: str = "", body: bytes = b""
    ) -> WireReply | None:
        """PLAN MV11, FIRST of every request: an /api/v5/asset path is recorded FORBIDDEN_CALLED
        with whatever method, query and body the wire carried (no request validation, no fault
        taken, no key touched) and refused with a SYNTHETIC 405; None for any other path."""
        if type(method) is not str or type(path) is not str or type(query) is not str:
            raise ValueError("native raw wire text required")
        if type(body) is not bytes:
            raise ValueError("native raw body required")
        if not self._forbidden(path):
            return None
        pairs = dict(raw_params(query) or ())
        self.forbidden.append((method, path))
        self.log.append(
            RequestLog(
                method,
                path,
                pairs.get("clOrdId", pairs.get("algoClOrdId")),
                "FORBIDDEN_CALLED",
                executed=False,
                params_sha256=params_digest(query, body),
            )
        )
        refused = {"code": "50030", "data": [], "msg": "SYNTHETIC FakeOKX forbidden route"}
        return WireReply(405, json_bytes(refused), ())

    def _record(
        self,
        request: OkxRequest,
        params: dict[str, str],
        phase: str,
        *,
        write: bool = False,
        executed: bool = False,
    ) -> None:
        client = (
            _body_client(request.body)
            if write
            else params.get("clOrdId", params.get("algoClOrdId"))
        )
        self.log.append(
            RequestLog(
                request.method,
                request.path,
                client,
                phase,
                executed=executed,
                params_sha256=request.params_hash,
            )
        )

    def handle(self, request: OkxRequest) -> WireReply:
        if type(request) is not OkxRequest:
            raise ValueError("native OKX request required")
        request.__post_init__()
        refused = self.forbidden_call(request.method, request.path, request.query, request.body)
        if refused is not None:
            return refused
        pairs = request.params
        params = dict(pairs)
        if len(params) != len(pairs):
            raise ValueError("duplicate query name refused")
        self._expire_caa(self.now()[0])
        write = request.method == "POST" and request.path in WRITE_ROUTES
        fault = self.faults.take(request.method, request.path)
        if fault is not None and fault.kind in _UNMODELLED:
            raise ValueError("FakeOKX does not model " + fault.kind.value)
        if fault is not None and fault.kind is FaultKind.CONNECT_FAIL:
            self._record(request, params, "CONNECT", write=write)
            raise WireFaultError("CONNECT", "CONNECT_FAIL")
        executed = False
        try:
            if write:
                reply, executed = self._write(request, fault)
            else:
                reply = WireReply(200, reply_body(self._answer(request, params, fault)), ())
        except OkxRefusalError as refusal:
            body = refusal.body(error_data=self.switches.error_data)
            reply = WireReply(refusal.status, json_bytes(body), ())
        self._record(request, params, "WRITE" if write else "READ", write=write, executed=executed)
        return self._after_fault(reply, fault, write=write)

    def _answer(
        self, request: OkxRequest, params: dict[str, str], fault: Fault | None
    ) -> list[object]:
        route = ROUTES.get(request.path)
        if route is None and request.path in WRITE_ROUTES:
            raise OkxRefusalError(50115)  # DOC L54275: a write path read with GET
        if route is None:
            raise OkxRefusalError(404, data=True)
        if request.method != "GET":
            raise OkxRefusalError(50115)
        now_ms, _ = self.now()
        self._pre_fault(fault, request, now_ms)
        now_ms, mono = self.now()
        caller = self._authenticate(request, now_ms) if route.private else None
        if request.path != STATUS_PATH and self._in_maintenance(now_ms):
            raise OkxRefusalError(self.switches.maintenance_code)
        self._rate(request, route, params, mono)
        if request.path == CONFIG_PATH and caller is not None:
            return self._config(caller)
        return self._handlers[request.path](params)

    def _targets(self, request: OkxRequest) -> list[KeyState]:
        named = self.keys.get(request.header("OK-ACCESS-KEY") or "")
        return [named] if named is not None else list(self.keys.values())

    def _pre_fault(self, fault: Fault | None, request: OkxRequest, now_ms: int) -> None:
        if fault is None:
            return
        kind = fault.kind
        if kind in _REFUSING_FAULTS:
            raise OkxRefusalError(_REFUSING_FAULTS[kind])
        if kind is FaultKind.CLOCK_SKEW:
            self.server_offset_ms += fault.value
        elif kind is FaultKind.PERMISSION_FLIP:
            for state in self.keys.values():
                state.perm = "read_only"
        elif kind is FaultKind.ACCOUNT_MODE_FLIP:
            self.pos_mode = "long_short_mode" if self.pos_mode == "net_mode" else "net_mode"
        elif kind is FaultKind.MAINTENANCE:
            if fault.value <= 0:
                raise ValueError("positive maintenance milliseconds required")
            self.maintenance.append((now_ms, now_ms + fault.value))
        else:
            self._key_fault(kind, self._targets(request), now_ms)

    @staticmethod
    def _key_fault(kind: FaultKind, targets: list[KeyState], now_ms: int) -> None:
        for state in targets:
            if kind is FaultKind.KEY_EXPIRE:
                state.expired = True
            elif kind is FaultKind.KEY_INACTIVITY_EXPIRE:
                state.last_use_ms = min(state.last_use_ms, now_ms - INACTIVITY_MS - 60_000)
            elif kind is FaultKind.PASSPHRASE_WRONG:
                state.passphrase = "SYNTHETIC_ROTATED_" + str(now_ms)

    @staticmethod
    def _after_fault(reply: WireReply, fault: Fault | None, *, write: bool = False) -> WireReply:
        if fault is None:
            return reply
        if fault.kind is FaultKind.DROP_RESPONSE:
            raise WireFaultError("READ", "DROP_RESPONSE")
        code = (_WRITE_AFTER_FAULTS if write else _AFTER_FAULTS).get(fault.kind)
        if code is None:
            return reply
        refusal = OkxRefusalError(code, data=True)
        return WireReply(refusal.status, json_bytes(refusal.body(error_data=True)), ())

    def _in_maintenance(self, now_ms: int) -> bool:
        return any(begin <= now_ms < end for begin, end in self.maintenance)

    def _rate(self, request: OkxRequest, route: Route, params: dict[str, str], mono: int) -> None:
        scope = ("UID", self.account.uid) if route.private else ("IP", request.source_ip)
        key = (request.path, *scope, *(params.get(name, "") for name in route.scope))
        window = self._windows.setdefault(key, deque())
        span = route.window_s * NS_PER_S
        while window and mono - window[0] >= span:
            window.popleft()
        if len(window) >= route.limit:
            raise OkxRefusalError(50011)
        window.append(mono)

    # --- authentication (DOC L1824-1877, error table L54245-54289) ----------------------------

    @staticmethod
    def _auth_headers(request: OkxRequest) -> tuple[str, str, str, str]:
        found: list[str] = []
        for name, code in (
            ("OK-ACCESS-KEY", 50103),
            ("OK-ACCESS-PASSPHRASE", 50104),
            ("OK-ACCESS-SIGN", 50106),
            ("OK-ACCESS-TIMESTAMP", 50107),
        ):
            value = request.header(name)
            if not value:
                raise OkxRefusalError(code)
            found.append(value)
        return found[0], found[1], found[2], found[3]

    def _authenticate(self, request: OkxRequest, now_ms: int) -> KeyState:
        api_key, phrase, sign, stamp = self._auth_headers(request)
        state = self.keys.get(api_key)
        if state is None:
            raise OkxRefusalError(50111)
        try:
            self._check_key(state, request, now_ms)
            self._check_stamp(stamp, now_ms)
            self._check_passphrase(state, phrase)
            self._check_sign(state, request, stamp, sign)
        except OkxRefusalError:
            if self.switches.refused_call_is_use and not (state.expired or state.deleted):
                state.last_use_ms = now_ms
            raise
        state.last_use_ms = now_ms  # DOC L1816: an authenticated call is use of the key
        return state

    def _inactive(self, state: KeyState, now_ms: int) -> bool:
        """DOC L1814 (INACTIVITY_EXPIRY): trade/withdraw, no IP, not demo, 14 days unused."""
        return (
            self.switches.inactivity_expiry
            and state.key.expires_when_idle
            and now_ms - state.last_use_ms > INACTIVITY_MS
        )

    def key_gone(self, state: KeyState, now_ms: int) -> bool:
        """A deleted, expired or (now) inactive key; an inactive key stays expired."""
        if not state.deleted and not state.expired and self._inactive(state, now_ms):
            state.expired = True
        return state.deleted or state.expired

    def _check_key(self, state: KeyState, request: OkxRequest, now_ms: int) -> None:
        if (request.header(DEMO_HEADER) == "1") is not state.key.demo:
            raise OkxRefusalError(50101)  # DOC L2263, L54247
        if self.key_gone(state, now_ms):
            raise OkxRefusalError(self.switches.gone_key_code)
        if state.key.ip and not ip_allowed(state.key.ip, request.source_ip):
            raise OkxRefusalError(50110, params=(request.source_ip,))  # DOC L1812, L54265

    def _skewed(self, stamp_ms: int, now_ms: int) -> bool:
        """DOC L1837: differs from server time by MORE than 30 seconds."""
        return abs(stamp_ms - now_ms) > TOLERANCE_MS

    def _check_stamp(self, stamp: str, now_ms: int) -> None:
        stamp_ms = parse_iso_ms(stamp)
        if stamp_ms is None:
            raise OkxRefusalError(self.switches.malformed_timestamp_code)
        if self._skewed(stamp_ms, now_ms):
            raise OkxRefusalError(50102)

    def _check_passphrase(self, state: KeyState, phrase: str) -> None:
        """DOC L1796, L54255: the passphrase given at key creation."""
        if not hmac.compare_digest(phrase.encode("utf-8"), state.passphrase.encode("utf-8")):
            raise OkxRefusalError(50105)

    @staticmethod
    def _check_sign(state: KeyState, request: OkxRequest, stamp: str, sign: str) -> None:
        """DOC L1850-1872: timestamp + METHOD + requestPath (with ?query) + body."""
        expected = rest_signature(
            state.key.secret, stamp + request.method + request.target, request.body
        )
        if not hmac.compare_digest(sign.encode("utf-8"), expected.encode("ascii")):
            raise OkxRefusalError(50113)

    # --- public reads (LIVE captures, DOC parameters) ------------------------------------------

    def _capture(self, name: str) -> list[object]:
        if name not in self._captured:
            self._captured[name] = captured_body(name)
        rows = self._captured[name]["data"]
        if not isinstance(rows, list):
            raise TypeError("captured data list required")
        return copy.deepcopy(rows)

    @staticmethod
    def _required(params: dict[str, str], name: str) -> str:
        value = params.get(name, "")
        if not value:
            raise OkxRefusalError(50014, params=(name,))  # DOC L54133
        return value

    def _inst_type(self, params: dict[str, str]) -> str:
        value = self._required(params, "instType")
        if value not in INST_TYPES:
            raise OkxRefusalError(51000, params=("instType",), data=True)  # LIVE HTTP 400
        return value

    def _known(self, inst_id: str) -> None:
        """51001 only for an instId no read of this fake serves (``InstrumentWorld.known``)."""
        if inst_id not in self.world.known:
            raise OkxRefusalError(51001, data=False)  # LIVE error_books_unknown_instid.json

    def _captured_for(self, inst_id: str, name: str) -> list[object]:
        """The BTC-USDT-SWAP capture ``name``; any other served instrument has no capture of this
        read here: a SYNTHETIC empty answer (code 0, data []), never a borrowed BTC answer."""
        self._known(inst_id)
        return self._capture(name) if inst_id == INST_ID else []

    def _live_rows(self, name: str, inst_id: str) -> list[object]:
        """The LIVE rows of the multi-instrument capture ``name`` for one served instrument."""
        self._known(inst_id)
        return [row for row in self._capture(name) if _field(row, "instId") == inst_id]

    @staticmethod
    def _limit(params: dict[str, str], default: int, maximum: int) -> int:
        raw = params.get("limit", str(default))
        if not raw.isascii() or not raw.isdigit() or not 0 < int(raw) <= maximum:
            raise OkxRefusalError(51000, params=("limit",))
        return int(raw)

    def _time(self, params: dict[str, str]) -> list[object]:
        del params
        return [{"ts": str(self.now()[0])}]  # DOC L39191; LIVE time.json shape

    def _status(self, params: dict[str, str]) -> list[object]:
        """DOC L53722: scheduled, ongoing and pre_open by default; LIVE [] when none."""
        now_ms, _ = self.now()
        rows: list[object] = []
        for begin, end in self.maintenance:
            state = "scheduled" if now_ms < begin else "ongoing" if now_ms < end else "completed"
            wanted = params.get("state")
            if (wanted is None and state != "completed") or wanted == state:
                rows.append(
                    {
                        "begin": str(begin),
                        "end": str(end),
                        "env": "1",
                        "href": "",
                        "maintType": "1",
                        "preOpenBegin": "",
                        "scheDesc": "",
                        "serviceType": "8",
                        "state": state,
                        "system": "unified",
                        "title": "SYNTHETIC maintenance",
                    }
                )
        return rows

    def _instruments(self, params: dict[str, str]) -> list[object]:
        """Every served SWAP record (LIVE where captured, else SYNTHETIC, see InstrumentWorld);
        FUTURES rows appear only in the LIVE funding ANY answer, so other types list none."""
        if self._inst_type(params) != "SWAP":
            return []
        wanted = params.get("instId")
        return [
            copy.deepcopy(dict(record))
            for record in self.world.records
            if wanted is None or record.get("instId") == wanted
        ]

    def _funding(self, params: dict[str, str]) -> list[object]:
        inst_id = self._required(params, "instId")
        if inst_id == "ANY":
            return self._capture("funding_rate_any_selected.json")
        if inst_id == INST_ID:
            return self._captured_for(inst_id, "funding_rate_btc.json")
        return self._live_rows("funding_rate_any_selected.json", inst_id)

    def _funding_history(self, params: dict[str, str]) -> list[object]:
        inst_id = self._required(params, "instId")
        rows = self._captured_for(inst_id, "funding_rate_history_btc_l10.json")
        return rows[: self._limit(params, 100, 400)]

    def _one_or_all(self, params: dict[str, str], one: str, every: str) -> list[object]:
        self._inst_type(params)
        inst_id = params.get("instId")
        if inst_id is None:
            return self._capture(every)
        if inst_id == INST_ID:
            return self._captured_for(inst_id, one)
        return self._live_rows(every, inst_id)

    def _open_interest(self, params: dict[str, str]) -> list[object]:
        return self._one_or_all(
            params, "open_interest_btc.json", "open_interest_swap_all_selected.json"
        )

    def _mark_price(self, params: dict[str, str]) -> list[object]:
        return self._one_or_all(params, "mark_price_btc.json", "mark_price_swap_all_selected.json")

    def _price_limit(self, params: dict[str, str]) -> list[object]:
        return self._captured_for(self._required(params, "instId"), "price_limit_btc.json")

    def _position_tiers(self, params: dict[str, str]) -> list[object]:
        inst_type = self._inst_type(params)
        mode = self._required(params, "tdMode")
        family = self._required(params, "instFamily")
        if (inst_type, mode, family) != ("SWAP", "isolated", "BTC-USDT"):
            return []
        return self._capture("position_tiers_btc_isolated.json")

    def _tickers(self, params: dict[str, str]) -> list[object]:
        if self._inst_type(params) != "SWAP":
            return []
        return self._capture("tickers_swap_all_selected.json")

    def _books(self, params: dict[str, str]) -> list[object]:
        inst_id = self._required(params, "instId")
        self._known(inst_id)
        depth = self._limit({"limit": params.get("sz", "1")}, 1, 400)  # DOC L28158 default 1
        rows = self._captured_for(inst_id, "books_btc_sz50.json")
        for row in rows:
            if isinstance(row, dict):
                row["asks"] = row["asks"][:depth]
                row["bids"] = row["bids"][:depth]
        return rows

    def _candle_rows(self, params: dict[str, str], *, history: bool) -> list[object]:
        inst_id = self._required(params, "instId")
        self._known(inst_id)
        bar = params.get("bar", "1m")
        if bar not in BARS:
            raise OkxRefusalError(51000, params=("bar",), data=True, status=200)  # LIVE
        limit = self._limit(params, 100, 300)
        if history and bar == "1H":
            return self._captured_for(inst_id, "history_candles_btc_1h_l5.json")[:limit]
        if not history and bar == "1m":
            return self._captured_for(inst_id, "candles_btc_1m_l10.json")[:limit]
        return []  # a valid bar this world holds no capture of: synthetic empty

    def _candles(self, params: dict[str, str]) -> list[object]:
        return self._candle_rows(params, history=False)

    def _history_candles(self, params: dict[str, str]) -> list[object]:
        return self._candle_rows(params, history=True)

    def _trades(self, params: dict[str, str]) -> list[object]:
        rows = self._captured_for(self._required(params, "instId"), "trades_btc_l20.json")
        return rows[: self._limit(params, 100, 500)]

    # --- signed reads (DOC sections cited per handler; state is synthetic) ---------------------

    def _config(self, state: KeyState) -> list[object]:
        """DOC L4418-4560: one row of exactly the documented keys; ``ip`` and ``perm`` describe the
        CURRENT REQUESTING key (DOC L4539, L4541), never another key of the account."""
        row = _blank(CONFIG_KEYS)
        row.update(dict.fromkeys(CONFIG_BOOLEANS, False))
        row.update({name: [] for name in CONFIG_LISTS})
        row.update(
            {
                "acctLv": self.account.acct_lv,
                "acctStpMode": "cancel_maker",
                "ctIsoMode": self.account.ct_iso_mode,
                "greeksType": "PA",
                "feeType": "0",
                "ip": ",".join(state.key.ip),
                "type": "0",
                "kycLv": "2",
                "label": self.account.label,
                "level": "Lv1",
                "liquidationGear": "-1",
                "mainUid": self.account.uid,
                "mgnIsoMode": "automatic",
                "opAuth": "0",
                "perm": state.perm,
                "posMode": self.pos_mode,
                "roleType": "0",
                "spotRoleType": "0",
                "stgyType": "0",
                "uid": self.account.uid,
                "settleCcy": "USDT",
                "settleCcyList": ["USDT"],
            }
        )
        return [row]

    def _balance(self, params: dict[str, str]) -> list[object]:
        """DOC L2896-2941: one account row; ``ccy`` filters the details (comma list)."""
        wanted = set(params["ccy"].split(",")) if params.get("ccy") else None
        details = [
            balance.row()
            for ccy, balance in sorted(self.balances.items())
            if wanted is None or ccy in wanted
        ]
        total = sum(
            (balance.cash_bal + balance.upl for balance in self.balances.values()), Fraction(0)
        )
        row = _blank(BALANCE_KEYS)
        stamp = max((b.u_time_ms for b in self.balances.values()), default=0)
        row.update({"details": details, "totalEq": _shown(total), "uTime": str(stamp)})
        return [row]

    def _positions(self, params: dict[str, str]) -> list[object]:
        """DOC L3291-3341: net-mode rows; instType and instId (comma list) filter."""
        if params.get("instType", "SWAP") != "SWAP":
            return []
        wanted = set(params["instId"].split(",")) if params.get("instId") else None
        rows: list[object] = [
            position.row(str(900_000 + index))
            for index, (inst_id, position) in enumerate(sorted(self.positions.items()))
            if wanted is None or inst_id in wanted
        ]
        rows += [  # MV16: long/short mode positions (DOC L3341 posSide long or short)
            position.row(str(950_000 + index))
            for index, ((inst_id, _), position) in enumerate(sorted(self.hedged.items()))
            if wanted is None or inst_id in wanted
        ]
        return rows

    @staticmethod
    def _page[T](rows: list[T], ident: Callable[[T], str], params: dict[str, str]) -> list[T]:
        """Newest first; ``after`` older than, ``before`` newer than an id (DOC L12258-12262)."""
        ordered = sorted(rows, key=lambda row: int(ident(row)), reverse=True)
        for name, older in (("after", True), ("before", False)):
            raw = params.get(name)
            if raw is None:
                continue
            if not raw.isascii() or not raw.isdigit():
                raise OkxRefusalError(51000, params=(name,))
            bound = int(raw)
            ordered = [r for r in ordered if (int(ident(r)) < bound) is older and ident(r) != raw]
        return ordered[: FakeOKX._limit(params, PAGE_MAX, PAGE_MAX)]

    @staticmethod
    def _matches(params: dict[str, str], inst_id: str, ord_type: str) -> bool:
        if params.get("instType", "SWAP") != "SWAP":
            return False
        if params.get("instId") not in {None, inst_id}:
            return False
        types = params.get("ordType")
        return types is None or ord_type in types.split(",")

    def _orders_pending(self, params: dict[str, str]) -> list[object]:
        """DOC L12210-12266: incomplete orders (live, partially_filled)."""
        wanted = params.get("state")
        rows = [
            order
            for order in self.orders.values()
            if order.state in _OPEN_STATES
            and (wanted is None or order.state == wanted)
            and self._matches(params, order.inst_id, order.ord_type)
        ]
        return [order.row() for order in self._page(rows, lambda row: row.ord_id, params)]

    def _algos_pending(self, params: dict[str, str]) -> list[object]:
        """DOC L17351-17404: ordType is required; pending algos of that type."""
        self._required(params, "ordType")
        rows = [
            algo
            for algo in self.algos.values()
            if algo.state in _ALGO_PENDING and self._matches(params, algo.inst_id, algo.ord_type)
        ]
        return [algo.row() for algo in self._page(rows, lambda row: row.algo_id, params)]

    def _fills(self, params: dict[str, str]) -> list[object]:
        """DOC L13030-13087: the last 3 days; begin/end filter ``ts``; ordId filters."""
        now_ms, _ = self.now()
        bounds = []
        for name in ("begin", "end"):
            raw = params.get(name)
            if raw is not None and (not raw.isascii() or not raw.isdigit()):
                raise OkxRefusalError(51000, params=(name,))
            bounds.append(None if raw is None else int(raw))
        begin, end = bounds
        rows = [
            fill
            for fill in self.fills
            if now_ms - fill.ts_ms <= FILLS_WINDOW_MS
            and (begin is None or fill.ts_ms >= begin)
            and (end is None or fill.ts_ms <= end)
            and params.get("ordId") in {None, fill.ord_id}
            and self._matches(params, fill.inst_id, "")
        ]
        return [fill.row() for fill in self._page(rows, lambda row: row.bill_id, params)]

    def _order(self, params: dict[str, str]) -> list[object]:
        """DOC L11951-11999: instId required; ordId wins over clOrdId; latest clOrdId match."""
        inst_id = self._required(params, "instId")
        ord_id, client = params.get("ordId"), params.get("clOrdId")
        if not ord_id and not client:
            raise OkxRefusalError(50015, params=("ordId", "clOrdId"))  # DOC L54135
        found = [
            order
            for order in self.orders.values()
            if order.inst_id == inst_id
            and (order.ord_id == ord_id if ord_id else order.cl_ord_id == client)
            and not self._expired(order)
        ]
        if not found:
            raise OkxRefusalError(51603)  # DOC L55131
        return [max(found, key=lambda row: int(row.ord_id)).row()]

    def _expired(self, order: OkxOrder) -> bool:
        """MV16: an order the MODEL cancelled with no fill is kept 2 hours; the DOC states it for
        the history reads (L12481, L12489; L35237, L35245) and UNFILLED_CANCEL_RETENTION=DETAILS
        (UNVERIFIED) applies it here; a seeded read fact has no cancel time and stays."""
        if self.switches.unfilled_cancel_retention != "DETAILS" or order.canceled_ms is None:
            return False
        unfilled = order.state == "canceled" and order.acc_fill_sz == 0
        return unfilled and self.now()[0] - order.canceled_ms >= RETENTION_MS

    def _order_algo(self, params: dict[str, str]) -> list[object]:
        """DOC L17107-17131: algoId or algoClOrdId; absent is ALGO_ABSENT_CODE (UNVERIFIED)."""
        algo_id, client = params.get("algoId"), params.get("algoClOrdId")
        if not algo_id and not client:
            raise OkxRefusalError(50015, params=("algoId", "algoClOrdId"))
        found = [
            algo
            for algo in self.algos.values()
            if (algo.algo_id == algo_id if algo_id else algo.algo_cl_ord_id == client)
        ]
        if not found:
            raise OkxRefusalError(self.switches.algo_absent_code)
        return [max(found, key=lambda row: int(row.algo_id)).row()]

    # --- MV16 write side: synthetic market facts and scripted liquidity -----------------------

    def market(self, inst_id: str) -> OkxMarket:
        """The write prices of ``inst_id`` (``set_market``, else ``market_default``)."""
        found = self.markets.get(inst_id)
        if found is None:
            found = market_default(inst_id)
            self.markets[inst_id] = found
        return found

    def set_market(
        self,
        inst_id: str,
        *,
        mark: Fraction,
        last: Fraction,
        index: Fraction,
        buy_lmt: Fraction,
        sell_lmt: Fraction,
    ) -> None:
        """Replace the synthetic prices, then run the algo orders of ``inst_id`` against them."""
        self.markets[inst_id] = OkxMarket(mark, last, index, buy_lmt, sell_lmt)
        self._reprice(inst_id)

    def move(
        self,
        inst_id: str,
        *,
        mark: Fraction | None = None,
        last: Fraction | None = None,
        index: Fraction | None = None,
    ) -> None:
        """Move the named price feeds (the band stays), then run the algo orders."""
        current = self.market(inst_id)
        self.set_market(
            inst_id,
            mark=current.mark if mark is None else mark,
            last=current.last if last is None else last,
            index=current.index if index is None else index,
            buy_lmt=current.buy_lmt,
            sell_lmt=current.sell_lmt,
        )

    def script_fills(self, cl_ord_id: str, fills: tuple[ScriptFill, ...]) -> None:
        """The taker fills the next placement with ``cl_ord_id`` meets (none: no liquidity)."""
        if not cl_ord_id or not fills or any(type(row) is not ScriptFill for row in fills):
            raise ValueError("a client id and native scripted fills required")
        self.scripted[cl_ord_id] = list(fills)

    def fill(self, ord_id: str, sz: Fraction, px: Fraction, *, fee: Fraction) -> OkxFill:
        """A scripted MAKER fill of a resting order (execType M, DOC L13087 field meaning)."""
        order = self.orders[ord_id]
        if order.state not in _OPEN_STATES or not 0 < sz <= order.sz - order.acc_fill_sz:
            raise ValueError("invalid scripted maker fill")
        if order.px is not None and (
            (order.side == "buy" and px > order.px) or (order.side == "sell" and px < order.px)
        ):
            raise ValueError("a scripted fill violates the order price")
        if self._beyond_position(order, sz):
            raise ValueError("a reduce-only fill beyond the position is not modelled")
        now_ms, _ = self.now()
        return self._fill(order, sz, px, fee, "M", now_ms)

    def _beyond_position(self, order: OkxOrder, sz: Fraction) -> bool:
        """A lower-priority reduce-only (long/short: closing) order may rest beyond the position
        (DOC L10987 counts only the orders ahead of it); what OKX does when such an order would
        then fill past the position is not in the DOC, so a scripted fill there is refused."""
        if order.pos_side != "net":
            closes = (order.side == "sell") is (order.pos_side == "long")
            return closes and sz > self._held(order.inst_id, order.pos_side)
        if not order.reduce_only or not self._reduce_only_applies():
            return False
        held = self._held(order.inst_id, "net")
        delta = sz if order.side == "buy" else -sz
        return held * delta >= 0 or sz > abs(held)

    def tick(self) -> None:
        """Apply the model clock: a due Cancel All After countdown fires (DOC L14187)."""
        self._expire_caa(self.now()[0])

    def _next_id(self) -> str:
        self._seq += 1
        return str(self._seq)

    # --- MV16 write side: the request prelude (the order of the checks is a model choice) -----

    def _write(self, request: OkxRequest, fault: Fault | None) -> tuple[WireReply, bool]:
        route = WRITE_ROUTES[request.path]
        now_ms, _ = self.now()
        self._pre_fault(fault, request, now_ms)
        now_ms, mono = self.now()
        caller = self._authenticate(request, now_ms)
        if self._in_maintenance(now_ms):
            raise OkxRefusalError(self.switches.maintenance_code)
        document = self._document(request)
        if "trade" not in caller.perm.split(","):
            raise OkxRefusalError(50120)  # DOC L1802 (Trade), L54283
        if route.exp_time:
            self._check_exp_time(request, now_ms)
        self._write_rate(request.path, route, document, mono)
        rows, executed = self._write_handler(request.path, document, now_ms)
        return WireReply(200, self._envelope(request.path, rows, now_ms), ()), executed

    def _write_handler(
        self, path: str, document: object, now_ms: int
    ) -> tuple[list[dict[str, object]], bool]:
        if path == WRITE_ORDER:
            return self._single(path, document, now_ms, self._place)
        if path == WRITE_CANCEL:
            return self._single(path, document, now_ms, self._cancel_request)
        if path == WRITE_ALGO:
            return self._single(path, document, now_ms, self._place_algo)
        if path == WRITE_CANCEL_ALGOS:
            return self._cancel_algos(document, now_ms)
        if path == WRITE_LEVERAGE:
            return self._set_leverage(self._object(document), now_ms)
        return self._cancel_all_after(self._object(document), now_ms)

    @staticmethod
    def _document(request: OkxRequest) -> object:
        content = request.header("Content-Type")
        if content is None or content.split(";")[0].strip().lower() != JSON_CONTENT:
            raise OkxRefusalError(50006)  # DOC L54115
        if not request.body:
            raise OkxRefusalError(50000)  # DOC L54105
        try:
            document: object = json.loads(
                request.body.decode("utf-8"),
                parse_constant=_refuse_constant,
                object_pairs_hook=_unique_pairs,
            )
        except (ValueError, UnicodeDecodeError):
            raise OkxRefusalError(50002) from None  # DOC L54109
        return document

    @staticmethod
    def _object(document: object) -> dict[str, object]:
        if not isinstance(document, dict):
            raise OkxRefusalError(51000, params=("body",))
        return document

    def _check_exp_time(self, request: OkxRequest, now_ms: int) -> None:
        """DOC L2387: not processed when the server time is AFTER expTime (EXPTIME_CODE)."""
        raw = request.header(EXP_TIME_HEADER)
        if raw is None:
            return
        if not raw.isascii() or not raw.isdigit():
            raise OkxRefusalError(51000, params=(EXP_TIME_HEADER,))
        if now_ms > int(raw):
            raise OkxRefusalError(self.switches.exptime_code)

    def _write_rate(self, path: str, route: WriteRoute, document: object, mono: int) -> None:
        elements = document if isinstance(document, list) else [document]
        keys: list[str] = []
        for element in elements:
            row = element if isinstance(element, dict) else {}
            name = {"INST": "instId", "TAG": "tag", "UID": ""}[route.scope]
            value = row.get(name, "") if name else ""
            keys.append(value if type(value) is str else "")
        span = route.window_s * NS_PER_S
        for value in keys:
            window = self._windows.setdefault((path, "POST", self.account.uid, value), deque())
            while window and mono - window[0] >= span:
                window.popleft()
            if len(window) >= route.limit:
                raise OkxRefusalError(50011)
            window.append(mono)

    def _single(
        self,
        path: str,
        document: object,
        now_ms: int,
        act: Callable[[dict[str, object], int], tuple[dict[str, object], bool]],
    ) -> tuple[list[dict[str, object]], bool]:
        """One-item writes: a business refusal answers per item (code 1 and the sCode), unless
        ERROR_FORM BY_STATUS and its DOC HTTP status is not 200 (then the top code decides)."""
        body = self._object(document)
        try:
            item, executed = act(body, now_ms)
        except OkxRefusalError as refusal:
            if self.switches.error_form == "BY_STATUS" and refusal.status != 200:
                raise
            return [self._failed_item(path, body, refusal, now_ms)], False
        return [item], executed

    @staticmethod
    def _failed_item(
        path: str, body: Mapping[str, object], refusal: OkxRefusalError, now_ms: int
    ) -> dict[str, object]:
        common: dict[str, object] = {"sCode": str(refusal.code), "sMsg": refusal.message}
        if path == WRITE_ORDER:  # DOC L10853-10861
            return common | {
                "clOrdId": _echo(body, "clOrdId"),
                "ordId": "",
                "subCode": refusal.sub,
                "tag": _echo(body, "tag"),
                "ts": str(now_ms),
            }
        if path == WRITE_CANCEL:  # DOC L11368-11373
            return common | {
                "clOrdId": _echo(body, "clOrdId"),
                "ordId": _echo(body, "ordId"),
                "ts": str(now_ms),
            }
        return common | {  # DOC L16860-16867, L16955-16961
            "algoClOrdId": _echo(body, "algoClOrdId"),
            "algoId": _echo(body, "algoId"),
            "clOrdId": "",
            "tag": _echo(body, "tag"),
        }

    @staticmethod
    def _envelope(path: str, rows: list[dict[str, object]], now_ms: int) -> bytes:
        """DOC L54101-54103: 0 every item succeeded, 1 every item failed, 2 some failed."""
        codes = [row["sCode"] for row in rows if "sCode" in row]
        top, message = "0", ""
        if codes and all(code != "0" for code in codes):
            top, message = "1", "Operation failed."
        elif any(code != "0" for code in codes):
            top, message = "2", "Bulk operation partially succeeded."
        body: dict[str, object] = {"code": top, "data": rows, "msg": message}
        if path in {WRITE_ORDER, WRITE_CANCEL}:  # DOC L10863-10864, L11376-11377
            body |= {"inTime": str(now_ms * 1000), "outTime": str(now_ms * 1000)}
        return json_bytes(body)

    # --- MV16 write side: parameters --------------------------------------------------------

    @staticmethod
    def _text(body: Mapping[str, object], name: str, *, required: bool = False) -> str | None:
        """A String parameter: absent or "" is None (50014 when required); any other JSON type
        is a parameter error (the DOC types every value but the Boolean flags as String)."""
        value = body.get(name)
        if value is None or value == "":
            if required:
                raise OkxRefusalError(50014, params=(name,))  # DOC L54133
            return None
        if type(value) is not str:
            raise OkxRefusalError(51000, params=(name,))
        return value

    def _need(self, body: Mapping[str, object], name: str) -> str:
        value = self._text(body, name, required=True)
        if value is None:  # pragma: no cover - _text raised
            raise OkxRefusalError(50014, params=(name,))
        return value

    @staticmethod
    def _flag(body: Mapping[str, object], name: str) -> bool:
        """DOC L10797, L16709: reduceOnly is a JSON Boolean (default false)."""
        value = body.get(name, False)
        if type(value) is not bool:
            raise OkxRefusalError(51000, params=(name,))
        return value

    @staticmethod
    def _client_id_ok(value: str) -> bool:
        """DOC L10777, L16678: up to 32 case-sensitive alphanumerics (FO-01)."""
        return _CLIENT_ID.fullmatch(value) is not None

    @staticmethod
    def _price(text: str, name: str) -> Fraction:
        if not _PLAIN.fullmatch(text) or Fraction(text) <= 0:
            raise OkxRefusalError(51000, params=(name,))
        return Fraction(text)

    @staticmethod
    def _contracts(record: Mapping[str, object], sz: Fraction) -> Fraction:
        """DOC L10979: a FUTURES/SWAP sz IS the number of contracts (FO-05: never coins)."""
        del record
        return sz

    def _size(self, record: Mapping[str, object], text: str) -> Fraction:
        """DOC L38067-38069: a multiple of lotSz (51121) and at least minSz (51020)."""
        if not _PLAIN.fullmatch(text):
            raise OkxRefusalError(51000, params=("sz",))
        contracts = self._contracts(record, Fraction(text))
        if (contracts / _rule(record, "lotSz")).denominator != 1:
            raise OkxRefusalError(51121)
        if contracts < _rule(record, "minSz") or contracts <= 0:
            raise OkxRefusalError(51020)
        return contracts

    def _instrument(self, inst_id: str) -> Mapping[str, object]:
        """A served SWAP record (LIVE where captured): unknown 51001, preopen 51021 (the LIVE
        DNA-USDT-SWAP record), any other non-live state 51022."""
        record = self._records.get(inst_id)
        if record is None:
            raise OkxRefusalError(51001)  # DOC L54297
        state = record.get("state")
        if state == "preopen":
            raise OkxRefusalError(51021)  # DOC L54391
        if state != "live":
            raise OkxRefusalError(51022)  # DOC L54393
        return record

    def _td_mode(self, value: str) -> None:
        """DOC L10773, L10911 (cross for SWAP); isolated per ISOLATED_SWAP."""
        if value == "isolated" and self.switches.isolated_swap:
            return
        if value != "cross":
            raise OkxRefusalError(51000, params=("tdMode",))

    def _pos_side(self, value: str | None) -> str:
        """DOC L10783, L10933, L10949: net mode takes none or net; long/short needs long|short."""
        if self.pos_mode == "net_mode":
            if value not in {None, "net"}:
                raise OkxRefusalError(51000, params=("posSide",))
            return "net"
        if value not in {"long", "short"}:
            raise OkxRefusalError(51000, params=("posSide",))
        return value

    def _attach(self, value: object) -> tuple[dict[str, str], ...]:
        if value is None:
            return ()
        if not isinstance(value, list) or not value:
            raise OkxRefusalError(51000, params=("attachAlgoOrds",))
        found: list[dict[str, str]] = []
        for item in value:
            if (
                not isinstance(item, dict)
                or not set(item) <= _ATTACH_KEYS
                or any(type(text) is not str for text in item.values())
                or not ({"slTriggerPx", "tpTriggerPx"} & set(item))
            ):
                raise OkxRefusalError(51000, params=("attachAlgoOrds",))
            client = item.get("attachAlgoClOrdId", "")
            if client and not self._client_id_ok(client):
                raise OkxRefusalError(51000, params=("attachAlgoClOrdId",))
            found.append({str(name): str(text) for name, text in item.items()})
        return tuple(found)

    # --- MV16 write side: place order (DOC L10711-11097) ------------------------------------

    def _order_spec(self, body: Mapping[str, object]) -> OrderSpec:
        inst_id = self._need(body, "instId")
        td_mode = self._need(body, "tdMode")
        side = self._need(body, "side")
        ord_type = self._need(body, "ordType")
        size = self._need(body, "sz")
        record = self._instrument(inst_id)
        self._td_mode(td_mode)
        if side not in _SIDES:
            raise OkxRefusalError(51000, params=("side",))
        if ord_type not in SWAP_ORDER_TYPES:
            raise OkxRefusalError(51000, params=("ordType",))
        client = self._text(body, "clOrdId") or ""
        if client and not self._client_id_ok(client):
            raise OkxRefusalError(51000, params=("clOrdId",))
        tag = self._text(body, "tag") or ""
        if tag and _TAG_TEXT.fullmatch(tag) is None:
            raise OkxRefusalError(51000, params=("tag",))
        pos_side = self._pos_side(self._text(body, "posSide"))
        sz = self._size(record, size)
        px = self._price(self._need(body, "px"), "px") if ord_type in _PRICED else None
        stp = self._text(body, "stpMode") or "cancel_maker"
        if stp not in _STP_MODES:
            raise OkxRefusalError(51000, params=("stpMode",))
        if stp == "cancel_both" and ord_type == "fok":
            raise OkxRefusalError(50016, params=("stpMode", "ordType"))  # DOC L11091
        reduce_only = self._flag(body, "reduceOnly")
        amend = self._text(body, "pxAmendType") or "0"
        if amend not in {"0", "1"}:
            raise OkxRefusalError(51000, params=("pxAmendType",))
        return OrderSpec(
            inst_id,
            td_mode,
            side,
            ord_type,
            sz,
            px,
            client,
            tag,
            reduce_only,
            pos_side,
            stp,
            amend_px=amend == "1",
            attach=self._attach(body.get("attachAlgoOrds")),
        )

    def _place(self, body: dict[str, object], now_ms: int) -> tuple[dict[str, object], bool]:
        order = self._admit(self._order_spec(body), now_ms)
        self._run_order(order, now_ms)
        item: dict[str, object] = {  # DOC L10853-10861: no order state in the answer
            "clOrdId": order.cl_ord_id,
            "ordId": order.ord_id,
            "sCode": "0",
            "sMsg": "",
            "subCode": "",
            "tag": order.tag,
            "ts": str(order.c_time_ms),
        }
        return item, True

    def _pending(self, inst_id: str) -> list[OkxOrder]:
        return [
            order
            for order in self.orders.values()
            if order.inst_id == inst_id and order.state in _OPEN_STATES
        ]

    def _reduce_only_applies(self) -> bool:
        """DOC L10797, L10991: reduceOnly applies to SWAP orders in NET mode only (FO-02)."""
        return self.pos_mode == "net_mode"

    def _held(self, inst_id: str, pos_side: str) -> Fraction:
        """The signed net position, or the (positive) long or short position."""
        if pos_side == "net":
            found = self.positions.get(inst_id)
        else:
            found = self.hedged.get((inst_id, pos_side))
        return Fraction(0) if found is None else found.pos

    def _check_reduce(self, spec: OrderSpec) -> None:
        """DOC L10983-10995: a reduce-only order never grows the position and is REJECTED, never
        trimmed, when it (with the pending reduce-only orders of its side AHEAD of it in
        price-time priority, DOC L10987) exceeds it."""
        delta = spec.sz if spec.side == "buy" else -spec.sz
        if spec.reduce_only and self._reduce_only_applies():
            held = self._held(spec.inst_id, "net")
            if held == 0:
                raise OkxRefusalError(51169)  # DOC L54709
            if held * delta > 0:
                raise OkxRefusalError(51170)  # DOC L54711
            self._within(spec, abs(held), lambda order: order.reduce_only)
            return
        if self.pos_mode != "long_short_mode":
            return
        if spec.reduce_only and self.switches.long_short_reduce_only == "REJECT_51205":
            raise OkxRefusalError(51205)  # DOC L54759
        if (spec.side == "sell") is not (spec.pos_side == "long"):
            return  # opening long or short: reduceOnly protects nothing here (DOC L10993)
        held = self._held(spec.inst_id, spec.pos_side)
        if held == 0:
            raise OkxRefusalError(51169)
        self._within(spec, held, lambda order: order.pos_side == spec.pos_side)

    def _within(self, spec: OrderSpec, held: Fraction, counts: Callable[[OkxOrder], bool]) -> None:
        """DOC L10987: the new size plus the pending same-side reduce-only (long/short: closing)
        orders whose price-time priority is HIGHER than the new order's cannot exceed ``held``."""
        ahead = sum(
            (
                order.sz - order.acc_fill_sz
                for order in self._pending(spec.inst_id)
                if order.side == spec.side and counts(order) and self._ahead(order, spec)
            ),
            Fraction(0),
        )
        if spec.sz + ahead > held:
            raise OkxRefusalError(self.switches.reduce_oversize_code)

    def _ahead(self, order: OkxOrder, spec: OrderSpec) -> bool:
        """Price-time priority (DOC L10987): a market order comes first, then the better price
        (higher for a buy, lower for a sell), then the earlier time; every pending order is
        earlier than ``spec``, so an equal priority counts it. The new order's price is the one
        it will carry (``_band``: the band edge for optimal_limit_ioc or pxAmendType 1)."""
        if order.ord_type == "market" or order.px is None:
            return True
        if spec.ord_type == "market":
            return False
        try:
            price = self._band(spec, self.market(spec.inst_id))
        except OkxRefusalError:  # refused 51006 later; its own px decides here
            price = spec.px
        if price is None:  # pragma: no cover - every non-market order type has a price
            return True
        return order.px >= price if spec.side == "buy" else order.px <= price

    def _band(self, spec: OrderSpec, market: OkxMarket) -> Fraction | None:
        """DOC L10803, L54333: a buy above buyLmt or a sell below sellLmt is 51006 (pxAmendType
        0, the default) or moved to the band edge (1); optimal_limit_ioc is at the edge."""
        if spec.ord_type == "optimal_limit_ioc":
            return market.edge(spec.side)
        if spec.px is None:
            return None
        outside = (spec.side == "buy" and spec.px > market.buy_lmt) or (
            spec.side == "sell" and spec.px < market.sell_lmt
        )
        if not outside:
            return spec.px
        if spec.amend_px:
            return market.edge(spec.side)
        limits = (exact_text(market.buy_lmt), exact_text(market.sell_lmt))
        raise OkxRefusalError(51006, params=limits)

    def _lever(self, inst_id: str, pos_side: str) -> int:
        return self.leverage.get((inst_id, pos_side), DEFAULT_LEVER)

    def _opening(self, spec: OrderSpec) -> Fraction:
        """The contracts of ``spec`` that open exposure (they need margin; DOC L10713)."""
        if spec.reduce_only and self._reduce_only_applies():
            return Fraction(0)
        if spec.pos_side != "net":
            closes = (spec.side == "sell") is (spec.pos_side == "long")
            return Fraction(0) if closes else spec.sz
        held = self._held(spec.inst_id, "net")
        delta = spec.sz if spec.side == "buy" else -spec.sz
        closing = min(abs(held), spec.sz) if held * delta < 0 else Fraction(0)
        return spec.sz - closing

    def _usdt(self) -> OkxBalance:
        found = self.balances.get("USDT")
        if found is None:
            found = OkxBalance("USDT", Fraction(0), Fraction(0))
            self.balances["USDT"] = found
        return found

    def _adjust(self, *, avail: Fraction = Fraction(0), cash: Fraction = Fraction(0)) -> None:
        if avail or cash:
            balance = self._usdt()
            balance.avail_bal += avail
            balance.cash_bal += cash
            balance.u_time_ms = self.now()[0]

    def _admit(self, spec: OrderSpec, now_ms: int) -> OkxOrder:
        """The business checks, then the order exists (state live, pushed on orders)."""
        if spec.cl_ord_id and any(
            order.cl_ord_id == spec.cl_ord_id for order in self._pending_all()
        ):
            raise OkxRefusalError(51016)  # DOC L10929, L54381
        market = self.market(spec.inst_id)
        self._check_reduce(spec)
        px = self._band(spec, market)
        record = self._records[spec.inst_id]
        lever = self._lever(spec.inst_id, spec.pos_side)
        margin = money(self._opening(spec) * _rule(record, "ctVal") * market.mark / lever)
        available = self.balances["USDT"].avail_bal if "USDT" in self.balances else Fraction(0)
        if margin > available:
            raise OkxRefusalError(51008, params=("USDT",), sub="1001")  # DOC L54339
        held = self.positions.get(spec.inst_id) if spec.pos_side == "net" else None
        if held is not None and held.mgn_mode != spec.td_mode:
            raise ValueError("one net position per instrument and margin mode is not modelled")
        order = OkxOrder(
            self._next_id(),
            spec.cl_ord_id,
            spec.inst_id,
            spec.side,
            spec.ord_type,
            spec.sz,
            px,
            "live",
            reduce_only=spec.reduce_only,
            c_time_ms=now_ms,
            u_time_ms=now_ms,
            td_mode=spec.td_mode,
            tag=spec.tag,
            stp_mode=spec.stp_mode,
            pos_side=spec.pos_side,
            lever=str(lever),
            algo_id=spec.algo_id,
            algo_cl_ord_id=spec.algo_cl_ord_id,
            attach=[dict(item) for item in spec.attach],
            frozen=margin,
        )
        self._adjust(avail=-margin)
        self.orders[order.ord_id] = order
        self._push_order(order, None)
        return order

    def _pending_all(self) -> list[OkxOrder]:
        return [order for order in self.orders.values() if order.state in _OPEN_STATES]

    def _run_order(self, order: OkxOrder, now_ms: int, script: str | None = None) -> None:
        """Match the scripted taker liquidity (DOC L10955-10965), then the unfilled rest; the
        liquidity is scripted under the clOrdId (an algo child: its algo's algoClOrdId)."""
        client = order.cl_ord_id if script is None else script
        fills = self.scripted.pop(client, []) if client else []
        market = self.market(order.inst_id)
        bound = order.px if order.px is not None else market.edge(order.side)
        for row in fills:
            if (order.side == "buy" and row.px > bound) or (
                order.side == "sell" and row.px < bound
            ):
                raise ValueError("a scripted fill crosses the order's price bound")
        total = sum((row.sz for row in fills), Fraction(0))
        if total > order.sz:
            raise ValueError("scripted fills exceed the order size")
        if order.ord_type == "post_only" and fills:
            self._cancel(order, now_ms)  # DOC L10959: it would have executed
            return
        if order.ord_type == "fok" and total < order.sz:
            self._cancel(order, now_ms)  # DOC L10961: never partially filled
            return
        for row in fills:
            self._fill(order, row.sz, row.px, row.fee, "T", now_ms)
        if order.state not in _OPEN_STATES:
            return
        if order.ord_type in _IMMEDIATE:
            self._cancel(order, now_ms)  # DOC L10963, L10965
        elif order.ord_type == "market":
            if self.switches.market_rest_at_band:
                order.px = market.edge(order.side)  # DOC L10957 (MARKET_REST_AT_BAND)
                self._push_order(order, None)
            else:
                self._cancel(order, now_ms)

    def _cancel(self, order: OkxOrder, now_ms: int) -> None:
        """The order is canceled: its frozen margin is released; attached TP/SL orders are
        discarded when nothing filled (DOC L11043) and, after a partial fill, generated only
        under PARTIAL_CANCEL_ATTACH=True (UNVERIFIED; the default follows DOC L10817 "filled
        completely")."""
        order.state = "canceled"
        order.u_time_ms = now_ms
        order.canceled_ms = now_ms
        self._adjust(avail=order.frozen)
        order.frozen = Fraction(0)
        if order.acc_fill_sz > 0 and self.switches.partial_cancel_attach:
            self._activate_attached(order, now_ms)
        self._push_order(order, None)

    def _fill(
        self,
        order: OkxOrder,
        sz: Fraction,
        px: Fraction,
        fee: Fraction,
        exec_type: str,
        now_ms: int,
    ) -> OkxFill:
        record = self._records[order.inst_id]
        remaining = order.sz - order.acc_fill_sz
        released = money(order.frozen * sz / remaining)
        order.frozen -= released
        self._adjust(avail=released)
        pnl = self._position_fill(order, sz, px, _rule(record, "ctVal"), now_ms)
        self._adjust(avail=fee, cash=fee)
        before = order.acc_fill_sz
        order.avg_px = (
            px if order.avg_px is None else money((order.avg_px * before + px * sz) / (before + sz))
        )
        order.acc_fill_sz = before + sz
        order.fee = fee if order.fee is None else order.fee + fee
        order.pnl = pnl if order.pnl is None else order.pnl + pnl
        order.state = "filled" if order.acc_fill_sz == order.sz else "partially_filled"
        order.u_time_ms = now_ms
        fill = OkxFill(
            self._next_id(),
            self._next_id(),
            order.ord_id,
            order.cl_ord_id,
            order.inst_id,
            order.side,
            sz,
            px,
            fee,
            "USDT",
            pnl,
            now_ms,
            now_ms + 1,  # DOC L13087: ts (record generated) differs from fillTime
            exec_type,
        )
        self.fills.append(fill)
        order.last_fill = fill
        self._push_order(order, fill)
        if order.state == "filled":
            self._activate_attached(order, now_ms)
        return fill

    def _position_fill(
        self, order: OkxOrder, sz: Fraction, px: Fraction, ct_val: Fraction, now_ms: int
    ) -> Fraction:
        """Net mode: signed contracts; long/short: the positive size of that side. Realized
        PnL = closed contracts x ctVal x the price move from the EXACT entry price (DOC L10979
        notional, linear); only the wire text is rounded (``_shown``)."""
        sign = -1 if order.pos_side == "short" else 1
        current = self._position(order.inst_id, order.pos_side)
        exposure = Fraction(0) if current is None else current.pos * sign
        delta = sz if order.side == "buy" else -sz
        closing = min(abs(exposure), sz) if exposure * delta < 0 else Fraction(0)
        opening = sz - closing
        realized = Fraction(0)
        lever = int(order.lever) if order.lever else DEFAULT_LEVER
        margin = Fraction(0) if current is None or current.margin is None else current.margin
        if current is not None and closing:
            entry = current.avg_px if current.avg_px is not None else px
            realized = closing * ct_val * (px - entry) * (1 if exposure > 0 else -1)
            freed = money(margin * closing / abs(exposure))
            margin -= freed
            self._adjust(avail=freed + realized, cash=realized)
        new = exposure + delta
        if opening:
            added = money(opening * ct_val * px / lever)
            margin += added
            self._adjust(avail=-added)
        pos_id = self._position_id(order.inst_id, order.pos_side)
        market = self.market(order.inst_id)
        if new == 0:
            gone = OkxPosition(
                order.inst_id,
                Fraction(0),
                None,
                market.mark,
                lever,
                "isolated" if order.td_mode == "isolated" else "cross",
                u_time_ms=now_ms,
                pos_side=order.pos_side,
                realized_pnl=realized
                + (Fraction(0) if current is None else current.realized_pnl or Fraction(0)),
                margin=Fraction(0),
            )
            self._store_position(order.inst_id, order.pos_side, None)
            self._push_position(gone, pos_id, now_ms)
            return realized
        if current is None or exposure == 0 or exposure * new < 0:
            entry_px = px
        elif closing:
            entry_px = current.avg_px if current.avg_px is not None else px
        else:  # the exact average (displayed rounded, ``_shown``): PnL never loses a digit
            base = current.avg_px if current.avg_px is not None else px
            entry_px = (abs(exposure) * base + sz * px) / abs(new)
        realized_total = realized + (
            Fraction(0) if current is None else current.realized_pnl or Fraction(0)
        )
        position = OkxPosition(
            order.inst_id,
            new * sign,
            entry_px,
            market.mark,
            lever,
            "isolated" if order.td_mode == "isolated" else "cross",
            upl=new * ct_val * (market.mark - entry_px),
            u_time_ms=now_ms,
            pos_side=order.pos_side,
            realized_pnl=realized_total,
            margin=margin,
        )
        self._store_position(order.inst_id, order.pos_side, position)
        self._push_position(position, self._position_id(order.inst_id, order.pos_side), now_ms)
        return realized

    def _position(self, inst_id: str, pos_side: str) -> OkxPosition | None:
        if pos_side == "net":
            return self.positions.get(inst_id)
        return self.hedged.get((inst_id, pos_side))

    def _store_position(self, inst_id: str, pos_side: str, position: OkxPosition | None) -> None:
        if pos_side == "net":
            if position is None:
                self.positions.pop(inst_id, None)
            else:
                self.positions[inst_id] = position
        elif position is None:
            self.hedged.pop((inst_id, pos_side), None)
        else:
            self.hedged[inst_id, pos_side] = position

    def _position_id(self, inst_id: str, pos_side: str) -> str:
        """The posId of the positions read (net: 900000 + the sorted index; long/short:
        950000 + it); a position about to close keeps the id it was read with."""
        if pos_side == "net":
            keys = sorted({*self.positions, inst_id})
            return str(900_000 + keys.index(inst_id))
        pairs = sorted({*self.hedged, (inst_id, pos_side)})
        return str(950_000 + pairs.index((inst_id, pos_side)))

    def _reprice(self, inst_id: str) -> None:
        market = self.market(inst_id)
        record = self._records.get(inst_id)
        for position in [self.positions.get(inst_id)] + [
            row for (name, _), row in self.hedged.items() if name == inst_id
        ]:
            if position is None or record is None:
                continue
            position.mark_px = market.mark
            if position.avg_px is not None:
                sign = -1 if position.pos_side == "short" else 1
                move = market.mark - position.avg_px
                position.upl = position.pos * sign * _rule(record, "ctVal") * move
        self._run_algos(inst_id, self.now()[0])

    # --- MV16 write side: cancel order (DOC L11314-11404) ----------------------------------

    def _cancel_request(
        self, body: dict[str, object], now_ms: int
    ) -> tuple[dict[str, object], bool]:
        inst_id = self._need(body, "instId")
        ord_id, client = self._text(body, "ordId"), self._text(body, "clOrdId")
        if ord_id is None and client is None:
            raise OkxRefusalError(50015, params=("ordId", "clOrdId"))  # DOC L54135
        pending = [
            order
            for order in self._pending(inst_id)
            if (order.ord_id == ord_id if ord_id is not None else order.cl_ord_id == client)
        ]
        if not pending:
            raise OkxRefusalError(51400)  # DOC L55009
        order = max(pending, key=lambda row: int(row.ord_id))
        self._cancel(order, now_ms)
        item: dict[str, object] = {  # DOC L11368-11373; sCode 0 is acceptance (DOC L11404)
            "clOrdId": order.cl_ord_id,
            "ordId": order.ord_id,
            "sCode": "0",
            "sMsg": "",
            "ts": str(now_ms),
        }
        return item, True

    # --- MV16 write side: algo orders (DOC L16527-16889) -----------------------------------

    def _place_algo(self, body: dict[str, object], now_ms: int) -> tuple[dict[str, object], bool]:
        inst_id = self._need(body, "instId")
        td_mode = self._need(body, "tdMode")
        side = self._need(body, "side")
        ord_type = self._need(body, "ordType")
        record = self._instrument(inst_id)
        self._td_mode(td_mode)
        if side not in _SIDES:
            raise OkxRefusalError(51000, params=("side",))
        if ord_type not in _WRITE_ALGO_TYPES:
            raise OkxRefusalError(51000, params=("ordType",))
        client = self._text(body, "algoClOrdId") or ""
        if client and not self._client_id_ok(client):
            raise OkxRefusalError(51000, params=("algoClOrdId",))
        ever = self.switches.algo_client_scope == "EVER"
        if client and any(
            algo.algo_cl_ord_id == client and (ever or algo.state in _ALGO_PENDING)
            for algo in self.algos.values()
        ):
            raise OkxRefusalError(51065)  # DOC L54533 (ALGO_CLIENT_SCOPE, UNVERIFIED)
        tag = self._text(body, "tag") or ""
        if tag and _TAG_TEXT.fullmatch(tag) is None:
            raise OkxRefusalError(51000, params=("tag",))
        pos_side = self._pos_side(self._text(body, "posSide"))
        reduce_only = self._flag(body, "reduceOnly")
        sz, fraction = self._algo_size(body, record, inst_id, pos_side, reduce_only)
        if ord_type == "trigger" and (
            self.pos_mode == "net_mode" and not self.switches.trigger_in_net_mode
        ):
            raise OkxRefusalError(51298)  # DOC L54881 (TRIGGER_IN_NET_MODE)
        market = self.market(inst_id)
        algo = OkxAlgo(
            self._next_id(),
            client,
            inst_id,
            ord_type,
            side,
            sz,
            "live",
            close_fraction=fraction,
            reduce_only=reduce_only,
            c_time_ms=now_ms,
            u_time_ms=now_ms,
            td_mode=td_mode,
            tag=tag,
            pos_side=pos_side,
            placed_position=abs(self._held(inst_id, pos_side)) if fraction else None,
        )
        if ord_type in {"conditional", "oco"}:
            self._legs(algo, body, market)
        elif ord_type == "trigger":
            self._trigger_leg(algo, body, market)
        else:
            self._trailing(algo, body, market)
        self.algos[algo.algo_id] = algo
        self._push_algo(algo)
        item: dict[str, object] = {  # DOC L16860-16867
            "algoClOrdId": client,
            "algoId": algo.algo_id,
            "clOrdId": "",
            "sCode": "0",
            "sMsg": "",
            "tag": tag,
        }
        return item, True

    def _algo_size(
        self,
        body: Mapping[str, object],
        record: Mapping[str, object],
        inst_id: str,
        pos_side: str,
        reduce_only: bool,
    ) -> tuple[Fraction, str]:
        """DOC L16672: sz or closeFraction; DOC L16680: closeFraction is only 1, needs
        reduceOnly true when posSide is net (51328), one per position (51088)."""
        size, fraction = self._text(body, "sz"), self._text(body, "closeFraction")
        if size is None and fraction is None:
            raise OkxRefusalError(50015, params=("sz", "closeFraction"))  # DOC L54135
        if size is not None and fraction is not None:
            raise OkxRefusalError(51000, params=("closeFraction",))
        if size is not None:
            return self._size(record, size), ""
        if fraction != "1":
            raise OkxRefusalError(51000, params=("closeFraction",))
        if pos_side == "net" and not reduce_only:
            raise OkxRefusalError(51328)  # DOC L54915
        if any(
            algo.close_fraction == "1"
            and algo.inst_id == inst_id
            and algo.pos_side == pos_side
            and algo.state in _ALGO_PENDING
            for algo in self.algos.values()
        ):
            raise OkxRefusalError(51088)  # DOC L54583
        return Fraction(0), "1"

    def _legs(self, algo: OkxAlgo, body: Mapping[str, object], market: OkxMarket) -> None:
        """DOC L16691-16713: the TP and SL legs; an oco has both (DOC L16670)."""
        stop, profit = self._text(body, "slTriggerPx"), self._text(body, "tpTriggerPx")
        if stop is None and profit is None:
            raise OkxRefusalError(51000, params=("slTriggerPx",))
        if algo.ord_type == "oco" and (stop is None or profit is None):
            raise OkxRefusalError(
                51000, params=("tpTriggerPx" if profit is None else "slTriggerPx",)
            )
        for leg, trigger in (("sl", stop), ("tp", profit)):
            if trigger is None:
                continue
            price = self._price(trigger, leg + "TriggerPx")
            ord_px = self._need(body, leg + "OrdPx")
            if ord_px != MARKET_PRICE:
                self._price(ord_px, leg + "OrdPx")
            kind = self._text(body, leg + "TriggerPxType") or "last"
            if kind not in _TRIGGER_TYPES:
                raise OkxRefusalError(51000, params=(leg + "TriggerPxType",))
            self._direction(algo.side, leg, price, market, kind)
            if leg == "sl":
                algo.sl_trigger_px, algo.sl_ord_px, algo.sl_trigger_px_type = price, ord_px, kind
            else:
                algo.tp_trigger_px, algo.tp_ord_px, algo.tp_trigger_px_type = price, ord_px, kind

    def _direction(
        self, side: str, leg: str, trigger: Fraction, market: OkxMarket, kind: str
    ) -> None:
        """DOC L54843-54849: a TP or SL trigger on the wrong side of the price is refused."""
        current = market.last if self.switches.trigger_check_price == "LAST" else market.feed(kind)
        if leg == "sl":
            if side == "sell" and trigger > current:
                raise OkxRefusalError(51280)
            if side == "buy" and trigger < current:
                raise OkxRefusalError(51278)
        elif side == "sell" and trigger < current:
            raise OkxRefusalError(51279)
        elif side == "buy" and trigger > current:
            raise OkxRefusalError(51277)

    def _trigger_leg(self, algo: OkxAlgo, body: Mapping[str, object], market: OkxMarket) -> None:
        """DOC L16733-16760: triggerPx, orderPx (-1 market) and triggerPxType (default last)."""
        trigger = self._price(self._need(body, "triggerPx"), "triggerPx")
        ord_px = self._need(body, "orderPx")
        if ord_px != MARKET_PRICE:
            self._price(ord_px, "orderPx")
        kind = self._text(body, "triggerPxType") or "last"
        if kind not in _TRIGGER_TYPES:
            raise OkxRefusalError(51000, params=("triggerPxType",))
        algo.trigger_px, algo.ord_px, algo.trigger_px_type = trigger, ord_px, kind
        algo.above = market.feed(kind) > trigger

    def _trailing(self, algo: OkxAlgo, body: Mapping[str, object], market: OkxMarket) -> None:
        """DOC L16788-16808: callbackRatio OR callbackSpread, and an optional activePx."""
        ratio, spread = self._text(body, "callbackRatio"), self._text(body, "callbackSpread")
        if ratio is not None and spread is not None:
            raise OkxRefusalError(51000, params=("callbackSpread",))
        if ratio is None and spread is None:
            raise OkxRefusalError(50015, params=("callbackRatio", "callbackSpread"))
        if ratio is not None:
            if self._price(ratio, "callbackRatio") >= 1:
                raise OkxRefusalError(51000, params=("callbackRatio",))
            algo.callback_ratio = ratio
        if spread is not None:
            self._price(spread, "callbackSpread")
            algo.callback_spread = spread
        active = self._text(body, "activePx")
        if active is not None:
            algo.active_px = self._price(active, "activePx")
            algo.activated = False
        else:
            algo.extreme = self._tracked(market)
            algo.move_trigger_px = self._trail_price(algo)

    def _tracked(self, market: OkxMarket) -> Fraction:
        """The price a move_order_stop tracks: DOC L16790 "the market price", read per
        TRAILING_PRICE (UNVERIFIED, default LAST)."""
        return market.feed(self.switches.trailing_price.lower())

    @staticmethod
    def _trail_price(algo: OkxAlgo) -> Fraction:
        """DOC L16792-16794: a sell trails the highest price down, a buy the lowest up."""
        if algo.extreme is None:  # pragma: no cover - set when activated
            raise ValueError("trailing extreme required")
        if algo.callback_ratio:
            ratio = Fraction(algo.callback_ratio)
            return algo.extreme * (1 - ratio if algo.side == "sell" else 1 + ratio)
        spread = Fraction(algo.callback_spread)
        return algo.extreme - spread if algo.side == "sell" else algo.extreme + spread

    def _run_algos(self, inst_id: str, now_ms: int) -> None:
        if inst_id not in self.markets:
            return
        market = self.markets[inst_id]
        for algo in sorted(self.algos.values(), key=lambda row: int(row.algo_id)):
            if algo.inst_id != inst_id or algo.state not in _ALGO_PENDING:
                continue
            leg = self._fired(algo, market)
            if leg is not None:
                self._trigger(algo, leg, market, now_ms)

    @staticmethod
    def _legs_armed(algo: OkxAlgo) -> list[str]:
        """DOC L16713: a NET conditional with both legs runs only the stop-loss."""
        legs = ["sl"] if algo.sl_trigger_px is not None else []
        if algo.tp_trigger_px is not None and (
            algo.ord_type == "oco" or algo.sl_trigger_px is None or algo.pos_side != "net"
        ):
            legs.append("tp")
        return legs

    def _fired(self, algo: OkxAlgo, market: OkxMarket) -> str | None:
        if algo.ord_type in {"conditional", "oco"}:
            for leg in self._legs_armed(algo):
                if leg == "sl":
                    trigger, kind = algo.sl_trigger_px, algo.sl_trigger_px_type
                else:
                    trigger, kind = algo.tp_trigger_px, algo.tp_trigger_px_type
                if trigger is None:  # pragma: no cover - armed legs have a trigger
                    continue
                price = market.feed(kind)
                falls = (leg == "sl") is (algo.side == "sell")
                if (price <= trigger) if falls else (price >= trigger):
                    return leg
            return None
        if algo.ord_type == "trigger":
            trigger = algo.trigger_px
            if trigger is None:  # pragma: no cover - placed with one
                return None
            price = market.feed(algo.trigger_px_type)
            return "trigger" if ((price <= trigger) if algo.above else (price >= trigger)) else None
        return self._trail_fired(algo, self._tracked(market))

    def _trail_fired(self, algo: OkxAlgo, last: Fraction) -> str | None:
        """The trailing order follows ``last``, the TRAILING_PRICE feed (``_tracked``)."""
        sell = algo.side == "sell"
        if not algo.activated:
            active = algo.active_px
            if active is None or not ((last >= active) if sell else (last <= active)):
                return None
            algo.activated, algo.extreme = True, last
        extreme = algo.extreme if algo.extreme is not None else last
        algo.extreme = max(extreme, last) if sell else min(extreme, last)
        algo.move_trigger_px = self._trail_price(algo)
        trigger = algo.move_trigger_px
        return "trail" if ((last <= trigger) if sell else (last >= trigger)) else None

    def _take_algo_reject(self) -> Fault | None:
        for index, fault in enumerate(self.faults.pending):
            if fault.kind is FaultKind.ALGO_REJECT:
                return self.faults.pending.pop(index)
        return None

    def _trigger(self, algo: OkxAlgo, leg: str, market: OkxMarket, now_ms: int) -> None:
        """The algo places its child order (DOC L16686, L16735, L16790); a child the engine
        refuses leaves the algo order_failed with that failCode (DOC L17299). How a market
        child fills is TRIGGER_CHILD_FILL (UNVERIFIED); a limit child rests."""
        algo.trigger_time_ms, algo.u_time_ms = now_ms, now_ms
        fault = self._take_algo_reject()
        if fault is not None:
            algo.state, algo.fail_code = "order_failed", str(fault.value or 51008)
            self._push_algo(algo)
            return
        size = algo.sz
        if algo.close_fraction == "1":
            held = abs(self._held(algo.inst_id, algo.pos_side))
            limit = algo.placed_position if algo.placed_position is not None else held
            size = held if self.switches.closefraction_rule == "AT_TRIGGER" else min(held, limit)
        ord_px = {"sl": algo.sl_ord_px, "tp": algo.tp_ord_px, "trigger": algo.ord_px}.get(
            leg, MARKET_PRICE
        )
        priced = ord_px != MARKET_PRICE
        try:
            child = self._admit_child(
                OrderSpec(
                    algo.inst_id,
                    algo.td_mode,
                    algo.side,
                    "limit" if priced else "market",
                    size,
                    Fraction(ord_px) if priced else None,
                    "",
                    algo.tag,
                    algo.reduce_only,
                    algo.pos_side,
                    "cancel_maker",
                    algo_id=algo.algo_id,
                    algo_cl_ord_id=algo.algo_cl_ord_id,
                ),
                now_ms,
            )
        except OkxRefusalError as refusal:
            algo.state, algo.fail_code = "order_failed", str(refusal.code)
            self._push_algo(algo)
            return
        algo.state, algo.ord_id, algo.actual_sz = "effective", child.ord_id, size
        algo.actual_side = leg if leg in {"sl", "tp"} else ""
        if priced:
            algo.actual_px = child.px
        elif self.switches.trigger_child_fill == "SCRIPTED":
            self._run_order(child, now_ms, script=algo.algo_cl_ord_id)
            algo.actual_px = child.avg_px
        else:  # TRIGGER_CHILD_FILL=FULL_AT_LAST (UNVERIFIED): last price in the band, no fee
            price = min(max(market.last, market.sell_lmt), market.buy_lmt)
            self._fill(child, child.sz, price, Fraction(0), "T", now_ms)
            algo.actual_px = price
        self._push_algo(algo)

    def _admit_child(self, spec: OrderSpec, now_ms: int) -> OkxOrder:
        """A closeFraction algo finding no position has nothing to close (51169)."""
        if spec.sz <= 0:
            raise OkxRefusalError(51169)
        return self._admit(spec, now_ms)

    def _activate_attached(self, order: OkxOrder, now_ms: int) -> None:
        """DOC L11043-11045, L10817: attached TP/SL become live algo orders only once the
        parent filled; the attachAlgoClOrdId becomes their algoClOrdId. Their ordType is
        ATTACHED_ALGO_TYPE (UNVERIFIED; the DOC names none)."""
        attach, order.attach = order.attach, []
        for item in attach:
            both = "slTriggerPx" in item and "tpTriggerPx" in item
            oco = both and self.switches.attached_algo_type == "OCO_WHEN_BOTH"
            algo = OkxAlgo(
                self._next_id(),
                item.get("attachAlgoClOrdId", ""),
                order.inst_id,
                "oco" if oco else "conditional",
                "sell" if order.side == "buy" else "buy",
                order.acc_fill_sz or order.sz,
                "live",
                reduce_only=True,
                c_time_ms=now_ms,
                u_time_ms=now_ms,
                td_mode=order.td_mode,
                tag=order.tag,
                pos_side=order.pos_side,
            )
            for leg in ("sl", "tp"):
                trigger = item.get(leg + "TriggerPx")
                if trigger is None:
                    continue
                kind = item.get(leg + "TriggerPxType", "last")
                ord_px = item.get(leg + "OrdPx", MARKET_PRICE)
                if leg == "sl":
                    algo.sl_trigger_px, algo.sl_ord_px = Fraction(trigger), ord_px
                    algo.sl_trigger_px_type = kind
                else:
                    algo.tp_trigger_px, algo.tp_ord_px = Fraction(trigger), ord_px
                    algo.tp_trigger_px_type = kind
            self.algos[algo.algo_id] = algo
            self._push_algo(algo)

    # --- MV16 write side: cancel algos (DOC L16891-16981) ----------------------------------

    def _cancel_algos(self, document: object, now_ms: int) -> tuple[list[dict[str, object]], bool]:
        """DOC L16893: an array of at most 10; each item answers its own sCode (code 2 when
        some failed, DOC L54103)."""
        if not isinstance(document, list) or not document:
            raise OkxRefusalError(51000, params=("body",))
        if len(document) > CANCEL_ALGOS_MAX:
            raise OkxRefusalError(51406, params=(str(CANCEL_ALGOS_MAX),))
        items: list[dict[str, object]] = []
        executed = False
        for element in document:
            body = element if isinstance(element, dict) else {}
            try:
                items.append(self._cancel_one_algo(element, now_ms))
                executed = True
            except OkxRefusalError as refusal:
                items.append(self._failed_item(WRITE_CANCEL_ALGOS, body, refusal, now_ms))
        return items, executed

    def _cancel_one_algo(self, element: object, now_ms: int) -> dict[str, object]:
        body = self._object(element)
        inst_id = self._need(body, "instId")
        algo_id, client = self._text(body, "algoId"), self._text(body, "algoClOrdId")
        if algo_id is None and client is None:
            raise OkxRefusalError(50015, params=("algoId", "algoClOrdId"))
        found = [
            algo
            for algo in self.algos.values()
            if algo.inst_id == inst_id
            and algo.state in _ALGO_PENDING
            and (algo.algo_id == algo_id if algo_id is not None else algo.algo_cl_ord_id == client)
        ]
        if not found:
            raise OkxRefusalError(self.switches.algo_absent_code)
        algo = max(found, key=lambda row: int(row.algo_id))
        if algo.ord_type == "move_order_stop" and not self.switches.cancel_algos_trailing:
            raise OkxRefusalError(51000, params=("algoId",))
        algo.state, algo.u_time_ms = "canceled", now_ms
        self._push_algo(algo)
        return {
            "algoClOrdId": algo.algo_cl_ord_id,
            "algoId": algo.algo_id,
            "clOrdId": "",
            "sCode": "0",
            "sMsg": "",
            "tag": algo.tag,
        }

    # --- MV16 write side: set leverage (DOC L4618-4821) and Cancel All After (L14185-14258) --

    def _set_leverage(
        self, body: dict[str, object], now_ms: int
    ) -> tuple[list[dict[str, object]], bool]:
        """Every refusal answers at the top level (the answer has no sCode, DOC L4794-4817)."""
        del now_ms
        lever_text = self._need(body, "lever")
        mode = self._need(body, "mgnMode")
        inst_id = self._need(body, "instId")
        record = self._instrument(inst_id)
        if mode not in {"isolated", "cross"} or (
            mode == "isolated" and not self.switches.isolated_swap
        ):
            raise OkxRefusalError(51000, params=("mgnMode",))
        if not lever_text.isascii() or not lever_text.isdigit() or int(lever_text) < 1:
            raise OkxRefusalError(51000, params=("lever",))
        if int(lever_text) > int(str(record["lever"])):
            raise OkxRefusalError(59102)  # DOC L2822 (max leverage), L55761
        pos_side = self._text(body, "posSide")
        if self.pos_mode == "long_short_mode" and mode == "isolated":
            if pos_side not in {"long", "short"}:
                raise OkxRefusalError(51000, params=("posSide",))  # DOC L4790
            sides: tuple[str, ...] = (pos_side,)
        else:
            if pos_side not in {None, "net"}:
                raise OkxRefusalError(51000, params=("posSide",))
            sides = ("net", "long", "short")
        for name in sides:
            self.leverage[inst_id, name] = int(lever_text)
            position = self._position(inst_id, name)
            if position is not None:
                position.lever = int(lever_text)
        row: dict[str, object] = {
            "instId": inst_id,
            "lever": lever_text,
            "mgnMode": mode,
            "posSide": pos_side or "net",
        }
        return [row], True

    def _cancel_all_after(
        self, body: dict[str, object], now_ms: int
    ) -> tuple[list[dict[str, object]], bool]:
        """DOC L14226-14252: timeOut 0 (off) or 10-120 s; times in seconds (DOC L14237)."""
        raw = self._need(body, "timeOut")
        tag = self._text(body, "tag") or ""
        if tag and _TAG_TEXT.fullmatch(tag) is None:
            raise OkxRefusalError(51000, params=("tag",))
        if not raw.isascii() or not raw.isdigit():
            raise OkxRefusalError(51000, params=("timeOut",))
        seconds = int(raw)
        low, high = CAA_SECONDS
        if seconds != 0 and not low <= seconds <= high:
            raise OkxRefusalError(51000, params=("timeOut",))
        if seconds == 0:
            self.caa.pop(tag, None)
            trigger = "0"
        else:
            self.caa[tag] = now_ms + seconds * 1000
            trigger = str(self.caa[tag] // 1000)
        return [{"tag": tag, "triggerTime": trigger, "ts": str(now_ms // 1000)}], True

    def _expire_caa(self, now_ms: int) -> None:
        """DOC L14187, L14256: a due countdown cancels the pending orders (of its tag, or all
        for the account level); algo orders only with CAA_CANCELS_ALGOS."""
        for tag, due in sorted(self.caa.items()):
            if now_ms < due:
                continue
            del self.caa[tag]
            for order in sorted(self._pending_all(), key=lambda row: int(row.ord_id)):
                if not tag or order.tag == tag:
                    self._cancel(order, due)
            if not self.switches.caa_cancels_algos:
                continue
            for algo in sorted(self.algos.values(), key=lambda row: int(row.algo_id)):
                if algo.state in _ALGO_PENDING and (not tag or algo.tag == tag):
                    algo.state, algo.u_time_ms = "canceled", due
                    self._push_algo(algo)

    # --- MV16 private channels (orders, positions; orders-algo on business) -----------------

    def _subscribers(
        self, channel: str, inst_id: str
    ) -> list[tuple["OkxWsSession", dict[str, str]]]:
        route = "business" if channel in BUSINESS_PRIVATE else "private"
        family = inst_id.removesuffix("-SWAP")
        found: list[tuple[OkxWsSession, dict[str, str]]] = []
        for session in self.sessions:
            if session.closed or session.route != route or session.logged_in is None:
                continue
            found.extend(
                (session, arg)
                for arg in session.subscriptions
                if arg.get("channel") == channel
                and arg.get("instType", "") in {"SWAP", "ANY"}
                and arg.get("instId", inst_id) == inst_id
                and arg.get("instFamily", family) == family
            )
        return found

    def _push(
        self,
        channel: str,
        inst_id: str,
        data: list[dict[str, object]],
        extra: Mapping[str, object] | None = None,
    ) -> None:
        for session, arg in self._subscribers(channel, inst_id):
            frame: dict[str, object] = {"arg": arg | {"uid": self.account.uid}, "data": data}
            frame.update(extra or {})
            session.deliver(json_bytes(frame).decode("utf-8"))

    def _push_order(self, order: OkxOrder, fill: OkxFill | None) -> None:
        """DOC L14468: every new order and every update; never a snapshot."""
        self._push("orders", order.inst_id, [order.push_row(fill)])

    def _push_algo(self, algo: OkxAlgo) -> None:
        """DOC L17944-17948: orders-algo on the business URL; never a snapshot."""
        self._push("orders-algo", algo.inst_id, [algo.push_row()])

    @staticmethod
    def _position_push_row(position: OkxPosition, pos_id: str) -> dict[str, object]:
        row = position.row(pos_id)
        row.update(dict.fromkeys(POSITION_PUSH_EXTRA, str(position.u_time_ms)))
        return row

    def _push_position(self, position: OkxPosition, pos_id: str, now_ms: int) -> None:
        """DOC L9447, L9923-9927: an event_update carries the changed position only."""
        del now_ms
        row = self._position_push_row(position, pos_id)
        self._push("positions", position.inst_id, [row], {"eventType": "event_update"})

    def position_snapshot(self, session: "OkxWsSession", arg: dict[str, str]) -> None:
        """DOC L9447, L9642-9644, L10087: the initial snapshot of the non-zero positions."""
        rows: list[dict[str, object]] = []
        for index, (inst_id, position) in enumerate(sorted(self.positions.items())):
            if position.pos != 0 and arg.get("instId", inst_id) == inst_id:
                rows.append(self._position_push_row(position, str(900_000 + index)))
        for index, (pair, position) in enumerate(sorted(self.hedged.items())):
            if position.pos != 0 and arg.get("instId", pair[0]) == pair[0]:
                rows.append(self._position_push_row(position, str(950_000 + index)))
        frame: dict[str, object] = {
            "arg": arg | {"uid": self.account.uid},
            "curPage": 1,
            "data": rows,
            "eventType": "snapshot",
            "lastPage": True,
        }
        session.deliver(json_bytes(frame).decode("utf-8"))

    # --- WebSocket -----------------------------------------------------------------------------

    def connect_ws(self, path: str) -> "OkxWsSession":
        if path not in WS_ROUTES:
            raise ValueError("closed OKX WS route required")
        session = OkxWsSession(self, path, f"{len(self.sessions) + 1:08x}")
        self.sessions.append(session)
        return session

    def publish(self, path: str, arg: dict[str, str], data: list[object]) -> None:
        """Push one data frame to every open session of ``path`` subscribed to ``arg``."""
        frame = json_bytes({"arg": arg, "data": data}).decode("utf-8")
        for session in self.sessions:
            if session.path == path and arg in session.subscriptions:
                session.deliver(frame)

    def take_stream_fault(self, path: str) -> Fault | None:
        """The first pending stream fault for this route (other faults stay pending)."""
        for index, fault in enumerate(self.faults.pending):
            if fault.kind in STREAM_FAULTS and fault.path in {None, path}:
                return self.faults.pending.pop(index)
        return None


def _field(row: object, name: str) -> object:
    return row.get(name) if isinstance(row, dict) else None


WS_ROUTES: Final[Mapping[str, str]] = MappingProxyType(
    {"/ws/v5/public": "public", "/ws/v5/business": "business", "/ws/v5/private": "private"}
)
"""DOC L2237-2241 (the public, private and business WebSocket URLs); LIVE ws_control_public.json
and ws_control_business.json."""
PUBLIC_CHANNELS: Final = frozenset(
    {
        "tickers",
        "bbo-tbt",
        "books5",
        "books",
        "trades",
        "mark-price",
        "funding-rate",
        "liquidation-orders",
        "price-limit",
        "open-interest",
        "status",
    }
)
"""LIVE ws_control_public.json acknowledged the first eight on /ws/v5/public."""
PRIVATE_CHANNELS: Final = frozenset({"orders", "positions", "account", "balance_and_position"})
BUSINESS_PRIVATE: Final = frozenset({"orders-algo"})


class OkxWsSession:
    """One WS connection: text controls in, text frames out; time from the venue's clock."""

    def __init__(self, venue: FakeOKX, path: str, conn_id: str) -> None:
        self.venue, self.path, self.route, self.conn_id = venue, path, WS_ROUTES[path], conn_id
        _, mono = venue.now()
        self.connected_ns = self.last_push_ns = mono
        self.subscriptions: list[dict[str, str]] = []
        self.established = False
        self.logged_in: str | None = None
        self.ops: deque[int] = deque()
        self.closed = False
        self.close_code: int | None = None
        self.received: list[str] = []
        self._outbox: list[str] = []
        self._delayed: list[tuple[int, str]] = []

    def __repr__(self) -> str:
        return f"OkxWsSession(route={self.route},subscriptions={len(self.subscriptions)})"

    def _mono(self) -> int:
        return self.venue.now()[1]

    def _push(self, frame: str) -> None:
        self._outbox.append(frame)
        self.last_push_ns = self._mono()

    def _drain(self) -> tuple[str, ...]:
        out = tuple(self._outbox)
        self._outbox.clear()
        return out

    def _close(self, code: int) -> None:
        self.closed, self.close_code = True, code

    def _idle(self, mono: int) -> bool:
        """DOC L1904: nothing pushed for MORE than 30 s, or no subscription (UNSUBSCRIBED_CUT)."""
        if mono - self.last_push_ns > WS_IDLE_NS:
            return True
        return (
            self.venue.switches.unsubscribed_cut
            and not self.established
            and mono - self.connected_ns > WS_IDLE_NS
        )

    def _expire(self) -> None:
        if not self.closed and self._idle(self._mono()):
            self._close(self.venue.switches.idle_close_code)

    def receive(self, message: str) -> tuple[str, ...]:
        self._expire()
        if self.closed:
            return ()
        self.received.append(message)
        if message == "ping":
            self._push("pong")  # LIVE ws_control_public.json: text ping, text pong
        else:
            self._control(message)
        return self._drain()

    def poll(self) -> tuple[str, ...]:
        self._expire()
        if self.closed:
            return ()
        mono = self._mono()
        due = [frame for at, frame in self._delayed if at <= mono]
        self._delayed = [(at, frame) for at, frame in self._delayed if at > mono]
        for frame in due:
            self._push(frame)
        return self._drain()

    def deliver(self, frame: str) -> None:
        self._expire()
        if self.closed:
            return
        fault = self.venue.take_stream_fault(self.path)
        kind = None if fault is None else fault.kind
        if kind is FaultKind.STREAM_DROP:
            return
        if kind is FaultKind.STREAM_DELAY and fault is not None:
            if fault.value <= 0:
                raise ValueError("positive scripted delay milliseconds required")
            self._delayed.append((self._mono() + fault.value * NS_PER_MS, frame))
            return
        if kind is FaultKind.STREAM_REORDER and self._outbox:
            self._outbox.insert(len(self._outbox) - 1, frame)
            self.last_push_ns = self._mono()
            return
        self._push(frame)
        if kind is FaultKind.STREAM_DUP:
            self._push(frame)

    def _error(self, code: int, request_id: object, **values: str) -> None:
        message = WS_ERRORS[code]
        for name, value in values.items():
            message = message.replace("{" + name + "}", value)
        frame: dict[str, object] = {
            "event": "error",
            "code": str(code),
            "msg": message,
            "connId": self.conn_id,
        }
        if type(request_id) is str:
            frame["id"] = request_id
        self._push(json_bytes(frame).decode("utf-8"))

    def _over_limit(self, mono: int) -> bool:
        """DOC L1900: 480 subscribe/unsubscribe/login requests per connection per hour."""
        if self.venue.switches.ops_window == "ROLLING":
            while self.ops and mono - self.ops[0] >= HOUR_NS:
                self.ops.popleft()
            return len(self.ops) >= WS_OPS_PER_HOUR
        bucket = (mono - self.connected_ns) // HOUR_NS
        same = [at for at in self.ops if (at - self.connected_ns) // HOUR_NS == bucket]
        return len(same) >= WS_OPS_PER_HOUR

    def _control(self, message: str) -> None:
        try:
            document: object = json.loads(message)
        except ValueError:
            document = None
        if not isinstance(document, dict):
            self._error(60012, None)
            return
        op, request_id = document.get("op"), document.get("id")
        if op not in {"subscribe", "unsubscribe", "login"}:
            self._error(60019, request_id, op=str(op))
            return
        mono = self._mono()
        if self._over_limit(mono):
            if self.venue.switches.ops_over_limit == "CLOSE":
                self._close(1008)
            else:
                self._error(60014, request_id)
            return
        self.ops.append(mono)
        if op == "login":
            self._login(document.get("args"))
        else:
            self._subscribe(str(op), document.get("args"), request_id)

    def _refusal(self, arg: dict[str, str]) -> int | None:
        channel = arg.get("channel", "")
        if channel in PRIVATE_CHANNELS and self.route == "private":
            return None if self.logged_in else 60011
        if channel in BUSINESS_PRIVATE and self.route == "business":
            return None if self.logged_in else 60011
        candle = channel.startswith("candle") and channel.removeprefix("candle") in BARS
        if (candle and self.route == "business") or (
            channel in PUBLIC_CHANNELS and self.route == "public"
        ):
            return None
        return 60018

    def _subscribe(self, op: str, args: object, request_id: object) -> None:
        if (
            not isinstance(args, list)
            or not args
            or any(
                not isinstance(arg, dict) or any(type(v) is not str for v in arg.values())
                for arg in args
            )
        ):
            self._error(60013, request_id)
            return
        for raw in args:
            arg = {str(k): str(v) for k, v in raw.items()}
            code = self._refusal(arg)
            if code is not None:
                names = ("instType", "instFamily", "instId")
                selector = arg.get("channel", "") + "".join(
                    f",{name}:{arg[name]}" for name in names if name in arg
                )
                self._error(code, request_id, selector=selector)
                continue
            if op == "subscribe":
                if arg not in self.subscriptions:
                    self.subscriptions.append(arg)
                self.established = True
            elif arg in self.subscriptions:
                self.subscriptions.remove(arg)
            ack: dict[str, object] = {"event": op, "arg": arg, "connId": self.conn_id}
            if type(request_id) is str:
                ack["id"] = request_id
            self._push(json_bytes(ack).decode("utf-8"))
            if op == "subscribe" and self.route == "private" and arg.get("channel") == "positions":
                self.venue.position_snapshot(self, arg)  # MV16: DOC L9447 initial snapshot

    def _login_failure(self, code: int, **values: str) -> None:
        generic = self.venue.switches.login_failure == "GENERIC_60009"
        self._error(60009 if generic and code != 60031 else code, None, **values)

    def _login(self, args: object) -> None:
        """DOC L1958-2040; only the login is use of the key (DOC L1820)."""
        if self.route == "public":
            self._error(60028, None)  # model choice: the public service has no login (no row)
            return
        if self.logged_in is not None:
            self._login_failure(60031)
            return
        row = args[0] if isinstance(args, list) and len(args) == 1 else None
        if not isinstance(row, dict):
            self._error(60013, None)
            return
        values: dict[str, str] = {}
        for name in ("apiKey", "passphrase", "timestamp", "sign"):
            value = row.get(name)
            if type(value) is not str or not value:
                self._login_failure(60027, param0=name)
                return
            values[name] = value
        code = self._login_code(values)
        if code is not None:
            self._login_failure(code)
            return
        self.logged_in = values["apiKey"]
        self.venue.keys[values["apiKey"]].last_use_ms = self.venue.now()[0]
        frame = {"event": "login", "code": "0", "msg": "", "connId": self.conn_id}
        self._push(json_bytes(frame).decode("utf-8"))

    def _login_code(self, values: dict[str, str]) -> int | None:
        stamp = values["timestamp"]
        state = self.venue.keys.get(values["apiKey"])
        if not stamp.isascii() or not stamp.isdigit():
            return 60004
        if state is None:
            return 60005
        now_ms, _ = self.venue.now()
        expected = rest_signature(state.key.secret, stamp + "GET" + WS_LOGIN_PATH)
        checks = (
            (self.venue.key_gone(state, now_ms), 60032),
            (abs(now_ms // 1000 - int(stamp)) > WS_LOGIN_TOLERANCE_S, 60006),
            (not self._passphrase_ok(state, values["passphrase"]), 60024),
            (
                not hmac.compare_digest(values["sign"].encode("utf-8"), expected.encode("ascii")),
                60007,
            ),
        )
        return next((code for failed, code in checks if failed), None)

    @staticmethod
    def _passphrase_ok(state: KeyState, phrase: str) -> bool:
        """DOC L1796, L56371: the WS login carries the passphrase given at key creation."""
        return hmac.compare_digest(phrase.encode("utf-8"), state.passphrase.encode("utf-8"))


# --- the synthetic world and the deterministic trace -------------------------------------------


def okx_world(
    *,
    switches: OkxSwitches | None = None,
    keys: tuple[OkxKey, ...] | None = None,
    account: OkxAccount = SYNTHETIC_ACCOUNT,
) -> tuple[FakeOKX, ManualClock]:
    """A fresh synthetic account (one read+trade key unless ``keys`` says otherwise)."""
    clock = ManualClock(WORLD_UTC_NS)
    venue = FakeOKX(
        clock,
        switches=switches or DEFAULT_SWITCHES,
        keys=keys or (synthetic_key(),),
        account=account,
    )
    return venue, clock


def world_ms(venue: FakeOKX) -> int:
    """The venue's server time in milliseconds (the time a synced client signs with)."""
    return venue.now()[0]


def seed_scenario(venue: FakeOKX) -> None:
    """A small synthetic book: one open order, one stop, one fill, one position, USDT."""
    now_ms = world_ms(venue)
    venue.seed_order(
        OkxOrder(
            "1001",
            "SYNTHETICent1",
            INST_ID,
            "buy",
            "limit",
            Fraction(3),
            Fraction(60000),
            "partially_filled",
            acc_fill_sz=Fraction(1),
            avg_px=Fraction(60000),
            c_time_ms=now_ms - 5_000,
            u_time_ms=now_ms - 1_000,
        )
    )
    venue.seed_algo(
        OkxAlgo(
            "2001",
            "SYNTHETICstp1",
            INST_ID,
            "conditional",
            "sell",
            Fraction(1),
            "live",
            sl_trigger_px=Fraction(59000),
            sl_trigger_px_type="mark",
            reduce_only=True,
            c_time_ms=now_ms - 4_000,
            u_time_ms=now_ms - 4_000,
        )
    )
    venue.seed_fill(
        OkxFill(
            "3001",
            "4001",
            "1001",
            "SYNTHETICent1",
            INST_ID,
            "buy",
            Fraction(1),
            Fraction(60000),
            Fraction(-3, 10),
            "USDT",
            Fraction(0),
            now_ms - 2_000,
            now_ms - 1_999,
        )
    )
    venue.seed_position(
        OkxPosition(
            INST_ID, Fraction(1), Fraction(60000), Fraction(60010), 5, "cross", Fraction(1, 10)
        )
    )
    venue.set_balance(OkxBalance("USDT", Fraction(10000), Fraction(9000), u_time_ms=now_ms))


_TRACE_READS: Final = (
    ("/api/v5/account/config", ()),
    ("/api/v5/account/balance", (("ccy", "USDT"),)),
    ("/api/v5/account/positions", (("instType", "SWAP"),)),
    ("/api/v5/trade/orders-pending", (("instType", "SWAP"), ("limit", "100"))),
    ("/api/v5/trade/orders-algo-pending", (("instType", "SWAP"), ("ordType", "conditional"))),
    ("/api/v5/trade/fills", (("instType", "SWAP"), ("instId", INST_ID))),
    ("/api/v5/trade/order", (("instId", INST_ID), ("clOrdId", "SYNTHETICent1"))),
)


TRACE_CLIENT: Final = "SYNTHETICdet1"


def _trace_write(venue: FakeOKX, key: OkxKey, replies: list[object]) -> list[str]:
    """MV16: one ioc buy of 2 contracts (BTC's LIVE band) meeting a scripted fill, watched on
    the orders and positions channels of a logged-in private session."""
    private = venue.connect_ws("/ws/v5/private")
    frames = list(private.receive(ws_login_frame(key, world_ms(venue) // 1000)))
    channels = [
        {"channel": "orders", "instType": "SWAP"},
        {"channel": "positions", "instType": "SWAP"},
    ]
    frames += private.receive(ws_op_frame("subscribe", channels, "2"))
    venue.script_fills(TRACE_CLIENT, (ScriptFill(Fraction(2), Fraction(82000), Fraction(-1, 10)),))
    order = {
        "clOrdId": TRACE_CLIENT,
        "instId": INST_ID,
        "ordType": "ioc",
        "px": "82000",
        "side": "buy",
        "sz": "2",
        "tdMode": "cross",
    }
    request = signed_write(WRITE_ORDER, order, key=key, timestamp_ms=world_ms(venue))
    replies.append(venue.handle(request).json())
    frames += private.poll()
    return frames


def determinism_trace() -> bytes:
    """A bounded deterministic FakeOKX scenario as canonical JSON bytes (MV11 hash-seed oracle)."""
    venue, clock = okx_world()
    seed_scenario(venue)
    key = next(iter(venue.keys.values())).key
    replies: list[object] = [
        venue.handle(signed_request(path, params, key=key, timestamp_ms=world_ms(venue))).json()
        for path, params in _TRACE_READS
    ]
    replies.append(venue.handle(public_request("/api/v5/public/time")).json())
    replies.append(
        venue.handle(
            public_request("/api/v5/market/books", (("instId", INST_ID), ("sz", "2")))
        ).json()
    )
    replies.append(
        venue.handle(
            signed_request(
                "/api/v5/account/config",
                key=key,
                timestamp_ms=world_ms(venue) + TOLERANCE_MS + 1,
            )
        ).json()
    )
    replies.append(
        venue.handle(
            signed_request(
                "/api/v5/account/config",
                key=key,
                timestamp_ms=world_ms(venue),
                tamper=Tamper(passphrase="SYNTHETIC_wrong"),
            )
        ).json()
    )
    replies.append(venue.handle(public_request("/api/v5/asset/balances")).json())
    session = venue.connect_ws("/ws/v5/public")
    frames = list(
        session.receive(ws_op_frame("subscribe", [{"channel": "tickers", "instId": INST_ID}], "1"))
    )
    frames += session.receive("ping")
    venue.publish("/ws/v5/public", {"channel": "tickers", "instId": INST_ID}, [{"last": "1"}])
    frames += session.poll()
    private = _trace_write(venue, key, replies)
    clock.advance_ns(WS_IDLE_NS + NS_PER_MS)
    frames += session.poll()
    clock.advance_ns(INACTIVITY_MS * NS_PER_MS + 60 * NS_PER_S)
    replies.append(
        venue.handle(
            signed_request("/api/v5/account/config", key=key, timestamp_ms=world_ms(venue))
        ).json()
    )
    return json_bytes(
        {
            "replies": replies,
            "log": [asdict(row) for row in venue.log],
            "forbidden": [list(row) for row in venue.forbidden],
            "ws": frames,
            "ws_close": session.close_code,
            "ws_private": private,
            "orders": [order.row() for _, order in sorted(venue.orders.items())],
            "positions": [
                position.row(inst_id) for inst_id, position in sorted(venue.positions.items())
            ],
        }
    )
