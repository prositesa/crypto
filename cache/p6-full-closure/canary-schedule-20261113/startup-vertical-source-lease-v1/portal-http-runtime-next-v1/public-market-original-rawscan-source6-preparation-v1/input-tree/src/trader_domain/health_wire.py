"""Strict read-only public core.sock schemas (Linux PLAN L8); pure L0.

This is a public health/market channel, separate from brain.sock. All values
are explicit, frozen native records; no frame conveys execution authority.
A four-byte big-endian size precedes canonical JSON. Limits are engineering
bounds on local IPC, not trading policy. Unknown/duplicate/missing fields,
noncanonical JSON, coercions and unsupported verbs are refused.
"""

from typing import TYPE_CHECKING, Annotated, Final, Literal, Self, cast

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
    HEALTH_CANONICAL_ORIGINALS,
    CanonicalJsonError,
    canonical_bytes,
    health_canonical_check,
    loads_strict,
)
from trader_domain.market_models import SymbolSnapshot
from trader_domain.market_quality import (
    MARKET_MARKET_QUALITY_ORIGINALS,
    GlobalVerdict,
    SymbolVerdict,
)

if TYPE_CHECKING:
    from types import FunctionType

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


def _health_http_storage_check() -> None:
    """Check only the original constructor/adapter dispatch and raw storage paths."""
    for owner, metaclass, original_mro, class_bindings in _HEALTH_HTTP_CLASS_PATHS:
        actual_mro = type.__getattribute__(owner, "__mro__")
        if type(owner) is not metaclass or len(actual_mro) != len(original_mro):
            raise _HEALTH_HTTP_ERROR("invalid message")
        if any(
            actual is not original
            for actual, original in zip(actual_mro, original_mro, strict=True)
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")
        namespace = type.__getattribute__(owner, "__dict__")
        if len(namespace) != len(class_bindings) or any(
            namespace.get(key, _HEALTH_HTTP_ABSENT) is not value for key, value in class_bindings
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")
    for adapter_name, adapter, original_type, adapter_bindings in _HEALTH_HTTP_ADAPTERS:
        if (
            _HEALTH_HTTP_NAMESPACE.get(adapter_name) is not adapter
            or type(adapter) is not original_type
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")
        storage = object.__getattribute__(adapter, "__dict__")
        if type(storage) is not dict or len(storage) != len(adapter_bindings):
            raise _HEALTH_HTTP_ERROR("invalid message")
        if any(
            storage.get(key, _HEALTH_HTTP_ABSENT) is not value for key, value in adapter_bindings
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")


def _health_http_methods_check() -> None:
    for (
        owner,
        name,
        descriptor,
        function,
        code,
        namespace,
        bindings,
        closure,
        contents,
    ) in _HEALTH_HTTP_METHODS:
        current = type.__getattribute__(owner, "__dict__").get(name)
        if (
            current is not descriptor
            or function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(namespace.get(key, _HEALTH_HTTP_ABSENT) is not value for key, value in bindings)
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")
        if closure is not None:
            try:
                if len(closure) != len(contents) or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure, contents, strict=True)
                ):
                    raise _HEALTH_HTTP_ERROR("invalid message")
            except ValueError:
                raise _HEALTH_HTTP_ERROR("invalid message") from None


def _health_http_canonical_check() -> None:
    function, code, namespace, bindings, closure, contents, missing = (
        _HEALTH_HTTP_CANONICAL_ORIGINALS
    )
    if (
        function is not health_canonical_check
        or function.__code__ is not code
        or function.__globals__ is not namespace
        or function.__closure__ is not closure
        or any(namespace.get(key, missing) is not value for key, value in bindings)
    ):
        raise _HEALTH_HTTP_ERROR("invalid message")
    if closure is not None:
        try:
            if len(closure) != len(contents) or any(
                cell.cell_contents is not value
                for cell, value in zip(closure, contents, strict=True)
            ):
                raise _HEALTH_HTTP_ERROR("invalid message")
        except ValueError:
            raise _HEALTH_HTTP_ERROR("invalid message") from None
    function()


def health_http_check() -> None:
    """Authenticate the defining health sources before a consumer invokes them."""
    if HEALTH_HTTP_ORIGINALS is not _HEALTH_HTTP_ORIGINALS:
        raise _HEALTH_HTTP_ERROR("invalid message")
    for name, model, class_bindings in _HEALTH_HTTP_MODELS:
        if _HEALTH_HTTP_NAMESPACE.get(name) is not model:
            raise _HEALTH_HTTP_ERROR("invalid message")
        current = type.__getattribute__(model, "__dict__")
        if len(current) != len(class_bindings) or any(
            current.get(key, _HEALTH_HTTP_ABSENT) is not value for key, value in class_bindings
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")
    for codec_name, codec, codec_code, codec_namespace, codec_bindings in _HEALTH_HTTP_FUNCTIONS:
        if _HEALTH_HTTP_NAMESPACE.get(codec_name) is not codec:
            raise _HEALTH_HTTP_ERROR("invalid message")
        if codec is None:
            raise _HEALTH_HTTP_ERROR("invalid message")
        if (
            codec.__code__ is not codec_code
            or codec.__globals__ is not codec_namespace
            or any(
                codec_namespace.get(key, _HEALTH_HTTP_ABSENT) is not value
                for key, value in codec_bindings
            )
        ):
            raise _HEALTH_HTTP_ERROR("invalid message")
    _health_http_canonical_check()
    _health_http_methods_check()
    _health_http_storage_check()


def health_http_request(request_id: str) -> bytes:
    """Encode only the original public health request; no caller-selected verb."""
    health_http_check()
    return encode_request(HealthRequest(v=1, request_id=request_id, verb="health"))


def health_http_state(frame: bytes, request_id: str) -> str:
    """Read the closed original reply after all transport/cleanup suspension."""
    health_http_check()
    # The original shared adapter also owns market families. Refuse those native
    # JSON tags before their unrelated model validators could be dispatched.
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    if len(frame) != FRAME_HEADER_BYTES + size:
        raise _HEALTH_HTTP_ERROR("invalid message")
    payload = loads_strict(frame[FRAME_HEADER_BYTES:])
    if (
        type(payload) is not dict
        or type(payload.get("verb")) is not str
        or payload["verb"] not in ("health", "error")
    ):
        raise _HEALTH_HTTP_ERROR("invalid message")
    value = decode_reply(frame)
    health_http_check()
    if type(value) is not HealthReply:
        raise _HEALTH_HTTP_ERROR("invalid message")
    # The declaring class namespaces above are checked before native storage access;
    # no newly installed field/property or model getter is allowed to execute.
    data = object.__getattribute__(value, "__dict__")
    if type(data) is not dict:
        raise _HEALTH_HTTP_ERROR("invalid message")
    if (
        type(data.get("v")) is not int
        or data["v"] != 1
        or data.get("request_id") != request_id
        or data.get("verb") != "health"
    ):
        raise _HEALTH_HTTP_ERROR("invalid message")
    health = data.get("health")
    if type(health) is not CoreHealth:
        raise _HEALTH_HTTP_ERROR("invalid message")
    health_data = object.__getattribute__(health, "__dict__")
    if type(health_data) is not dict:
        raise _HEALTH_HTTP_ERROR("invalid message")
    state: object = health_data.get("service_state")
    if type(state) is not str or state not in ("STARTING", "RUNNING", "STOPPING"):
        raise _HEALTH_HTTP_ERROR("invalid message")
    health_http_check()
    return state


# Passive declarations are made by the real producer, before a Dash consumer can
# import it. Consumers retain this original tuple, never re-capture live aliases.
_HEALTH_HTTP_ABSENT: Final = object()
_HEALTH_HTTP_ERROR: Final = ValueError
_HEALTH_HTTP_NAMESPACE: Final = health_http_check.__globals__
_HEALTH_HTTP_CANONICAL_ORIGINALS: Final = HEALTH_CANONICAL_ORIGINALS
_HEALTH_HTTP_ADAPTERS: Final = tuple(
    (name, adapter, type(adapter), tuple(object.__getattribute__(adapter, "__dict__").items()))
    for name, adapter in (("_REQUEST", _REQUEST), ("_REPLY", _REPLY))
)
_HEALTH_HTTP_CLASS_PATHS: Final = tuple(
    (
        owner,
        type(owner),
        type.__getattribute__(owner, "__mro__"),
        tuple(type.__getattribute__(owner, "__dict__").items()),
    )
    for subject in (
        _Wire,
        HealthRequest,
        HealthReply,
        CoreHealth,
        MarketHealth,
        ErrorReply,
        TypeAdapter,
        *(
            type(value)
            for _, adapter, _, _ in _HEALTH_HTTP_ADAPTERS
            for key, value in object.__getattribute__(adapter, "__dict__").items()
            if key in ("validator", "serializer")
        ),
    )
    for owner in (
        *type.__getattribute__(subject, "__mro__"),
        *type.__getattribute__(type(subject), "__mro__"),
    )
)
_HEALTH_HTTP_MODELS: Final = tuple(
    (name, model, tuple(type.__getattribute__(model, "__dict__").items()))
    for name, model in (
        ("_Wire", _Wire),
        ("HealthRequest", HealthRequest),
        ("HealthReply", HealthReply),
        ("ErrorReply", ErrorReply),
        ("CoreHealth", CoreHealth),
        ("MarketHealth", MarketHealth),
        ("WireError", WireError),
    )
)
_HEALTH_HTTP_METHODS: Final = tuple(
    (
        owner,
        name,
        descriptor,
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _HEALTH_HTTP_ABSENT))
            for key in function.__code__.co_names
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for owner, names in (
        (_Wire, ("native_version",)),
        (BaseModel, ("__init__", "__getattr__", "model_dump")),
        (type(_Wire), ("__getattr__",)),
        (TypeAdapter, ("validate_python", "validate_json")),
    )
    for name in names
    for descriptor in (type.__getattribute__(owner, "__dict__")[name],)
    for function in (descriptor.__func__ if type(descriptor) is classmethod else descriptor,)
)
_HEALTH_HTTP_FUNCTIONS: Final = tuple(
    (
        name,
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _HEALTH_HTTP_ABSENT))
            for key in function.__code__.co_names
            if key
            not in ("_HEALTH_HTTP_FUNCTIONS", "_HEALTH_HTTP_ORIGINALS", "HEALTH_HTTP_ORIGINALS")
        ),
    )
    for name, function in (
        ("frame_length", frame_length),
        ("_pack", _pack),
        ("_decode", _decode),
        ("encode_request", encode_request),
        ("decode_reply", decode_reply),
        ("canonical_bytes", canonical_bytes),
        ("loads_strict", loads_strict),
        ("health_http_check", health_http_check),
        ("_health_http_storage_check", _health_http_storage_check),
        ("_health_http_methods_check", _health_http_methods_check),
        ("_health_http_canonical_check", _health_http_canonical_check),
        ("health_http_request", health_http_request),
        ("health_http_state", health_http_state),
    )
)
_HEALTH_HTTP_ORIGINALS: Final = (
    (
        health_http_check,
        health_http_check.__code__,
        health_http_check.__globals__,
        tuple(
            (key, health_http_check.__globals__.get(key, _HEALTH_HTTP_ABSENT))
            for key in health_http_check.__code__.co_names
            if key not in ("_HEALTH_HTTP_ORIGINALS", "HEALTH_HTTP_ORIGINALS")
        ),
        _HEALTH_HTTP_ABSENT,
    ),
    (
        health_http_request,
        health_http_request.__code__,
        health_http_request.__globals__,
        tuple(
            (key, health_http_request.__globals__.get(key, _HEALTH_HTTP_ABSENT))
            for key in health_http_request.__code__.co_names
            if key not in ("_HEALTH_HTTP_ORIGINALS", "HEALTH_HTTP_ORIGINALS")
        ),
        _HEALTH_HTTP_ABSENT,
    ),
    (
        health_http_state,
        health_http_state.__code__,
        health_http_state.__globals__,
        tuple(
            (key, health_http_state.__globals__.get(key, _HEALTH_HTTP_ABSENT))
            for key in health_http_state.__code__.co_names
            if key not in ("_HEALTH_HTTP_ORIGINALS", "HEALTH_HTTP_ORIGINALS")
        ),
        _HEALTH_HTTP_ABSENT,
    ),
    (
        frame_length,
        frame_length.__code__,
        frame_length.__globals__,
        tuple(
            (key, frame_length.__globals__.get(key, _HEALTH_HTTP_ABSENT))
            for key in frame_length.__code__.co_names
            if key not in ("_HEALTH_HTTP_ORIGINALS", "HEALTH_HTTP_ORIGINALS")
        ),
        _HEALTH_HTTP_ABSENT,
    ),
)
HEALTH_HTTP_ORIGINALS: Final = _HEALTH_HTTP_ORIGINALS


# The stream purpose has its own finite decoder roots; health stays health-only.
def market_channel_check() -> None:
    """Check genuine defining market origins before any codec or model dispatch."""
    for function, code, namespace, bindings, missing in _MARKET_CHANNEL_DEPENDENCIES:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or any(namespace.get(key, missing) is not value for key, value in bindings)
        ):
            raise _MARKET_CHANNEL_ERROR("invalid message")
        function()
    for name, model, metaclass, mro, bindings in _MARKET_CHANNEL_MODELS:
        current = type.__getattribute__(model, "__dict__")
        current_mro = type.__getattribute__(model, "__mro__")
        if (
            _MARKET_CHANNEL_NAMESPACE.get(name, _MARKET_CHANNEL_ABSENT) is not model
            or type(model) is not metaclass
            or len(current_mro) != len(mro)
            or any(left is not right for left, right in zip(current_mro, mro, strict=True))
            or len(current) != len(bindings)
            or any(current.get(key, _MARKET_CHANNEL_ABSENT) is not value for key, value in bindings)
        ):
            raise _MARKET_CHANNEL_ERROR("invalid message")
    for function, code, namespace, bindings, closure, contents in _MARKET_CHANNEL_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(
                namespace.get(key, _MARKET_CHANNEL_ABSENT) is not value for key, value in bindings
            )
        ):
            raise _MARKET_CHANNEL_ERROR("invalid message")
        try:
            if any(
                cell.cell_contents is not value
                for cell, value in zip(closure or (), contents, strict=True)
            ):
                raise _MARKET_CHANNEL_ERROR("invalid message")
        except ValueError:
            raise _MARKET_CHANNEL_ERROR("invalid message") from None


def market_channel_request(symbols: tuple[str, ...], request_id: str) -> bytes:
    """Encode only one native market.subscribe request, never a caller verb."""
    market_channel_check()
    if type(symbols) is not tuple or any(type(symbol) is not str for symbol in symbols):
        raise _MARKET_CHANNEL_ERROR("invalid message")
    return encode_request(
        SubscribeRequest(v=1, request_id=request_id, verb="market.subscribe", symbols=symbols)
    )


def _market_channel_message(frame: bytes, request_id: str, expected: str) -> CoreReply:
    market_channel_check()
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    if len(frame) != FRAME_HEADER_BYTES + size:
        raise _MARKET_CHANNEL_ERROR("invalid message")
    payload = loads_strict(frame[FRAME_HEADER_BYTES:])
    if (
        type(payload) is not dict
        or type(payload.get("verb")) is not str
        or payload["verb"] not in (expected, "error")
    ):
        raise _MARKET_CHANNEL_ERROR("invalid message")
    value = decode_reply(frame)
    market_channel_check()
    data = object.__getattribute__(value, "__dict__")
    if (
        type(data) is not dict
        or type(data.get("v")) is not int
        or data["v"] != 1
        or data.get("request_id") != request_id
        or data.get("verb") != expected
    ):
        raise _MARKET_CHANNEL_ERROR("invalid message")
    return value


def market_channel_ack(frame: bytes, request_id: str) -> None:
    """Require the one original correlated Subscribed acknowledgement."""
    value = _market_channel_message(frame, request_id, "market.subscribe")
    if type(value) is not Subscribed:
        raise _MARKET_CHANNEL_ERROR("invalid message")


def market_channel_update(frame: bytes, request_id: str) -> MarketUpdate:
    """Return only an original native future MarketUpdate, without replay or snapshot."""
    value = _market_channel_message(frame, request_id, "market.update")
    if type(value) is not MarketUpdate:
        raise _MARKET_CHANNEL_ERROR("invalid message")
    return value


_MARKET_CHANNEL_ABSENT: Final = object()
_MARKET_CHANNEL_ERROR: Final = ValueError
_MARKET_CHANNEL_NAMESPACE: Final = globals()
_MARKET_CHANNEL_DEPENDENCIES: Final = (
    MARKET_MARKET_QUALITY_ORIGINALS,
    _HEALTH_HTTP_ORIGINALS[0],
)
_MARKET_CHANNEL_MODELS: Final = tuple(
    (
        model.__name__,
        model,
        type(model),
        type.__getattribute__(model, "__mro__"),
        tuple(type.__getattribute__(model, "__dict__").items()),
    )
    for model in (_SymbolsRequest, SubscribeRequest, Subscribed, MarketRow, MarketUpdate)
)
_MARKET_CHANNEL_FUNCTIONS: Final = tuple(
    (
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _MARKET_CHANNEL_ABSENT))
            for key in function.__code__.co_names
            if key not in ("_MARKET_CHANNEL_FUNCTIONS", "MARKET_CHANNEL_ORIGINALS")
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for raw in (
        market_channel_check,
        market_channel_request,
        _market_channel_message,
        market_channel_ack,
        market_channel_update,
        _SymbolsRequest.unique_symbols,
        MarketRow.same_symbol,
        MarketUpdate.row_kind,
    )
    for function in (cast("FunctionType", raw),)
)
MARKET_CHANNEL_ORIGINALS: Final = (
    (
        market_channel_check,
        market_channel_check.__code__,
        market_channel_check.__globals__,
        tuple(
            (key, market_channel_check.__globals__.get(key, _MARKET_CHANNEL_ABSENT))
            for key in market_channel_check.__code__.co_names
            if key != "MARKET_CHANNEL_ORIGINALS"
        ),
        _MARKET_CHANNEL_ABSENT,
    ),
    (
        market_channel_request,
        market_channel_request.__code__,
        market_channel_request.__globals__,
        tuple(
            (key, market_channel_request.__globals__.get(key, _MARKET_CHANNEL_ABSENT))
            for key in market_channel_request.__code__.co_names
            if key != "MARKET_CHANNEL_ORIGINALS"
        ),
        _MARKET_CHANNEL_ABSENT,
    ),
    (
        market_channel_ack,
        market_channel_ack.__code__,
        market_channel_ack.__globals__,
        tuple(
            (key, market_channel_ack.__globals__.get(key, _MARKET_CHANNEL_ABSENT))
            for key in market_channel_ack.__code__.co_names
            if key != "MARKET_CHANNEL_ORIGINALS"
        ),
        _MARKET_CHANNEL_ABSENT,
    ),
    (
        market_channel_update,
        market_channel_update.__code__,
        market_channel_update.__globals__,
        tuple(
            (key, market_channel_update.__globals__.get(key, _MARKET_CHANNEL_ABSENT))
            for key in market_channel_update.__code__.co_names
            if key != "MARKET_CHANNEL_ORIGINALS"
        ),
        _MARKET_CHANNEL_ABSENT,
    ),
    (
        frame_length,
        frame_length.__code__,
        frame_length.__globals__,
        tuple(
            (key, frame_length.__globals__.get(key, _MARKET_CHANNEL_ABSENT))
            for key in frame_length.__code__.co_names
            if key != "MARKET_CHANNEL_ORIGINALS"
        ),
        _MARKET_CHANNEL_ABSENT,
    ),
)
