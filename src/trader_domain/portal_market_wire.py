"""Closed V2 candle READ transport with an actual listed InstrumentKey.

V1's reference-only PortalRequest and its codecs stay unchanged. V2 carries the
native instrument as its existing canonical text form, never a guessed venue or
a client-supplied Universe mapping. The original frame limit, canonical JSON
implementation, candle row contract and portal UID policy remain authoritative.
The original private admin codec requires its V1 base model, so this bounded
wrapper reuses its public framing/JSON primitives for this one read shape.
"""

from typing import Annotated, Final, Literal, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    ValidationInfo,
    field_serializer,
    field_validator,
    model_validator,
)

from trader_domain.admin_wire import PORTAL_CANDLES_MAX, PortalRefusalCode, PortalVerb, Row
from trader_domain.candles import CandleKind, Timeframe, bar_close_ms, bucket_open_ms
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.contract_family import ContractVenue
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length
from trader_domain.portal_rows import validate_rows
from trader_domain.venues import InstrumentKey

MARKET_WIRE_VERSION: Final = 2

_Nat = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_Limit = Annotated[int, Field(strict=True, ge=1, le=PORTAL_CANDLES_MAX)]


class _MarketWireV2(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", revalidate_instances="always", allow_inf_nan=False
    )

    v: Literal[2]

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != MARKET_WIRE_VERSION:
            raise ValueError("version must be native integer two")
        return value


class _CandleContextV2(_MarketWireV2):
    request_id: _RequestId
    instrument: InstrumentKey
    tf: Timeframe
    before_ms: _Nat | None
    limit: _Limit

    @field_validator("instrument", mode="before")
    @classmethod
    def native_instrument(cls, value: object, info: ValidationInfo) -> InstrumentKey:
        if info.mode == "json":
            if type(value) is not str:
                raise ValueError("the wire instrument is its canonical InstrumentKey text")
            key = InstrumentKey.parse(value)
            if key.text != value:
                raise ValueError("the instrument key must be canonical")
        elif isinstance(value, InstrumentKey):
            key = InstrumentKey(value.segment, value.symbol)
        else:
            raise ValueError("an actual InstrumentKey is required")
        if key.segment is ContractVenue.COIN_M:
            raise ValueError("inverse products are outside the current portal scope")
        return key

    @field_serializer("instrument")
    def instrument_text(self, instrument: InstrumentKey) -> str:
        return instrument.text


class MarketCandlesRequestV2(_CandleContextV2):
    """A public DATA read; before_ms excludes that bar opening, null means newest."""

    verb: Literal["market.candles"]


class MarketCandlesReplyV2(_CandleContextV2):
    """The response retains the full requested native page context."""

    verb: Literal["market.candles"]
    as_of_utc_ns: _Nat
    rows: Annotated[tuple[Row, ...], Field(max_length=PORTAL_CANDLES_MAX)]

    @model_validator(mode="after")
    def rows_match_page(self) -> Self:
        validate_rows(PortalVerb.MARKET_CANDLES, self.rows)
        if len(self.rows) > self.limit:
            raise ValueError("the reply exceeds the requested limit")
        previous: int | None = None
        for row in self.rows:
            fields = dict(row)
            # The original row contract has already checked native scalar types.
            opened = cast("int", fields["open_time_ms"])
            if (
                fields["symbol"] != self.instrument.symbol
                or fields["timeframe"] != self.tf.value
                or fields["candle_kind"] != CandleKind.TRADE.value
                or fields["closed"] != 1
                or bucket_open_ms(opened, self.tf) != opened
                or fields["close_time_ms"] != bar_close_ms(opened, self.tf)
                or (self.before_ms is not None and opened >= self.before_ms)
                or (previous is not None and opened - previous != self.tf.milliseconds)
            ):
                raise ValueError("the candle row does not match the requested closed page")
            previous = opened
        return self


class MarketCandlesRefusedV2(_MarketWireV2):
    request_id: _RequestId | None
    verb: Literal["refused"]
    code: PortalRefusalCode


type MarketCandlesResponseV2 = MarketCandlesReplyV2 | MarketCandlesRefusedV2

_REQUEST: Final = TypeAdapter(MarketCandlesRequestV2)
_REPLY: Final[TypeAdapter[MarketCandlesResponseV2]] = TypeAdapter(
    Annotated[MarketCandlesResponseV2, Field(discriminator="verb")]
)


def _pack(value: _MarketWireV2) -> bytes:
    try:
        payload = canonical_bytes(value.model_dump(mode="python"))
    except (CanonicalJsonError, ValueError, TypeError):
        raise WireError("message cannot be encoded") from None
    if not 0 < len(payload) <= MAX_FRAME_BYTES:
        raise WireError("frame size refused")
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def _decode[T: _MarketWireV2](frame: bytes, adapter: TypeAdapter[T]) -> T:
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    payload = frame[FRAME_HEADER_BYTES:]
    if len(payload) != size:
        raise WireError("frame length differs")
    try:
        if canonical_bytes(loads_strict(payload)) != payload:
            raise WireError("noncanonical frame")
        value = adapter.validate_json(payload, strict=True)
        if _pack(value) != frame:
            raise WireError("noncanonical model fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid candle read message") from None
    return value


def encode_market_request(value: MarketCandlesRequestV2) -> bytes:
    try:
        return _pack(_REQUEST.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid candle read request") from None


def decode_market_request(frame: bytes) -> MarketCandlesRequestV2:
    return _decode(frame, _REQUEST)


def encode_market_reply(value: MarketCandlesResponseV2) -> bytes:
    try:
        return _pack(_REPLY.validate_python(value, strict=True))
    except ValidationError:
        raise WireError("invalid candle read reply") from None


def decode_market_reply(frame: bytes) -> MarketCandlesResponseV2:
    return _decode(frame, _REPLY)


def validate_market_response(
    request: MarketCandlesRequestV2, response: MarketCandlesResponseV2
) -> None:
    """Bind a decoded read-only response to this exact native request context."""
    if response.request_id != request.request_id:
        raise WireError("the candle response request identity differs")
    if isinstance(response, MarketCandlesReplyV2) and (
        response.instrument != request.instrument
        or response.tf is not request.tf
        or response.before_ms != request.before_ms
        or response.limit != request.limit
    ):
        raise WireError("the candle response native page context differs")
