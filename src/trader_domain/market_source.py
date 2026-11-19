"""Native market originals and producer ports, never an ENTRY permission token.

Public frames are detached historical inspection. Actual registered producer
operations and the existing repository's private root own source association.
Raw host REST times remain unmapped; no capture renews a receipt or judgment.
"""

import sys as _quality_sys
from _thread import LockType
from collections.abc import Callable
from dataclasses import dataclass, field, fields, is_dataclass
from decimal import Decimal
from enum import Enum, StrEnum
from itertools import repeat
from math import isfinite
from operator import attrgetter, is_
from threading import Lock
from types import (
    FunctionType,
    GetSetDescriptorType,
    MappingProxyType,
    MemberDescriptorType,
    ModuleType,
    UnionType,
)
from typing import (
    Annotated,
    Any,
    Final,
    Generic,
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

import trader_domain as _quality_parent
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


def _typed(value: object, annotation: object) -> object:  # noqa: C901, PLR0911, PLR0912 - closed native type dispatch
    """Check original native types before reconstruction can supply defaults."""
    if isinstance(annotation, TypeAliasType):
        return _typed(value, annotation.__value__)
    # Three exact shortcuts of the general dispatch below, each with its same result or error:
    # a value of exactly the annotated class (no class is a generic alias, a union or a special
    # form, so the dispatch reaches its final branch and clones it); a native union (the same
    # loop over its own arguments); and a plain class the value is not exactly (the same final
    # TypeError). Enum and model classes have another metaclass and take the general dispatch.
    kind = type(annotation)
    if type(value) is annotation:
        return _clone(value)
    if kind is UnionType:
        for alternative in cast("UnionType", annotation).__args__:
            try:
                return _typed(value, alternative)
            except (TypeError, ValueError):
                continue
        raise TypeError("a native original field has the wrong union member")
    if kind is type and annotation is not Generic:
        raise TypeError("an exact original native field type is required")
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
        # The exact text is the same exact identity as as_tuple() (sign, digits, exponent;
        # NaN payloads and signs included) at C level, without building digit tuples.
        return str(left) == str(right)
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
    if kind is OwnedInstrument or kind is OwnedSchedule:
        operation, role = _CHECKED_MARKET_COPY
        function, code, namespace, cells, contents, defaults, kwdefaults, kwitems = role
        if (
            operation is not function
            or type(function) is not FunctionType
            or function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not cells
            or len(function.__closure__ or ()) != len(contents)
            or any(
                cell.cell_contents is not original
                for cell, original in zip(function.__closure__ or (), contents, strict=True)
            )
            or function.__defaults__ is not defaults
            or function.__kwdefaults__ is not kwdefaults
            or any(type(name) is not str for name in function.__kwdefaults__ or {})
            or len(function.__kwdefaults__ or {}) != len(kwitems)
            or any(
                (function.__kwdefaults__ or {}).get(name) is not original
                for name, original in kwitems
            )
        ):
            raise TypeError("the defining checked market copier is required")
        return operation(value, kind)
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
    """Same synchronous Store reads; the terminal's one checked copy detaches them.

    The fields mirror OwnedSeries in its order. It is producer DATA only: the terminal
    copy reads it through the original slots after its live checks.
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
    """Retain original runtime function metadata, never source data or authority.

    Import creates only this empty private cell. Original admin binding installs
    the same identities before source callbacks. Conflicting preseed refuses
    native construction without ever invoking supplied functions.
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
                raise TypeError("original native quality operation metadata is already installed")
            if (
                type(kind) is not type
                or type(run) is not FunctionType
                or type(validate) is not FunctionType
                or type(lease) is not FunctionType
            ):
                raise TypeError(
                    "native quality operation metadata needs original class and functions"
                )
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


def _series_with_contract_price(
    original: OwnedSeries, value: OwnedContractPrice | None
) -> OwnedSeries:
    """Reuse ONLY this actual owned row's immutable history; copy the new scalar.

    The native controller calls this after authenticating the producer completion.
    Reconstructing OwnedSeries normally would clone every historical Candle on
    each price tick. No history field is supplied by the scalar update.
    """
    if type(original) is not OwnedSeries or any(
        vars(OwnedSeries).get(name) is not descriptor for name, descriptor in _CONTRACT_SERIES_SLOTS
    ):
        raise TypeError("the original owned series storage is required")
    copied = None if value is None else _copy_market_value(value, OwnedContractPrice)
    key = _CONTRACT_SERIES_SLOTS[0][1].__get__(original, OwnedSeries)
    timeframe = _CONTRACT_SERIES_SLOTS[1][1].__get__(original, OwnedSeries)
    if timeframe is not Timeframe.M1 or (copied is not None and copied.key != key):
        raise ValueError("a raw1m scalar belongs to this exact original series key")
    result = object.__new__(OwnedSeries)
    for name, descriptor in _CONTRACT_SERIES_SLOTS:
        object.__setattr__(
            result,
            name,
            copied if name == "contract_price" else descriptor.__get__(original, OwnedSeries),
        )
    return result


_CONTRACT_SERIES_WITH_PRICE = _series_with_contract_price
_CONTRACT_SERIES_WITH_PRICE_ROLE = (
    _series_with_contract_price,
    _series_with_contract_price.__code__,
    _series_with_contract_price.__globals__,
)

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


def _checked_market_function_role(binding: str | None, function: object) -> tuple[Any, ...]:
    if type(function) is not FunctionType:
        raise TypeError("an original checked market function is required")
    return (
        binding,
        function,
        function.__code__,
        function.__globals__,
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
        function.__defaults__,
        function.__kwdefaults__,
        tuple((function.__kwdefaults__ or {}).items()),
    )


def _checked_market_role_vectors(roles: tuple[tuple[Any, ...], ...]) -> tuple[Any, ...]:
    """One defining completion of a role census into per-fact vectors.

    A check point verifies one fact for every role in one C-level pass, in this order: exact
    FunctionType; code, globals and closure-tuple identity; the flat closure cell contents;
    defaults and keyword-default identity, then keyword key types before any ``.get``; and
    last the module bindings. Each fact is the same per-role test as before; only the order
    across roles changes, so a single fault raises the same error, while which of several
    simultaneous faults is reported first may differ.
    """
    functions = tuple(role[1] for role in roles)
    keywords = tuple(
        (role[7], tuple(name for name, _item in role[8]), tuple(item for _name, item in role[8]))
        for role in roles
        if role[7] is not None
    )
    return (
        functions,
        tuple(role[2] for role in roles),
        tuple(role[3] for role in roles),
        tuple(role[4] for role in roles),
        tuple(cell for role in roles for cell in role[4] or ()),
        tuple(item for role in roles for item in role[5]),
        tuple(role[6] for role in roles),
        tuple(role[7] for role in roles),
        keywords,
        tuple(role[0] for role in roles if role[0] is not None),
        tuple(role[1] for role in roles if role[0] is not None),
    )


# The C-level fact readers of the role vectors; each check point holds its own references.
_ROLE_FACTS: Final = (
    attrgetter("__code__"),
    attrgetter("__globals__"),
    attrgetter("__closure__"),
    attrgetter("cell_contents"),
    attrgetter("__defaults__"),
    attrgetter("__kwdefaults__"),
)


def _checked_market_class_definition(
    kind: type[OwnedInstrument] | type[OwnedSchedule],
) -> tuple[Any, ...]:
    mro = kind.__mro__
    specs = vars(kind)["__dataclass_fields__"]
    field_kinds = tuple(dict.fromkeys(type(spec) for spec in specs.values()))
    owners = tuple(
        dict.fromkeys((*mro, *(base for field_kind in field_kinds for base in field_kind.__mro__)))
    )
    surfaces = tuple(
        (owner, owner.__mro__, tuple(vars(owner).items()))
        for owner in owners
        if owner is not object
    )
    annotations = []
    annotate_descriptor = vars(type)["__annotate__"]
    annotations_descriptor = vars(type)["__annotations__"]
    for owner in mro:
        if owner is object:
            continue
        annotate = annotate_descriptor.__get__(owner, type)
        declared = annotations_descriptor.__get__(owner, type)
        annotations.append(
            (
                owner,
                annotate_descriptor,
                annotations_descriptor,
                annotate,
                None if annotate is None else _checked_market_function_role(None, annotate),
                declared,
                tuple(declared.items()),
            )
        )
    field_rows = tuple(
        (
            name,
            spec,
            type(spec),
            tuple(
                (attribute, getattr(spec, attribute))
                for attribute in (
                    "name",
                    "type",
                    "default",
                    "default_factory",
                    "init",
                    "repr",
                    "hash",
                    "compare",
                    "metadata",
                    "kw_only",
                )
            ),
        )
        for name, spec in specs.items()
    )
    return kind, mro, surfaces, tuple(annotations), specs, field_rows, tuple(fields(kind))


def _same_plan_part(left: object, right: object) -> bool:
    """Definition-time identity of two captured parts; tuples compare element-wise."""
    return left is right or (
        type(left) is tuple
        and type(right) is tuple
        and len(left) == len(right)
        and all(map(_same_plan_part, left, right))
    )


def _compile_checked_market_plan(definitions: tuple[tuple[Any, ...], ...]) -> tuple[Any, ...]:
    """Compile the class definitions of one check point into one verification plan.

    The plan is DATA only: the original identities its definitions captured, flattened
    once at definition time. It holds no verdict, cache or trusted identity: every check
    re-reads every live class, MRO, namespace, annotation and field specification. Its
    helpers travel inside the plan, never as new module aliases.
    """
    absent = object()
    getter = vars(type)["__annotate__"]
    reader = vars(type)["__annotations__"]
    kinds: list[tuple[Any, ...]] = []
    surfaces: dict[int, tuple[Any, ...]] = {}
    annotations: dict[int, tuple[Any, ...]] = {}
    specs: list[tuple[Any, ...]] = []

    def merge(table: dict[int, tuple[Any, ...]], row: tuple[Any, ...]) -> None:
        held = table.setdefault(id(row[0]), row)
        if held is not row and not _same_plan_part(held, row):
            raise TypeError("the original checked market definitions disagree")

    for (
        kind,
        mro,
        kind_surfaces,
        kind_annotations,
        kind_specs,
        field_rows,
        kind_fields,
    ) in definitions:
        kinds.append((kind, mro))
        for owner, owner_mro, image in kind_surfaces:
            merge(
                surfaces,
                (
                    owner,
                    owner_mro,
                    tuple(name for name, _ in image),
                    tuple(item for _, item in image),
                ),
            )
        for (
            owner,
            annotate_descriptor,
            annotations_descriptor,
            annotate,
            role,
            held,
            image,
        ) in kind_annotations:
            if (
                annotate_descriptor is not getter
                or annotations_descriptor is not reader
                or (role is not None and role[1] is not annotate)
            ):
                raise TypeError("the original checked market annotation descriptor is required")
            merge(
                annotations,
                (
                    owner,
                    annotate,
                    (False, None, None, None, (), None, None, (), ())
                    if role is None
                    else (
                        True,
                        *role[2:8],
                        tuple(name for name, _ in role[8]),
                        tuple(item for _, item in role[8]),
                    ),
                    held,
                    tuple(name for name, _ in image),
                    tuple(item for _, item in image),
                ),
            )
        specs.append(
            (
                kind,
                kind_specs,
                tuple(row[0] for row in field_rows),
                tuple(row[1] for row in field_rows),
                tuple(row[2] for row in field_rows),
                tuple(row[1] for row in field_rows for _ in row[3]),
                tuple(attribute for row in field_rows for attribute, _ in row[3]),
                tuple(item for row in field_rows for _, item in row[3]),
                kind_fields,
            )
        )
    tools = (
        is_,
        repeat,
        attrgetter("cell_contents"),
        absent,
        GetSetDescriptorType,
        FunctionType,
        fields,
        getter,
        reader,
    )
    return (
        tools,
        tuple(kinds),
        tuple(surfaces.values()),
        tuple(annotations.values()),
        tuple(specs),
    )


def _require_checked_market_plan(plan: tuple[Any, ...]) -> None:
    """Verify one compiled check point against the live classes, failing closed.

    The guard order of the per-class check is kept: the classes and their MROs, then every
    namespace (class and field-specification class) before any attribute read, the annotator
    before its annotations getter, key types before every keyed lookup, and each class's
    field specifications before its fields(). The checks iterate the rows at C level.
    """
    tools, kinds, surfaces, annotations, specs = plan
    same, repeat_of, contents_of, absent, getset, function_kind, fields_of, getter, reader = tools
    missing = repeat_of(absent)
    text = repeat_of(str)
    for kind, mro in kinds:
        if (
            type(kind) is not type
            or len(kind.__mro__) != len(mro)
            or not all(map(same, kind.__mro__, mro))
        ):
            raise TypeError("the original checked market class is required")
    for owner, owner_mro, names, items in surfaces:
        current = vars(owner)
        bases = owner.__mro__
        if (
            len(bases) != len(owner_mro)
            or not all(map(same, bases, owner_mro))
            or len(current) != len(names)
            or not all(map(same, map(current.get, names, missing), items))
        ):
            raise TypeError("the original checked market storage is required")
    namespace = vars(type)
    if (
        type(getter) is not getset
        or not same(namespace.get("__annotate__"), getter)
        or getter.__objclass__ is not type
        or getter.__name__ != "__annotate__"
        or type(reader) is not getset
        or not same(namespace.get("__annotations__"), reader)
        or reader.__objclass__ is not type
        or reader.__name__ != "__annotations__"
    ):
        raise TypeError("the original checked market annotation descriptor is required")
    for owner, annotate, role, declared, names, items in annotations:
        current_annotate = getter.__get__(owner, type)
        if current_annotate is not annotate:
            raise TypeError("the original checked market annotator is required")
        checked, code, home, closure, cells, defaults, kwdefaults, kwnames, kwitems = role
        keywords = kwdefaults or {}
        if checked and (
            type(current_annotate) is not function_kind
            or current_annotate.__code__ is not code
            or current_annotate.__globals__ is not home
            or current_annotate.__closure__ is not closure
            or len(closure or ()) != len(cells)
            or not all(map(same, map(contents_of, closure or ()), cells))
            or current_annotate.__defaults__ is not defaults
            or current_annotate.__kwdefaults__ is not kwdefaults
            or not all(map(same, map(type, keywords), text))
            or len(keywords) != len(kwnames)
            or not all(map(same, map(keywords.get, kwnames), kwitems))
        ):
            raise TypeError("the original checked market annotator code is required")
        current = reader.__get__(owner, type)
        if (
            current is not declared
            or type(current) is not dict
            or len(current) != len(names)
            or not all(map(same, map(type, current), text))
            or not all(map(same, map(current.get, names, missing), items))
        ):
            raise TypeError("the original checked market annotations are required")
    for kind, spec_map, names, values, spec_kinds, owners, attributes, originals, expected in specs:
        current = vars(kind).get("__dataclass_fields__")
        if (
            current is not spec_map
            or type(current) is not dict
            or len(current) != len(names)
            or not all(map(same, map(type, current), text))
            or not all(map(same, map(current.get, names, missing), values))
            or not all(map(same, map(type, values), spec_kinds))
            or not all(map(same, map(getattr, owners, attributes), originals))
            # fields() reads these specifications only after all of them passed above.
            or len(current_fields := fields_of(kind)) != len(expected)
            or not all(map(same, current_fields, expected))
        ):
            raise TypeError("the original checked market fields are required")


def _make_checked_market_copy() -> tuple[Callable[[object, type[object]], object], tuple[Any, ...]]:
    kinds = (OwnedInstrument, OwnedSchedule)
    # Evaluate normal lazy annotations at defining completion, not at the first
    # borrowed value. The constructor still reads fresh resolved annotations and
    # validates EVERY value; no hint/schema/value cache supplies reconstruction.
    for kind in kinds:
        get_type_hints(kind)
    definitions = tuple(_checked_market_class_definition(kind) for kind in kinds)
    checks = tuple(
        (definition, _compile_checked_market_plan((definition,))) for definition in definitions
    )
    require_class = _require_checked_market_plan
    namespace = globals()
    functions = (
        ("_require_checked_market_plan", require_class),
        ("_clone", _clone),
        ("_typed", _typed),
        ("_checked_fields", _checked_fields),
        ("fields", fields),
        ("get_type_hints", get_type_hints),
        (None, _CheckedValue.__post_init__),
        *((None, vars(kind)["__init__"]) for kind in kinds),
    )
    roles = tuple(
        _checked_market_function_role(binding, function) for binding, function in functions
    )
    vectors = _checked_market_role_vectors(roles)
    code_of, home_of, closure_of, contents_of, defaults_of, keywords_of = _ROLE_FACTS

    def copy(value: object, kind: type[object]) -> object:
        fns, codes, homes, closures, cells, values, defaults, keywords, rows, names, bound = vectors
        if (
            not all(map(is_, map(type, fns), repeat(FunctionType)))
            or not all(map(is_, map(code_of, fns), codes))
            or not all(map(is_, map(home_of, fns), homes))
            or not all(map(is_, map(closure_of, fns), closures))
            or not all(map(is_, map(contents_of, cells), values))
            or not all(map(is_, map(defaults_of, fns), defaults))
            or not all(map(is_, map(keywords_of, fns), keywords))
            # Key types before any .get; runs only when a role has keyword defaults.
            or (
                rows
                and any(
                    not all(map(is_, map(type, kw), repeat(str)))
                    or len(kw) != len(kn)
                    or not all(map(is_, map(kw.get, kn), kv))
                    for kw, kn, kv in rows
                )
            )
            or not all(map(is_, map(namespace.get, names), bound))
        ):
            raise TypeError("the original checked market constructor is required")
        check = next((item for item in checks if item[0][0] is kind), None)
        if check is None or type(value) is not kind:
            raise TypeError("the exact original checked market value is required")
        definition, plan = check
        require_class(plan)
        # These two original post-inits perform all strict nested _typed copies.
        # Precloning their fields here would repeat that whole reconstruction.
        try:
            raw = {item.name: getattr(value, item.name) for item in fields(definition[0])}
        except AttributeError as error:
            raise ValueError("an original declared dataclass field is missing") from error
        return cast("Callable[..., object]", kind)(**raw)

    role = _checked_market_function_role(None, copy)[1:]
    return copy, role


def _complete_nested_market_clone() -> Callable[..., object]:
    original = _clone
    generic_role = _checked_market_function_role(None, original)[1:]
    # The original generic body has no closure and no defaults. Its per-call fence keeps the
    # three is-None checks; the closure-cell and keyword-default loops those checks then make
    # provably empty are not run. This defining check fails closed if that ever changes.
    if generic_role[3:] != (None, (), None, None, ()):
        raise TypeError("the defining original market clone has no closure or defaults")
    groups = (
        (OwnedSession, SessionState),
        (OwnedSeries, InstrumentKey, Candle, CandleGap, SeriesFacts, OwnedContractPrice),
    )
    tuple(get_type_hints(kind) for group in groups for kind in group)
    plans = tuple(
        _compile_checked_market_plan(
            tuple(_checked_market_class_definition(cast("Any", kind)) for kind in group)
        )
        for group in groups
    )
    shared = (
        ("_require_checked_market_plan", _require_checked_market_plan),
        ("_typed", _typed),
        ("_checked_fields", _checked_fields),
        ("fields", fields),
        ("get_type_hints", get_type_hints),
        (None, _CheckedValue.__post_init__),
    )
    roles = tuple(
        tuple(
            _checked_market_function_role(binding, function)
            for binding, function in (
                *shared,
                *((None, vars(kind)["__init__"]) for kind in group),
                *(
                    (None, vars(kind)["__post_init__"])
                    for kind in group
                    if "__post_init__" in vars(kind)
                ),
            )
        )
        for group in groups
    )
    bindings = tuple(tuple((kind.__name__, kind) for kind in group) for group in groups)
    vectors = tuple(_checked_market_role_vectors(group) for group in roles)
    code_of, home_of, closure_of, contents_of, defaults_of, keywords_of = _ROLE_FACTS
    namespace = globals()
    require_class = _require_checked_market_plan

    def clone(value: object) -> object:
        # The original generic body is captured at this defining completion,
        # independently of any later module alias or caller-supplied witness.
        function, code, home = generic_role[:3]
        if (
            type(namespace) is not dict
            or original is not function
            or type(function) is not FunctionType
            or function.__code__ is not code
            or function.__globals__ is not home
            or namespace is not home
            or namespace.get("_clone") is not clone
            # The retained role has no closure and no defaults (checked at completion above).
            or function.__closure__ is not None
            or function.__defaults__ is not None
            or function.__kwdefaults__ is not None
        ):
            raise TypeError("the defining original market clone is required")
        kind = type(value)
        if kind is groups[0][0]:
            index = 0
        elif kind is groups[1][0]:
            index = 1
        else:
            return original(value)
        if require_class is not roles[index][0][1] or any(
            namespace.get(name) is not retained for name, retained in bindings[index]
        ):
            raise TypeError("the exact original nested market value is required")
        fns, codes, homes, closures, cells, values, defaults, keywords, rows, names, bound = (
            vectors[index]
        )
        if (
            not all(map(is_, map(type, fns), repeat(FunctionType)))
            or not all(map(is_, map(code_of, fns), codes))
            or not all(map(is_, map(home_of, fns), homes))
            or not all(map(is_, map(closure_of, fns), closures))
            or not all(map(is_, map(contents_of, cells), values))
            or not all(map(is_, map(defaults_of, fns), defaults))
            or not all(map(is_, map(keywords_of, fns), keywords))
            # Key types before any .get; runs only when a role has keyword defaults.
            or (
                rows
                and any(
                    not all(map(is_, map(type, kw), repeat(str)))
                    or len(kw) != len(kn)
                    or not all(map(is_, map(kw.get, kn), kv))
                    for kw, kn, kv in rows
                )
            )
            or not all(map(is_, map(namespace.get, names), bound))
        ):
            raise TypeError("the original nested market constructor is required")
        require_class(plans[index])
        try:
            raw = {item.name: getattr(value, item.name) for item in fields(kind)}
        except AttributeError as error:
            raise ValueError("an original declared dataclass field is missing") from error
        return cast("Callable[..., object]", kind)(**raw)

    return clone


# Complete the fixed entry before any old checked/row/quality roles capture it.
# The original generic function body above stays unchanged and remains private
# in the entry's defining closure; there is no globally dispatched copier pair.
_clone = _complete_nested_market_clone()


_CONTRACT_VALUE_ROLES = tuple(
    (name, *_checked_market_function_role(None, operation)[1:])
    for name in (
        "_copy_market_value",
        "_clone",
        "_typed",
        "_checked_fields",
        "_series_with_contract_price",
    )
    for operation in (cast("FunctionType", globals()[name]),)
)


_CHECKED_MARKET_COPY = _make_checked_market_copy()


def _complete_series_pass_copy() -> tuple[  # noqa: C901, PLR0915 - one closed fail-closed check point
    Callable[[object, object], _SeriesUpdate], tuple[Any, ...]
]:
    """The terminal's one checked copy of a series pass, reusing exactly equal owned bars.

    Every call re-verifies the live classes and functions of this check point before and
    after the copy. A bar of the current owned row is reused only when it is an exact
    original Candle whose every field has the exact original type, the same value and, for
    a Decimal, the same text (digits, sign and exponent) as the exact producer Candle at the
    same open time: the bar the original strict constructor builds from that producer bar.
    Every other bar and every other field takes the original strict copy with its original
    errors and their order. No verdict, index or identity survives a call.
    """
    kinds = (
        _SeriesPassUpdate,
        _SeriesUpdate,
        OwnedSeries,
        InstrumentKey,
        Candle,
        CandleGap,
        SeriesFacts,
        OwnedContractPrice,
    )
    tuple(get_type_hints(kind) for kind in kinds)
    plan = _compile_checked_market_plan(
        tuple(_checked_market_class_definition(cast("Any", kind)) for kind in kinds)
    )
    functions = (
        ("_require_checked_market_plan", _require_checked_market_plan),
        ("_typed", _typed),
        ("_clone", _clone),
        ("_checked_fields", _checked_fields),
        ("fields", fields),
        ("get_type_hints", get_type_hints),
        (None, _CheckedValue.__post_init__),
        *((None, vars(kind)["__init__"]) for kind in kinds),
        *((None, vars(kind)["__post_init__"]) for kind in kinds if "__post_init__" in vars(kind)),
    )
    roles = tuple(_checked_market_function_role(binding, fn) for binding, fn in functions)
    vectors = _checked_market_role_vectors(roles)
    code_of, home_of, closure_of, contents_of, defaults_of, keywords_of = _ROLE_FACTS
    bindings = tuple((kind.__name__, kind) for kind in kinds)
    names = tuple(item.name for item in fields(OwnedSeries))
    history_hint: object = OwnedSeries.__annotations__["closed"]
    bar_names = tuple(item.name for item in fields(Candle))
    bar_types = tuple(Candle.__annotations__[name] for name in bar_names)
    if (
        tuple(item.name for item in fields(_SeriesPassUpdate)) != names
        or get_origin(history_hint) is not tuple
        or get_args(history_hint) != (Candle, Ellipsis)
        or any(not isinstance(kind, type) for kind in bar_types)
    ):
        raise TypeError("the series pass mirrors the original owned series fields")
    pass_slots = tuple(vars(_SeriesPassUpdate)[name] for name in names)
    series_slots = tuple(vars(OwnedSeries)[name] for name in names)
    if any(
        type(descriptor) is not MemberDescriptorType
        or descriptor.__objclass__ is not kind
        or descriptor.__name__ != name
        for kind, slots in ((_SeriesPassUpdate, pass_slots), (OwnedSeries, series_slots))
        for name, descriptor in zip(names, slots, strict=True)
    ):
        raise TypeError("the original series slot is required")
    history = names.index("closed")
    values_of = attrgetter(*bar_names)
    decimals_of = attrgetter(
        *(name for name, kind in zip(bar_names, bar_types, strict=True) if kind is Decimal)
    )
    open_of, contents_of = attrgetter("open_time_ms"), attrgetter("cell_contents")
    rows_kind, bar_kind, open_kind = MappingProxyType, Candle, int
    namespace = globals()
    require_class = _require_checked_market_plan

    def current() -> None:
        # The same binding fence, evaluated once per check instead of once per role.
        if any(namespace.get(name) is not kind for name, kind in bindings):
            raise TypeError("the defining series pass copy function is required")
        fns, codes, homes, closures, cells, values, defaults, keywords, rows, names, bound = vectors
        if (
            not all(map(is_, map(type, fns), repeat(FunctionType)))
            or not all(map(is_, map(code_of, fns), codes))
            or not all(map(is_, map(home_of, fns), homes))
            or not all(map(is_, map(closure_of, fns), closures))
            or not all(map(is_, map(contents_of, cells), values))
            or not all(map(is_, map(defaults_of, fns), defaults))
            or not all(map(is_, map(keywords_of, fns), keywords))
            # Key types before any .get; runs only when a role has keyword defaults.
            or (
                rows
                and any(
                    not all(map(is_, map(type, kw), repeat(str)))
                    or len(kw) != len(kn)
                    or not all(map(is_, map(kw.get, kn), kv))
                    for kw, kn, kv in rows
                )
            )
            or not all(map(is_, map(namespace.get, names), bound))
        ):
            raise TypeError("the defining series pass copy function is required")
        require_class(plan)

    current_role = _checked_market_function_role(None, current)[1:]

    def copy(rows: object, value: object) -> _SeriesUpdate:  # noqa: C901, PLR0912 - closed copy
        fn, code, home, cells, contents, defaults, kwdefaults, _kwitems = current_role
        if (
            fn is not current
            or fn.__code__ is not code
            or fn.__globals__ is not home
            or fn.__closure__ is not cells
            or len(fn.__closure__ or ()) != len(contents)
            or not all(map(is_, map(contents_of, fn.__closure__ or ()), contents))
            or fn.__defaults__ is not defaults
            or fn.__kwdefaults__ is not kwdefaults
        ):
            raise TypeError("the defining series pass copy function is required")
        current()
        if type(value) is not _SeriesPassUpdate:
            raise TypeError("an exact original series pass is required")
        if type(rows) is not rows_kind:
            raise TypeError("the owned series rows are required")
        raw = tuple(descriptor.__get__(value, _SeriesPassUpdate) for descriptor in pass_slots)
        # The same fresh resolved mapping the original post-init reads, after the live plan.
        hints = dict(OwnedSeries.__annotations__)
        copied: list[object] = []
        for name, item in zip(names, raw, strict=True):
            if name != "closed":
                copied.append(_typed(item, hints[name]))
                continue
            retained: dict[object, object] = {}
            held = rows.get((copied[0], copied[1]))
            if type(held) is OwnedSeries:
                owned = series_slots[history].__get__(held, OwnedSeries)
                if type(owned) is tuple and all(map(is_, map(type, owned), repeat(bar_kind))):
                    try:
                        opens = tuple(map(open_of, owned))
                    except AttributeError:
                        opens = None
                    if opens is not None and all(map(is_, map(type, opens), repeat(open_kind))):
                        retained = dict(zip(opens, owned, strict=True))
            fresh_opens: tuple[object, ...] | None = None
            if (
                retained
                and hints[name] is history_hint
                and type(item) is tuple
                and all(map(is_, map(type, item), repeat(bar_kind)))
            ):
                try:
                    fresh_opens = tuple(map(open_of, item))
                except AttributeError:
                    fresh_opens = None
            if (
                not fresh_opens
                or type(item) is not tuple
                or not all(map(is_, map(type, fresh_opens), repeat(open_kind)))
            ):
                # The original strict copy of every bar, with its original first error.
                copied.append(_typed(item, hints[name]))
                continue
            bars: list[object] = []
            for bar, kept in zip(item, map(retained.get, fresh_opens), strict=True):
                if kept is not None:
                    pair: tuple[tuple[object, ...], tuple[object, ...]] | None
                    try:
                        pair = values_of(bar), values_of(kept)
                    except AttributeError:
                        pair = None
                    # Exact types first, so every comparison below is a C-level native one.
                    if (
                        pair is not None
                        and tuple(map(type, pair[0])) == bar_types
                        and tuple(map(type, pair[1])) == bar_types
                        and pair[0] == pair[1]
                        and tuple(map(str, decimals_of(bar))) == tuple(map(str, decimals_of(kept)))
                    ):
                        bars.append(kept)
                        continue
                bars.append(_typed(bar, bar_kind))
            copied.append(tuple(bars))
        result = object.__new__(OwnedSeries)
        for descriptor, item in zip(series_slots, copied, strict=True):
            descriptor.__set__(result, item)
        update = _SeriesUpdate(
            cast("InstrumentKey", copied[0]), cast("Timeframe", copied[1]), result
        )
        current()
        return update

    return copy, _checked_market_function_role(None, copy)[1:]


_SERIES_PASS_COPY, _SERIES_PASS_COPY_ROLE = _complete_series_pass_copy()


class _RowCopy(Protocol):
    """The terminal row copy: the pass, then the owner's held row(s) of its own family."""

    def __call__(
        self, value: object, held: object = None, /
    ) -> _InstrumentUpdate | _ScheduleUpdate: ...


@dataclass(frozen=True, slots=True)
class _QualityPassOperations:
    prepare: Callable[[QualityPassPublication], _QualityPassUpdate]
    copy: Callable[[object], _QualityUpdate]
    prepare_instrument: Callable[
        [str, SymbolSnapshot, tuple[str | None, str | None, str | None], tuple[int, float, int]],
        _InstrumentPassUpdate,
    ]
    prepare_schedule: Callable[
        [TradingSchedule | None, int | None, OriginalTimeBasis, tuple[OwnedSession, ...]],
        _SchedulePassUpdate,
    ]
    copy_row: _RowCopy
    schedule_session_type: Callable[[], type[OwnedSession]]


type _RowPassFunctions = tuple[
    Callable[
        [str, SymbolSnapshot, tuple[str | None, str | None, str | None], tuple[int, float, int]],
        _InstrumentPassUpdate,
    ],
    Callable[
        [TradingSchedule | None, int | None, OriginalTimeBasis, tuple[OwnedSession, ...]],
        _SchedulePassUpdate,
    ],
    _RowCopy,
    Callable[[], type[OwnedSession]],
    Callable[[type[object]], None],
    Callable[[_QualityPassOperations], None],
]


# One field of a held-leaf shape: the exact native scalar types the original strict copy keeps
# unchanged, the nested leaf shape (or None), whether that nested field is a variadic tuple of
# such leaves, and the original Decimal class when a Decimal is one of the scalar types.
type _HeldField = tuple[tuple[type[object], ...], _HeldShape | None, bool, type[Decimal] | None]
type _HeldShape = tuple[type[object], tuple[MemberDescriptorType, ...], tuple[_HeldField, ...]]


def _reusable_kinds(annotation: object) -> tuple[type[object], ...] | None:
    """The exact native scalar types whose strict copy is the value itself, or None.

    Only str, int, bool, None, Decimal and enum members qualify: ``_typed`` accepts each only
    with its exact type and ``_clone`` returns it unchanged. Any other annotation (a float with
    its finiteness check, a literal, a nested model or dataclass) is never reused.
    """
    if isinstance(annotation, TypeAliasType):
        return _reusable_kinds(annotation.__value__)
    origin = get_origin(annotation)
    if origin is Annotated:
        return _reusable_kinds(get_args(annotation)[0])
    if origin in (UnionType, Union):
        found: list[type[object]] = []
        for alternative in get_args(annotation):
            kinds = _reusable_kinds(alternative)
            if kinds is None:
                return None
            found.extend(kinds)
        return tuple(found)
    if (
        isinstance(annotation, type)
        and origin is None
        and (
            annotation in (str, int, bool, Decimal, type(None))
            or (issubclass(annotation, Enum) and annotation is not Enum)
        )
    ):
        return (annotation,)
    return None


def _held_shape(kind: type[object], nested: tuple[_HeldShape, ...] = ()) -> _HeldShape:
    """The defining slot and type census of one leaf kind, read once at completion."""
    hints = dict(kind.__annotations__)
    items = fields(cast("Any", kind))
    slots = tuple(vars(kind)[item.name] for item in items)
    spec: list[_HeldField] = []
    for item, descriptor in zip(items, slots, strict=True):
        if (
            type(descriptor) is not MemberDescriptorType
            or descriptor.__objclass__ is not kind
            or descriptor.__name__ != item.name
        ):
            raise TypeError("the original held leaf slot is required")
        hint = hints[item.name]
        inner = next((shape for shape in nested if shape[0] is hint), None)
        if inner is not None:
            spec.append(((), inner, False, None))
            continue
        args = get_args(hint)
        if get_origin(hint) is tuple and len(args) == _VARIADIC_TUPLE_ANNOTATION_ARITY:
            inner = next((shape for shape in nested if shape[0] is args[0]), None)
            if inner is not None and args[1] is Ellipsis:
                spec.append(((), inner, True, None))
                continue
        kinds = _reusable_kinds(hint)
        if kinds is None:
            raise TypeError("a held leaf field has no exact native scalar type")
        spec.append((kinds, None, False, Decimal if Decimal in kinds else None))
    return (kind, slots, tuple(spec))


def _same_held_scalar(
    value: object, kept: object, kinds: tuple[type[object], ...], decimal: object
) -> bool:
    """One exact native scalar: its exact type first (the annotation's and the other side's),
    then a Decimal by its text (sign, digits and exponent), anything else by its C-level ==.

    Never a pydantic or a Decimal ``==``.
    """
    native = type(value)
    if native is not type(kept) or not any(native is item for item in kinds):
        return False
    if native is decimal:
        return str(value) == str(kept)
    return bool(value == kept)


def _same_held_field(value: object, kept: object, field: _HeldField) -> bool:
    kinds, inner, variadic, decimal = field
    if inner is None:
        return _same_held_scalar(value, kept, kinds, decimal)
    if not variadic:
        return _same_held_leaf(value, kept, inner)
    return (
        type(value) is tuple
        and type(kept) is tuple
        and len(value) == len(kept)
        and all(map(_same_held_leaf, value, kept, repeat(inner)))
    )


def _same_held_leaf(fresh: object, held: object, shape: _HeldShape) -> bool:
    """True only when ``held`` is exactly what the original strict copy builds from ``fresh``.

    Both are the exact original class; every field is read through its authenticated slot
    descriptor and compared by ``_same_held_field``.
    """
    kind, slots, spec = shape
    if type(fresh) is not kind or type(held) is not kind:
        return False
    try:
        return all(
            _same_held_field(descriptor.__get__(fresh, kind), descriptor.__get__(held, kind), item)
            for descriptor, item in zip(slots, spec, strict=True)
        )
    except AttributeError:
        return False


type _HeldRecord = tuple[
    type[ContractRecord],
    tuple[tuple[str, object], ...],
    tuple[tuple[type[object], ...], ...],
    frozenset[str],
    type[Decimal],
]


def _held_record_shape() -> _HeldRecord:
    """The defining field census of the original contract record model."""
    items = tuple(ContractRecord.model_fields.items())
    found = tuple(_reusable_kinds(info.annotation) for _name, info in items)
    kinds = tuple(item for item in found if item is not None)
    if len(kinds) != len(items):
        raise TypeError("a held record field has no exact native scalar type")
    return (ContractRecord, items, kinds, frozenset(name for name, _info in items), Decimal)


def _held_record_storage(value: object, names: frozenset[str]) -> bool:
    """The original ``_model_fields`` storage preconditions, on the raw model storage."""
    raw = vars(value)
    return (
        type(raw) is dict
        and all(type(key) is str for key in raw)
        and raw.keys() == names
        and cast("BaseModel", value).__pydantic_extra__ is None
        and cast("BaseModel", value).__pydantic_private__ is None
    )


def _same_held_record(fresh: object, held: object, shape: _HeldRecord) -> bool:
    """The record form of ``_same_held_leaf``, on the original raw model storage.

    Both models first pass the original storage preconditions; the held one also carries every
    field as set, as the original strict reconstruction leaves it. Each field value then is
    compared by ``_same_held_scalar``.
    """
    kind, items, kinds, names, decimal = shape
    if type(fresh) is not kind or type(held) is not kind:
        return False
    declared = kind.model_fields
    if (
        type(declared) is not dict
        or len(declared) != len(items)
        or any(declared.get(name) is not info for name, info in items)
        or not _held_record_storage(fresh, names)
        or not _held_record_storage(held, names)
        or cast("BaseModel", held).__pydantic_fields_set__ != names
    ):
        return False
    fresh_raw, held_raw = vars(fresh), vars(held)
    return all(
        _same_held_scalar(fresh_raw[name], held_raw[name], allowed, decimal)
        for (name, _info), allowed in zip(items, kinds, strict=True)
    )


# The held-row reuse census of the instrument copy, fixed at the row pass completion.
type _InstrumentReuse = tuple[
    tuple[MemberDescriptorType, ...],
    tuple[MemberDescriptorType, ...],
    tuple[str, ...],
    tuple[_HeldShape | None, ...],
    tuple[object, ...],
    _HeldRecord,
    type[ContractVenue],
    type[MappingProxyType[object, object]],
]


def _held_instrument_leaves(
    held: object, symbol: str, snapshot: object, reuse: _InstrumentReuse
) -> tuple[object, ...] | None:
    """The leaves of the owner's held row of the SAME key, or None.

    The key comes from the exact raw record of the pass (its venue and the pass symbol, which
    the record must carry), and the held row's own exact raw record must carry that same venue
    and symbol; no held row, a row of another key or kind, or any unreadable slot is None.
    """
    instrument_slots, snapshot_slots, _names, _shapes, hints_kept, record_shape, venue, rows = reuse
    try:
        record = (
            snapshot_slots[0].__get__(snapshot, SymbolSnapshot)
            if type(held) is rows and type(snapshot) is SymbolSnapshot
            else None
        )
        raw = vars(record) if type(record) is record_shape[0] else {}
        key = raw.get("venue"), raw.get("symbol")
        row = (
            cast("MappingProxyType[object, object]", held).get(InstrumentKey(key[0], symbol))
            if type(key[0]) is venue and type(key[1]) is str and key[1] == symbol
            else None
        )
        kept = (
            instrument_slots[0].__get__(row, OwnedInstrument)
            if type(row) is OwnedInstrument
            else None
        )
        if type(kept) is not SymbolSnapshot:
            return None
        owner = snapshot_slots[0].__get__(kept, SymbolSnapshot)
        mine = vars(owner) if type(owner) is record_shape[0] else {}
        if mine.get("venue") is not key[0] or type(mine.get("symbol")) is not str:
            return None
        if mine["symbol"] != symbol:
            return None
        return tuple(
            None if hint is None else descriptor.__get__(kept, SymbolSnapshot)
            for descriptor, hint in zip(snapshot_slots, hints_kept, strict=True)
        )
    except (AttributeError, TypeError, ValueError):
        return None


def _instrument_from_held(
    held: object, symbol: str, values: tuple[object, ...], reuse: _InstrumentReuse
) -> OwnedInstrument | None:
    """The original strict copy of one instrument pass, reusing exactly equal held leaves.

    ``held`` is the owner's actual row map. Only its row of the SAME key is consulted, and only
    that row's record, top, mark and session leaves are candidates. Every other field takes the
    original ``_typed`` copy with its original first error, and the snapshot goes through the
    original strict ``SymbolSnapshot`` constructor every time. None (the caller then runs the
    original constructor) when there is no held row of the key or a precondition fails.
    """
    instrument_slots, snapshot_slots, names, shapes, hints_kept, record_shape, _venue, _rows = reuse
    snapshot = values[0]
    leaves = _held_instrument_leaves(held, symbol, snapshot, reuse)
    owned_hints = dict(OwnedInstrument.__annotations__)
    if leaves is None or owned_hints.get("snapshot") is not SymbolSnapshot:
        return None
    hints = dict(SymbolSnapshot.__annotations__)
    copied: dict[str, object] = {}
    try:
        for name, descriptor, shape, hint_kept, leaf in zip(
            names, snapshot_slots, shapes, hints_kept, leaves, strict=True
        ):
            item = descriptor.__get__(snapshot, SymbolSnapshot)
            hint = hints[name]
            reused = (
                leaf is not None
                and hint is hint_kept
                and (
                    _same_held_record(item, leaf, record_shape)
                    if shape is None
                    else _same_held_leaf(item, leaf, shape)
                )
            )
            copied[name] = leaf if reused else _typed(item, hint)
    except AttributeError as error:
        raise ValueError("an original declared dataclass field is missing") from error
    # The original strict constructor, exactly as the generic copy calls it.
    owned: list[object] = [cast("Callable[..., object]", SymbolSnapshot)(**copied)]
    owned.extend(
        _typed(item, owned_hints[descriptor.__name__])
        for descriptor, item in zip(instrument_slots[1:], values[1:], strict=True)
    )
    point = object.__new__(OwnedInstrument)
    for descriptor, item in zip(instrument_slots, owned, strict=True):
        descriptor.__set__(point, item)
    return point


def _copy_instrument_pass(
    value: object,
    slots: tuple[MemberDescriptorType, ...],
    held: object = None,
    reuse: _InstrumentReuse | None = None,
) -> _InstrumentUpdate:
    symbol, snapshot, top, mark, book, tracked, rate, evaluated = (
        descriptor.__get__(value, _InstrumentPassUpdate) for descriptor in slots
    )
    if type(symbol) is not str:
        raise TypeError("an exact original source symbol is required")
    if held is not None and (reuse is None or type(held) is not reuse[7]):
        raise TypeError("the owned instrument rows are required")
    point = (
        None
        if held is None or reuse is None
        else _instrument_from_held(
            held, symbol, (snapshot, top, mark, book, tracked, rate, evaluated), reuse
        )
    )
    if point is None:
        point = OwnedInstrument(snapshot, top, mark, book, tracked, rate, evaluated)
    return _InstrumentUpdate(InstrumentKey(point.snapshot.record.venue, symbol), point)


# The held-row reuse census of the schedule copy, fixed at the row pass completion.
type _ScheduleReuse = tuple[tuple[MemberDescriptorType, ...], _HeldShape, _HeldShape, object]


def _schedule_from_held(
    held: object, values: tuple[object, ...], reuse: _ScheduleReuse
) -> OwnedSchedule | None:
    """The original strict copy of one schedule pass, reusing exactly equal held parts.

    The held TradingSchedule is reused only when it is exactly equal as a whole (its scalars
    and every session, in order); each held selected OwnedSession only when it is exactly
    equal at the same position. Everything else takes the original ``_typed`` copy with its
    original first error. None (the caller then runs the original constructor) when a
    precondition of this path does not hold.
    """
    schedule_slots, schedule_shape, session_shape, sessions_hint = reuse
    schedule, mono, basis, sessions = values
    if (
        type(held) is not OwnedSchedule
        or type(schedule) is not schedule_shape[0]
        or type(sessions) is not tuple
    ):
        return None
    owned_hints = dict(OwnedSchedule.__annotations__)
    if (
        owned_hints.get("schedule") is not schedule_shape[0]
        or owned_hints.get("selected_sessions") is not sessions_hint
    ):
        return None
    try:
        kept_schedule = schedule_slots[0].__get__(held, OwnedSchedule)
        kept_sessions = schedule_slots[3].__get__(held, OwnedSchedule)
    except AttributeError:
        return None
    if type(kept_schedule) is not schedule_shape[0] or type(kept_sessions) is not tuple:
        return None
    owned: list[object] = [
        kept_schedule
        if _same_held_leaf(schedule, kept_schedule, schedule_shape)
        else _typed(schedule, owned_hints["schedule"]),
        _typed(mono, owned_hints["accepted_mono_ns"]),
        _typed(basis, owned_hints["read_time_basis"]),
    ]
    session_hint = session_shape[0]
    owned.append(
        tuple(
            kept_sessions[index]
            if index < len(kept_sessions)
            and _same_held_leaf(item, kept_sessions[index], session_shape)
            else _typed(item, session_hint)
            for index, item in enumerate(sessions)
        )
    )
    point = object.__new__(OwnedSchedule)
    for descriptor, item in zip(schedule_slots, owned, strict=True):
        descriptor.__set__(point, item)
    return point


def _copy_schedule_pass(
    value: object,
    slots: tuple[MemberDescriptorType, ...],
    time_basis: OriginalTimeBasis,
    held: object = None,
    reuse: _ScheduleReuse | None = None,
) -> _ScheduleUpdate:
    schedule, mono, basis, sessions = (
        descriptor.__get__(value, _SchedulePassUpdate) for descriptor in slots
    )
    if basis is not time_basis:
        raise TypeError("the original unmapped schedule time basis is required")
    if held is not None and (reuse is None or type(held) is not OwnedSchedule):
        raise TypeError("the owned schedule row is required")
    if schedule is None:
        if mono is not None or type(sessions) is not tuple or len(sessions) != 0:
            raise TypeError("an exact original empty schedule is required")
        return _ScheduleUpdate(None)
    point = (
        None
        if held is None or reuse is None
        else _schedule_from_held(held, (schedule, mono, basis, sessions), reuse)
    )
    if point is None:
        point = OwnedSchedule(schedule, mono, basis, sessions)
    return _ScheduleUpdate(point)


def _make_row_pass_metadata() -> Callable[[type[object]], None]:
    groups = (
        (_InstrumentPassUpdate, _InstrumentUpdate, OwnedInstrument, InstrumentKey, SymbolSnapshot),
        (_SchedulePassUpdate, _ScheduleUpdate, OwnedSchedule, OwnedSession, TradingSchedule),
    )
    tuple(get_type_hints(kind) for group in groups for kind in group)
    plans = tuple(
        _compile_checked_market_plan(
            tuple(_checked_market_class_definition(cast("Any", kind)) for kind in group)
        )
        for group in groups
    )
    # The held-row reuse reads these leaf kinds only through their captured slot descriptors
    # (never a class attribute lookup, never their constructors), so each check also fences
    # their exact MRO and those slot descriptors in the live class namespace.
    leaves = tuple(
        tuple(
            (
                kind,
                kind.__mro__,
                tuple(item.name for item in fields(cast("Any", kind))),
                tuple(vars(kind)[item.name] for item in fields(cast("Any", kind))),
            )
            for kind in group
        )
        for group in ((BookTop, MarkPriceTick, SessionState), (SessionState,))
    )
    shared = (
        ("_require_checked_market_plan", _require_checked_market_plan),
        ("fields", fields),
        ("get_type_hints", get_type_hints),
        ("_checked_fields", _checked_fields),
        ("_typed", _typed),
        ("_clone", _clone),
        (None, _CheckedValue.__post_init__),
    )
    functions = (
        (
            ("_copy_instrument_pass", _copy_instrument_pass),
            ("_instrument_from_held", _instrument_from_held),
            ("_held_instrument_leaves", _held_instrument_leaves),
            ("_same_held_record", _same_held_record),
            ("_held_record_storage", _held_record_storage),
            ("_same_held_leaf", _same_held_leaf),
            ("_same_held_field", _same_held_field),
            ("_same_held_scalar", _same_held_scalar),
            (None, vars(InstrumentKey)["__hash__"]),
            (None, vars(InstrumentKey)["__eq__"]),
        ),
        (
            ("_copy_schedule_pass", _copy_schedule_pass),
            ("_schedule_from_held", _schedule_from_held),
            ("_same_held_leaf", _same_held_leaf),
            ("_same_held_field", _same_held_field),
            ("_same_held_scalar", _same_held_scalar),
        ),
    )
    roles = tuple(
        tuple(
            _checked_market_function_role(binding, fn)
            for binding, fn in (
                *shared,
                *selected,
                *((None, vars(kind)["__init__"]) for kind in group),
                *(
                    (None, vars(kind)["__post_init__"])
                    for kind in group
                    if "__post_init__" in vars(kind)
                ),
            )
        )
        for group, selected in zip(groups, functions, strict=True)
    )
    bindings = tuple(tuple((kind.__name__, kind) for kind in group) for group in groups)
    vectors = tuple(_checked_market_role_vectors(group) for group in roles)
    code_of, home_of, closure_of, contents_of, defaults_of, keywords_of = _ROLE_FACTS
    namespace = globals()
    require_class = _require_checked_market_plan

    def current(kind: type[object]) -> None:
        if kind is groups[0][0]:
            index = 0
        elif kind is groups[1][0]:
            index = 1
        else:
            raise TypeError("an exact original instrument or schedule pass is required")
        # The same binding fence, evaluated once per check instead of once per role.
        if any(namespace.get(name) is not original for name, original in bindings[index]):
            raise TypeError("the defining row copy function is required")
        fns, codes, homes, closures, cells, values, defaults, keywords, rows, names, bound = (
            vectors[index]
        )
        if (
            not all(map(is_, map(type, fns), repeat(FunctionType)))
            or not all(map(is_, map(code_of, fns), codes))
            or not all(map(is_, map(home_of, fns), homes))
            or not all(map(is_, map(closure_of, fns), closures))
            or not all(map(is_, map(contents_of, cells), values))
            or not all(map(is_, map(defaults_of, fns), defaults))
            or not all(map(is_, map(keywords_of, fns), keywords))
            # Key types before any .get; runs only when a role has keyword defaults.
            or (
                rows
                and any(
                    not all(map(is_, map(type, kw), repeat(str)))
                    or len(kw) != len(kn)
                    or not all(map(is_, map(kw.get, kn), kv))
                    for kw, kn, kv in rows
                )
            )
            or not all(map(is_, map(namespace.get, names), bound))
        ):
            raise TypeError("the defining row copy function is required")
        require_class(plans[index])
        for leaf, mro, leaf_names, leaf_slots in leaves[index]:
            if (
                len(leaf.__mro__) != len(mro)
                or not all(map(is_, leaf.__mro__, mro))
                or not all(map(is_, map(vars(leaf).get, leaf_names), leaf_slots))
            ):
                raise TypeError("the original checked market storage is required")

    return current


def _row_reuse_census() -> tuple[_InstrumentReuse, _ScheduleReuse]:
    """The held-row reuse census of the row pass copy (repair 4, the repair-3 precedent).

    The original slot descriptors and exact scalar types of every leaf a terminal copy may take
    from the owner's held row of the same key instead of strictly rebuilding an exactly equal
    value, read once at this defining completion.
    """
    owned_kinds = (OwnedInstrument, SymbolSnapshot, OwnedSchedule)
    owned_slots = tuple(
        tuple(vars(kind)[item.name] for item in fields(kind)) for kind in owned_kinds
    )
    if any(
        type(descriptor) is not MemberDescriptorType
        or descriptor.__objclass__ is not kind
        or descriptor.__name__ != item.name
        for kind, slots in zip(owned_kinds, owned_slots, strict=True)
        for item, descriptor in zip(fields(kind), slots, strict=True)
    ):
        raise TypeError("the original row pass slot is required")
    session_shape = _held_shape(SessionState)
    leaf_fields: dict[str, tuple[type[object], _HeldShape | None]] = {
        "record": (ContractRecord, None),
        "top": (BookTop, _held_shape(BookTop)),
        "mark": (MarkPriceTick, _held_shape(MarkPriceTick)),
        "session": (SessionState, session_shape),
    }
    snapshot_hints = dict(SymbolSnapshot.__annotations__)
    names = tuple(item.name for item in fields(SymbolSnapshot))
    sessions_hint = dict(OwnedSchedule.__annotations__)["selected_sessions"]
    if (
        any(
            snapshot_hints[name] is not leaf
            and get_args(snapshot_hints[name]) != (leaf, type(None))
            for name, (leaf, _shape) in leaf_fields.items()
        )
        or dict(OwnedInstrument.__annotations__)["snapshot"] is not SymbolSnapshot
        or get_origin(sessions_hint) is not tuple
        or get_args(sessions_hint) != (OwnedSession, Ellipsis)
    ):
        raise TypeError("the original held row annotations are required")
    return (
        (
            owned_slots[0],
            owned_slots[1],
            names,
            tuple(leaf_fields[name][1] if name in leaf_fields else None for name in names),
            tuple(snapshot_hints[name] if name in leaf_fields else None for name in names),
            _held_record_shape(),
            ContractVenue,
            MappingProxyType,
        ),
        (
            owned_slots[2],
            _held_shape(TradingSchedule, (session_shape,)),
            _held_shape(OwnedSession, (session_shape,)),
            sessions_hint,
        ),
    )


def _complete_row_pass_copy(
    prepare: Callable[[QualityPassPublication], _QualityPassUpdate],
    copy: Callable[[object], _QualityUpdate],
) -> _RowPassFunctions:
    current = _make_row_pass_metadata()
    row_kinds = (_InstrumentPassUpdate, _SchedulePassUpdate)
    row_slots = tuple(tuple(vars(kind)[item.name] for item in fields(kind)) for kind in row_kinds)
    holder_names = (
        "prepare",
        "copy",
        "prepare_instrument",
        "prepare_schedule",
        "copy_row",
        "schedule_session_type",
    )
    holder_slots = tuple(vars(_QualityPassOperations)[name] for name in holder_names)
    slot_rows = tuple(
        (kind, item.name, descriptor)
        for kind, slots in zip(row_kinds, row_slots, strict=True)
        for item, descriptor in zip(fields(kind), slots, strict=True)
    ) + tuple(
        (_QualityPassOperations, name, descriptor)
        for name, descriptor in zip(holder_names, holder_slots, strict=True)
    )
    if any(
        type(descriptor) is not MemberDescriptorType
        or descriptor.__objclass__ is not kind
        or descriptor.__name__ != name
        for kind, name, descriptor in slot_rows
    ):
        raise TypeError("the original row pass slot is required")
    time_basis = OriginalTimeBasis.HOST_UTC_UNMAPPED
    original_session_type = OwnedSession
    instrument_reuse, schedule_reuse = _row_reuse_census()

    def schedule_session_type() -> type[OwnedSession]:
        current(_SchedulePassUpdate)
        return original_session_type

    def prepare_instrument(
        symbol: str,
        snapshot: SymbolSnapshot,
        connections: tuple[str | None, str | None, str | None],
        activity: tuple[int, float, int],
    ) -> _InstrumentPassUpdate:
        current(_InstrumentPassUpdate)
        if type(connections) is not tuple or type(activity) is not tuple:
            raise TypeError("exact original connection and activity tuples are required")
        top, mark, book = connections
        tracked, rate, evaluated = activity
        result = _InstrumentPassUpdate(symbol, snapshot, top, mark, book, tracked, rate, evaluated)
        current(_InstrumentPassUpdate)
        return result

    def prepare_schedule(
        schedule: TradingSchedule | None,
        accepted_mono_ns: int | None,
        basis: OriginalTimeBasis,
        sessions: tuple[OwnedSession, ...],
    ) -> _SchedulePassUpdate:
        current(_SchedulePassUpdate)
        if basis is not time_basis:
            raise TypeError("the original unmapped schedule time basis is required")
        result = (
            _SchedulePassUpdate(None, None, basis, ())
            if schedule is None or accepted_mono_ns is None
            else _SchedulePassUpdate(schedule, accepted_mono_ns, basis, sessions)
        )
        current(_SchedulePassUpdate)
        return result

    def copy_row(value: object, held: object = None, /) -> _InstrumentUpdate | _ScheduleUpdate:
        # ``held`` is the owner's actual held row(s) of this family: its instrument row map or
        # its schedule row. None takes the original full strict copy.
        kind = type(value)
        current(kind)
        result: _InstrumentUpdate | _ScheduleUpdate
        if type(value) is _InstrumentPassUpdate:
            result = _copy_instrument_pass(value, row_slots[0], held, instrument_reuse)
        elif type(value) is _SchedulePassUpdate:
            result = _copy_schedule_pass(value, row_slots[1], time_basis, held, schedule_reuse)
        else:
            raise TypeError("an exact original instrument or schedule pass is required")
        current(kind)
        return result

    expected = (
        prepare,
        copy,
        prepare_instrument,
        prepare_schedule,
        copy_row,
        schedule_session_type,
    )

    def check_holder(operations: _QualityPassOperations) -> None:
        if any(
            descriptor.__get__(operations, _QualityPassOperations) is not original
            for descriptor, original in zip(holder_slots, expected, strict=True)
        ):
            raise TypeError("the original row pass operations are required")

    return (
        prepare_instrument,
        prepare_schedule,
        copy_row,
        schedule_session_type,
        current,
        check_holder,
    )


def _complete_quality_pass_update() -> tuple[object, Callable[[object], _QualityPassOperations]]:
    kinds = (
        _QualityPassUpdate,
        _QualityUpdate,
        _QualityPassOperations,
        QualityPassPublication,
        SymbolVerdict,
        GlobalVerdict,
    )
    tuple(get_type_hints(kind) for kind in kinds)
    plan = _compile_checked_market_plan(
        tuple(_checked_market_class_definition(cast("Any", kind)) for kind in kinds)
    )
    require_class = _require_checked_market_plan
    copier = _copy_market_value
    namespace = globals()
    functions = (
        ("_require_checked_market_plan", require_class),
        ("fields", fields),
        ("_copy_market_value", copier),
        ("_clone", _clone),
        ("_typed", _typed),
        ("copy_quality_pass", copy_quality_pass),
        ("copy_symbol_verdict", copy_symbol_verdict),
        ("copy_global_verdict", copy_global_verdict),
        *((None, vars(kind)["__init__"]) for kind in kinds),
        *((None, vars(kind)["__post_init__"]) for kind in (QualityPassPublication,)),
    )
    roles = tuple(_checked_market_function_role(binding, fn) for binding, fn in functions)
    vectors = _checked_market_role_vectors(roles)
    code_of, home_of, closure_of, contents_of, defaults_of, keywords_of = _ROLE_FACTS
    bindings = tuple((kind.__name__, kind) for kind in kinds)
    slot = vars(_QualityPassUpdate)["publication"]
    completion = object()

    def current() -> None:
        # The same binding fence, evaluated once per check instead of once per role.
        if any(namespace.get(name) is not kind for name, kind in bindings):
            raise TypeError("the defining quality copy function is required")
        fns, codes, homes, closures, cells, values, defaults, keywords, rows, names, bound = vectors
        if (
            not all(map(is_, map(type, fns), repeat(FunctionType)))
            or not all(map(is_, map(code_of, fns), codes))
            or not all(map(is_, map(home_of, fns), homes))
            or not all(map(is_, map(closure_of, fns), closures))
            or not all(map(is_, map(contents_of, cells), values))
            or not all(map(is_, map(defaults_of, fns), defaults))
            or not all(map(is_, map(keywords_of, fns), keywords))
            # Key types before any .get; runs only when a role has keyword defaults.
            or (
                rows
                and any(
                    not all(map(is_, map(type, kw), repeat(str)))
                    or len(kw) != len(kn)
                    or not all(map(is_, map(kw.get, kn), kv))
                    for kw, kn, kv in rows
                )
            )
            or not all(map(is_, map(namespace.get, names), bound))
        ):
            raise TypeError("the defining quality copy function is required")
        require_class(plan)

    def prepare(publication: QualityPassPublication) -> _QualityPassUpdate:
        current()
        result = _QualityPassUpdate(publication)
        current()
        return result

    def copy(value: object) -> _QualityUpdate:
        current()
        if type(value) is not _QualityPassUpdate:
            raise TypeError("an exact _QualityPassUpdate is required")
        publication = copier(slot.__get__(value, _QualityPassUpdate), QualityPassPublication)
        verdicts = tuple(
            (row.final.symbol, copier(row.final, SymbolVerdict))
            for row in publication.rows
            if not row.final.excluded
        )
        global_verdict = copier(publication.global_verdict, GlobalVerdict)
        result = _QualityUpdate(publication, verdicts, global_verdict)
        current()
        return result

    current()
    (
        prepare_instrument,
        prepare_schedule,
        copy_row,
        schedule_session_type,
        row_current,
        check_holder,
    ) = _complete_row_pass_copy(prepare, copy)
    operations = _QualityPassOperations(
        prepare, copy, prepare_instrument, prepare_schedule, copy_row, schedule_session_type
    )
    operation_roles = tuple(
        _checked_market_function_role(None, fn)
        for fn in (
            current,
            prepare,
            copy,
            prepare_instrument,
            prepare_schedule,
            copy_row,
            schedule_session_type,
            row_current,
            check_holder,
        )
    )

    def require(candidate: object) -> _QualityPassOperations:
        for (
            _binding,
            fn,
            code,
            home,
            cells,
            contents,
            defaults,
            kwdefaults,
            kwitems,
        ) in operation_roles:
            if (
                candidate is not completion
                or type(fn) is not FunctionType
                or fn.__code__ is not code
                or fn.__globals__ is not home
                or fn.__closure__ is not cells
                or len(fn.__closure__ or ()) != len(contents)
                # The same exact identity test at C level: equal id() of two live objects is `is`.
                or not all(
                    map(
                        int.__eq__,
                        map(
                            id,
                            map(getattr, fn.__closure__ or (), ("cell_contents",) * len(contents)),
                        ),
                        map(id, contents),
                    )
                )
                or fn.__defaults__ is not defaults
                or fn.__kwdefaults__ is not kwdefaults
                # Each generator runs only when its iterable is not empty, exactly as before.
                or (fn.__kwdefaults__ and any(type(n) is not str for n in fn.__kwdefaults__))
                or len(fn.__kwdefaults__ or {}) != len(kwitems)
                or (kwitems and any((fn.__kwdefaults__ or {}).get(n) is not v for n, v in kwitems))
            ):
                raise TypeError(
                    "the issued quality copy completion is required"
                    if candidate is not completion
                    else "the defining quality copy operation is required"
                )
        current()
        # The fixed final role is checked above, preserving the existing four-cell require ABI.
        cast("Callable[[_QualityPassOperations], None]", operation_roles[-1][1])(operations)
        return operations

    return completion, require


_QUALITY_PASS_UPDATE_COMPLETION, _require_quality_pass_update = _complete_quality_pass_update()


if (
    type(_quality_parent) is not ModuleType
    or _quality_sys.modules.get("trader_domain") is not _quality_parent
):
    raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
_quality_home = vars(_quality_parent)
_quality_operation = None
for _quality_table_name, _quality_names in (
    (
        "_QUALITY_COPY_ORIGIN_OPERATIONS",
        {"_declare_quality_copy_origin", "_require_quality_copy_origin"},
    ),
    (
        "_QUALITY_COPY_ORIGIN_DEFINITIONS",
        {
            "_quality_copy_function_role",
            "_quality_copy_check_role",
            "_quality_copy_parent_current",
            "_quality_copy_declare",
            "_quality_copy_require",
        },
    ),
):
    _quality_table = _quality_home.get(_quality_table_name)
    if type(_quality_table) is not tuple or len(_quality_table) != len(_quality_names):
        raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
    _quality_seen = set()
    for _quality_row in _quality_table:
        if (
            type(_quality_row) is not tuple
            or len(_quality_row) != len(("name", "role"))
            or type(_quality_row[0]) is not str
        ):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        _quality_name, _quality_role = _quality_row
        if (
            _quality_name not in _quality_names
            or _quality_name in _quality_seen
            or type(_quality_role) is not tuple
            or len(_quality_role)
            != len(("fn", "code", "home", "cells", "contents", "defaults", "kwdefaults", "kwitems"))
        ):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        _quality_seen.add(_quality_name)
        (
            _quality_fn,
            _quality_code,
            _quality_namespace,
            _quality_cells,
            _quality_values,
            _quality_defaults,
            _quality_kwdefaults,
            _quality_kwitems,
        ) = _quality_role
        if (
            type(_quality_fn) is not FunctionType
            or _quality_fn.__code__ is not _quality_code
            or _quality_fn.__globals__ is not _quality_namespace
            or _quality_namespace is not _quality_home
            or _quality_fn.__closure__ is not _quality_cells
            or type(_quality_values) is not tuple
            or len(_quality_fn.__closure__ or ()) != len(_quality_values)
            or any(
                c.cell_contents is not v
                for c, v in zip(_quality_fn.__closure__ or (), _quality_values, strict=True)
            )
            or _quality_fn.__defaults__ is not _quality_defaults
            or _quality_fn.__kwdefaults__ is not _quality_kwdefaults
            or type(_quality_kwitems) is not tuple
            or any(type(n) is not str for n in _quality_fn.__kwdefaults__ or {})
            or len(_quality_fn.__kwdefaults__ or {}) != len(_quality_kwitems)
            or any((_quality_fn.__kwdefaults__ or {}).get(n) is not v for n, v in _quality_kwitems)
            or _quality_home.get(_quality_name) is not _quality_fn
        ):
            raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
        if _quality_name == "_declare_quality_copy_origin":
            _quality_operation = _quality_fn
if _quality_operation is None:
    raise TypeError("QUALITY_COPY_DEFINING_ORIGIN_REQUIRED")
_QUALITY_PASS_UPDATE_ORIGIN = _quality_operation()
