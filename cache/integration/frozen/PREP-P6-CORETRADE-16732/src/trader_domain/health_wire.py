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

from trader_domain import trade_display as td
from trader_domain.candles import CandleKind, Timeframe
from trader_domain.canonical_json import (
    CanonicalJsonError,
    canonical_bytes,
    loads_strict,
)
from trader_domain.market_models import DataSource, SymbolSnapshot
from trader_domain.market_quality import (
    GlobalVerdict,
    SymbolVerdict,
)

FRAME_HEADER_BYTES: Final = 4
MAX_FRAME_BYTES: Final = 256 * 1024
MAX_SYMBOLS: Final = 64
READ_ONLY_VERBS: Final = (
    "health",
    "market.snapshot",
    "market.subscribe",
    "trade.universe",
    "trade.detail",
)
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


class TradePageChangedError(WireError):
    """The actual listing changed while its ordered pages were being read."""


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
    details: bool = False


class TradeUniverseRequest(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["trade.universe"]
    after: SymbolName | None = None
    revision: _Nat | None = None
    limit: Annotated[int, Field(strict=True, ge=1, le=MAX_SYMBOLS)] = MAX_SYMBOLS

    @model_validator(mode="after")
    def continuation_revision(self) -> Self:
        if self.after is not None and self.revision is None:
            raise ValueError("continuation needs a listing revision")
        return self


class TradeDetailRequest(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["trade.detail"]
    symbol: SymbolName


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
    kind: Literal["TOP", "MARK", "VERDICT", "GLOBAL", "UNIVERSE", "INVALIDATED", "DISPLAY"]
    as_of_mono_ns: _Nat
    row: MarketRow | None
    global_verdict: GlobalVerdict
    dropped: _Nat
    conflated: _Nat
    rejected: _Nat
    display: td.TradeDisplayChange | None = None

    @model_validator(mode="after")
    def row_kind(self) -> Self:
        if self.kind == "DISPLAY":
            change = self.display
            if change is None:
                raise ValueError("display event needs its source observation")
            _TRADE_SYMBOL.validate_python(change.symbol, strict=True)
            if change.kind is td.TradeDisplayKind.TICKER24H:
                if self.row is not None and self.row.symbol != change.symbol:
                    raise ValueError("display row belongs to another symbol")
                if change.ticker24h is not None:
                    _trade_ticker(change.ticker24h, change.symbol, self.as_of_mono_ns)
            elif change.kind is td.TradeDisplayKind.UNAVAILABLE:
                if change.ticker24h is not None or (
                    self.row is not None and self.row.symbol != change.symbol
                ):
                    raise ValueError("unavailable display event has mixed data")
            elif (
                self.row is None or self.row.symbol != change.symbol or change.ticker24h is not None
            ):
                raise ValueError("selected display event needs its matching row")
        elif self.display is not None or (self.row is not None) != (
            self.kind in {"TOP", "MARK", "VERDICT", "UNIVERSE"}
        ):
            raise ValueError("symbol event and row come together")
        return self


class TradeUniverseReply(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["trade.universe"]
    page: td.TradeUniversePage

    @model_validator(mode="after")
    def bounded_page(self) -> Self:
        _trade_page(self.page)
        return self


class TradeDetailReply(_Wire):
    v: Literal[1]
    request_id: _RequestId
    verb: Literal["trade.detail"]
    symbol: SymbolName
    detail: td.TradeSymbolDetail | None

    @model_validator(mode="after")
    def bounded_detail(self) -> Self:
        if self.detail is not None:
            if self.detail.record.symbol != self.symbol:
                raise ValueError("detail belongs to another requested symbol")
            _trade_detail(self.detail)
        return self


class ErrorReply(_Wire):
    v: Literal[1]
    request_id: _RequestId | None
    verb: Literal["error"]
    code: Literal["BAD_REQUEST", "UNAVAILABLE", "LIMIT", "PAGE_REVISION_CHANGED"]


_TRADE_SYMBOL: Final = TypeAdapter(SymbolName)
_TRADE_BOOK_LEVELS: Final = 20
_TRADE_CLOSED_BARS: Final = 120
_TRADE_PRINTS: Final = 50
_TRADE_CONNECTION_CHARS: Final = 256


def _wire_nat(value: int) -> None:
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ValueError("invalid display integer")


def _wire_receipt(value: int | None, now: int) -> None:
    if value is not None:
        _wire_nat(value)
        if value > now:
            raise ValueError("display receipt is after its projection")


def _trade_ticker(observed: td.ObservedTicker24h | None, symbol: str, now: int) -> None:
    if observed is None:
        return
    tick = observed.ticker
    if tick.symbol != symbol:
        raise ValueError("ticker belongs to another symbol")
    _wire_receipt(observed.received_mono_ns, now)
    for number in (
        tick.open_time_ms,
        tick.close_time_ms,
        tick.first_trade_id,
        tick.last_trade_id,
        tick.trade_count,
    ):
        _wire_nat(number)
    if tick.open_time_ms > tick.close_time_ms or tick.first_trade_id > tick.last_trade_id:
        raise ValueError("invalid display ticker range")
    if any(
        value < 0
        for value in (
            tick.weighted_average_price,
            tick.last_price,
            tick.last_quantity,
            tick.open_price,
            tick.high_price,
            tick.low_price,
            tick.volume,
            tick.counter_volume,
        )
    ):
        raise ValueError("negative unsigned display ticker")
    if tick.event_ms is not None:
        _wire_nat(tick.event_ms)
    if observed.source is DataSource.STREAM and observed.connection is None:
        raise ValueError("stream display has no source connection")
    if (observed.connection is None) != (observed.generation is None):
        raise ValueError("display connection and generation come together")
    if (
        observed.connection is not None
        and not 0 < len(observed.connection) <= _TRADE_CONNECTION_CHARS
    ):
        raise ValueError("invalid display connection")
    if observed.generation is not None:
        _wire_nat(observed.generation)


def _trade_row(row: td.TradeUniverseRow, now: int) -> None:
    if row.snapshot.record != row.record or row.verdict.symbol != row.record.symbol:
        raise ValueError("display row has mixed contracts")
    if not row.record.is_trading:
        raise ValueError("display universe row is not trading")
    _trade_ticker(row.ticker24h, row.record.symbol, now)
    if row.ticker24h is not None and row.ticker24h.ticker.venue is not row.record.venue:
        raise ValueError("display ticker has another venue")


def _trade_page(page: td.TradeUniversePage) -> None:
    _wire_nat(page.as_of_mono_ns)
    _wire_nat(page.revision)
    if len(page.rows) > MAX_SYMBOLS:
        raise ValueError("display page is too large")
    symbols = tuple(row.record.symbol for row in page.rows)
    if tuple(sorted(set(symbols))) != symbols:
        raise ValueError("display page symbols are not strictly ordered")
    if page.next_after is not None and (not symbols or page.next_after != symbols[-1]):
        raise ValueError("display page cursor has no matching final row")
    for row in page.rows:
        _trade_row(row, page.as_of_mono_ns)


def _trade_book(detail: td.TradeSymbolDetail) -> None:
    book = detail.book
    if book is None:
        return
    if (
        book.symbol != detail.record.symbol
        or max(len(book.bids), len(book.asks)) > _TRADE_BOOK_LEVELS
    ):
        raise ValueError("invalid display book scope")
    _wire_nat(book.version)
    _wire_nat(book.last_update_id)
    for side, reverse in ((book.bids, True), (book.asks, False)):
        prices = tuple(level[0] for level in side)
        if prices != tuple(sorted(set(prices), reverse=reverse)):
            raise ValueError("display book levels are not strictly ordered")
        if any(price <= 0 or quantity <= 0 for price, quantity in side):
            raise ValueError("invalid display book level")


def _trade_detail(detail: td.TradeSymbolDetail) -> None:
    _wire_nat(detail.as_of_mono_ns)
    _trade_row(
        td.TradeUniverseRow(
            record=detail.record,
            snapshot=detail.snapshot,
            verdict=detail.verdict,
            ticker24h=detail.ticker24h,
        ),
        detail.as_of_mono_ns,
    )
    _trade_book(detail)
    if len(detail.closed_candles) > _TRADE_CLOSED_BARS or len(detail.recent_trades) > _TRADE_PRINTS:
        raise ValueError("display history is too large")
    for reading in (
        detail.book_verified_mono_ns,
        detail.candle_observed_mono_ns,
        detail.forming_received_mono_ns,
    ):
        _wire_receipt(reading, detail.as_of_mono_ns)
    if any(
        candle.symbol != detail.record.symbol
        or not candle.closed
        or candle.timeframe is not Timeframe.M1
        or candle.kind is not CandleKind.TRADE
        for candle in detail.closed_candles
    ):
        raise ValueError("invalid closed display candle")
    if detail.forming_candle is not None and (
        detail.forming_candle.symbol != detail.record.symbol
        or detail.forming_candle.closed
        or detail.forming_candle.timeframe is not Timeframe.M1
        or detail.forming_candle.kind is not CandleKind.TRADE
    ):
        raise ValueError("invalid forming display candle")
    for observed in detail.recent_trades:
        trade = observed.trade
        if trade.symbol != detail.record.symbol or observed.venue is not detail.record.venue:
            raise ValueError("display print belongs to another contract")
        if (
            trade.price < 0
            or trade.quantity < 0
            or (trade.normal_quantity is not None and trade.normal_quantity < 0)
        ):
            raise ValueError("invalid unsigned display print")
        _wire_receipt(observed.received_mono_ns, detail.as_of_mono_ns)
        for number in (
            observed.generation,
            trade.event_ms,
            trade.trade_ms,
            trade.aggregate_id,
            trade.first_trade_id,
            trade.last_trade_id,
        ):
            _wire_nat(number)
        if (
            not 0 < len(observed.connection) <= _TRADE_CONNECTION_CHARS
            or trade.first_trade_id > trade.last_trade_id
        ):
            raise ValueError("invalid display print source")
    if detail.open_interest is not None:
        observed_interest = detail.open_interest
        interest = observed_interest.interest
        if (
            interest.symbol != detail.record.symbol
            or interest.venue is not detail.record.venue
            or interest.quantity < 0
        ):
            raise ValueError("invalid display open interest")
        _wire_nat(interest.exchange_ms)
        _wire_receipt(observed_interest.received_mono_ns, detail.as_of_mono_ns)


CoreRequest = (
    HealthRequest | SnapshotRequest | SubscribeRequest | TradeUniverseRequest | TradeDetailRequest
)
CoreReply = (
    HealthReply
    | SnapshotReply
    | Subscribed
    | MarketUpdate
    | TradeUniverseReply
    | TradeDetailReply
    | ErrorReply
)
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
        document = value.model_dump(mode="python")
        # These two additive defaults preserve the actual external field presence:
        # old requests/replies retain their canonical bytes; new explicit fields remain explicit.
        if (
            isinstance(value, SubscribeRequest)
            and not value.details
            and "details" not in value.model_fields_set
        ):
            document.pop("details")
        if (
            isinstance(value, MarketUpdate)
            and value.display is None
            and "display" not in value.model_fields_set
        ):
            document.pop("display")
        payload = canonical_bytes(document)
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


def market_channel_request(
    symbols: tuple[str, ...], request_id: str, *, details: bool = False
) -> bytes:
    """Encode one bounded market.subscribe request, never a caller-selected verb."""
    if type(symbols) is not tuple or any(type(symbol) is not str for symbol in symbols):
        raise ValueError("invalid message")
    if type(details) is not bool:
        raise ValueError("invalid message")
    if details:
        return encode_request(
            SubscribeRequest(
                v=1, request_id=request_id, verb="market.subscribe", symbols=symbols, details=True
            )
        )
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


def trade_universe_request(
    request_id: str,
    *,
    after: str | None = None,
    revision: int | None = None,
    limit: int = MAX_SYMBOLS,
) -> bytes:
    return encode_request(
        TradeUniverseRequest(
            v=1,
            request_id=request_id,
            verb="trade.universe",
            after=after,
            revision=revision,
            limit=limit,
        )
    )


def trade_detail_request(request_id: str, symbol: str) -> bytes:
    return encode_request(
        TradeDetailRequest(v=1, request_id=request_id, verb="trade.detail", symbol=symbol)
    )


def trade_universe_state(
    frame: bytes,
    request_id: str,
    *,
    after: str | None = None,
    revision: int | None = None,
    limit: int = MAX_SYMBOLS,
) -> td.TradeUniversePage:
    value = decode_reply(frame)
    if (
        isinstance(value, ErrorReply)
        and value.request_id == request_id
        and value.code == "PAGE_REVISION_CHANGED"
    ):
        raise TradePageChangedError("trade listing revision changed")
    if not isinstance(value, TradeUniverseReply) or value.request_id != request_id:
        raise WireError("invalid trade universe reply")
    page = value.page
    if (
        len(page.rows) > limit
        or (revision is not None and page.revision != revision)
        or (after is not None and any(row.record.symbol <= after for row in page.rows))
    ):
        raise WireError("trade universe differs from its request scope")
    return page


def trade_detail_state(frame: bytes, request_id: str, symbol: str) -> td.TradeSymbolDetail | None:
    value = decode_reply(frame)
    if (
        not isinstance(value, TradeDetailReply)
        or value.request_id != request_id
        or value.symbol != symbol
    ):
        raise WireError("invalid trade detail reply")
    return value.detail
