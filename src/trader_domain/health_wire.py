"""Strict read-only public core.sock schemas (Linux PLAN L8); pure L0.

This is a public health/market channel, separate from brain.sock. All values
are explicit, frozen native records; no frame conveys execution authority.
A four-byte big-endian size precedes canonical JSON. Limits are engineering
bounds on local IPC, not trading policy. Unknown/duplicate/missing fields,
noncanonical JSON, coercions and unsupported verbs are refused.
"""

from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import (
    GlobalVerdict,
    SymbolVerdict,
)

FRAME_HEADER_BYTES: Final = 4
MAX_FRAME_BYTES: Final = 256 * 1024
MAX_SYMBOLS: Final = 64
READ_ONLY_VERBS: Final = ("health", "market.snapshot", "market.subscribe")
_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_State = Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Z][A-Z0-9_]{0,63}$")]
SymbolName = Annotated[
    str,
    StringConstraints(
        strict=True, min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$"
    ),
]
_Symbols = Annotated[tuple[SymbolName, ...], Field(min_length=1, max_length=MAX_SYMBOLS)]


class WireError(ValueError):
    """A fixed protocol refusal, never an exception or arbitrary peer text."""


class _Wire(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    @field_validator("v", mode="before", check_fields=False)
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != 1:
            raise ValueError("version must be native integer one")
        return value


class CoreHealth(_Wire):
    """Actual composition grades; no invented provider/account/readiness facts.

    P5 E16 heartbeat fields, both REQUIRED and None when unknown (no exchange account composed,
    or its read failed): ``non_flat`` is True while any position of the account is open, and
    ``last_protect_verified_ns`` is the UTC time of the last verified protection of every open
    position. They are facts for the supervisor's report, never an authority (C-16: the
    supervisor builds no emergency auto-trigger from them).
    """

    ts_utc_ns: _Nat
    ts_mono_ns: _Nat
    service_state: Literal["STARTING", "RUNNING", "STOPPING"]
    store_state: _State
    vault_state: _State
    preflight_state: _State
    non_flat: bool | None
    last_protect_verified_ns: _Nat | None


class HealthRequest(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["health"]


class _SymbolsRequest(_Wire):
    v: Literal[1]
    request_id: _RequestId
    symbols: _Symbols

    @model_validator(mode="after")
    def unique_symbols(self) -> Self:
        if len(set(self.symbols)) != len(self.symbols):
            raise ValueError("duplicate symbol")
        return self


class SnapshotRequest(_SymbolsRequest):
    verb: Literal["market.snapshot"]


class SubscribeRequest(_SymbolsRequest):
    verb: Literal["market.subscribe"]


class MarketHealth(_Wire):
    as_of_mono_ns: _Nat
    connections: _Nat
    parse_errors: _Nat
    unknown_events: _Nat
    dropped: _Nat
    conflated: _Nat
    rejected: _Nat


class MarketRow(_Wire):
    symbol: SymbolName
    snapshot: SymbolSnapshot | None
    verdict: SymbolVerdict

    @model_validator(mode="after")
    def same_symbol(self) -> Self:
        if self.verdict.symbol != self.symbol or (
            self.snapshot is not None and self.snapshot.record.symbol != self.symbol
        ):
            raise ValueError("market row belongs to another symbol")
        return self


class HealthReply(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["health"]
    health: CoreHealth
    market: MarketHealth


class SnapshotReply(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["market.snapshot"]
    rows: Annotated[tuple[MarketRow, ...], Field(min_length=1, max_length=MAX_SYMBOLS)]
    global_verdict: GlobalVerdict

    @model_validator(mode="after")
    def unique_rows(self) -> Self:
        if len({row.symbol for row in self.rows}) != len(self.rows):
            raise ValueError("duplicate market row")
        return self


class Subscribed(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["market.subscribe"]


class MarketUpdate(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["market.update"]
    sequence: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
    kind: Literal["TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED"]
    as_of_mono_ns: _Nat
    row: MarketRow | None
    global_verdict: GlobalVerdict
    dropped: _Nat
    conflated: _Nat
    rejected: _Nat

    @model_validator(mode="after")
    def row_kind(self) -> Self:
        if (self.row is not None) != (self.kind in {"TOP", "MARK", "VERDICT", "UNIVERSE"}):
            raise ValueError("symbol event and row come together")
        return self


class ErrorReply(_Wire):
    v: Literal[1]
    request_id: _RequestId | None
    verb: Literal["error"]
    code: Literal["BAD_REQUEST", "UNAVAILABLE", "LIMIT"]


CoreRequest = HealthRequest | SnapshotRequest | SubscribeRequest
CoreReply = HealthReply | SnapshotReply | Subscribed | MarketUpdate | ErrorReply
_REQUEST: Final[TypeAdapter[CoreRequest]] = TypeAdapter(
    Annotated[CoreRequest, Field(discriminator="verb")]
)
_REPLY: Final[TypeAdapter[CoreReply]] = TypeAdapter(
    Annotated[CoreReply, Field(discriminator="verb")]
)


def frame_length(header: bytes) -> int:
    """Check the cap before any reader allocates/reads the body."""
    if len(header) != FRAME_HEADER_BYTES:
        raise WireError("invalid frame header")
    size = int.from_bytes(header, "big")
    if not 0 < size <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    return size


def _pack(value: _Wire) -> bytes:
    try:
        payload = canonical_bytes(value.model_dump(mode="python"))
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("message cannot be encoded") from None
    if not 0 < len(payload) <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def _decode[T](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    payload = frame[FRAME_HEADER_BYTES:]
    if len(payload) != size:
        raise WireError("frame length differs")
    try:
        if canonical_bytes(loads_strict(payload)) != payload:
            raise WireError("noncanonical frame")
        value = adapter.validate_json(payload, strict=True)
        if not isinstance(value, _Wire) or _pack(value) != frame:
            raise WireError("noncanonical model fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid message") from None
    return value


def encode_request(value: CoreRequest) -> bytes:
    """Validate even a model_copy, then encode the closed request union."""
    try:
        return _pack(_REQUEST.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid request") from None


def decode_request(frame: bytes) -> CoreRequest:
    return _decode(frame, _REQUEST)


def encode_reply(value: CoreReply) -> bytes:
    try:
        return _pack(_REPLY.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid reply") from None


def decode_reply(frame: bytes) -> CoreReply:
    return _decode(frame, _REPLY)


def health_http_request(request_id: str) -> bytes:
    """Encode the public health request using the closed protocol schema."""
    return encode_request(HealthRequest(v=1, request_id=request_id, verb="health"))


def health_http_state(frame: bytes, request_id: str) -> str:
    """Decode the external health reply and require its original request ID."""
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    if len(frame) != FRAME_HEADER_BYTES + size:
        raise ValueError("invalid message")
    payload = loads_strict(frame[FRAME_HEADER_BYTES:])
    if (
        type(payload) is not dict
        or type(payload.get("verb")) is not str
        or payload["verb"] not in ("health", "error")
    ):
        raise ValueError("invalid message")
    value = decode_reply(frame)
    if type(value) is not HealthReply or value.request_id != request_id:
        raise ValueError("invalid message")
    return value.health.service_state


def market_channel_request(symbols: tuple[str, ...], request_id: str) -> bytes:
    """Encode one bounded market.subscribe request, never a caller-selected verb."""
    if type(symbols) is not tuple or any(type(symbol) is not str for symbol in symbols):
        raise ValueError("invalid message")
    return encode_request(
        SubscribeRequest(v=1, request_id=request_id, verb="market.subscribe", symbols=symbols)
    )


def _market_channel_message(frame: bytes, request_id: str, expected: str) -> CoreReply:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    if len(frame) != FRAME_HEADER_BYTES + size:
        raise ValueError("invalid message")
    payload = loads_strict(frame[FRAME_HEADER_BYTES:])
    if (
        type(payload) is not dict
        or type(payload.get("verb")) is not str
        or payload["verb"] not in (expected, "error")
    ):
        raise ValueError("invalid message")
    value = decode_reply(frame)
    if value.request_id != request_id or value.verb != expected:
        raise ValueError("invalid message")
    return value


def market_channel_ack(frame: bytes, request_id: str) -> None:
    """Require the correlated subscription acknowledgement from the external frame."""
    value = _market_channel_message(frame, request_id, "market.subscribe")
    if type(value) is not Subscribed:
        raise ValueError("invalid message")


def market_channel_update(frame: bytes, request_id: str) -> MarketUpdate:
    """Decode the next correlated update; transport retains sequence ownership."""
    value = _market_channel_message(frame, request_id, "market.update")
    if type(value) is not MarketUpdate:
        raise ValueError("invalid message")
    return value
