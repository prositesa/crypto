"""Independent E6 synthetic exchange truth; no reducer, risk or database imports.

Executions are explicit fake state; RV switches are fixture assumptions, never
verified vendor behaviour. Request logs are independent wire oracles, no runtime
outcome/permission. Every monetary operation uses exact Fraction arithmetic.
"""

import copy
import hashlib
import hmac
from collections import deque
from dataclasses import dataclass
from fractions import Fraction

from tests.contract.venue.faults import Fault, FaultKind, FaultSchedule, WireFaultError
from tests.contract.venue.wire_facts import (
    CID,
    CONDITIONAL,
    OPEN_STATUSES,
    ModelRefusalError,
    RequestLog,
    ScriptFill,
    Switches,
    SymbolRules,
    SyntheticSettings,
    WireReply,
    WireRequest,
    encoded,
    json_bytes,
    number,
    rule_number,
    text,
)
from trader_domain.clock import Clock

_API_RESTRICTIONS = "/sapi/v1/account/apiRestrictions"
_ALL_ORDERS_SPAN_MS = 7 * 24 * 60 * 60 * 1000
_ALL_ORDERS_MAX = 1000


@dataclass(slots=True)
class Order:
    identity: int
    segment: str
    symbol: str
    client_id: str
    side: str
    kind: str
    tif: str
    quantity: Fraction
    price: Fraction
    reduce_only: bool
    created_ms: int
    updated_ms: int
    status: str = "NEW"
    executed: Fraction = Fraction(0)
    quote: Fraction = Fraction(0)
    modify_id: int | None = None
    queue_revision: int = 0
    algo_id: int | None = None
    stp: str = "NONE"
    contract_size: Fraction = Fraction(1)

    def average(self) -> Fraction:
        if not self.executed:
            return Fraction(0)
        if self.segment == "dapi":
            return self.executed * self.contract_size / self.quote
        return self.quote / self.executed

    def body(self, *, place: bool = False) -> dict[str, object]:
        result: dict[str, object] = {
            "orderId": self.identity,
            "symbol": self.symbol,
            "clientOrderId": self.client_id,
            "side": self.side,
            "type": self.kind,
            "origType": self.kind,
            "timeInForce": self.tif,
            "origQty": text(self.quantity, 8),
            "executedQty": text(self.executed, 8),
            "price": text(self.price, 8),
            "status": self.status,
            "reduceOnly": self.reduce_only,
            "closePosition": False,  # BX-ORD-05: every order object has it; a normal order never
            "positionSide": "BOTH",
            "updateTime": self.updated_ms,
            "time": self.created_ms,
        }
        if not place:
            result["avgPrice"] = text(self.average(), 8)
            result["cumBase" if self.segment == "dapi" else "cumQuote"] = text(self.quote, 8)
        if self.modify_id is not None:
            result["modifyId"] = self.modify_id
        return result


@dataclass(slots=True)
class Algo:
    identity: int
    segment: str
    symbol: str
    client_id: str
    side: str
    kind: str
    tif: str
    quantity: Fraction
    price: Fraction
    trigger: Fraction
    working: str
    reduce_only: bool
    close_position: bool
    price_protect: bool
    callback_rate: Fraction
    activation: Fraction
    extreme: Fraction
    created_ms: int
    updated_ms: int
    status: str = "NEW"
    child_id: int | None = None
    trigger_ms: int = 0
    activated: bool = False
    actual_price: Fraction = Fraction(0)
    actual_qty: Fraction = Fraction(0)

    def body(self) -> dict[str, object]:
        return {
            "algoId": self.identity,
            "clientAlgoId": self.client_id,
            "algoType": "CONDITIONAL",
            "symbol": self.symbol,
            "side": self.side,
            "positionSide": "BOTH",  # BX-ALG-07: every algo row has it (one-way mode here)
            "orderType": self.kind,
            "timeInForce": self.tif,
            "quantity": text(self.quantity, 8),
            "price": text(self.price, 8),
            "triggerPrice": text(self.trigger, 8),
            "workingType": self.working,
            "reduceOnly": self.reduce_only,
            "closePosition": self.close_position,
            "priceProtect": self.price_protect,
            "algoStatus": self.status,
            "actualOrderId": "" if self.child_id is None else self.child_id,
            "actualPrice": text(self.actual_price, 8),
            "actualQty": text(self.actual_qty, 8),
            "createTime": self.created_ms,
            "updateTime": self.updated_ms,
            "triggerTime": self.trigger_ms,
        }


class FakeBinance:
    def __init__(
        self,
        clock: Clock,
        *,
        switches: Switches,
        rules: tuple[SymbolRules, ...],
        settings: SyntheticSettings,
    ) -> None:
        if (
            type(switches) is not Switches
            or not rules
            or any(type(row) is not SymbolRules for row in rules)
            or type(settings) is not SyntheticSettings
        ):
            raise ValueError("explicit native synthetic world facts required")
        switches.__post_init__()
        settings.__post_init__()
        self.clock, self.switches = clock, switches
        self.rules = {(row.segment, row.symbol): row for row in rules}
        if len(self.rules) != len(rules):
            raise ValueError("duplicate captured symbol")
        self.wallet = number(settings.wallet)
        self.bracket_notional = number(settings.bracket_notional)
        self._signature_key, self._api_key = settings.signature_key, settings.api_key
        self.require_signatures = settings.require_signatures
        self.initial_leverage = settings.initial_leverage
        self.ip_limit, self.order_limit_10s, self.order_limit_1m = (
            settings.ip_limit,
            settings.order_limit_10s,
            settings.order_limit_1m,
        )
        self.orders: dict[int, Order] = {}
        self.algos: dict[int, Algo] = {}
        self.positions: dict[tuple[str, str], Fraction] = {}
        self.entries: dict[tuple[str, str], Fraction | None] = {}
        self.leverages: dict[tuple[str, str], int] = {}
        self.margin: dict[tuple[str, str], str] = {}
        self.mark: dict[tuple[str, str], Fraction] = {}
        self.contract: dict[tuple[str, str], Fraction] = {}
        self.log: list[RequestLog] = []
        self.faults = FaultSchedule()
        self.events: dict[str, list[dict[str, object]]] = {"fapi": [], "dapi": []}
        self.history: dict[int, list[dict[str, object]]] = {}
        self.fills: list[dict[str, object]] = []
        self.commissions: dict[tuple[int, str], Fraction] = {}
        self.fill_schedule: dict[str, tuple[ScriptFill, ...]] = {}
        self._requests: deque[tuple[int, int, int]] = deque()
        self._order_id = self._algo_id = self._trade_id = self._listen_id = 0
        self.listenkeys: dict[str, tuple[str, int]] = {}
        self.server_offset_ms = 0
        self.permissions = True
        self.withdrawals_enabled = False
        self._ban_until_ns = 0
        self._last_mono = -1

    def __repr__(self) -> str:
        return (
            f"FakeBinance(symbols={len(self.rules)},orders={len(self.orders)},"
            f"algos={len(self.algos)})"
        )

    def _time(self) -> tuple[int, int]:
        utc, mono = self.clock.now_utc_ns(), self.clock.monotonic_ns()
        if (
            type(utc) is not int
            or utc < 0
            or type(mono) is not int
            or mono < 0
            or mono < self._last_mono
        ):
            raise ValueError("native nonregressing synthetic clock required")
        self._last_mono = mono
        return utc // 1_000_000 + self.server_offset_ms, mono

    def set_prices(self, segment: str, symbol: str, *, mark: str, contract: str) -> None:
        self._rule(segment, symbol)
        self.mark[segment, symbol], self.contract[segment, symbol] = number(mark), number(contract)

    def seed_position(
        self, segment: str, symbol: str, quantity: str, *, entry_price: str | None = None
    ) -> None:
        self._rule(segment, symbol)
        qty = number(quantity)
        entry = number(entry_price) if entry_price is not None else None
        if entry is not None and entry <= 0 and qty != 0:
            raise ValueError("nonflat synthetic entry must be positive or unknown")
        self.positions[segment, symbol] = qty
        self.entries[segment, symbol] = entry

    def _rule(self, segment: str, symbol: str) -> SymbolRules:
        if (segment, symbol) not in self.rules:
            raise ModelRefusalError(-1121, "Invalid symbol")
        return self.rules[segment, symbol]

    def _params(self, request: WireRequest) -> dict[str, str]:
        request.__post_init__()
        return dict(request.params)

    @staticmethod
    def _required(params: dict[str, str], name: str) -> str:
        if not params.get(name):
            raise ModelRefusalError(-1102, "Mandatory parameter missing")
        return params[name]

    @staticmethod
    def _flag(params: dict[str, str], name: str) -> bool:
        value = params.get(name, "false")
        if value not in {"true", "false"}:
            raise ModelRefusalError(-1100, "Illegal boolean text")
        return value == "true"

    @staticmethod
    def _price_protect(params: dict[str, str]) -> bool:
        """priceProtect is the STRING "TRUE" or "FALSE" (default FALSE), never true/false.

        The frozen SafeBox algo rows (BN-UM/CM-ALGO-NEW) take exactly this enum, so the fake
        refuses the lowercase form the gate refuses.
        """
        value = params.get("priceProtect", "FALSE")
        if value not in {"TRUE", "FALSE"}:
            raise ModelRefusalError(-1100, "Illegal characters found in parameter priceProtect")
        return value == "TRUE"

    @staticmethod
    def _number(params: dict[str, str], name: str, *, optional: bool = False) -> Fraction:
        if name not in params and optional:
            return Fraction(0)
        raw = FakeBinance._required(params, name)
        try:
            value = number(raw)
        except ValueError:
            raise ModelRefusalError(-1100, "Illegal numeric text") from None
        if value < 0:
            raise ModelRefusalError(-4003, "Quantity or price less than zero")
        return value

    @staticmethod
    def _cid(value: str) -> str:
        if not value:
            raise ModelRefusalError(-1118, "Empty new client order id")
        if len(value) > 36:
            raise ModelRefusalError(
                -4015, "Client order id length should not be more than 36 chars"
            )
        if CID.fullmatch(value) is None:
            raise ModelRefusalError(-1100, "Illegal client id")
        return value

    def _auth(self, request: WireRequest, params: dict[str, str]) -> None:
        if not self.permissions:
            raise ModelRefusalError(-2015, "Permissions changed")
        if not self.require_signatures:
            return
        if request.header("X-MBX-APIKEY") != self._api_key:
            raise ModelRefusalError(-2015, "Invalid API-key or permissions")
        if request.path.endswith("/listenKey"):
            return
        timestamp = self._required(params, "timestamp")
        if not timestamp.isascii() or not timestamp.isdigit():
            raise ModelRefusalError(-1021, "Invalid timestamp")
        window = params.get("recvWindow", "5000")
        if not window.isascii() or not window.isdigit():
            raise ModelRefusalError(-1021, "Invalid recvWindow")
        now, _ = self._time()
        if int(timestamp) > now + 1000 or now - int(timestamp) > int(window):
            raise ModelRefusalError(-1021, "Timestamp outside recvWindow")
        payload = encoded(tuple((k, v) for k, v in request.params if k != "signature")).encode(
            "utf-8"
        )
        expected = hmac.new(self._signature_key, payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(params.get("signature", ""), expected):
            raise ModelRefusalError(-1022, "Invalid signature")

    def _rate(self, request: WireRequest) -> tuple[tuple[str, str], ...]:
        _, mono = self._time()
        if mono < self._ban_until_ns:
            raise ModelRefusalError(-1003, "Synthetic auto-ban")
        while self._requests and mono - self._requests[0][0] >= 60_000_000_000:
            self._requests.popleft()
        order = int(
            request.method in {"POST", "PUT"} and request.path.endswith(("/order", "/algoOrder"))
        )
        weight = 0 if order else 1
        w = sum(row[1] for row in self._requests)
        one = sum(row[2] for row in self._requests)
        ten = sum(row[2] for row in self._requests if mono - row[0] < 10_000_000_000)
        if (
            w + weight > self.ip_limit
            or one + order > self.order_limit_1m
            or ten + order > self.order_limit_10s
        ):
            self._ban_until_ns = mono + 60_000_000_000
            raise ModelRefusalError(-1003, "Synthetic rate limit exceeded")
        self._requests.append((mono, weight, order))
        return (
            ("X-MBX-USED-WEIGHT-1M", str(w + weight)),
            ("X-MBX-ORDER-COUNT-1M", str(one + order)),
            ("X-MBX-ORDER-COUNT-10S", str(ten + order)),
        )

    def handle(self, request: WireRequest) -> WireReply:
        if type(request) is not WireRequest:
            raise ValueError("native raw test request required")
        request.__post_init__()
        params = self._params(request)
        fault = self.faults.take(request.method, request.path)
        cid = params.get(
            "newClientOrderId", params.get("clientAlgoId", params.get("origClientOrderId"))
        )
        if fault is not None and fault.kind is FaultKind.CONNECT_FAIL:
            self.log.append(
                RequestLog(
                    request.method,
                    request.path,
                    cid,
                    "CONNECT",
                    executed=False,
                    params_sha256=request.params_hash,
                )
            )
            raise WireFaultError("CONNECT", "CONNECT_FAIL")
        headers: tuple[tuple[str, str], ...] = ()
        executed = False
        try:
            if self._forbidden_route(request):
                response = WireReply(
                    405, json_bytes({"code": -1000, "msg": "Forbidden synthetic route"}), headers
                )
            else:
                if fault is not None and fault.kind is FaultKind.CLOCK_SKEW:
                    self.server_offset_ms += fault.value
                refused = self._pre_fault(fault)
                if refused is not None:
                    response = WireReply(refused[0], json_bytes(refused[1]), headers)
                else:
                    public = request.path.endswith(("/time", "/exchangeInfo"))
                    if not public:
                        self._auth(request, params)
                    headers = self._rate(request)
                    body: object
                    if request.method == "GET" and request.path == _API_RESTRICTIONS:
                        body, executed = self._api_restrictions(), False
                    else:
                        body, executed = self._route(request, params, fault)
                    response = WireReply(200, json_bytes(body), headers)
        except ModelRefusalError as error:
            status = 400
            if error.code == -1003:
                status = 429 if "rate limit" in error.message else 418
            response = WireReply(
                status, json_bytes({"code": error.code, "msg": error.message}), headers
            )
        self.log.append(
            RequestLog(request.method, request.path, cid, "READ", executed, request.params_hash)
        )
        return self._after_fault(response, fault)

    @staticmethod
    def _forbidden_route(request: WireRequest) -> bool:
        """PLAN E6: any /sapi write, transfer or withdraw answers 405 (whatever the method).

        A GET under /sapi is not a write: GET apiRestrictions is the permission read the gate
        polls (si-design 4.5, PLAN 4.5); any other /sapi GET is an unknown synthetic route.
        """
        lower = request.path.lower()
        if any(token in lower for token in ("withdraw", "transfer")):
            return True
        return lower.startswith("/sapi/") and request.method != "GET"

    def _api_restrictions(self) -> dict[str, object]:
        """GET /sapi/v1/account/apiRestrictions (weight 1, signed): synthetic key permissions."""
        return {
            "ipRestrict": True,
            "createTime": 1_789_000_000_000,
            "enableReading": True,
            "enableFutures": self.permissions,
            "enableWithdrawals": self.withdrawals_enabled,
            "enableInternalTransfer": False,
            "permitsUniversalTransfer": False,
            "enableMargin": False,
            "enableSpotAndMarginTrading": False,
            "enableVanillaOptions": False,
            "enablePortfolioMarginTrading": False,
            "enableFixApiTrade": False,
            "enableFixReadOnly": False,
        }

    def _pre_fault(self, fault: Fault | None) -> tuple[int, object] | None:
        if fault is None:
            return None
        failures = {
            FaultKind.REFUSE_503: (503, {"code": -1000, "msg": "Service Unavailable."}),
            FaultKind.REFUSE_1008: (
                503,
                {"code": -1008, "msg": "Request throttled by system-level protection."},
            ),
            FaultKind.REFUSE_1001: (
                500,
                {"code": -1001, "msg": "Internal error; unable to process your request."},
            ),
            FaultKind.RATE_429: (429, {"code": -1003, "msg": "Synthetic rate limit"}),
            FaultKind.BAN_418: (418, {"code": -1003, "msg": "Synthetic auto-ban"}),
        }
        if fault.kind is FaultKind.PERMISSION_FLIP:
            self.permissions = False
            return (401, {"code": -2015, "msg": "Permissions changed"})
        if fault.kind is FaultKind.SYMBOL_RESTRICT:
            return (400, {"code": -5024, "msg": "Symbol not trading"})
        return failures.get(fault.kind)

    @staticmethod
    def _after_fault(response: WireReply, fault: Fault | None) -> WireReply:
        if fault is None:
            return response
        if fault.kind is FaultKind.DROP_RESPONSE:
            raise WireFaultError("READ", "DROP_RESPONSE")
        failures = {
            FaultKind.HTTP_503_UNKNOWN: (
                503,
                {
                    "code": -1000,
                    "msg": "Unknown error, please check your request or try again later.",
                },
            ),
            FaultKind.HTTP_408: (
                408,
                {"code": -1007, "msg": "Timeout waiting for response from backend server."},
            ),
            FaultKind.ERROR_1006: (
                500,
                {"code": -1006, "msg": "Unexpected response. Execution status unknown."},
            ),
            FaultKind.ERROR_1007: (
                500,
                {
                    "code": -1007,
                    "msg": (
                        "Timeout waiting for response from backend server. "
                        "Execution status unknown."
                    ),
                },
            ),
        }
        if fault.kind in failures:
            status, body = failures[fault.kind]
            return WireReply(status, json_bytes(body), response.headers)
        return response

    def _route(
        self, request: WireRequest, p: dict[str, str], fault: Fault | None
    ) -> tuple[object, bool]:
        pieces = request.path.split("/")
        if (
            len(pieces) != 4
            or pieces[1] not in {"fapi", "dapi"}
            or pieces[2] not in {"v1", "v2", "v3"}
            or (pieces[2] != "v1" and pieces[-1] != "positionRisk")
        ):
            raise ModelRefusalError(-1100, "Unknown synthetic route")
        segment, leaf = pieces[1], pieces[-1]
        if leaf == "time" and request.method == "GET":
            return {"serverTime": self._time()[0]}, False
        if leaf == "exchangeInfo" and request.method == "GET":
            return {
                "timezone": "UTC",
                "symbols": [
                    row.row for key, row in sorted(self.rules.items()) if key[0] == segment
                ],
            }, False
        if leaf == "order":
            return self._order_route(segment, request.method, p, fault)
        if leaf in {"algoOrder", "openAlgoOrders", "allAlgoOrders", "algoOpenOrders"}:
            return self._algo_route(segment, leaf, request.method, p), request.method != "GET"
        if request.method == "GET":
            return self._read_route(segment, leaf, p)
        return self._write_route(segment, leaf, request.method, p)

    def _read_route(self, segment: str, leaf: str, p: dict[str, str]) -> tuple[object, bool]:
        if leaf == "openOrders":
            rows = [
                order.body()
                for order in self.orders.values()
                if order.segment == segment
                and order.status in OPEN_STATUSES
                and ("symbol" not in p or order.symbol == p["symbol"])
            ]
            if self.switches.openorders_includes_algo:
                rows.extend(
                    algo.body()
                    for algo in self.algos.values()
                    if algo.segment == segment
                    and algo.status == "NEW"
                    and ("symbol" not in p or algo.symbol == p["symbol"])
                )
            return rows, False
        if leaf == "positionRisk":
            return [
                self._position(seg, symbol, qty)
                for (seg, symbol), qty in sorted(self.positions.items())
                if seg == segment and ("symbol" not in p or symbol == p["symbol"])
            ], False
        if leaf == "allOrders" and segment == "fapi":
            return self._all_orders_window(p), False
        if leaf == "userTrades":
            return [
                copy.deepcopy(row)
                for row in self.fills
                if row["segment"] == segment and row["symbol"] == p.get("symbol")
            ], False
        raise ModelRefusalError(-1100, "Unsupported synthetic endpoint")

    def _all_orders_window(self, p: dict[str, str]) -> list[dict[str, object]]:
        """The fapi window form Recon requests, from actual retained order truth."""
        symbol = self._required(p, "symbol")
        self._rule("fapi", symbol)
        raw = tuple(self._required(p, name) for name in ("startTime", "endTime", "limit"))
        if any(not value.isascii() or not value.isdigit() for value in raw):
            raise ModelRefusalError(-1100, "Illegal numeric history text")
        start, end, limit = (int(value) for value in raw)
        if end < start or end - start >= _ALL_ORDERS_SPAN_MS or not 1 <= limit <= _ALL_ORDERS_MAX:
            raise ModelRefusalError(-1100, "Invalid synthetic allOrders window")
        rows = sorted(
            (
                order
                for order in self.orders.values()
                if order.segment == "fapi"
                and order.symbol == symbol
                and start <= order.created_ms <= end
            ),
            key=lambda order: order.identity,
        )
        return [order.body() for order in rows[:limit]]

    def _write_route(
        self, segment: str, leaf: str, method: str, p: dict[str, str]
    ) -> tuple[object, bool]:
        if leaf == "allOpenOrders" and method == "DELETE":
            symbol = self._required(p, "symbol")
            for order in self.orders.values():
                if (
                    order.segment == segment
                    and order.symbol == symbol
                    and order.status in OPEN_STATUSES
                ):
                    self._cancel(order)
            return {"code": 200, "msg": "The operation of cancel all open order is done."}, True
        if leaf == "leverage" and method == "POST":
            return self._set_leverage(segment, p), True
        if leaf == "marginType" and method == "POST":
            return self._set_margin(segment, p), True
        if leaf == "listenKey":
            return self._listen(segment, method, p), method != "GET"
        raise ModelRefusalError(-1100, "Unsupported synthetic endpoint")

    def _order_route(
        self, segment: str, method: str, p: dict[str, str], fault: Fault | None
    ) -> tuple[object, bool]:
        if method == "POST":
            response = p.get("newOrderRespType", "ACK")
            if response not in {"ACK", "RESULT"}:
                raise ModelRefusalError(-1100, "Unsupported response type")
            if (
                p.get("type") == "MARKET"
                and response == "RESULT"
                and p.get("newClientOrderId") not in self.fill_schedule
            ):
                raise ModelRefusalError(
                    -1000, "Synthetic RESULT market needs an explicit fill schedule"
                )
            order = self._place(segment, p)
            self._script_placement(order)
            if response == "ACK":
                return {"orderId": order.identity, "clientOrderId": order.client_id}, True
            return order.body(place=True), True
        order = self._find_order(segment, p)
        if method == "GET":
            if fault is not None and fault.kind is FaultKind.QUERY_LAG:
                history = self.history[order.identity]
                if len(history) < 2:
                    raise ModelRefusalError(-2013, "Order does not exist")
                return copy.deepcopy(history[-2]), False
            return order.body(), False
        if method == "DELETE":
            if order.status not in OPEN_STATUSES:
                raise ModelRefusalError(-2011, "Unknown order sent")
            self._cancel(order)
            return order.body(place=True), True
        if method == "PUT":
            return self._modify(order, p), True
        raise ModelRefusalError(-1100, "Unsupported synthetic method")

    def _find_order(self, segment: str, p: dict[str, str]) -> Order:
        symbol = self._required(p, "symbol")
        if "orderId" in p:
            try:
                identity = int(p["orderId"])
            except ValueError:
                raise ModelRefusalError(-2013, "Order does not exist") from None
            order = self.orders.get(identity)
        else:
            cid = self._required(p, "origClientOrderId")
            candidates = [
                item
                for item in self.orders.values()
                if item.segment == segment and item.symbol == symbol and item.client_id == cid
            ]
            order = candidates[-1] if candidates else None
        if order is None or order.segment != segment or order.symbol != symbol:
            raise ModelRefusalError(-2013, "Order does not exist")
        return order

    def _place(self, segment: str, p: dict[str, str], *, algo_id: int | None = None) -> Order:
        symbol = self._required(p, "symbol")
        rule = self._rule(segment, symbol)
        kind = self._required(p, "type")
        side = self._required(p, "side")
        if kind in CONDITIONAL and not (
            segment == "dapi" and self.switches.coinm_conditional_route == "ORDER"
        ):
            raise ModelRefusalError(-4120, "Order type not supported for this endpoint")
        if kind not in {"LIMIT", "MARKET"} | CONDITIONAL or side not in {"BUY", "SELL"}:
            raise ModelRefusalError(-1116, "Invalid order type or side")
        if rule.row.get("contractStatus" if segment == "dapi" else "status") != "TRADING":
            raise ModelRefusalError(-5024, "Symbol not trading")
        cid = self._cid(p.get("newClientOrderId", f"SYNTHETIC_AUTO_{self._order_id + 1}"))
        if any(
            item.segment == segment
            and item.symbol == symbol
            and item.client_id == cid
            and (item.status in OPEN_STATUSES or not self.switches.closed_client_id_reusable)
            for item in self.orders.values()
        ):
            raise ModelRefusalError(-4116, "clientOrderId is duplicated")
        quantity = self._number(p, "quantity")
        if quantity <= 0:
            raise ModelRefusalError(-4003, "Quantity less than or equal to zero")
        price = Fraction(0) if kind == "MARKET" else self._number(p, "price")
        mark = self.mark.get((segment, symbol))
        if mark is None:
            raise ModelRefusalError(-1000, "Synthetic price fact missing")
        valuation = mark if kind == "MARKET" else price
        reduce = self._flag(p, "reduceOnly")
        position = self.positions.get((segment, symbol), Fraction(0))
        delta = quantity if side == "BUY" else -quantity
        if reduce and (position == 0 or position * delta >= 0):
            raise ModelRefusalError(-2022, "ReduceOnly Order is rejected")
        rule.check(quantity, valuation, market=kind == "MARKET", reduce=reduce)
        self._placement_filters(rule, quantity, price, mark, kind)
        tif = self._required(p, "timeInForce") if kind == "LIMIT" else p.get("timeInForce", "GTC")
        if tif not in {"GTC", "IOC", "FOK", "GTX", "GTD"}:
            raise ModelRefusalError(-1115, "Invalid time in force")
        if (
            kind == "LIMIT"
            and tif == "GTX"
            and ((side == "BUY" and price >= mark) or (side == "SELL" and price <= mark))
        ):
            raise ModelRefusalError(-5022, "Post Only order will be rejected")
        stp = p.get("selfTradePreventionMode", "EXPIRE_MAKER")
        if stp not in {"NONE", "EXPIRE_TAKER", "EXPIRE_MAKER", "EXPIRE_BOTH"}:
            raise ModelRefusalError(-1100, "Unsupported self trade prevention mode")
        now = self._time()[0]
        self._order_id += 1
        order = Order(
            self._order_id,
            segment,
            symbol,
            cid,
            side,
            kind,
            tif,
            quantity,
            price,
            reduce,
            now,
            now,
            algo_id=algo_id,
            stp=stp,
            contract_size=rule.contract_size,
        )
        self.orders[order.identity] = order
        self._remember(order)
        self._order_event(order, "NEW", Fraction(0), Fraction(0))
        return order

    def _remember(self, order: Order) -> None:
        self.history.setdefault(order.identity, []).append(copy.deepcopy(order.body()))

    def _cancel(self, order: Order) -> None:
        order.status = "CANCELED"
        order.updated_ms = self._time()[0]
        self._remember(order)
        self._order_event(order, "CANCELED", Fraction(0), Fraction(0))

    def _modify(self, order: Order, p: dict[str, str]) -> dict[str, object]:
        if order.kind != "LIMIT":
            raise ModelRefusalError(-5025, "Only limit orders can be modified")
        if order.status not in OPEN_STATUSES:
            raise ModelRefusalError(-2011, "Unknown order sent")
        if self._required(p, "side") != order.side:
            raise ModelRefusalError(-1100, "Side mismatch")
        quantity, price = self._number(p, "quantity"), self._number(p, "price")
        self._rule(order.segment, order.symbol).check(
            quantity, price, market=False, reduce=order.reduce_only
        )
        if quantity == order.quantity and price == order.price:
            raise ModelRefusalError(-5027, "No need to modify")
        modify = None
        if "modifyId" in p:
            if not p["modifyId"].isascii() or not p["modifyId"].isdigit():
                raise ModelRefusalError(-1100, "modifyId must be integer")
            modify = int(p["modifyId"])
        # Validate all fields before changing truth; rejection preserves the old row.
        order.quantity, order.price = quantity, price
        order.queue_revision += 1
        order.modify_id = modify
        order.stp = "NONE"
        mark = self.mark[order.segment, order.symbol]
        if quantity <= order.executed or (
            order.tif == "GTX"
            and (
                (order.side == "BUY" and price >= mark) or (order.side == "SELL" and price <= mark)
            )
        ):
            self._cancel(order)
        else:
            order.updated_ms = self._time()[0]
            self._remember(order)
            self._order_event(order, "AMENDMENT", Fraction(0), Fraction(0))
        return order.body(place=True)

    def _reduction_quantity(
        self, order: Order, position: Fraction, direction: int, qty: Fraction
    ) -> Fraction | None:
        if order.reduce_only:
            if position == 0 or position * direction >= 0:
                order.status = "EXPIRED"
                order.updated_ms = self._time()[0]
                self._remember(order)
                self._order_event(order, "EXPIRED", Fraction(0), Fraction(0))
                return None
            qty = min(qty, abs(position))
        return qty

    def fill(
        self,
        identity: int,
        quantity: str,
        price: str,
        *,
        commission: str | None,
        commission_asset: str | None,
        final_market: bool = False,
    ) -> None:
        order = self.orders[identity]
        qty, px = number(quantity), number(price)
        if (
            order.status not in OPEN_STATUSES
            or qty <= 0
            or qty > order.quantity - order.executed
            or px <= 0
        ):
            raise ValueError("invalid scripted fill")
        if order.kind == "LIMIT" and (
            (order.side == "BUY" and px > order.price)
            or (order.side == "SELL" and px < order.price)
        ):
            raise ValueError("scripted fill violates the order limit")
        if commission is not None:
            number(commission)
        if commission_asset is not None and type(commission_asset) is not str:
            raise ValueError("native commission asset required")
        key = order.segment, order.symbol
        position = self.positions.get(key, Fraction(0))
        direction = 1 if order.side == "BUY" else -1
        clamped = self._reduction_quantity(order, position, direction, qty)
        if clamped is None:
            return
        qty = clamped
        order.executed += qty
        order.quote += qty * order.contract_size / px if order.segment == "dapi" else qty * px
        order.updated_ms = self._time()[0]
        order.status = "FILLED" if order.executed == order.quantity else "PARTIALLY_FILLED"
        if order.kind == "MARKET" and order.status != "FILLED" and final_market:
            order.status = self.switches.partial_market_final_status
        realized = self._fill_position(order, qty, px, position)
        self._trade_id += 1
        self.fills.append(
            {
                "id": self._trade_id,
                "orderId": order.identity,
                "segment": order.segment,
                "symbol": order.symbol,
                "side": order.side,
                "qty": text(qty, 8),
                "price": text(px, 8),
                "realizedPnl": None if realized is None else text(realized, 8),
                "commission": commission,
                "commissionAsset": commission_asset,
                "time": order.updated_ms,
            }
        )
        event_commission = self._event_commission(identity, commission, commission_asset)
        self._remember(order)
        self._order_event(
            order,
            "TRADE",
            qty,
            px,
            commission=event_commission,
            commission_asset=commission_asset,
            realized=realized,
        )
        if order.algo_id is not None:
            algo = self.algos[order.algo_id]
            algo.actual_price, algo.actual_qty = order.average(), order.executed
            if order.status not in OPEN_STATUSES:
                algo.status = "FINISHED"
            algo.updated_ms = order.updated_ms
            self._algo_event(algo)

    def _event_commission(
        self, identity: int, commission: str | None, asset: str | None
    ) -> str | None:
        if commission is None:
            return None
        if self.switches.n_commission_semantics == "PER_FILL":
            return commission
        if asset is None:
            return None
        key = identity, asset
        self.commissions[key] = self.commissions.get(key, Fraction(0)) + number(commission)
        return text(self.commissions[key], 8)

    def _fill_position(
        self, order: Order, qty: Fraction, px: Fraction, position: Fraction
    ) -> Fraction | None:
        direction = 1 if order.side == "BUY" else -1
        new_position = position + direction * qty
        key = order.segment, order.symbol
        old_entry = self.entries.get(key)
        realized: Fraction | None = Fraction(0)
        if position * direction < 0:
            closing = min(abs(position), qty)
            if old_entry is None:
                realized = None
            elif order.segment == "dapi":
                realized = (
                    closing
                    * order.contract_size
                    * (1 / old_entry - 1 / px)
                    * (1 if position > 0 else -1)
                )
            else:
                realized = closing * (px - old_entry) * (1 if position > 0 else -1)
        if new_position == 0:
            self.entries[key] = Fraction(0)
        elif position == 0 or position * new_position < 0:
            self.entries[key] = px
        elif position * direction > 0:
            if old_entry is None:
                self.entries[key] = None
            elif order.segment == "dapi":
                self.entries[key] = abs(new_position) / (abs(position) / old_entry + qty / px)
            else:
                self.entries[key] = (abs(position) * old_entry + qty * px) / abs(new_position)
        self.positions[key] = new_position
        return realized

    def _order_event(
        self,
        order: Order,
        execution: str,
        last_qty: Fraction,
        last_price: Fraction,
        *,
        commission: str | None = None,
        commission_asset: str | None = None,
        realized: Fraction | None = Fraction(0),
    ) -> None:
        self.events[order.segment].append(
            {
                "e": "ORDER_TRADE_UPDATE",
                "E": order.updated_ms,
                "T": order.updated_ms,
                "o": {
                    "s": order.symbol,
                    "c": order.client_id,
                    "S": order.side,
                    "o": order.kind,
                    "f": order.tif,
                    "q": text(order.quantity, 8),
                    "p": text(order.price, 8),
                    "ap": text(order.average(), 8),
                    "sp": "0",
                    "x": execution,
                    "X": order.status,
                    "i": order.identity,
                    "l": text(last_qty, 8),
                    "z": text(order.executed, 8),
                    "L": text(last_price, 8),
                    "n": commission,
                    "N": commission_asset,
                    "T": order.updated_ms,
                    "t": self._trade_id if last_qty else 0,
                    "b": "0",
                    "a": "0",
                    "m": False,
                    "R": order.reduce_only,
                    "wt": "CONTRACT_PRICE",
                    "ot": order.kind,
                    "ps": "BOTH",
                    "cp": False,
                    "rp": None if realized is None else text(realized, 8),
                    "V": order.stp,
                    "pm": "NONE",
                    "gtd": 0,
                    **({"M": order.modify_id} if order.modify_id is not None else {}),
                },
            }
        )

    def _position(self, segment: str, symbol: str, quantity: Fraction) -> dict[str, object]:
        """A positionRisk row (fapi v3 BX-ACC-06; dapi v1 BX-ACC-01). A fact the model does not
        know (an unknown entry, no mark set) is left out, so a strict reader fails closed."""
        key = segment, symbol
        entry = self.entries.get(key)
        mark = self.mark.get(key)
        result: dict[str, object] = {
            "symbol": symbol,
            "positionAmt": text(quantity, 8),
            "positionSide": "BOTH",
            "liquidationPrice": "0",  # no liquidation is modelled: the venue's 0 is "none"
            "updateTime": self._time()[0],
        }
        if entry is not None:
            result["entryPrice"] = text(entry, 8)
        if mark is not None:
            result["markPrice"] = text(mark, 8)
            size = self._rule(segment, symbol).contract_size
            if segment == "dapi":
                result["notionalValue"] = text(quantity * size / mark, 8)
            else:
                result["notional"] = text(quantity * mark, 8)
            if entry is not None:
                pnl = (
                    quantity * size * (1 / entry - 1 / mark)
                    if segment == "dapi" and entry
                    else quantity * (mark - entry)
                )
                result["unRealizedProfit"] = text(pnl, 8)
        if segment == "dapi":  # v3 fapi carries neither (symbolConfig has them)
            result["leverage"] = str(self.leverages.get(key, self.initial_leverage))
            native = self.margin.get(key, "ISOLATED")
            result["marginType"] = "cross" if native == "CROSSED" else native.lower()
        return result

    def _set_leverage(self, segment: str, p: dict[str, str]) -> dict[str, object]:
        symbol = self._required(p, "symbol")
        rule = self._rule(segment, symbol)
        value = self._required(p, "leverage")
        if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= rule.max_leverage:
            raise ModelRefusalError(-4028, "Leverage is not valid")
        leverage = int(value)
        key = segment, symbol
        if self.positions.get(key, Fraction(0)) and leverage < self.leverages.get(
            key, self.initial_leverage
        ):
            raise ModelRefusalError(
                -4161, "Leverage reduction not supported with open isolated positions"
            )
        if (
            abs(self.positions.get(key, Fraction(0))) * self.mark.get(key, Fraction(0))
            > self.bracket_notional
        ):
            raise ModelRefusalError(
                -2027, "Exceeded the maximum allowable position at current leverage"
            )
        self.leverages[key] = leverage
        return {
            "symbol": symbol,
            "leverage": leverage,
            "maxNotionalValue": text(self.bracket_notional, 8),
        }

    def _set_margin(self, segment: str, p: dict[str, str]) -> dict[str, object]:
        symbol = self._required(p, "symbol")
        self._rule(segment, symbol)
        if any(
            order.segment == segment and order.symbol == symbol and order.status in OPEN_STATUSES
            for order in self.orders.values()
        ):
            raise ModelRefusalError(
                -4047, "Margin type cannot be changed if there exists open orders"
            )
        if self.positions.get((segment, symbol), Fraction(0)):
            raise ModelRefusalError(-4048, "Margin type cannot be changed if there exists position")
        value = self._required(p, "marginType")
        if value not in {"ISOLATED", "CROSSED"}:
            raise ModelRefusalError(-1100, "Invalid margin type")
        self.margin[segment, symbol] = value
        return {"code": 200, "msg": "success"}

    def _listen(self, segment: str, method: str, p: dict[str, str]) -> dict[str, object]:
        _, mono = self._time()
        if method == "POST":
            self._listen_id += 1
            key = f"SYNTHETIC_ONLY_{segment}_{self._listen_id}"
            self.listenkeys[key] = segment, mono
            return {"listenKey": key}
        key = self._required(p, "listenKey")
        if (
            key not in self.listenkeys
            or self.listenkeys[key][0] != segment
            or mono - self.listenkeys[key][1] >= 3_600_000_000_000
        ):
            raise ModelRefusalError(-1125, "This listenKey does not exist")
        if method == "PUT":
            self.listenkeys[key] = segment, mono
            return {}
        if method == "DELETE":
            del self.listenkeys[key]
            return {}
        raise ModelRefusalError(-1100, "Unsupported synthetic listen-key method")

    def _algo_route(self, segment: str, leaf: str, method: str, p: dict[str, str]) -> object:
        if leaf == "algoOrder" and method == "POST":
            return self._place_algo(segment, p).body()
        if leaf in {"openAlgoOrders", "allAlgoOrders"} and method == "GET":
            return [
                algo.body()
                for algo in self.algos.values()
                if algo.segment == segment
                and (leaf == "allAlgoOrders" or algo.status == "NEW")
                and ("symbol" not in p or algo.symbol == p["symbol"])
            ]
        if leaf == "algoOpenOrders" and method == "DELETE":
            symbol = self._required(p, "symbol")
            for algo in self.algos.values():
                if algo.segment == segment and algo.symbol == symbol and algo.status == "NEW":
                    algo.status = "CANCELED"
                    algo.updated_ms = self._time()[0]
                    self._algo_event(algo)
            return {"code": 200, "msg": "success"}
        symbol = self._required(p, "symbol")
        matches = [
            algo
            for algo in self.algos.values()
            if algo.segment == segment
            and algo.symbol == symbol
            and (
                ("algoId" in p and str(algo.identity) == p["algoId"])
                or (
                    "algoId" not in p
                    and "clientAlgoId" in p
                    and algo.client_id == p["clientAlgoId"]
                )
            )
        ]
        if not matches:
            raise ModelRefusalError(-2013, "Algo order does not exist")
        algo = matches[-1]
        if method == "DELETE":
            if algo.status != "NEW":
                raise ModelRefusalError(-2011, "Unknown algo order sent")
            algo.status = "CANCELED"
            algo.updated_ms = self._time()[0]
            self._algo_event(algo)
        elif method != "GET":
            raise ModelRefusalError(-1100, "Algo modification is not supported")
        return algo.body()

    def _conditional_quantity(self, kind: str, p: dict[str, str]) -> tuple[Fraction, bool, bool]:
        close = self._flag(p, "closePosition")
        reduce = self._flag(p, "reduceOnly")
        qty = self._number(
            p, "quantity", optional=close or not self.switches.conditional_requires_quantity
        )
        if close:
            if kind not in {"STOP_MARKET", "TAKE_PROFIT_MARKET"}:
                raise ModelRefusalError(-4136, "Target strategy invalid for closePosition")
            if self.switches.closeposition_rule == "DOC_OMIT_QTY_REDUCE" and (
                "quantity" in p or "reduceOnly" in p
            ):
                raise ModelRefusalError(-4137, "Synthetic documented closePosition branch")
            if self.switches.closeposition_rule == "ERROR_ZERO_QTY_REDUCE_TRUE" and (
                qty != 0 or not reduce
            ):
                raise ModelRefusalError(-4138, "Synthetic error-list closePosition branch")
        elif self.switches.conditional_requires_quantity and qty <= 0:
            raise ModelRefusalError(-1102, "Synthetic required conditional quantity")
        return qty, close, reduce

    def _algo_filters(
        self, rule: SymbolRules, kind: str, p: dict[str, str], qty: Fraction, close: bool
    ) -> None:
        """BX-FLT at placement: the captured PRICE_FILTER on every given price and the lot
        filter of the child order type on the quantity, as the triggered child would face."""
        for name in ("triggerPrice", "price", "activatePrice"):
            if name in p:
                rule.check_price(self._number(p, name))
        if not close and qty > 0:
            rule.check_quantity(qty, market=kind.endswith("MARKET"))

    def _place_algo(self, segment: str, p: dict[str, str]) -> Algo:
        symbol = self._required(p, "symbol")
        rule = self._rule(segment, symbol)
        if p.get("algoType") != "CONDITIONAL":
            raise ModelRefusalError(-1102, "algoType CONDITIONAL required")
        kind = self._required(p, "type")
        side = self._required(p, "side")
        if kind not in CONDITIONAL or side not in {"BUY", "SELL"}:
            raise ModelRefusalError(-1116, "Invalid conditional type or side")
        cid = self._cid(p.get("clientAlgoId", f"SYNTHETIC_ALGO_{self._algo_id + 1}"))
        if any(
            algo.segment == segment
            and algo.symbol == symbol
            and algo.client_id == cid
            and algo.status == "NEW"
            for algo in self.algos.values()
        ):
            raise ModelRefusalError(-4116, "clientAlgoId is duplicated")
        qty, close, reduce = self._conditional_quantity(kind, p)
        working = p.get("workingType", "CONTRACT_PRICE")
        if working not in {"MARK_PRICE", "CONTRACT_PRICE"}:
            raise ModelRefusalError(-1100, "Invalid workingType")
        latest = (self.mark if working == "MARK_PRICE" else self.contract).get((segment, symbol))
        if latest is None:
            raise ModelRefusalError(-1000, "Synthetic price fact missing")
        trigger = self._number(
            p,
            "triggerPrice",
            optional=kind == "TRAILING_STOP_MARKET"
            or not self.switches.conditional_requires_trigger,
        )
        limit = self._number(
            p,
            "price",
            optional=kind not in {"STOP", "TAKE_PROFIT"}
            or not self.switches.conditional_requires_limit_price,
        )
        activation = self._number(p, "activatePrice", optional=True) or latest
        callback = self._number(p, "callbackRate", optional=kind != "TRAILING_STOP_MARKET")
        if kind == "TRAILING_STOP_MARKET" and not number("0.1") <= callback <= number("10"):
            raise ModelRefusalError(-1100, "Invalid callbackRate")
        price_protect = self._price_protect(p)
        self._algo_filters(rule, kind, p, qty, close)
        stop = kind in {"STOP", "STOP_MARKET"}
        immediate = (
            (latest >= trigger if side == "BUY" else latest <= trigger)
            if stop
            else (latest <= trigger if side == "BUY" else latest >= trigger)
        )
        if (
            kind == "TRAILING_STOP_MARKET"
            and "activatePrice" in p
            and (
                (side == "BUY" and activation >= latest)
                or (side == "SELL" and activation <= latest)
            )
        ):
            raise ModelRefusalError(
                self.switches.immediate_trigger_error, "Order would immediately trigger"
            )
        if kind != "TRAILING_STOP_MARKET" and trigger and immediate:
            raise ModelRefusalError(
                self.switches.immediate_trigger_error, "Order would immediately trigger"
            )
        if not self.switches.two_stops_coexist and any(
            algo.segment == segment
            and algo.symbol == symbol
            and algo.side == side
            and algo.status == "NEW"
            for algo in self.algos.values()
        ):
            raise ModelRefusalError(-4130, "Synthetic one-protection branch")
        self._algo_id += 1
        now = self._time()[0]
        algo = Algo(
            self._algo_id,
            segment,
            symbol,
            cid,
            side,
            kind,
            p.get("timeInForce", "GTC"),
            qty,
            limit,
            trigger,
            working,
            reduce,
            close,
            price_protect,
            callback,
            activation,
            latest,
            now,
            now,
        )
        self.algos[algo.identity] = algo
        self._algo_event(algo)
        return algo

    def trigger(self, segment: str, symbol: str, *, mark: str, contract: str) -> None:
        self.set_prices(segment, symbol, mark=mark, contract=contract)
        for algo in sorted(self.algos.values(), key=lambda row: row.identity):
            if algo.segment != segment or algo.symbol != symbol or algo.status != "NEW":
                continue
            latest = (self.mark if algo.working == "MARK_PRICE" else self.contract)[segment, symbol]
            if algo.kind == "TRAILING_STOP_MARKET":
                algo.extreme = (
                    min(algo.extreme, latest) if algo.side == "BUY" else max(algo.extreme, latest)
                )
                active = (
                    algo.extreme <= algo.activation
                    if algo.side == "BUY"
                    else algo.extreme >= algo.activation
                )
                if active and not algo.activated:
                    algo.activated = True
                    algo.updated_ms = self._time()[0]
                    self._algo_event(algo)
                reached = active and (
                    latest >= algo.extreme * (1 + algo.callback_rate / 100)
                    if algo.side == "BUY"
                    else latest <= algo.extreme * (1 - algo.callback_rate / 100)
                )
            else:
                stop = algo.kind in {"STOP", "STOP_MARKET"}
                reached = (
                    (latest >= algo.trigger if algo.side == "BUY" else latest <= algo.trigger)
                    if stop
                    else (latest <= algo.trigger if algo.side == "BUY" else latest >= algo.trigger)
                )
            if reached:
                self._activate(algo)

    def _activate(self, algo: Algo) -> None:
        key = algo.segment, algo.symbol
        rule = self._rule(*key)
        if algo.price_protect:
            contract = self.contract[key]
            threshold = rule.row.get("triggerProtect")
            if type(threshold) is not str:
                raise ValueError("captured triggerProtect missing")
            if not contract or abs(self.mark[key] - contract) / abs(contract) > number(threshold):
                return
        algo.status = "TRIGGERING"
        algo.trigger_ms = self._time()[0]
        algo.updated_ms = algo.trigger_ms
        self._algo_event(algo)
        fault = self.faults.take("TRIGGER", "/synthetic/algo")
        if fault is not None and fault.kind is FaultKind.ALGO_REJECT:
            algo.status = "REJECTED"
            self._algo_event(algo)
            return
        qty = abs(self.positions.get(key, Fraction(0))) if algo.close_position else algo.quantity
        cid = (
            algo.client_id
            if self.switches.algo_trigger_client_id_form == "KEEP_ALGO"
            else f"synthetic-child-{algo.identity}"
        )
        params = {
            "symbol": algo.symbol,
            "side": algo.side,
            "type": "MARKET" if algo.kind.endswith("MARKET") else "LIMIT",
            "quantity": text(qty, 8),
            "newClientOrderId": cid,
            "reduceOnly": "true" if algo.reduce_only or algo.close_position else "false",
            "timeInForce": algo.tif,
            "selfTradePreventionMode": "NONE",
        }
        if params["type"] == "LIMIT":
            params["price"] = text(algo.price, 8)
        try:
            child = self._place(algo.segment, params, algo_id=algo.identity)
        except ModelRefusalError:
            algo.status = "REJECTED"
            self._algo_event(algo)
            return
        algo.child_id = child.identity
        algo.status = "TRIGGERED"
        self._algo_event(algo)

    def _algo_event(self, algo: Algo) -> None:
        self.events[algo.segment].append(
            {
                "e": "ALGO_UPDATE",
                "E": algo.updated_ms,
                "T": algo.updated_ms,
                "o": {
                    "caid": algo.client_id,
                    "aid": algo.identity,
                    "at": "CONDITIONAL",
                    "o": algo.kind,
                    "s": algo.symbol,
                    "S": algo.side,
                    "ps": "BOTH",
                    "f": algo.tif,
                    "q": text(algo.quantity, 8),
                    "X": algo.status,
                    "ai": "" if algo.child_id is None else algo.child_id,
                    "ap": text(algo.actual_price, 8),
                    "aq": text(algo.actual_qty, 8),
                    "act": "MARKET" if algo.kind.endswith("MARKET") else "LIMIT",
                    "tp": text(algo.trigger, 8),
                    "p": text(algo.price, 8),
                    "V": "NONE",
                    "wt": algo.working,
                    "pm": "NONE",
                    "cp": algo.close_position,
                    "pP": algo.price_protect,
                    "R": algo.reduce_only,
                    "tt": algo.trigger_ms,
                    "gtd": 0,
                    "rm": "",
                    "ia": algo.activated if algo.kind == "TRAILING_STOP_MARKET" else True,
                },
            }
        )

    def external_close(self, segment: str, symbol: str, *, reason: str) -> None:
        rule = self._rule(segment, symbol)
        if reason not in {"EXTERNAL_CLOSE", "LIQUIDATE", "ADL"}:
            raise ValueError("closed synthetic account event required")
        old = self.positions.get((segment, symbol), Fraction(0))
        if old and reason in {"LIQUIDATE", "ADL"}:
            self._order_id += 1
            now = self._time()[0]
            cid = ("autoclose-" if reason == "LIQUIDATE" else "adl_autoclose-") + str(
                self._order_id
            )
            order = Order(
                self._order_id,
                segment,
                symbol,
                cid,
                "SELL" if old > 0 else "BUY",
                "MARKET",
                "GTC",
                abs(old),
                Fraction(0),
                reduce_only=True,
                created_ms=now,
                updated_ms=now,
                contract_size=rule.contract_size,
            )
            order.executed = abs(old)
            order.status = "FILLED"
            px = self.mark[segment, symbol]
            order.quote = (
                abs(old) * order.contract_size / px if segment == "dapi" else abs(old) * px
            )
            realized = self._fill_position(order, abs(old), px, old)
            self.orders[order.identity] = order
            self._remember(order)
            self._order_event(order, "CALCULATED", abs(old), px, realized=realized)
        self.positions[segment, symbol] = Fraction(0)
        self.entries[segment, symbol] = Fraction(0)
        now = self._time()[0]
        self.events[segment].append(
            {
                "e": "ACCOUNT_UPDATE",
                "E": now,
                "T": now,
                "a": {
                    "m": "ORDER" if reason == "EXTERNAL_CLOSE" else reason,
                    "B": [],
                    "P": [
                        {
                            "s": symbol,
                            "pa": "0",
                            "ep": "0",
                            "cr": None,
                            "up": "0",
                            "mt": "isolated",
                            "iw": None,
                            "ps": "BOTH",
                            "bep": "0",
                        }
                    ],
                },
            }
        )

    def delivery(self, segment: str, symbol: str) -> None:
        self._rule(segment, symbol)
        if self.switches.delivery_cancels_open_orders:
            for order in self.orders.values():
                if (
                    order.segment == segment
                    and order.symbol == symbol
                    and order.status in OPEN_STATUSES
                ):
                    self._cancel(order)
        self.external_close(segment, symbol, reason="EXTERNAL_CLOSE")

    def self_trade(self, taker_id: int, maker_id: int) -> None:
        """Explicit same-owner match script; normal fills never invent a counterparty."""
        taker, maker = self.orders[taker_id], self.orders[maker_id]
        if (
            taker is maker
            or taker.segment != maker.segment
            or taker.symbol != maker.symbol
            or taker.side == maker.side
            or taker.status not in OPEN_STATUSES
            or maker.status not in OPEN_STATUSES
        ):
            raise ValueError("synthetic opposing open orders required")
        if taker.tif not in {"IOC", "GTC", "GTD"}:
            return
        affected = []
        if taker.stp in {"EXPIRE_TAKER", "EXPIRE_BOTH"}:
            affected.append(taker)
        if taker.stp in {"EXPIRE_MAKER", "EXPIRE_BOTH"}:
            affected.append(maker)
        for order in affected:
            order.status = "EXPIRED_IN_MATCH"
            order.updated_ms = self._time()[0]
            self._remember(order)
            self._order_event(order, "TRADE_PREVENTION", Fraction(0), Fraction(0))

    def account_event(self, segment: str, payload: dict[str, object]) -> None:
        """Explicit scripted wire facts, including deliberately missing fields; no wallet guess."""
        if segment not in self.events or type(payload) is not dict:
            raise ValueError("native synthetic account payload required")
        now = self._time()[0]
        self.events[segment].append(
            {"e": "ACCOUNT_UPDATE", "E": now, "T": now, "a": copy.deepcopy(payload)}
        )

    def schedule_fills(self, client_id: str, fills: tuple[ScriptFill, ...]) -> None:
        self._cid(client_id)
        if type(fills) is not tuple or any(type(fill) is not ScriptFill for fill in fills):
            raise ValueError("native immutable fill schedule required")
        for fill in fills:
            fill.__post_init__()
        self.fill_schedule[client_id] = fills

    def _script_placement(self, order: Order) -> None:
        scripted = self.fill_schedule.pop(order.client_id, ())
        total = sum((number(fill.quantity) for fill in scripted), Fraction(0))
        if total > order.quantity:
            raise ValueError("synthetic fill schedule exceeds order quantity")
        if order.tif == "FOK" and total != order.quantity:
            scripted = ()
        for index, fill in enumerate(scripted):
            self.fill(
                order.identity,
                fill.quantity,
                fill.price,
                commission=fill.commission,
                commission_asset=fill.commission_asset,
                final_market=order.kind == "MARKET" and index == len(scripted) - 1,
            )
        if order.tif in {"IOC", "FOK"} and order.status in OPEN_STATUSES:
            order.status = "EXPIRED"
            order.updated_ms = self._time()[0]
            self._remember(order)
            self._order_event(order, "EXPIRED", Fraction(0), Fraction(0))

    def _placement_filters(
        self, rule: SymbolRules, quantity: Fraction, price: Fraction, mark: Fraction, kind: str
    ) -> None:
        del quantity
        percent = rule.filter("PERCENT_PRICE")
        if kind == "LIMIT" and percent is not None:
            low, high = rule_number(percent["multiplierDown"]), rule_number(percent["multiplierUp"])
            if not low * mark <= price <= high * mark:
                raise ModelRefusalError(-1013, "Percent price filter failure")
        limit = rule.filter("MAX_NUM_ORDERS")
        if limit is not None:
            count_limit = limit.get("limit")
            if type(count_limit) is not int or count_limit <= 0:
                raise ValueError("captured native order-count limit required")
            count = sum(
                order.segment == rule.segment
                and order.symbol == rule.symbol
                and order.status in OPEN_STATUSES
                for order in self.orders.values()
            )
            if count >= count_limit:
                raise ModelRefusalError(-1013, "Maximum open order filter failure")
