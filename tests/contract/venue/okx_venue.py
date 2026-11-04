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
MV16 appends the write side (placement, cancel, algo orders, private channels) to this model.
"""

import copy
import functools
import hmac
import json
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from types import MappingProxyType
from typing import Final, Literal

from tests.contract.venue.faults import Fault, FaultKind, FaultSchedule, WireFaultError
from tests.contract.venue.okx_wire_facts import (
    ALGO_KEYS,
    BALANCE_DETAIL_KEYS,
    BALANCE_KEYS,
    CONFIG_BOOLEANS,
    CONFIG_KEYS,
    CONFIG_LISTS,
    DEFAULT_SWITCHES,
    DEMO_HEADER,
    DETAIL_BOOLEANS,
    FILL_KEYS,
    FORBIDDEN_PREFIX,
    HOUR_NS,
    INACTIVITY_MS,
    ORDER_KEYS,
    POSITION_KEYS,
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
    synthetic_key,
    under,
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


def _ids(value: str) -> None:
    if type(value) is not str or not value.isascii() or not value.isdigit():
        raise ValueError("numeric synthetic id required")


# --- seeded truth (MV16 adds placement on top) -------------------------------------------------


@dataclass(slots=True)
class OkxOrder:
    """One order (DOC L12266 row); ``sz`` and ``acc_fill_sz`` are CONTRACTS (DOC trade/order)."""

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
        row.update(
            {
                "accFillSz": exact_text(self.acc_fill_sz),
                "attachAlgoOrds": [],
                "avgPx": _opt(self.avg_px),
                "cTime": str(self.c_time_ms),
                "category": "normal",
                "clOrdId": self.cl_ord_id,
                "instId": self.inst_id,
                "instType": "SWAP",
                "isTpLimit": "false",
                "linkedAlgoOrd": {"algoId": ""},
                "ordId": self.ord_id,
                "ordType": self.ord_type,
                "posSide": "net",
                "px": _opt(self.px),
                "reduceOnly": "true" if self.reduce_only else "false",
                "side": self.side,
                "state": self.state,
                "sz": exact_text(self.sz),
                "tdMode": "cross",
                "uTime": str(self.u_time_ms),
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

    def __post_init__(self) -> None:
        _ids(self.algo_id)
        if (
            self.side not in _SIDES
            or self.ord_type not in _ALGO_TYPES
            or self.state not in _ALGO_STATES
            or self.sz <= 0
        ):
            raise ValueError("closed synthetic algo facts required")

    def row(self) -> dict[str, object]:
        row = _blank(ALGO_KEYS)
        row.update(
            {
                "algoClOrdId": self.algo_cl_ord_id,
                "algoId": self.algo_id,
                "attachAlgoOrds": [],
                "cTime": str(self.c_time_ms),
                "callbackRatio": self.callback_ratio,
                "closeFraction": self.close_fraction,
                "instId": self.inst_id,
                "instType": "SWAP",
                "linkedOrd": {"ordId": ""},
                "ordIdList": [],
                "ordType": self.ord_type,
                "posSide": "net",
                "reduceOnly": "true" if self.reduce_only else "false",
                "side": self.side,
                "slTriggerPx": _opt(self.sl_trigger_px),
                "slTriggerPxType": self.sl_trigger_px_type,
                "state": self.state,
                "sz": exact_text(self.sz),
                "tdMode": "cross",
                "tpTriggerPx": _opt(self.tp_trigger_px),
                "tpTriggerPxType": self.tp_trigger_px_type,
                "uTime": str(self.u_time_ms),
            }
        )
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
                "execType": "T",
                "fee": exact_text(self.fee),
                "feeCcy": self.fee_ccy,
                "fillPnl": exact_text(self.fill_pnl),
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

    def row(self, pos_id: str) -> dict[str, object]:
        row = _blank(POSITION_KEYS)
        row.update(
            {
                "avgPx": _opt(self.avg_px),
                "ccy": "USDT",
                "closeOrderAlgo": [],
                "instId": self.inst_id,
                "instType": "SWAP",
                "lever": str(self.lever),
                "liqPx": _opt(self.liq_px),
                "markPx": exact_text(self.mark_px),
                "mgnMode": self.mgn_mode,
                "pos": exact_text(self.pos),
                "posCcy": "",
                "posId": pos_id,
                "posSide": "net",
                "uTime": str(self.u_time_ms),
                "upl": exact_text(self.upl),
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
                "availBal": exact_text(self.avail_bal),
                "cashBal": exact_text(self.cash_bal),
                "ccy": self.ccy,
                "eq": exact_text(self.cash_bal + self.upl),
                "uTime": str(self.u_time_ms),
                "upl": exact_text(self.upl),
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
        FaultKind.ALGO_REJECT,
        FaultKind.QUERY_LAG,
    }
)
"""FakeBinance fault names with no OKX read-side meaning: scheduling one is a test error."""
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

    def _record(self, request: OkxRequest, params: dict[str, str], phase: str) -> None:
        client = params.get("clOrdId", params.get("algoClOrdId"))
        self.log.append(
            RequestLog(
                request.method,
                request.path,
                client,
                phase,
                executed=False,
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
        fault = self.faults.take(request.method, request.path)
        if fault is not None and fault.kind in _UNMODELLED:
            raise ValueError("FakeOKX read side does not model " + fault.kind.value)
        if fault is not None and fault.kind is FaultKind.CONNECT_FAIL:
            self._record(request, params, "CONNECT")
            raise WireFaultError("CONNECT", "CONNECT_FAIL")
        try:
            reply = WireReply(200, reply_body(self._answer(request, params, fault)), ())
        except OkxRefusalError as refusal:
            body = refusal.body(error_data=self.switches.error_data)
            reply = WireReply(refusal.status, json_bytes(body), ())
        self._record(request, params, "READ")
        return self._after_fault(reply, fault)

    def _answer(
        self, request: OkxRequest, params: dict[str, str], fault: Fault | None
    ) -> list[object]:
        route = ROUTES.get(request.path)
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
    def _after_fault(reply: WireReply, fault: Fault | None) -> WireReply:
        if fault is None:
            return reply
        if fault.kind is FaultKind.DROP_RESPONSE:
            raise WireFaultError("READ", "DROP_RESPONSE")
        code = _AFTER_FAULTS.get(fault.kind)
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
        row.update({"details": details, "totalEq": exact_text(total), "uTime": str(stamp)})
        return [row]

    def _positions(self, params: dict[str, str]) -> list[object]:
        """DOC L3291-3341: net-mode rows; instType and instId (comma list) filter."""
        if params.get("instType", "SWAP") != "SWAP":
            return []
        wanted = set(params["instId"].split(",")) if params.get("instId") else None
        return [
            position.row(str(900_000 + index))
            for index, (inst_id, position) in enumerate(sorted(self.positions.items()))
            if wanted is None or inst_id in wanted
        ]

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
        ]
        if not found:
            raise OkxRefusalError(51603)  # DOC L55131
        return [max(found, key=lambda row: int(row.ord_id)).row()]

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
        }
    )
