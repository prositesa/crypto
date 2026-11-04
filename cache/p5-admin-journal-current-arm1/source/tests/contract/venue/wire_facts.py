"""Independent E6 wire values/filters. Captured rows stay data, not runtime authority."""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal, cast
from urllib.parse import quote

CID = re.compile(r"[.A-Z:/a-z0-9_-]{1,36}")
DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")
OPEN_STATUSES = frozenset({"NEW", "PARTIALLY_FILLED"})
CONDITIONAL = frozenset(
    {"STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET", "TRAILING_STOP_MARKET"}
)


def number(value: str) -> Fraction:
    if type(value) is not str or DECIMAL.fullmatch(value) is None:
        raise ValueError("plain decimal wire text required")
    return Fraction(Decimal(value))


def rule_number(value: object) -> Fraction:
    if type(value) is not str:
        raise ValueError("captured monetary filter must be native text")
    return number(value)


def text(value: Fraction, scale: int) -> str:
    """Synthetic wire formatting at the supplied captured precision, never float."""
    if type(value) is not Fraction or type(scale) is not int or scale < 0:
        raise ValueError("native exact formatting inputs required")
    sign = "-" if value < 0 else ""
    scaled = abs(value.numerator) * 10**scale // value.denominator
    if scale == 0:
        return sign + str(scaled)
    result = str(scaled).rjust(scale + 1, "0")
    return sign + result[:-scale] + "." + result[-scale:]


def encoded(pairs: tuple[tuple[str, str], ...]) -> str:
    return "&".join(quote(k, safe="-._~") + "=" + quote(v, safe="-._~") for k, v in pairs)


def json_bytes(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class Switches:
    """All RV choices explicit; this profile is not verified exchange behaviour."""

    immediate_trigger_error: Literal[-2021, -4142]
    coinm_conditional_route: Literal["ALGO", "ORDER"]
    closeposition_rule: Literal["DOC_OMIT_QTY_REDUCE", "ERROR_ZERO_QTY_REDUCE_TRUE"]
    openorders_includes_algo: bool
    partial_market_final_status: Literal["PARTIALLY_FILLED", "EXPIRED"]
    n_commission_semantics: Literal["PER_FILL", "CUMULATIVE"]
    algo_trigger_client_id_form: Literal["KEEP_ALGO", "SYNTHETIC_CHILD"]
    two_stops_coexist: bool
    delivery_cancels_open_orders: bool
    closed_client_id_reusable: bool
    conditional_requires_quantity: bool
    conditional_requires_trigger: bool
    conditional_requires_limit_price: bool

    def __post_init__(self) -> None:
        trigger_error: object = self.immediate_trigger_error
        if type(trigger_error) is not int or trigger_error not in {
            -2021,
            -4142,
        }:
            raise ValueError("closed immediate-trigger error fixture required")
        for name in (
            "openorders_includes_algo",
            "two_stops_coexist",
            "delivery_cancels_open_orders",
            "closed_client_id_reusable",
            "conditional_requires_quantity",
            "conditional_requires_trigger",
            "conditional_requires_limit_price",
        ):
            if type(getattr(self, name)) is not bool:
                raise ValueError("native RV boolean required")
        choices = {
            "coinm_conditional_route": {"ALGO", "ORDER"},
            "closeposition_rule": {"DOC_OMIT_QTY_REDUCE", "ERROR_ZERO_QTY_REDUCE_TRUE"},
            "partial_market_final_status": {"PARTIALLY_FILLED", "EXPIRED"},
            "n_commission_semantics": {"PER_FILL", "CUMULATIVE"},
            "algo_trigger_client_id_form": {"KEEP_ALGO", "SYNTHETIC_CHILD"},
        }
        if any(
            type(getattr(self, name)) is not str or getattr(self, name) not in allowed
            for name, allowed in choices.items()
        ):
            raise ValueError("closed RV fixture choice required")


def _check_pairs(value: object, *, headers: bool) -> None:
    if type(value) is not tuple:
        raise ValueError("native wire tuple required")
    names = []
    for row in value:
        if type(row) is not tuple or len(row) != 2 or any(type(x) is not str for x in row):
            raise ValueError("native wire text pairs required")
        name = cast("str", row[0])
        names.append(name.lower() if headers else name)
    if len(set(names)) != len(names):
        raise ValueError("duplicate wire name refused")


@dataclass(frozen=True, slots=True)
class SyntheticSettings:
    wallet: str
    signature_key: bytes = field(repr=False)
    api_key: str = field(repr=False)
    require_signatures: bool
    initial_leverage: int
    bracket_notional: str
    ip_limit: int
    order_limit_10s: int
    order_limit_1m: int

    def __post_init__(self) -> None:
        if type(self.signature_key) is not bytes or not self.signature_key.startswith(
            b"SYNTHETIC_"
        ):
            raise ValueError("synthetic fixture MAC only")
        if (
            type(self.api_key) is not str
            or not self.api_key.startswith("SYNTHETIC_")
            or type(self.require_signatures) is not bool
        ):
            raise ValueError("synthetic fixture auth only")
        for count in (
            self.initial_leverage,
            self.ip_limit,
            self.order_limit_10s,
            self.order_limit_1m,
        ):
            if type(count) is not int or count <= 0:
                raise ValueError("native fixture bound required")
        if number(self.wallet) < 0 or number(self.bracket_notional) <= 0:
            raise ValueError("exact synthetic account facts required")


@dataclass(frozen=True, slots=True)
class WireRequest:
    """A raw test-model request, distinct from the production GET-only HttpRequest."""

    method: str
    path: str
    params: tuple[tuple[str, str], ...]
    headers: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if type(self.method) is not str or self.method not in {"GET", "POST", "PUT", "DELETE"}:
            raise ValueError("closed raw wire method required")
        if (
            type(self.path) is not str
            or not self.path.startswith("/")
            or any(x in self.path for x in ("..", ":", "?", "#", "\0", "\r", "\n"))
        ):
            raise ValueError("closed raw wire path required")
        _check_pairs(self.params, headers=False)
        _check_pairs(self.headers, headers=True)

    def __repr__(self) -> str:
        names = tuple(k for k, _ in self.params)
        return f"WireRequest(method={self.method!r},path={self.path!r},names={names!r})"

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)

    @property
    def params_hash(self) -> str:
        return hashlib.sha256(
            encoded(tuple(sorted((k, v) for k, v in self.params if k != "signature"))).encode(
                "utf-8"
            )
        ).hexdigest()


@dataclass(frozen=True, slots=True)
class WireReply:
    status: int
    body: bytes
    headers: tuple[tuple[str, str], ...]

    def json(self) -> object:
        return json.loads(self.body)

    def __repr__(self) -> str:
        return f"WireReply(status={self.status},body_bytes={len(self.body)})"


@dataclass(frozen=True, slots=True)
class RequestLog:
    method: str
    path: str
    client_id: str | None
    phase: str
    executed: bool
    params_sha256: str


class ModelRefusalError(ValueError):
    def __init__(self, code: int, message: str) -> None:
        self.code, self.message = code, message
        super().__init__(f"SYNTHETIC_BINANCE_{code}")


@dataclass(frozen=True, slots=True)
class SymbolRules:
    segment: str
    symbol: str
    captured_row_json: bytes
    fixture_sha256: str
    max_leverage: int

    def __post_init__(self) -> None:
        if self.segment not in {"fapi", "dapi"} or type(self.symbol) is not str:
            raise ValueError("closed captured symbol binding required")
        if (
            type(self.captured_row_json) is not bytes
            or type(self.max_leverage) is not int
            or self.max_leverage <= 0
        ):
            raise ValueError("native captured rule facts required")
        if self.row["symbol"] != self.symbol:
            raise ValueError("captured symbol mismatch")

    @property
    def row(self) -> dict[str, object]:
        raw = json.loads(self.captured_row_json)
        if type(raw) is not dict:
            raise ValueError("captured rule object required")
        return raw

    def filter(self, name: str) -> Mapping[str, object] | None:
        rows = self.row.get("filters")
        if type(rows) is not list:
            raise ValueError("captured filters required")
        return next(
            (row for row in rows if type(row) is dict and row.get("filterType") == name), None
        )

    @property
    def contract_size(self) -> Fraction:
        if self.segment != "dapi":
            return Fraction(1)
        value = self.row.get("contractSize")
        if type(value) is not int or value <= 0:
            raise ValueError("captured COIN-M contractSize must be a positive native integer")
        return Fraction(value)

    def _bounded(self, name: str, value: Fraction, minimum: str, maximum: str, step: str) -> None:
        row = self.filter(name)
        if row is None:
            raise ModelRefusalError(-1013, "synthetic missing captured filter")
        low, high, tick = (rule_number(row[key]) for key in (minimum, maximum, step))
        if (low and value < low) or (high and value > high) or (tick and (value - low) % tick):
            raise ModelRefusalError(-1013, "Filter failure")

    def check_quantity(self, quantity: Fraction, *, market: bool) -> None:
        """LOT_SIZE, or MARKET_LOT_SIZE for a market order (BX-FLT)."""
        lot = "MARKET_LOT_SIZE" if market else "LOT_SIZE"
        self._bounded(lot, quantity, "minQty", "maxQty", "stepSize")

    def check_price(self, price: Fraction) -> None:
        """PRICE_FILTER: minPrice, maxPrice and tickSize (BX-FLT)."""
        self._bounded("PRICE_FILTER", price, "minPrice", "maxPrice", "tickSize")

    def check(self, quantity: Fraction, price: Fraction, *, market: bool, reduce: bool) -> None:
        self.check_quantity(quantity, market=market)
        self.check_price(price)
        notional = self.filter("MIN_NOTIONAL")
        if (
            not reduce
            and notional is not None
            and self.segment == "fapi"
            and quantity * price < rule_number(notional["notional"])
        ):
            raise ModelRefusalError(-4164, "Order's notional must be no smaller than the minimum")


@dataclass(frozen=True, slots=True)
class ScriptFill:
    """Explicit synthetic execution/fee facts; unknown commission stays unknown."""

    quantity: str
    price: str
    commission: str | None
    commission_asset: str | None

    def __post_init__(self) -> None:
        if number(self.quantity) <= 0 or number(self.price) <= 0:
            raise ValueError("positive synthetic fill required")
        if self.commission is not None:
            number(self.commission)
        if self.commission_asset is not None and (
            type(self.commission_asset) is not str or not self.commission_asset
        ):
            raise ValueError("native commission asset required")
