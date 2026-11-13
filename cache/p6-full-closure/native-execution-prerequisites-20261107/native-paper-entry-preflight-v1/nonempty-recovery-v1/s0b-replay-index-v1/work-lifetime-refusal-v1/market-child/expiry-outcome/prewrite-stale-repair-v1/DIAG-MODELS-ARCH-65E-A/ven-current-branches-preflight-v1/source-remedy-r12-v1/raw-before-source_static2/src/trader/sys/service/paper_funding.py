"""Owned public funding pair at one actual PAPER financial cut.

Only a current native STREAM estimate and a separately fetched latest settlement
form a pair. A REST lastFundingRate, copied DTO, guessed cadence, Special print,
stale publication or crossing settlement boundary never supplies either value.
The owner retains original reception facts; forecast UTC denotes the financial
cut after those facts are checked, rather than a new reception timestamp.
"""

# ruff: noqa: SLF001 -- Fixed original public Source/client/Clock/transport graph.

from __future__ import annotations

import asyncio
import weakref
from dataclasses import dataclass, field, replace
from decimal import Decimal
from types import FunctionType, GetSetDescriptorType, MemberDescriptorType, MethodType
from typing import TYPE_CHECKING, cast

from trader.adapters.base.transport.httpx2_transport import (
    _PAPER_FUNDING_TRANSPORT_STATE_ROLE,
)
from trader.adapters.binance.client import _PAPER_FUNDING_READ_METHODS, ReadClient
from trader.adapters.binance.market_client import (
    _USDM_FUNDING_NATIVE_METHODS,
    BinanceMarketClient,
)
from trader.admin.ctl.clock_service import (
    _PAPER_FUNDING_CLOCK_METHODS,
    BinanceClockBundle,
    DurableBinanceClockBundle,
    _OwnedExchangeTime,
)
from trader.admin.ctl.market_source import (
    _NQ_CONTROLLER_CAPTURE,
    _NQ_METHODS,
    _PAPER_FUNDING_ROOT_CONTEXT,
    _PAPER_PROFILE_CHECK_RISK_CLIENT,
    BinanceMarketSource,
)
from trader.admin.ctl.paper_clock_binding import (
    NativePaperMarketBundle,
)
from trader.admin.ctl.paper_clock_binding import (
    _original_is_native_paper_market_bundle as is_native_paper_market_bundle,
)
from trader.admin.ctl.paper_clock_binding import (
    _original_native_paper_market_owned_reader as native_paper_market_owned_reader,
)
from trader.marketdata.state import MarketStateStore
from trader.risk.market_source import _market_blocked
from trader.risk.memory_store import OwnedClockController
from trader_domain.clock import NS_PER_MS, ClockOffsetSnapshot, SystemClock
from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.market_models import DataSource, SymbolSnapshot
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import _SourceFamily
from trader_domain.paper_financial import PaperFundingForecast
from trader_domain.usdm_funding_history import (
    UsdFundingHistoryObservation,
    UsdFundingHistoryPage,
    UsdFundingHistoryRequest,
    UsdFundingHistoryRow,
)
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.venues import _NATIVE_SEGMENT_SUPPLIER, _native_segment_operations

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.adapters.base.transport.protocol import HttpTransport
    from trader.marketdata.session import MarketHub
    from trader.risk.memory_store import _Root
    from trader_domain.clock import Clock


class PaperFundingUnavailableError(ValueError):
    """An original public fact or its actual ownership is unavailable."""


_HUB = next(f for k, n, f in _NQ_METHODS if k is BinanceMarketSource and n == "_hub_required")
_LINKS = next(f for k, n, f in _NQ_METHODS if k is BinanceMarketSource and n == "_check_links")
_SNAPSHOT = next(f for k, n, f in _NQ_METHODS if k is MarketStateStore and n == "snapshot")
_BRACKET = next(f for k, n, f in _NQ_METHODS if k is SystemClock and n == "read_bracket")
_CAPTURE = next(
    f for k, n, f in _PAPER_FUNDING_CLOCK_METHODS if k is OwnedClockController and n == "capture"
)
_SOURCE = "BINANCE_USD_M_NATIVE_STREAM_AND_SETTLEMENT"
_HISTORY_ROWS = 2


def _methods(owner: object, kind: type, methods: tuple[tuple[str, object], ...]) -> None:
    if type(owner) is not kind:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_KIND_REQUIRED")
    for name, original in methods:
        if vars(kind).get(name) is not original:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_METHOD_CHANGED")
        actual = getattr(owner, name)
        if type(original) is staticmethod:
            if actual is not original.__func__:
                raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_METHOD_CHANGED")
        elif (
            type(actual) is not MethodType
            or actual.__self__ is not owner
            or actual.__func__ is not original
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_METHOD_CHANGED")


def _transport_state(owner: object) -> tuple[Clock, bool]:
    operation, code, namespace = _PAPER_FUNDING_TRANSPORT_STATE_ROLE
    if (
        type(operation) is not FunctionType
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
        or namespace.get("_original_paper_funding_transport_state") is not operation
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_METHOD_CHANGED")
    try:
        return cast("Callable[[object], tuple[Clock, bool]]", operation)(owner)
    except TypeError as error:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_KIND_REQUIRED") from error
    except ValueError as error:
        message = (
            "PAPER_FUNDING_ORIGINAL_GRAPH_CHANGED"
            if str(error) == "PAPER_TRANSPORT_ORIGINAL_STATE_CHANGED"
            else "PAPER_FUNDING_ORIGINAL_METHOD_CHANGED"
        )
        raise PaperFundingUnavailableError(message) from error


@dataclass(frozen=True, slots=True)
class _Point:
    utc_ns: int
    mono_ns: int
    clock_snapshot: ClockOffsetSnapshot
    source_root: _Root


@dataclass(frozen=True, slots=True)
class _History:
    observation: UsdFundingHistoryObservation
    next_funding_ms: int


@dataclass(frozen=True, slots=True)
class _Origin:
    source: BinanceMarketSource
    bundle: BinanceClockBundle | DurableBinanceClockBundle | NativePaperMarketBundle
    hub: MarketHub
    clock: SystemClock
    client: BinanceMarketClient
    raw: ReadClient
    transport: HttpTransport
    reader: _OwnedExchangeTime
    current: Callable[[], bool]
    keys: tuple[InstrumentKey, ...]
    history: dict[InstrumentKey, _History] = field(default_factory=dict)
    active: dict[InstrumentKey, asyncio.Task[object]] = field(default_factory=dict)
    loop: list[asyncio.AbstractEventLoop] = field(default_factory=list)


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class NativePaperFundingCut:
    """DATA alone; only its original owner's validate method qualifies issuance."""

    utc_ns: int
    mono_ns: int
    forecasts: tuple[PaperFundingForecast, ...]


@dataclass(frozen=True, slots=True)
class _Issued:
    origin: _Origin
    point: _Point
    forecasts: tuple[bytes, ...]
    pairs: tuple[_PairSeal, ...]


@dataclass(frozen=True, slots=True)
class _PairSeal:
    """Original observed DATA at cut0; never a source or operation permission."""

    key: InstrumentKey
    history: _History
    observation: UsdFundingHistoryObservation
    page: UsdFundingHistoryPage
    request: UsdFundingHistoryRequest
    rows: tuple[UsdFundingHistoryRow, ...]
    history_body: tuple[object, ...]
    material: tuple[object, ...]


def _decimal_body(value: Decimal) -> object:
    if type(value) is not Decimal:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    return value.as_tuple()


def _history_body(history: _History) -> tuple[object, ...]:
    observation = history.observation
    if type(observation) is not UsdFundingHistoryObservation:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_OBSERVATION_REQUIRED")
    page = observation.page
    if type(page) is not UsdFundingHistoryPage:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    request = page.request
    if (
        type(request) is not UsdFundingHistoryRequest
        or type(page.rows) is not tuple
        or any(type(row) is not UsdFundingHistoryRow for row in page.rows)
        or type(history.next_funding_ms) is not int
        or type(observation.body_available_mono_ns) is not int
        or type(observation.page_accepted_mono_ns) is not int
        or type(observation.body_sha256) is not str
        or type(request.venue) is not ContractVenue
        or type(request.symbol) is not str
        or type(request.limit) is not int
        or any(
            value is not None and type(value) is not int
            for value in (request.start_ms, request.end_ms)
        )
        or any(
            type(row.venue) is not ContractVenue
            or type(row.symbol) is not str
            or type(row.funding_time_ms) is not int
            or (row.rate_type is not None and type(row.rate_type) is not str)
            for row in page.rows
        )
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    return (
        history.next_funding_ms,
        observation.body_available_mono_ns,
        observation.page_accepted_mono_ns,
        observation.body_sha256,
        (request.venue, request.symbol, request.limit, request.start_ms, request.end_ms),
        tuple(
            (
                row.venue,
                row.symbol,
                row.funding_time_ms,
                _decimal_body(row.funding_rate),
                None if row.mark_price is None else _decimal_body(row.mark_price),
                row.rate_type,
            )
            for row in page.rows
        ),
    )


def _record_body(record: object) -> tuple[object, ...]:
    """Read the fixed native record DATA, never an executable serializer."""
    _pair_classes_current()
    if type(record) is not ContractRecord:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    storage = _RECORD_STORAGE
    raw = storage[0][2].__get__(record, ContractRecord)
    if (
        type(raw) is not dict
        or any(type(key) is not str for key in raw)
        or set(raw) != set(_RECORD_FIELDS)
        or storage[1][2].__get__(record, ContractRecord) is not None
        or storage[2][2].__get__(record, ContractRecord) is not None
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    body: list[object] = []
    for name in _RECORD_FIELDS:
        value = raw[name]
        if name in _RECORD_TEXT_FIELDS:
            valid = type(value) is str
        elif name == "venue":
            valid = type(value) is ContractVenue
        elif name in _RECORD_DECIMAL_FIELDS:
            valid = type(value) is Decimal
        elif name in _RECORD_OPTIONAL_DECIMAL_FIELDS:
            valid = value is None or type(value) is Decimal
        else:
            valid = value is None or type(value) is int
        if not valid:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
        body.append(Decimal.as_tuple(value) if type(value) is Decimal else value)
    return tuple(body)


def _snapshot_record_body(snapshot: object) -> tuple[object, ...]:
    _pair_classes_current()
    if type(snapshot) is not SymbolSnapshot:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    record = cast("MemberDescriptorType", _SNAPSHOT_RECORD).__get__(snapshot, SymbolSnapshot)
    return _record_body(record)


def _selected_record_body(origin: _Origin, key: InstrumentKey, point: _Point) -> tuple[object, ...]:
    if type(key) is not InstrumentKey or key not in origin.keys:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    market = point.source_root.market
    instrument = None if market is None else market.observations.instruments.get(key)
    if instrument is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    body = _snapshot_record_body(instrument.snapshot)
    # Both operands must be native before the old snapshot's Pydantic equality.
    counterpart = _SNAPSHOT(origin.hub._store, key.symbol)
    if counterpart is not None:
        _snapshot_record_body(counterpart)
    return body


def _pair_material(origin: _Origin, key: InstrumentKey, point: _Point) -> tuple[object, ...]:
    # Validate native storage/scalars BEFORE the old snapshot's record getters.
    record_body = _selected_record_body(origin, key, point)
    snapshot = _snapshot(origin, key, point)
    market = point.source_root.market
    if market is None or snapshot.mark is None or snapshot.mark.funding_rate is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    instrument = market.observations.instruments.get(key)
    if instrument is None or type(instrument.mark_connection) is not str:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    connection = market.observations.connections.get(instrument.mark_connection)
    if connection is None or type(connection.generation) is not int:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    if type(snapshot.mark.funding_rate) is not Decimal:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
    return (
        record_body,
        instrument.mark_connection,
        connection.generation,
        snapshot.mark.funding_rate,
        snapshot.mark.next_funding_ms,
    )


def _seal_pair(origin: _Origin, key: InstrumentKey, point: _Point) -> _PairSeal:
    history = origin.history.get(key)
    if type(history) is not _History:
        raise PaperFundingUnavailableError("PAPER_FUNDING_SETTLEMENT_READ_REQUIRED")
    body = _history_body(history)
    if not (
        history.observation.body_available_mono_ns
        <= history.observation.page_accepted_mono_ns
        <= point.mono_ns
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE")
    observation = history.observation
    return _PairSeal(
        key,
        history,
        observation,
        observation.page,
        observation.page.request,
        observation.page.rows,
        body,
        _pair_material(origin, key, point),
    )


def _history_current(origin: _Origin, pair: _PairSeal) -> bool:
    history = origin.history.get(pair.key)
    if type(history) is not _History or history is not pair.history:
        return False
    return (
        history.observation is pair.observation
        and history.observation.page is pair.page
        and history.observation.page.request is pair.request
        and history.observation.page.rows is pair.rows
        and _history_body(history) == pair.history_body
    )


_ORIGINS: weakref.WeakKeyDictionary[NativePaperFunding, _Origin] = weakref.WeakKeyDictionary()
_CONSTRUCTED: weakref.WeakSet[NativePaperFunding] = weakref.WeakSet()
_ISSUED: weakref.WeakKeyDictionary[NativePaperFundingCut, _Issued] = weakref.WeakKeyDictionary()


def _bundle_reader(
    bundle: BinanceClockBundle | DurableBinanceClockBundle | NativePaperMarketBundle,
) -> _OwnedExchangeTime:
    if is_native_paper_market_bundle(bundle):
        try:
            return native_paper_market_owned_reader(bundle)
        except RuntimeError as exc:
            raise PaperFundingUnavailableError(
                "PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED"
            ) from exc
    return cast("BinanceClockBundle | DurableBinanceClockBundle", bundle)._reader


def _check(origin: _Origin) -> None:
    transport_clock, transport_closed = _transport_state(origin.transport)
    source, bundle, hub = origin.source, origin.bundle, origin.hub
    if (
        source._bundle is not bundle
        or _HUB(source) is not hub
        or hub._clock is not origin.clock
        or bundle._clock is not origin.clock
        or bundle._raw_client is not origin.raw
        or bundle._market is not origin.client
        or bundle._transport is not origin.transport
        or _bundle_reader(bundle) is not origin.reader
        or transport_clock is not origin.clock
        or transport_closed
        or origin.reader._clock is not origin.clock
        or origin.reader._owner._repository is not bundle._repository
        or origin.reader._owner is not bundle._repository._clock_controller
        or origin.reader._owner._clock is not origin.clock
        or not origin.current()
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_GRAPH_CHANGED")
    _methods(origin.raw, ReadClient, _PAPER_FUNDING_READ_METHODS)
    _methods(origin.client, BinanceMarketClient, _USDM_FUNDING_NATIVE_METHODS)
    for kind, name, original in _PAPER_FUNDING_CLOCK_METHODS:
        if vars(kind).get(name) is not original:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_CLOCK_CHANGED")
    for source_kind, name, source_original in _NQ_METHODS:
        if (
            (source_kind is BinanceMarketSource and name in {"_hub_required", "_check_links"})
            or (source_kind is MarketStateStore and name == "snapshot")
            or (source_kind is SystemClock and name == "read_bracket")
        ) and vars(source_kind).get(name) is not source_original:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED")
    if BinanceMarketSource._check_risk_client is not _PAPER_PROFILE_CHECK_RISK_CLIENT:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_SOURCE_CHANGED")
    _PAPER_PROFILE_CHECK_RISK_CLIENT(source)
    _LINKS(source, hub)


def _point(origin: _Origin) -> _Point:
    _check(origin)
    root = _NQ_CONTROLLER_CAPTURE(origin.source._controller)
    held = _CAPTURE(origin.reader._owner)
    if type(held.snapshot) is not ClockOffsetSnapshot:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_CLOCK_CHANGED")
    bracket = _BRACKET(origin.clock)
    projected = held.snapshot.project_bracket(
        host_utc_ns=bracket.host_utc_ns,
        monotonic_before_ns=bracket.monotonic_before_ns,
        monotonic_after_ns=bracket.monotonic_after_ns,
    )
    before, after = projected.before.estimate, projected.after.estimate
    if (
        held.source is not VenueId.BINANCE
        or not projected.selection_stable
        or not projected.usable_membership_stable
        or not projected.state_reasons_stable
        or not before.usable_for_signing
        or not after.usable_for_signing
        or before.offset_ns is None
        or before.offset_ns != after.offset_ns
        or _CAPTURE(origin.reader._owner) != held
        or _NQ_CONTROLLER_CAPTURE(origin.source._controller) is not root
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_OWNED_CLOCK_UNAVAILABLE")
    _check(origin)
    return _Point(
        bracket.host_utc_ns + before.offset_ns, bracket.monotonic_after_ns, held.snapshot, root
    )


def _snapshot(origin: _Origin, key: InstrumentKey, point: _Point) -> SymbolSnapshot:
    if type(key) is not InstrumentKey or key not in origin.keys:
        raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")
    # A raw hub DTO or historical frame cannot replace actual private-root
    # publication, its connection generation or its current closure lineage.
    market = point.source_root.market
    if market is None or _market_blocked(market, _SourceFamily.INSTRUMENT, (key.symbol,)):
        raise PaperFundingUnavailableError("PAPER_FUNDING_PUBLISHED_INSTRUMENT_REQUIRED")
    instrument = market.observations.instruments.get(key)
    if instrument is None or instrument.mark_connection is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_PUBLISHED_INSTRUMENT_REQUIRED")
    connection = market.observations.connections.get(instrument.mark_connection)
    if (
        connection is None
        or connection.generation is None
        or connection.facts.phase is not LinkPhase.LIVE
        or _market_blocked(market, _SourceFamily.CONNECTION, (instrument.mark_connection,))
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_CONNECTION_REQUIRED")
    snapshot = instrument.snapshot
    current = _SNAPSHOT(origin.hub._store, key.symbol)
    if (
        current is None
        or snapshot.record != current.record
        or snapshot.mark != current.mark
        or snapshot.mark_received_mono_ns != current.mark_received_mono_ns
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
    def original_segment_operations() -> tuple[FunctionType, FunctionType]:
        segment_role = _NATIVE_SEGMENT_SUPPLIER
        segment_size = 7
        if type(segment_role) is not tuple or len(segment_role) != segment_size:
            raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        segment_current = segment_role[0]
        if (
            type(segment_current) is not FunctionType
            or _native_segment_operations is not segment_current
            or segment_current.__code__ is not segment_role[1]
            or segment_current.__globals__ is not segment_role[2]
            or segment_current.__closure__ is not segment_role[3]
            or segment_current.__defaults__ is not segment_role[5]
            or segment_current.__kwdefaults__ is not segment_role[6]
            or len(segment_current.__closure__ or ()) != len(segment_role[4])
            or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
        ):
            raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        try:
            guard_operation, model_operation = segment_current()
        except ValueError as refusal:
            raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
        if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
            raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
        return guard_operation, model_operation
    require_binance_segment, _ = original_segment_operations()
    try:
        require_binance_segment(snapshot.record.venue)
    except ValueError:
        raise PaperFundingUnavailableError('PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED') from None
    if (
        snapshot.record.venue is not ContractVenue.USD_M
        or snapshot.record.symbol != key.symbol
        or snapshot.record.family is not ContractFamily.CRYPTO_PERPETUAL
        or snapshot.record.margin_asset != "USDT"
        or not snapshot.record.is_trading
        or snapshot.mark is None
        or snapshot.mark.source is not DataSource.STREAM
        or snapshot.mark.funding_rate is None
        or snapshot.mark_received_mono_ns is None
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
    return snapshot


def _forecast(
    origin: _Origin, key: InstrumentKey, point: _Point, max_age_ns: int
) -> PaperFundingForecast:
    snapshot = _snapshot(origin, key, point)
    mark, received = snapshot.mark, snapshot.mark_received_mono_ns
    if mark is None or received is None or mark.funding_rate is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
    history = origin.history.get(key)
    if history is None:
        raise PaperFundingUnavailableError("PAPER_FUNDING_SETTLEMENT_READ_REQUIRED")
    observation = history.observation
    if type(observation) is not UsdFundingHistoryObservation:
        raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_OBSERVATION_REQUIRED")
    rows = observation.page.rows
    if (
        len(rows) != _HISTORY_ROWS
        or rows[0].funding_time_ms >= rows[1].funding_time_ms
        or any(row.rate_type not in (None, "Regular") for row in rows)
        or history.next_funding_ms != mark.next_funding_ms
        or mark.next_funding_ms - rows[1].funding_time_ms
        != rows[1].funding_time_ms - rows[0].funding_time_ms
        or not rows[1].funding_time_ms <= mark.event_ms < mark.next_funding_ms
        or mark.next_funding_ms * NS_PER_MS <= point.utc_ns
        or not 0 <= point.mono_ns - received <= max_age_ns
        or not 0 <= point.utc_ns - mark.event_ms * NS_PER_MS <= max_age_ns
        or not observation.body_available_mono_ns
        <= observation.page_accepted_mono_ns
        <= point.mono_ns
        or observation.page.request.symbol != key.symbol
        or observation.page.request.venue is not key.segment
    ):
        raise PaperFundingUnavailableError("PAPER_FUNDING_CURRENT_PAIR_UNAVAILABLE")
    return PaperFundingForecast(
        key=key,
        predicted_rate=mark.funding_rate,
        last_rate=rows[1].funding_rate,
        utc_ns=point.utc_ns,
        source=_SOURCE,
    )


def _age(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise PaperFundingUnavailableError("PAPER_FUNDING_APPROVED_AGE_REQUIRED")
    return value


class NativePaperFunding:
    """One finite actual public source graph; never a financial or ENTRY grant."""

    def __init__(self, source: BinanceMarketSource, keys: tuple[InstrumentKey, ...]) -> None:
        if (
            type(self) is not NativePaperFunding
            or self in _CONSTRUCTED
            or type(source) is not BinanceMarketSource
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_CONSTRUCTION_REQUIRED")
        if (
            type(keys) is not tuple
            or not keys
            or any(type(k) is not InstrumentKey for k in keys)
            or len(set(keys)) != len(keys)
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")
        def original_segment_operations() -> tuple[FunctionType, FunctionType]:
            segment_role = _NATIVE_SEGMENT_SUPPLIER
            segment_size = 7
            if type(segment_role) is not tuple or len(segment_role) != segment_size:
                raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            segment_current = segment_role[0]
            if (
                type(segment_current) is not FunctionType
                or _native_segment_operations is not segment_current
                or segment_current.__code__ is not segment_role[1]
                or segment_current.__globals__ is not segment_role[2]
                or segment_current.__closure__ is not segment_role[3]
                or segment_current.__defaults__ is not segment_role[5]
                or segment_current.__kwdefaults__ is not segment_role[6]
                or len(segment_current.__closure__ or ()) != len(segment_role[4])
                or any(cell.cell_contents is not value for cell, value in zip(segment_current.__closure__ or (), segment_role[4], strict=True))
            ):
                raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            try:
                guard_operation, model_operation = segment_current()
            except ValueError as refusal:
                raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED") from refusal
            if type(guard_operation) is not FunctionType or type(model_operation) is not FunctionType:
                raise PaperFundingUnavailableError("VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED")
            return guard_operation, model_operation
        require_binance_segment, _ = original_segment_operations()
        try:
            _ = (*(require_binance_segment(k.segment) for k in keys),)
        except ValueError:
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED") from None
        if any(k.segment is not ContractVenue.USD_M for k in keys):
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXACT_SELECTED_KEY_REQUIRED")
        bundle, hub = source._bundle, _HUB(source)
        if (
            (
                type(bundle) not in (BinanceClockBundle, DurableBinanceClockBundle)
                and not is_native_paper_market_bundle(bundle)
            )
            or type(bundle._clock) is not SystemClock
            or type(_bundle_reader(bundle)) is not _OwnedExchangeTime
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED")
        try:
            _transport_state(bundle._transport)
        except PaperFundingUnavailableError as error:
            if str(error) == "PAPER_FUNDING_ORIGINAL_KIND_REQUIRED":
                raise PaperFundingUnavailableError(
                    "PAPER_FUNDING_ORIGINAL_PUBLIC_OWNERS_REQUIRED"
                ) from error
            raise
        context = _PAPER_FUNDING_ROOT_CONTEXT(source, source._risk_operations)
        if context is None or not context[2]():
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_SOURCE_ROOT_REQUIRED")
        origin = _Origin(
            source,
            bundle,
            hub,
            bundle._clock,
            bundle._market,
            bundle._raw_client,
            bundle._transport,
            _bundle_reader(bundle),
            context[2],
            keys,
        )
        _check(origin)
        _CONSTRUCTED.add(self)
        _ORIGINS[self] = origin

    def _origin(self) -> _Origin:
        if type(self) is not NativePaperFunding:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED")
        origin = _ORIGINS.get(self)
        if origin is None:
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_OWNER_REQUIRED")
        _methods(self, NativePaperFunding, _OWNER_METHODS)
        _check(origin)
        return origin

    async def refresh(self, key: InstrumentKey, *, deadline_ns: int, max_age_ns: int) -> None:
        origin = _OWNER_ORIGIN(self)
        age = _age(max_age_ns)
        point = _point(origin)
        snapshot = _snapshot(origin, key, point)
        if type(deadline_ns) is not int or point.mono_ns >= deadline_ns:
            raise PaperFundingUnavailableError("PAPER_FUNDING_REFRESH_DEADLINE_EXPIRED")
        try:
            _forecast(origin, key, point, age)
        except PaperFundingUnavailableError:
            pass
        else:
            return  # Latest settled print is still proven for this same actual period.
        task, loop = asyncio.current_task(), asyncio.get_running_loop()
        if task is None or key in origin.active or (origin.loop and origin.loop[0] is not loop):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_REFRESH_TASK_REQUIRED")
        if not origin.loop:
            origin.loop.append(loop)
        origin.active[key] = task
        try:
            observed = await origin.client.fetch_usdm_funding_history_observed(
                symbol=key.symbol, limit=_HISTORY_ROWS
            )
            _OWNER_ORIGIN(self)
            after = _point(origin)
            current = _snapshot(origin, key, after)
            if snapshot.mark is None or current.mark is None:
                raise PaperFundingUnavailableError("PAPER_FUNDING_NATIVE_STREAM_ESTIMATE_REQUIRED")
            if (
                origin.active.get(key) is not task
                or asyncio.current_task() is not task
                or after.mono_ns >= deadline_ns
                or current.mark.next_funding_ms != snapshot.mark.next_funding_ms
                or observed.body_available_mono_ns < point.mono_ns
                or observed.page_accepted_mono_ns > after.mono_ns
            ):
                raise PaperFundingUnavailableError("PAPER_FUNDING_REFRESH_CUT_CHANGED")
            candidate = _History(observed, current.mark.next_funding_ms)
            previous = origin.history.get(key)
            origin.history[key] = candidate
            try:
                _forecast(origin, key, after, age)
            except BaseException:
                if previous is None:
                    origin.history.pop(key, None)
                else:
                    origin.history[key] = previous
                raise
        finally:
            if origin.active.get(key) is task:
                origin.active.pop(key)

    def capture(self, *, max_age_ns: int) -> NativePaperFundingCut:
        origin = _OWNER_ORIGIN(self)
        age = _age(max_age_ns)
        _pair_classes_current()
        point = _point(origin)
        pairs = tuple(_seal_pair(origin, key, point) for key in origin.keys)
        forecasts = tuple(_forecast(origin, key, point, age) for key in origin.keys)
        latest = replace(point, source_root=_NQ_CONTROLLER_CAPTURE(origin.source._controller))
        if (
            _CAPTURE(origin.reader._owner).snapshot != point.clock_snapshot
            or tuple(_forecast(origin, key, latest, age) for key in origin.keys) != forecasts
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_CLOCK_CHANGED_DURING_CUT")
        _check(origin)
        cut = NativePaperFundingCut(point.utc_ns, point.mono_ns, forecasts)
        _ISSUED[cut] = _Issued(
            origin, point, tuple(row.model_dump_json().encode("utf-8") for row in forecasts), pairs
        )
        return cut

    def require_source(self, source: BinanceMarketSource, keys: tuple[InstrumentKey, ...]) -> None:
        origin = _OWNER_ORIGIN(self)
        if (
            source is not origin.source
            or type(keys) is not tuple
            or any(type(key) is not InstrumentKey for key in keys)
            or keys != origin.keys
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_EXPECTED_SOURCE_REQUIRED")

    def validate(self, cut: NativePaperFundingCut, *, max_age_ns: int) -> None:
        origin = _OWNER_ORIGIN(self)
        age = _age(max_age_ns)
        _pair_classes_current()
        issued = _ISSUED.get(cut) if type(cut) is NativePaperFundingCut else None
        if (
            issued is None
            or issued.origin is not origin
            or cut.utc_ns != issued.point.utc_ns
            or cut.mono_ns != issued.point.mono_ns
            or type(cut.forecasts) is not tuple
            or any(type(row) is not PaperFundingForecast for row in cut.forecasts)
            or tuple(row.model_dump_json().encode("utf-8") for row in cut.forecasts)
            != issued.forecasts
            or type(issued.pairs) is not tuple
            or any(type(pair) is not _PairSeal for pair in issued.pairs)
            or tuple(pair.key for pair in issued.pairs) != origin.keys
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_CUT_REQUIRED")
        current = _point(origin)
        for key in origin.keys:
            _selected_record_body(origin, key, current)
        if not all(_history_current(origin, pair) for pair in issued.pairs):
            raise PaperFundingUnavailableError("PAPER_FUNDING_CUT_NO_LONGER_CURRENT")
        # The original cut can be young while the settlement boundary has
        # already passed. Check the pair at NOW too, without refreshing its
        # original mark/history reception times or rewriting the issued cut.
        for key in origin.keys:
            _forecast(origin, key, current, age)
        if (
            not 0 <= current.mono_ns - cut.mono_ns <= age
            or current.clock_snapshot != issued.point.clock_snapshot
            or any(
                _pair_material(origin, pair.key, current) != pair.material for pair in issued.pairs
            )
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_CUT_NO_LONGER_CURRENT")

    def close(self) -> None:
        _ORIGINS.pop(self, None)


_OWNER_METHODS = tuple(
    (name, vars(NativePaperFunding)[name])
    for name in (
        "__init__",
        "_origin",
        "refresh",
        "capture",
        "require_source",
        "validate",
        "close",
    )
)
_OWNER_ORIGIN = NativePaperFunding._origin

# Literal native ContractRecord fields: no model/schema/serializer discovery.
_RECORD_TEXT_FIELDS = (
    "symbol",
    "pair",
    "contract_type_raw",
    "status_raw",
    "underlying_raw",
    "base_asset",
    "quote_asset",
    "margin_asset",
)
_RECORD_DECIMAL_FIELDS = ("tick_size", "step_size", "min_price", "max_price")
_RECORD_OPTIONAL_DECIMAL_FIELDS = (
    "contract_size",
    "percent_price_up",
    "percent_price_down",
    "min_notional",
    "contract_value",
)
_RECORD_FIELDS = (
    "venue",
    *_RECORD_TEXT_FIELDS,
    "delivery_ms",
    "onboard_ms",
    *_RECORD_DECIMAL_FIELDS,
    *_RECORD_OPTIONAL_DECIMAL_FIELDS,
)


def _record_storage_roles() -> tuple[
    tuple[type, str, GetSetDescriptorType | MemberDescriptorType], ...
]:
    roles = []
    for name, kind in (
        ("__dict__", GetSetDescriptorType),
        ("__pydantic_extra__", MemberDescriptorType),
        ("__pydantic_private__", MemberDescriptorType),
    ):
        owner = next((base for base in ContractRecord.__mro__ if name in vars(base)), None)
        descriptor = None if owner is None else vars(owner)[name]
        if (
            type(descriptor) is not kind
            or descriptor.__objclass__ is not owner
            or descriptor.__name__ != name
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
        roles.append((owner, name, descriptor))
    return tuple(roles)


_RECORD_STORAGE = _record_storage_roles()
_SNAPSHOT_RECORD = vars(SymbolSnapshot).get("record")


def _complete_pair_data_classes() -> Callable[[], None]:
    """Finite consumed DATA slots, including absent descriptor-dispatch slots."""
    namespace = globals()
    absent = object()
    declarations = tuple(
        (
            kind.__name__,
            kind,
            kind.__mro__,
            tuple(
                (name, vars(kind).get(name, absent))
                for name in (
                    *kind.__dataclass_fields__,
                    "__init__",
                    "__getattribute__",
                    "__getattr__",
                    "__setattr__",
                    "__delattr__",
                )
            ),
            tuple(
                (
                    fn,
                    fn.__code__,
                    fn.__globals__,
                    fn.__closure__,
                    tuple(cell.cell_contents for cell in fn.__closure__ or ()),
                )
                for fn in vars(kind).values()
                if type(fn) is FunctionType
            ),
        )
        for kind in (
            _History,
            _Issued,
            _PairSeal,
            UsdFundingHistoryObservation,
            UsdFundingHistoryPage,
            UsdFundingHistoryRequest,
            UsdFundingHistoryRow,
            SymbolSnapshot,
        )
    )
    record_kind = ContractRecord
    record_mro = record_kind.__mro__
    record_fields = _RECORD_FIELDS
    record_groups = (_RECORD_TEXT_FIELDS, _RECORD_DECIMAL_FIELDS, _RECORD_OPTIONAL_DECIMAL_FIELDS)
    record_storage = _RECORD_STORAGE
    snapshot_kind, snapshot_record = SymbolSnapshot, _SNAPSHOT_RECORD
    record_slots = tuple(
        (
            base,
            tuple(
                (name, vars(base).get(name, absent))
                for name in (
                    *record_fields,
                    "__dict__",
                    "__pydantic_extra__",
                    "__pydantic_private__",
                    "__getattribute__",
                    "__getattr__",
                    "__pydantic_serializer__",
                    "model_dump_json",
                    "family",
                    "status",
                    "is_trading",
                )
            ),
        )
        for base in record_mro
    )
    record_functions = tuple(
        (
            fn,
            fn.__code__,
            fn.__globals__,
            fn.__closure__,
            tuple(cell.cell_contents for cell in fn.__closure__ or ()),
        )
        for base in record_mro
        for name in ("model_dump_json", "__getattr__", "family", "status", "is_trading")
        for slot in (vars(base).get(name),)
        for fn in (slot.fget if type(slot) is property else slot,)
        if type(fn) is FunctionType
    )

    def current() -> None:
        if (
            namespace.get("SymbolSnapshot") is not snapshot_kind
            or namespace.get("_SNAPSHOT_RECORD") is not snapshot_record
            or type(snapshot_record) is not MemberDescriptorType
            or snapshot_record.__objclass__ is not snapshot_kind
            or snapshot_record.__name__ != "record"
            or vars(snapshot_kind).get("record") is not snapshot_record
            or namespace.get("ContractRecord") is not record_kind
            or namespace.get("_RECORD_FIELDS") is not record_fields
            or any(
                namespace.get(name) is not original
                for name, original in zip(
                    (
                        "_RECORD_TEXT_FIELDS",
                        "_RECORD_DECIMAL_FIELDS",
                        "_RECORD_OPTIONAL_DECIMAL_FIELDS",
                    ),
                    record_groups,
                    strict=True,
                )
            )
            or namespace.get("_RECORD_STORAGE") is not record_storage
            or record_kind.__mro__ != record_mro
            or any(
                type(descriptor) is not expected_kind
                or cast("GetSetDescriptorType | MemberDescriptorType", descriptor).__objclass__
                is not owner
                or cast("GetSetDescriptorType | MemberDescriptorType", descriptor).__name__ != name
                or owner not in record_mro
                or vars(owner).get(name) is not descriptor
                or any(name in vars(base) for base in record_mro[: record_mro.index(owner)])
                for (owner, name, descriptor), expected_kind in zip(
                    record_storage,
                    (GetSetDescriptorType, MemberDescriptorType, MemberDescriptorType),
                    strict=True,
                )
            )
            or any(
                vars(base).get(name, absent) is not original
                for base, fields in record_slots
                for name, original in fields
            )
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not function_namespace
                or fn.__closure__ is not cells
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, function_namespace, cells, values in record_functions
            )
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")
        if any(
            namespace.get(name) is not kind
            or kind.__mro__ != mro
            or any(vars(kind).get(field, absent) is not original for field, original in fields)
            or any(
                fn.__code__ is not code
                or fn.__globals__ is not function_namespace
                or fn.__closure__ is not cells
                or len(fn.__closure__ or ()) != len(values)
                or any(
                    cell.cell_contents is not value
                    for cell, value in zip(fn.__closure__ or (), values, strict=True)
                )
                for fn, code, function_namespace, cells, values in functions
            )
            for name, kind, mro, fields, functions in declarations
        ):
            raise PaperFundingUnavailableError("PAPER_FUNDING_ORIGINAL_PAIR_DATA_REQUIRED")

    return current


_pair_classes_current = _complete_pair_data_classes()
