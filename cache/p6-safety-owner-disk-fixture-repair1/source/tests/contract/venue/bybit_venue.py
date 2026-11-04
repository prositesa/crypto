"""MV11 FakeBybit: an independent Bybit V5 (UTA, linear) READ-side wire truth model.

Owner document: .cache/mv-design/PLAN.md task MV11 ("FakeBybit: signing and window rules; 10002,
10003, 10004, 10005, 10006 (with headers), 10009, 10010, 33004; the 600 per 5 s IP limit, then 403
and a 10-minute ban; the query-api shape; UTA wallet; public topics, ping, 10-minute idle cut";
"Every /v5/asset, /v5/user write ... path is recorded as FORBIDDEN_CALLED"). MV16 appends the write
side to these models: ``orders`` and ``executions`` are the stores it fills (empty here, and every
read already serves them with the DOC filters and windows).

Sources are cited where each rule is coded (``bybit_wire_facts``: DOC, LIVE or a named SWITCH).
No ``src`` adapter is imported (independence): the product's clients are driven against this model
only by the tests. Request logs are wire oracles. Every amount is an exact ``Fraction``; time comes
from the injected ``Clock`` only; nothing is random; no socket is opened here.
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
    BOOK_DEPTHS,
    BOUND_DEADLINE_DAY,
    CAPTURE_TIME_MS,
    DAY_MS,
    DEFAULT_RECV_WINDOW_MS,
    EPOCH_TEXT,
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
    MESSAGES,
    NS_PER_MS,
    NS_PER_S,
    OI_INTERVALS,
    PARAMS,
    PERMISSION,
    PERMISSION_GROUPS,
    PUBLIC_LINEAR_PATH,
    REGION,
    SERVER_ERROR,
    SERVER_TIMEOUT,
    SIGN_ERROR,
    SYMBOL_WHITELIST,
    SYNTHETIC_API,
    SYNTHETIC_SECRET,
    SYNTHETIC_UID,
    TIME_WINDOW,
    TOO_MANY_VISITS,
    UID_WINDOW_NS,
    UNMATCHED_IP,
    BybitKey,
    BybitRequest,
    BybitSettings,
    BybitSwitches,
    captured_frames,
    captured_result,
    captured_symbols,
    params_digest,
    path_forms,
    plain,
    public_get,
    signed_get,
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
"""Faults with no Bybit READ meaning: a listenKey (Binance), an algo trigger (the write side,
MV16), a 14-day inactivity expiry and a passphrase (OKX). Scheduling one is a fixture error."""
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
    leverage: int
    updated_ms: int

    def unrealised(self) -> Fraction:
        sign = 1 if self.side == "Buy" else -1
        return (self.mark - self.entry) * self.size * sign if self.size else Fraction(0)

    def row(self, *, isolated: bool) -> dict[str, object]:
        """DOC v5/position Response Example field names; values are synthetic facts."""
        return {
            "positionIdx": 0,
            "riskId": 1,
            "riskLimitValue": "2000000",
            "symbol": self.symbol,
            "side": self.side,
            "size": plain(self.size),
            "avgPrice": plain(self.entry),
            "positionValue": plain(self.size * self.entry),
            "tradeMode": 1 if isolated else 0,
            "positionStatus": "Normal",
            "autoAddMargin": 0,
            "adlRankIndicator": 2 if self.size else 0,
            "leverage": str(self.leverage),
            "breakEvenPrice": plain(self.entry),
            "positionBalance": "0",
            "markPrice": plain(self.mark),
            "liqPrice": "",
            "bustPrice": "",
            "positionMM": "0",
            "positionMMByMp": "0",
            "positionIM": "0",
            "positionIMByMp": "0",
            "tpslMode": "Full",
            "takeProfit": "0",
            "stopLoss": "0",
            "trailingStop": "0",
            "unrealisedPnl": plain(self.unrealised()),
            "curRealisedPnl": "0",
            "cumRealisedPnl": "0",
            "seq": 0,
            "isReduceOnly": False,
            "mmrSysUpdateTime": "",
            "leverageSysUpdatedTime": "",
            "sessionAvgPrice": "",
            "createdTime": str(self.updated_ms),
            "updatedTime": str(self.updated_ms),
        }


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
        self.orders: list[dict[str, object]] = []
        self.executions: list[dict[str, object]] = []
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
            symbol, number(size), side, number(entry), number(mark), leverage, self.server_ms()
        )

    # -- the request pipeline -----------------------------------------------------------------

    def handle(self, request: BybitRequest) -> WireReply:
        if type(request) is not BybitRequest:
            raise ValueError("native raw Bybit request required")
        request.__post_init__()
        refused = self.forbidden_call(request.method, request.path, request.query, request.body)
        if refused is not None:
            return refused
        server_ms, mono = self._time()
        fault = self.faults.take(request.method, request.path)
        if fault is not None and fault.kind in _NOT_BYBIT:
            raise ValueError("fault has no FakeBybit read meaning: " + fault.kind.value)
        client_id = dict(request.params).get("orderLinkId")
        if fault is not None and fault.kind is FaultKind.CONNECT_FAIL:
            self._record(request, client_id, "CONNECT")
            raise WireFaultError("CONNECT", "CONNECT_FAIL")
        phase = "BANNED" if self._banned(mono) else "READ"
        try:
            self._admit_ip(mono)
            self._pre_fault(fault, server_ms, mono)
            reply = self._route(request, mono)
        except BybitRefusal as refusal:
            reply = self._refusal(refusal, request.path)
        self._record(request, client_id, phase)
        return self._after_fault(reply, fault, request)

    def _record(self, request: BybitRequest, client_id: str | None, phase: str) -> None:
        self.log.append(
            RequestLog(
                request.method,
                request.path,
                client_id,
                phase,
                executed=False,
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
        if self.key.permissions:
            return False
        return not (path == QUERY_API and self.switches.query_api_after_flip)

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
        without coin only non-zero coins. Synthetic: 1 coin = 1 USD."""
        account = self._required(p, "accountType")
        if account != "UNIFIED":
            raise self._code(
                self.switches.non_unified_account_code, message="accountType only support UNIFIED"
            )
        wanted = p["coin"].split(",") if p.get("coin") else None
        unrealised = sum((row.unrealised() for row in self.positions.values()), Fraction(0))
        coins: list[dict[str, object]] = []
        for coin, balance in sorted(self.wallet.items()):
            if (wanted is None and balance == 0) or (wanted is not None and coin not in wanted):
                continue
            upl = unrealised if coin == "USDT" else Fraction(0)
            coins.append(
                {
                    "availableToBorrow": "",
                    "bonus": "0",
                    "accruedInterest": "0",
                    "availableToWithdraw": "",
                    "totalOrderIM": "0",
                    "equity": plain(balance + upl),
                    "totalPositionMM": "0",
                    "usdValue": plain(balance + upl),
                    "spotHedgingQty": "0",
                    "unrealisedPnl": plain(upl),
                    "collateralSwitch": True,
                    "borrowAmount": "0",
                    "totalPositionIM": "0",
                    "walletBalance": plain(balance),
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
                    "totalEquity": plain(total + unrealised),
                    "accountIMRate": "0",
                    "accountIMRateByMp": "0",
                    "totalMarginBalance": plain(total + unrealised),
                    "totalInitialMargin": "0",
                    "totalInitialMarginByMp": "0",
                    "accountType": "UNIFIED",
                    "totalAvailableBalance": plain(total + unrealised),
                    "accountMMRate": "0",
                    "accountMMRateByMp": "0",
                    "totalPerpUPL": plain(unrealised),
                    "totalWalletBalance": plain(total),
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
                symbol, Fraction(0), "", Fraction(0), Fraction(0), 5, self.server_ms()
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
        20), order-list and execution (startTime..endTime at most 7 days). The stores are MV16's:
        empty on the read side."""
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
        store = self.executions if path == EXECUTIONS else self.orders
        order_filter = p.get("orderFilter")
        rows = [
            dict(row)
            for row in store
            if ("symbol" not in p or row.get("symbol") == p["symbol"])
            and ("orderLinkId" not in p or row.get("orderLinkId") == p["orderLinkId"])
            and (
                order_filter is None
                or (order_filter == "Order") == (row.get("stopOrderType", "") == "")
            )
        ]
        page, cursor = self._page(rows, p, limit)
        return {"category": category, "list": page, "nextPageCursor": cursor}

    def _history_window(self, p: dict[str, str]) -> None:
        start, end = p.get("startTime"), p.get("endTime")
        if start is None or end is None:
            return
        if not (_digits(start) and _digits(end)) or not 0 <= int(end) - int(start) <= (
            HISTORY_WINDOW_MS
        ):
            raise self._code(PARAMS, message="params error: the time range is over 7 days")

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
    """A bounded scenario over REST, the UID limit, a lagged read and the public stream."""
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
    return wire_json(
        {
            "replies": replies,
            "frames": frames,
            "closed": [stream.closed, stream.close_code],
            "log": [asdict(row) for row in venue.log],
        }
    )
