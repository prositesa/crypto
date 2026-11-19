"""Native market originals and producer ports, never an ENTRY permission token.

Public frames are detached historical inspection. Actual registered producer
operations and the existing repository's private root own source association.
Raw host REST times remain unmapped; no capture renews a receipt or judgment.
"""

from _thread import LockType
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields, is_dataclass
from decimal import Decimal
from enum import Enum, StrEnum
from itertools import repeat
from math import isfinite
from operator import attrgetter, is_
from threading import Lock
from types import FunctionType, UnionType
from typing import (
    Annotated,
    Any,
    Final,
    Literal,
    Protocol,
    TypeAliasType,
    Union,
    cast,
    get_args,
    get_origin,
    get_type_hints,
)

from pydantic import BaseModel

from trader_domain.candles import Candle, CandleGap, Timeframe
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import (
    BookTop,
    DataSource,
    Listing,
    MarkPriceTick,
    SessionState,
    SymbolSnapshot,
    TradingSchedule,
)
from trader_domain.market_quality import (
    BookFacts,
    BookPolicy,
    ConnectionFacts,
    GlobalVerdict,
    QualityPolicy,
    RestProof,
    SeriesFacts,
    SymbolVerdict,
)
from trader_domain.order_book import BookView
from trader_domain.quality_publication import (
    NativeQualityPassPublication,
    NativeQualityUnavailableError,
    QualityPassPublication,
    _NativeQualityHistory,
    copy_global_verdict,
    copy_quality_pass,
    copy_symbol_verdict,
)
from trader_domain.risk_inputs import InstrumentRiskListing, InstrumentRiskSpec
from trader_domain.venues import InstrumentKey, VenueId, require_binance_segment

_VARIADIC_TUPLE_ANNOTATION_ARITY: Final = 2  # tuple[T, ...]: type and Ellipsis.


class OriginalTimeBasis(StrEnum):
    """The actual clock coordinate of current REST fetched timestamps."""

    HOST_UTC_UNMAPPED = "HOST_UTC_UNMAPPED"


class MarketSeriesSource(StrEnum):
    """Absence and diagnostic candle donors never imply owned native bars."""

    ABSENT = "ABSENT"
    NATIVE = "NATIVE"
    DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"


class MarketSourcePublishStatus(StrEnum):
    """An actual root install or a consumed unsuccessful positive attempt."""

    PUBLISHED = "PUBLISHED"
    STALE = "STALE"


class MarketControlKind(StrEnum):
    """Fixed conservative events; no event grants favorable permission."""

    LISTING_CHANGED = "LISTING_CHANGED"
    SESSION_CHANGED = "SESSION_CHANGED"
    LINK_LOST = "LINK_LOST"
    LINK_STOPPED = "LINK_STOPPED"
    STORE_INVALIDATED = "STORE_INVALIDATED"
    BOOK_UNAVAILABLE = "BOOK_UNAVAILABLE"
    PROOF_UNAVAILABLE = "PROOF_UNAVAILABLE"
    SERIES_UNAVAILABLE = "SERIES_UNAVAILABLE"
    SOURCE_REPLACED = "SOURCE_REPLACED"
    LEGACY_QUALITY_REPLACED = "LEGACY_QUALITY_REPLACED"
    QUALITY_CLOSED = "QUALITY_CLOSED"
    RISK_LISTING_REFRESH = "RISK_LISTING_REFRESH"


def _typed(value: object, annotation: object) -> object:  # noqa: C901, PLR0911
    """Check original native types before reconstruction can supply defaults."""
    if isinstance(annotation, TypeAliasType):
        return _typed(value, annotation.__value__)
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is Annotated:
        return _typed(value, args[0])
    if origin in (UnionType, Union):
        for alternative in args:
            try:
                return _typed(value, alternative)
            except (TypeError, ValueError):
                continue
        raise TypeError("a native original field has the wrong union member")
    if origin is Literal:
        if any(type(value) is type(item) and value == item for item in args):
            return value
        raise TypeError("an original literal field changed")
    if origin is tuple:
        if type(value) is not tuple:
            raise TypeError("an exact original tuple is required")
        if len(args) == _VARIADIC_TUPLE_ANNOTATION_ARITY and args[1] is Ellipsis:
            return tuple(_typed(item, args[0]) for item in value)
        if len(value) != len(args):
            raise ValueError("an original tuple has the wrong arity")
        return tuple(_typed(item, kind) for item, kind in zip(value, args, strict=True))
    if not isinstance(annotation, type) or type(value) is not annotation:
        raise TypeError("an exact original native field type is required")
    return _clone(value)


def _model_fields(value: BaseModel) -> dict[str, object]:
    kind = type(value)
    raw = vars(value)
    allowed_cache = {"_index"} if kind is Listing else set()
    if (
        any(type(key) is not str for key in raw)
        or not set(kind.model_fields) <= set(raw)
        or set(raw) - set(kind.model_fields) - allowed_cache
        or value.__pydantic_extra__ is not None
        or value.__pydantic_private__ is not None
    ):
        raise ValueError("all original model fields and no undeclared fields are required")
    return {
        name: _typed(raw[name], descriptor.annotation)
        for name, descriptor in kind.model_fields.items()
    }


def _same_native(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is Decimal and type(right) is Decimal:
        return left.as_tuple() == right.as_tuple()
    if isinstance(left, BaseModel) and isinstance(right, BaseModel):
        return all(
            _same_native(getattr(left, name), getattr(right, name))
            for name in type(left).model_fields
        )
    if is_dataclass(left) and not isinstance(left, type):
        return all(
            _same_native(getattr(left, item.name), getattr(right, item.name))
            for item in fields(left)
        )
    if type(left) is tuple and type(right) is tuple:
        return len(left) == len(right) and all(
            _same_native(first, second) for first, second in zip(left, right, strict=True)
        )
    return bool(left == right)


def _clone(value: object) -> object:  # noqa: C901, PLR0911, PLR0912 - closed native type dispatch
    kind = type(value)
    if (
        kind is OwnedInstrument
        or kind is OwnedSchedule
        or kind is OwnedSession
        or kind is OwnedSeries
    ):
        # Construct once from the raw fields: the original strict post-init performs every
        # nested _typed copy, so precloning the fields here would repeat that whole copy.
        try:
            raw = {item.name: getattr(value, item.name) for item in fields(kind)}
        except AttributeError as error:
            raise ValueError("an original declared dataclass field is missing") from error
        return cast("Callable[..., object]", kind)(**raw)
    if value is None or kind in (str, int, bool):
        return value
    if kind is Decimal:
        return value  # Decimal is immutable; preserve its exact coefficient/exponent.
    if kind is float:
        if not isfinite(cast("float", value)):
            raise ValueError("a native scalar cannot be NaN or infinite")
        return value
    if isinstance(value, Enum):
        return value
    if kind is QualityPassPublication:
        return copy_quality_pass(value)
    if kind is SymbolVerdict:
        return copy_symbol_verdict(value)
    if kind is GlobalVerdict:
        return copy_global_verdict(value)
    if isinstance(value, BaseModel):
        if kind not in (
            Listing,
            ContractRecord,
            QualityPolicy,
            BookPolicy,
            InstrumentRiskListing,
            InstrumentRiskSpec,
        ):
            raise TypeError("unsupported original market model")
        copied = kind.model_validate(_model_fields(value), strict=True)
        if not _same_native(value, copied):
            raise ValueError("model reconstruction changed an original native field")
        return copied
    if is_dataclass(value) and not isinstance(value, type):
        if kind not in (
            BookTop,
            MarkPriceTick,
            SessionState,
            SymbolSnapshot,
            TradingSchedule,
            ConnectionFacts,
            BookView,
            BookFacts,
            RestProof,
            Candle,
            CandleGap,
            SeriesFacts,
            InstrumentKey,
            OwnedListing,
            OwnedRiskListing,
            OwnedSchedule,
            OwnedSession,
            OwnedInstrument,
            OwnedConnection,
            OwnedBook,
            OwnedSeries,
            OwnedContractPrice,
            OwnedInvalidation,
            MarketSourceFrame,
            _ListingUpdate,
            _RiskListingUpdate,
            _ScheduleUpdate,
            _InstrumentUpdate,
            _ConnectionUpdate,
            _BookUpdate,
            _SeriesUpdate,
            _SeriesContractPriceUpdate,
            _WatchUpdate,
            _SeriesBindingUpdate,
            _QualityUpdate,
            _InvalidationUpdate,
        ):
            raise TypeError("unsupported original market dataclass")
        hints = dict(kind.__annotations__)
        try:
            raw = {
                item.name: _typed(getattr(value, item.name), hints[item.name])
                for item in fields(value)
            }
        except AttributeError as exc:
            raise ValueError("an original declared dataclass field is missing") from exc
        return cast("Callable[..., object]", kind)(**raw)
    raise TypeError("unsupported original market value")


def _copy_market_value[T](value: object, kind: type[T]) -> T:
    if type(value) is not kind:
        raise TypeError(f"an exact {kind.__name__} is required")
    return cast("T", _clone(value))


def _checked_fields(value: object) -> None:
    if not is_dataclass(value) or isinstance(value, type):
        raise TypeError("a native market dataclass is required")
    # These two original classes have only resolved own annotations and an
    # unannotated base. Their native producer fences authenticate that defining
    # surface before construction. Take a fresh mapping, never a schema cache.
    hints = (
        dict(type(value).__annotations__)
        if type(value) is OwnedInstrument or type(value) is OwnedSchedule
        else get_type_hints(type(value))
    )
    # Check nested originals before a constructor can fill defaults. Do not
    # clone self: reconstruction would recursively call its post-init again.
    for item in fields(value):
        object.__setattr__(value, item.name, _typed(getattr(value, item.name), hints[item.name]))


class _CheckedValue:
    __slots__ = ()

    def __post_init__(self) -> None:
        _checked_fields(self)


@dataclass(frozen=True, slots=True)
class OwnedListing(_CheckedValue):
    listing: Listing
    accepted_mono_ns: int
    read_time_basis: OriginalTimeBasis


@dataclass(frozen=True, slots=True)
class OwnedRiskListing(_CheckedValue):
    """Detached native filters in their original, still unmapped host time."""

    listing: InstrumentRiskListing
    read_time_basis: OriginalTimeBasis

    def __post_init__(self) -> None:
        _checked_fields(self)
        require_binance_segment(self.listing.venue)
        if self.read_time_basis is not OriginalTimeBasis.HOST_UTC_UNMAPPED:
            raise ValueError("native risk filters retain their original unmapped host time")


@dataclass(frozen=True, slots=True)
class OwnedSession(_CheckedValue):
    state: SessionState
    received_mono_ns: int
    received_host_utc_ns: int
    source: DataSource


@dataclass(frozen=True, slots=True)
class OwnedSchedule(_CheckedValue):
    schedule: TradingSchedule
    accepted_mono_ns: int
    read_time_basis: OriginalTimeBasis
    selected_sessions: tuple[OwnedSession, ...]


@dataclass(frozen=True, slots=True)
class OwnedInstrument(_CheckedValue):
    snapshot: SymbolSnapshot
    top_connection: str | None
    mark_connection: str | None
    book_connection: str | None
    tracked_since_mono_ns: int
    activity_rate_per_s: float
    activity_evaluated_mono_ns: int


@dataclass(frozen=True, slots=True)
class OwnedConnection(_CheckedValue):
    name: str
    generation: int | None
    facts: ConnectionFacts


@dataclass(frozen=True, slots=True)
class OwnedBook(_CheckedValue):
    key: InstrumentKey
    view: BookView | None
    facts: BookFacts | None
    proofs: tuple[RestProof, ...]
    connection: str | None
    source_generation: int | None
    receipt_mono_ns: int | None


@dataclass(frozen=True, slots=True)
class OwnedContractPrice(_CheckedValue):
    """One accepted raw1m close PRICE scalar, never a closed decision bar."""

    key: InstrumentKey
    price: Decimal
    event_ms: int
    received_mono_ns: int
    received_utc_ns: int
    open_time_ms: int
    closed: bool
    connection: str | None = None
    generation: int | None = None
    frame_sequence: int | None = None

    def __post_init__(self) -> None:
        _checked_fields(self)
        require_binance_segment(self.key.segment)
        if (
            not self.price.is_finite()
            or self.price <= 0
            or min(self.event_ms, self.received_mono_ns, self.received_utc_ns, self.open_time_ms)
            < 0
            or self.open_time_ms % Timeframe.M1.milliseconds
            or self.event_ms < self.open_time_ms
        ):
            raise ValueError("an original positive raw1m price and its reception are required")
        attached = (self.connection, self.generation, self.frame_sequence)
        if any(value is not None for value in attached) and (
            self.connection is None
            or not self.connection
            or self.generation is None
            or self.generation <= 0
            or self.frame_sequence is None
            or self.frame_sequence <= 0
        ):
            raise ValueError("a complete actual serving stream identity is required")


@dataclass(frozen=True, slots=True)
class OwnedSeries(_CheckedValue):
    key: InstrumentKey
    timeframe: Timeframe
    closed: tuple[Candle, ...]
    count: int
    first_open_ms: int | None
    last_open_ms: int | None
    gaps: tuple[CandleGap, ...]
    incomplete: bool
    facts: SeriesFacts
    original_observed_mono_ns: int | None
    contract_price: OwnedContractPrice | None = None


@dataclass(frozen=True, slots=True)
class OwnedInvalidation(_CheckedValue):
    reason: str
    at_mono_ns: int
    symbols: int
    epoch: int


@dataclass(frozen=True, slots=True)
class MarketSourceFrame(_CheckedValue):
    """Detached historical originals; private root lineage controls availability."""

    source: VenueId
    quality_policy: QualityPolicy
    book_policy: BookPolicy
    listings: tuple[OwnedListing, ...]
    schedule: OwnedSchedule | None
    instruments: tuple[OwnedInstrument, ...]
    connections: tuple[OwnedConnection, ...]
    books: tuple[OwnedBook, ...]
    series: tuple[OwnedSeries, ...]
    watched: tuple[str, ...]
    quality: QualityPassPublication | None
    legacy_verdicts: tuple[tuple[str, SymbolVerdict], ...]
    legacy_global: GlobalVerdict | None
    last_invalidation: OwnedInvalidation | None
    store_epoch: int
    series_source: MarketSeriesSource


class MarketSourceRead(Protocol):
    def capture(self) -> MarketSourceFrame | None:
        """Copy one captured historical root outside its lock, without time reads."""
        ...

    def capture_risk_listing(self, venue: ContractVenue) -> OwnedRiskListing | None:
        """Copy historical filters only; never grant current source authority."""
        ...


class MarketQualityPass(Protocol):
    def publish(self) -> MarketSourcePublishStatus:
        """Consume only the fixed Store's actual completed private candidate."""
        ...


class MarketSourceWriter(Protocol):
    def publish_listing(self, venue: ContractVenue) -> MarketSourcePublishStatus: ...
    def publish_schedule(self) -> MarketSourcePublishStatus: ...
    def publish_instrument(self, symbol: str) -> MarketSourcePublishStatus: ...
    def publish_book(self, symbol: str) -> MarketSourcePublishStatus: ...
    def publish_connections(self) -> MarketSourcePublishStatus: ...
    def publish_series(self, symbol: str, timeframe: Timeframe) -> MarketSourcePublishStatus: ...
    def publish_candle_binding(self) -> MarketSourcePublishStatus: ...
    def begin_quality_pass(self) -> MarketQualityPass: ...
    def close_control(self, kind: MarketControlKind, *, symbols: tuple[str, ...]) -> None: ...
    def _source_begin(
        self, invocation: "_ProducerInvocation", control: MarketControlKind | None
    ) -> object | None: ...

    def _source_complete(self, invocation: "_ProducerInvocation") -> MarketSourcePublishStatus: ...

    def _source_abort(self, invocation: "_ProducerInvocation") -> None: ...


class _SourceFamily(StrEnum):
    LISTING = "LISTING"
    SCHEDULE = "SCHEDULE"
    SESSION = "SESSION"
    CONNECTION = "CONNECTION"
    INSTRUMENT = "INSTRUMENT"
    BOOK = "BOOK"
    PROOF = "PROOF"
    SERIES = "SERIES"
    CANDLE_BINDING = "CANDLE_BINDING"
    QUALITY = "QUALITY"
    RISK_LISTING = "RISK_LISTING"


@dataclass(slots=True, eq=False)
class _ProducerInvocation:
    operations: "_SourceOperations"
    owner: object
    family: _SourceFamily
    key: tuple[str, ...]
    callsite: str
    revision: int
    expected_root: object | None = None
    ended: bool = False
    aborted: bool = False


@dataclass(frozen=True, slots=True)
class _ListingUpdate:
    value: OwnedListing


@dataclass(frozen=True, slots=True)
class _RiskListingUpdate:
    value: OwnedRiskListing


@dataclass(frozen=True, slots=True)
class _ScheduleUpdate:
    value: OwnedSchedule | None


@dataclass(frozen=True, slots=True)
class _InstrumentUpdate:
    key: InstrumentKey
    value: OwnedInstrument | None


@dataclass(frozen=True, slots=True)
class _ConnectionUpdate:
    name: str
    value: OwnedConnection | None


@dataclass(frozen=True, slots=True)
class _BookUpdate:
    key: InstrumentKey
    value: OwnedBook | None


@dataclass(frozen=True, slots=True)
class _SeriesUpdate:
    key: InstrumentKey
    timeframe: Timeframe
    value: OwnedSeries | None


@dataclass(frozen=True, slots=True)
class _SeriesPassUpdate:
    """Same synchronous Store reads; the terminal's one strict copy detaches them.

    The fields mirror OwnedSeries in its order. It is producer DATA only.
    """

    key: InstrumentKey
    timeframe: Timeframe
    closed: tuple[Candle, ...]
    count: int
    first_open_ms: int | None
    last_open_ms: int | None
    gaps: tuple[CandleGap, ...]
    incomplete: bool
    facts: SeriesFacts
    original_observed_mono_ns: int | None
    contract_price: OwnedContractPrice | None


@dataclass(frozen=True, slots=True)
class _SeriesContractPriceUpdate:
    key: InstrumentKey
    value: OwnedContractPrice | None


@dataclass(frozen=True, slots=True)
class _WatchUpdate:
    value: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _SeriesBindingUpdate:
    value: MarketSeriesSource


@dataclass(frozen=True, slots=True)
class _QualityUpdate:
    publication: QualityPassPublication | None
    verdicts: tuple[tuple[str, SymbolVerdict], ...]
    global_verdict: GlobalVerdict | None


@dataclass(frozen=True, slots=True)
class _InstrumentPassUpdate:
    """Same synchronous producer inputs; the final Owned constructor detaches them."""

    symbol: str
    snapshot: SymbolSnapshot
    top_connection: str | None
    mark_connection: str | None
    book_connection: str | None
    tracked_since_mono_ns: int
    activity_rate_per_s: float
    activity_evaluated_mono_ns: int


@dataclass(frozen=True, slots=True)
class _SchedulePassUpdate:
    schedule: TradingSchedule | None
    accepted_mono_ns: int | None
    read_time_basis: OriginalTimeBasis
    selected_sessions: tuple[OwnedSession, ...]


@dataclass(frozen=True, slots=True)
class _QualityPassUpdate:
    """Store-prepared DATA; producer completion supplies all publication authority."""

    publication: QualityPassPublication


@dataclass(frozen=True, slots=True)
class _NativeQualityUpdate:
    publication: NativeQualityPassPublication
    post_history: _NativeQualityHistory
    predecessor_history: _NativeQualityHistory


@dataclass(frozen=True, slots=True)
class _InvalidationUpdate:
    value: OwnedInvalidation
    store_epoch: int


type _MarketUpdate = (
    _ListingUpdate
    | _RiskListingUpdate
    | _ScheduleUpdate
    | _InstrumentUpdate
    | _ConnectionUpdate
    | _BookUpdate
    | _SeriesUpdate
    | _SeriesPassUpdate
    | _SeriesContractPriceUpdate
    | _WatchUpdate
    | _SeriesBindingUpdate
    | _QualityUpdate
    | _QualityPassUpdate
    | _InstrumentPassUpdate
    | _SchedulePassUpdate
    | _NativeQualityUpdate
    | _InvalidationUpdate
)


@dataclass(slots=True, eq=False)
class _ProducerCompletion:
    invocation: _ProducerInvocation
    updates: tuple[_MarketUpdate, ...]
    claimed: bool = False


@dataclass(frozen=True, slots=True)
class _MarketDelta:
    completion: _ProducerCompletion
    updates: tuple[_MarketUpdate, ...]


class _OperationSink(Protocol):
    def _source_begin(
        self, invocation: _ProducerInvocation, control: MarketControlKind | None
    ) -> object | None: ...

    def _source_complete(self, invocation: _ProducerInvocation) -> MarketSourcePublishStatus: ...
    def _source_abort(self, invocation: _ProducerInvocation) -> None: ...


class _RiskListingValidationSink(Protocol):
    """Fixed native terminal validation, separate from legacy writer ports."""

    def _source_validate(self, invocation: _ProducerInvocation) -> None: ...


@dataclass(slots=True)
class _ProducerSlot:
    revision: int = 0
    active: list[_ProducerInvocation] = field(default_factory=list)
    pending: _ProducerCompletion | None = None
    closed: bool = False


class _SourceOperations:
    """Private native producer bookkeeping; no caller completion/repair API."""

    def __init__(self, owner: object) -> None:
        self._owner = owner
        self._sink: _OperationSink | None = None
        self._slots: dict[tuple[_SourceFamily, tuple[str, ...]], _ProducerSlot] = {}
        self._revision = 0
        self._active = 0

    def _bind(self, sink: _OperationSink) -> None:
        if self._sink is not None:
            raise RuntimeError("the native producer sink is already bound")
        self._sink = sink

    def _begin(
        self,
        family: _SourceFamily,
        key: tuple[str, ...],
        callsite: str,
        control: MarketControlKind | None = None,
    ) -> _ProducerInvocation:
        if (
            type(family) is not _SourceFamily
            or type(key) is not tuple
            or not key
            or any(type(item) is not str for item in key)
            or type(callsite) is not str
            or not callsite
            or (control is not None and type(control) is not MarketControlKind)
        ):
            raise TypeError("exact native producer scope and callsite required")
        slot = self._slots.setdefault((family, key), _ProducerSlot())
        self._revision += 1
        slot.revision += 1
        slot.pending = None
        slot.closed = slot.closed or control is not None
        invocation = _ProducerInvocation(self, self._owner, family, key, callsite, slot.revision)
        slot.active.append(invocation)
        self._active += 1
        try:
            if self._sink is not None:
                invocation.expected_root = self._sink._source_begin(invocation, control)  # noqa: SLF001 - fixed private native protocol
        except BaseException:
            invocation.aborted = True
            slot.closed = True
            self._end(invocation)
            raise
        return invocation

    def _current(self, invocation: _ProducerInvocation) -> bool:
        slot = self._slots.get((invocation.family, invocation.key))
        return (
            invocation.operations is self
            and invocation.owner is self._owner
            and not invocation.ended
            and not invocation.aborted
            and slot is not None
            and slot.revision == invocation.revision
            and len(slot.active) == 1
            and slot.active[0] is invocation
        )

    def _stage(
        self, invocation: _ProducerInvocation, updates: tuple[_MarketUpdate, ...]
    ) -> _ProducerCompletion | None:
        if not self._current(invocation) or invocation.expected_root is None:
            return None
        slot = self._slots[(invocation.family, invocation.key)]
        if slot.pending is not None:
            return None
        completed = _ProducerCompletion(invocation, updates)
        slot.pending = completed
        return completed

    def _claim(self, family: _SourceFamily, key: tuple[str, ...]) -> _ProducerCompletion | None:
        slot = self._slots.get((family, key))
        completed = None if slot is None else slot.pending
        if completed is None or completed.claimed or not self._current(completed.invocation):
            return None
        completed.claimed = True
        return completed

    def _valid(self, completed: _ProducerCompletion) -> bool:
        invocation = completed.invocation
        slot = self._slots.get((invocation.family, invocation.key))
        return (
            type(completed) is _ProducerCompletion
            and self._current(invocation)
            and completed.claimed
            and slot is not None
            and slot.pending is completed
        )

    def _discard(self, completed: _ProducerCompletion) -> None:
        invocation = completed.invocation
        slot = self._slots.get((invocation.family, invocation.key))
        if slot is not None and slot.pending is completed:
            slot.pending = None

    def _validate_risk_listing(self, invocation: _ProducerInvocation) -> None:
        """Recheck the actual held native terminal after all final copies."""
        if (
            type(invocation) is not _ProducerInvocation
            or invocation.family is not _SourceFamily.RISK_LISTING
            or not self._current(invocation)
            or self._sink is None
        ):
            raise RuntimeError("the current bound risk-listing invocation is required")
        cast("_RiskListingValidationSink", self._sink)._source_validate(invocation)  # noqa: SLF001 - fixed registered native sink

    def _complete(self, invocation: _ProducerInvocation) -> MarketSourcePublishStatus:
        if self._sink is None:
            return MarketSourcePublishStatus.STALE
        if not self._current(invocation):
            self._abort(invocation)
            return MarketSourcePublishStatus.STALE
        try:
            result = self._sink._source_complete(invocation)  # noqa: SLF001
        except BaseException:
            self._abort(invocation)
            raise
        if result is not MarketSourcePublishStatus.PUBLISHED:
            self._abort(invocation)
        else:
            self._slots[(invocation.family, invocation.key)].closed = False
        return result

    def _abort(self, invocation: _ProducerInvocation) -> None:
        if invocation.operations is not self or invocation.aborted or invocation.ended:
            return
        invocation.aborted = True
        slot = self._slots[(invocation.family, invocation.key)]
        slot.closed = True
        slot.pending = None
        if self._sink is not None:
            self._sink._source_abort(invocation)  # noqa: SLF001

    def _end(self, invocation: _ProducerInvocation) -> None:
        if invocation.operations is not self or invocation.ended:
            return
        slot = self._slots[(invocation.family, invocation.key)]
        if invocation in slot.active:
            slot.active.remove(invocation)
            self._active -= 1
        if slot.pending is not None and slot.pending.invocation is invocation:
            slot.pending = None
        invocation.ended = True


# Native metadata only: the existing eight-position operation lease is unchanged.
type _NativeOperationLease = tuple[
    Callable[[], bool],
    Callable[[], bool],
    Callable[[], None],
    Callable[[], None],
    Callable[[], None],
    Callable[[], None],
    dict[str, Any],
    LockType,
]
type _NativeQualityRun = Callable[[object, object], NativeQualityPassPublication | None]
type _NativeQualityValidate = Callable[[object, _ProducerInvocation, _NativeQualityUpdate], bool]
type _NativeQualityLease = Callable[
    [object, _ProducerInvocation, _ProducerCompletion | None, object], _NativeOperationLease | None
]
type _NativeQualityOperations = tuple[
    type[object], _NativeQualityRun, _NativeQualityValidate, _NativeQualityLease
]
_NATIVE_QUALITY_LEASE_DISCARD: Final = 4
"""The existing native lease's off-lock discard action, not a new policy limit."""


def _make_native_quality_operation_binding() -> tuple[
    Callable[[type[object], _NativeQualityRun, _NativeQualityValidate, _NativeQualityLease], None],
    Callable[[], _NativeQualityOperations],
]:
    """One dependency-injection cell for the admin native quality operations.

    Lower layers reach the admin-defined run/validate/lease functions without an upward
    import. Import creates only this empty cell; reads are unavailable until the admin
    binding installs the operations. Rebinding the same operations is idempotent; a
    different second binding refuses.
    """
    binding_lock = Lock()
    operations: _NativeQualityOperations | None = None

    def bind(
        kind: type[object],
        run: _NativeQualityRun,
        validate: _NativeQualityValidate,
        lease: _NativeQualityLease,
    ) -> None:
        nonlocal operations
        with binding_lock:
            if operations is not None:
                if (
                    operations[0] is kind
                    and operations[1] is run
                    and operations[2] is validate
                    and operations[3] is lease
                ):
                    return
                raise RuntimeError("native quality operation metadata is already bound")
            operations = kind, run, validate, lease

    def read() -> _NativeQualityOperations:
        with binding_lock:
            if operations is None:
                raise NativeQualityUnavailableError(
                    "native quality operation metadata is not installed"
                )
            return operations

    return bind, read


_BIND_NATIVE_QUALITY_OPERATIONS, _READ_NATIVE_QUALITY_OPERATIONS = (
    _make_native_quality_operation_binding()
)


# SHIM-UNTIL-S17: paper_contract_prices (S05) reads the contract_price descriptor.
_CONTRACT_SERIES_SLOTS = tuple(
    (name, vars(OwnedSeries)[name])
    for name in (
        "key",
        "timeframe",
        "closed",
        "count",
        "first_open_ms",
        "last_open_ms",
        "gaps",
        "incomplete",
        "facts",
        "original_observed_mono_ns",
        "contract_price",
    )
)


_SERIES_FIELDS: Final = tuple(item.name for item in fields(OwnedSeries))


def _series_with_contract_price(
    original: OwnedSeries, value: OwnedContractPrice | None
) -> OwnedSeries:
    """Reuse ONLY this owned row's immutable history; copy the new scalar.

    The native controller calls this for an accepted producer completion. Reconstructing
    OwnedSeries normally would clone every historical Candle on each price tick. No
    history field is supplied by the scalar update.
    """
    if type(original) is not OwnedSeries:
        raise TypeError("the original owned series storage is required")
    copied = None if value is None else _copy_market_value(value, OwnedContractPrice)
    if original.timeframe is not Timeframe.M1 or (
        copied is not None and copied.key != original.key
    ):
        raise ValueError("a raw1m scalar belongs to this exact original series key")
    result = object.__new__(OwnedSeries)
    for name in _SERIES_FIELDS:
        object.__setattr__(
            result, name, copied if name == "contract_price" else getattr(original, name)
        )
    return result


# SHIM-UNTIL-S17: candle_store (S04) unpacks these three tuples; plain DATA, no checker.
_CONTRACT_SOURCE_OPERATIONS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "_begin",
        "_complete",
        "_abort",
        "_end",
        "_current",
        "_stage",
        "_claim",
        "_valid",
        "_discard",
    )
    for operation in (cast("FunctionType", vars(_SourceOperations)[name]),)
)


_CONTRACT_DATA_ROLES = tuple(
    (kind, name, operation, operation.__code__, operation.__globals__)
    for kind, names in (
        (OwnedContractPrice, ("__init__", "__post_init__")),
        (_SeriesContractPriceUpdate, ("__init__",)),
    )
    for name in names
    for operation in (cast("FunctionType", vars(kind)[name]),)
)

_CONTRACT_NATIVE_SOURCE_READ_ROLE = (
    _READ_NATIVE_QUALITY_OPERATIONS,
    _READ_NATIVE_QUALITY_OPERATIONS.__code__,
    _READ_NATIVE_QUALITY_OPERATIONS.__globals__,
)


# SHIM-UNTIL-S17: candle_store (S04) unpacks this 9-tuple per row; plain DATA, no checker.
_CONTRACT_VALUE_ROLES = tuple(
    (
        name,
        operation,
        operation.__code__,
        operation.__globals__,
        operation.__closure__,
        tuple(cell.cell_contents for cell in operation.__closure__ or ()),
        operation.__defaults__,
        operation.__kwdefaults__,
        tuple((operation.__kwdefaults__ or {}).items()),
    )
    for name in (
        "_copy_market_value",
        "_clone",
        "_typed",
        "_checked_fields",
        "_series_with_contract_price",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)


_CANDLE_FIELDS: Final = tuple(item.name for item in fields(Candle))
_CANDLE_TYPES: Final = tuple(Candle.__annotations__[name] for name in _CANDLE_FIELDS)
_CANDLE_VALUES: Final = attrgetter(*_CANDLE_FIELDS)
_CANDLE_DECIMALS: Final = attrgetter(
    *(name for name, kind in zip(_CANDLE_FIELDS, _CANDLE_TYPES, strict=True) if kind is Decimal)
)
_CANDLE_OPEN: Final = attrgetter("open_time_ms")


def _copy_series_history(held: OwnedSeries | None, item: object, hint: object) -> object:
    """Reuse an owned bar only when it equals the producer bar at the same open time.

    Every per-bar step is C level (no Python call per held bar), so the copy cost does not
    grow with the held history.
    """
    retained: dict[object, object] = {}
    if held is not None:
        owned = held.closed
        if type(owned) is tuple and all(map(is_, map(type, owned), repeat(Candle))):
            try:
                held_opens: tuple[object, ...] | None = tuple(map(_CANDLE_OPEN, owned))
            except AttributeError:
                held_opens = None
            if held_opens is not None and all(map(is_, map(type, held_opens), repeat(int))):
                retained = dict(zip(held_opens, owned, strict=True))
    opens: tuple[object, ...] | None = None
    if retained and type(item) is tuple and all(map(is_, map(type, item), repeat(Candle))):
        try:
            opens = tuple(map(_CANDLE_OPEN, item))
        except AttributeError:
            opens = None
    if not opens or not all(map(is_, map(type, opens), repeat(int))):
        # The original strict copy of every bar, with its original first error.
        return _typed(item, hint)
    bars: list[object] = []
    for bar, kept in zip(cast("tuple[Candle, ...]", item), map(retained.get, opens), strict=True):
        if kept is not None:
            pair: tuple[tuple[object, ...], tuple[object, ...]] | None
            try:
                pair = _CANDLE_VALUES(bar), _CANDLE_VALUES(kept)
            except AttributeError:
                pair = None
            # Exact types first, so every comparison below is a C-level native one.
            if (
                pair is not None
                and tuple(map(type, pair[0])) == _CANDLE_TYPES
                and tuple(map(type, pair[1])) == _CANDLE_TYPES
                and pair[0] == pair[1]
                and tuple(map(str, _CANDLE_DECIMALS(bar)))
                == tuple(map(str, _CANDLE_DECIMALS(kept)))
            ):
                bars.append(kept)
                continue
        bars.append(_typed(bar, Candle))
    return tuple(bars)


def _copy_series_pass(
    rows: Mapping[tuple[InstrumentKey, Timeframe], OwnedSeries], value: object
) -> _SeriesUpdate:
    """The terminal's one strict copy of a series pass, reusing exactly equal owned bars.

    A bar of the current owned row is reused only when it is an exact original Candle
    whose every field has the exact original type, the same value and, for a Decimal, the
    same text (digits, sign and exponent) as the exact producer Candle at the same open
    time: the bar the original strict constructor builds from that producer bar. Every
    other bar and every other field takes the original strict copy with its original
    errors and their order. Every field is a strict copy, so no OwnedSeries post-init runs.
    """
    if type(value) is not _SeriesPassUpdate:
        raise TypeError("an exact original series pass is required")
    # The same fresh resolved mapping the original post-init reads.
    hints = dict(OwnedSeries.__annotations__)
    copied: list[object] = []
    for name in _SERIES_FIELDS:
        item = getattr(value, name)
        if name == "closed":
            key = (cast("InstrumentKey", copied[0]), cast("Timeframe", copied[1]))
            copied.append(_copy_series_history(rows.get(key), item, hints[name]))
        else:
            copied.append(_typed(item, hints[name]))
    result = object.__new__(OwnedSeries)
    for name, item in zip(_SERIES_FIELDS, copied, strict=True):
        object.__setattr__(result, name, item)
    return _SeriesUpdate(cast("InstrumentKey", copied[0]), cast("Timeframe", copied[1]), result)


def _prepare_quality_pass(publication: QualityPassPublication) -> _QualityPassUpdate:
    """Store-prepared DATA; the risk terminal's strict copy detaches it."""
    return _QualityPassUpdate(publication)


def _copy_quality_update(value: object) -> _QualityUpdate:
    """The terminal's strict copy of a quality pass and its legacy verdict rows."""
    if type(value) is not _QualityPassUpdate:
        raise TypeError("an exact _QualityPassUpdate is required")
    publication = _copy_market_value(value.publication, QualityPassPublication)
    verdicts = tuple(
        (row.final.symbol, _copy_market_value(row.final, SymbolVerdict))
        for row in publication.rows
        if not row.final.excluded
    )
    global_verdict = _copy_market_value(publication.global_verdict, GlobalVerdict)
    return _QualityUpdate(publication, verdicts, global_verdict)


def _prepare_instrument_pass(
    symbol: str,
    snapshot: SymbolSnapshot,
    connections: tuple[str | None, str | None, str | None],
    activity: tuple[int, float, int],
) -> _InstrumentPassUpdate:
    """Same synchronous producer inputs; the final Owned constructor detaches them."""
    if type(connections) is not tuple or type(activity) is not tuple:
        raise TypeError("exact original connection and activity tuples are required")
    top, mark, book = connections
    tracked, rate, evaluated = activity
    return _InstrumentPassUpdate(symbol, snapshot, top, mark, book, tracked, rate, evaluated)


def _prepare_schedule_pass(
    schedule: TradingSchedule | None,
    accepted_mono_ns: int | None,
    basis: OriginalTimeBasis,
    sessions: tuple[OwnedSession, ...],
) -> _SchedulePassUpdate:
    """An empty schedule pass when the keeper has no schedule or no receipt."""
    if basis is not OriginalTimeBasis.HOST_UTC_UNMAPPED:
        raise TypeError("the original unmapped schedule time basis is required")
    if schedule is None or accepted_mono_ns is None:
        return _SchedulePassUpdate(None, None, basis, ())
    return _SchedulePassUpdate(schedule, accepted_mono_ns, basis, sessions)


def _copy_instrument_pass(value: _InstrumentPassUpdate) -> _InstrumentUpdate:
    symbol = value.symbol
    if type(symbol) is not str:
        raise TypeError("an exact original source symbol is required")
    point = OwnedInstrument(
        value.snapshot,
        value.top_connection,
        value.mark_connection,
        value.book_connection,
        value.tracked_since_mono_ns,
        value.activity_rate_per_s,
        value.activity_evaluated_mono_ns,
    )
    return _InstrumentUpdate(InstrumentKey(point.snapshot.record.venue, symbol), point)


def _copy_schedule_pass(value: _SchedulePassUpdate) -> _ScheduleUpdate:
    schedule, mono, sessions = value.schedule, value.accepted_mono_ns, value.selected_sessions
    if value.read_time_basis is not OriginalTimeBasis.HOST_UTC_UNMAPPED:
        raise TypeError("the original unmapped schedule time basis is required")
    if schedule is None:
        if mono is not None or type(sessions) is not tuple or len(sessions) != 0:
            raise TypeError("an exact original empty schedule is required")
        return _ScheduleUpdate(None)
    return _ScheduleUpdate(
        OwnedSchedule(schedule, cast("int", mono), value.read_time_basis, sessions)
    )


def _copy_row_pass(value: object) -> _InstrumentUpdate | _ScheduleUpdate:
    """The terminal's one strict copy of an instrument or schedule pass."""
    if type(value) is _InstrumentPassUpdate:
        return _copy_instrument_pass(value)
    if type(value) is _SchedulePassUpdate:
        return _copy_schedule_pass(value)
    raise TypeError("an exact original instrument or schedule pass is required")
