"""Borrowed original raw1m PRICE publications, never bars or an ENTRY grant.

The existing stream's close-so-far is only a scalar input to PaperMarket. No
forming Candle enters a decision history, and no lookup renews its receipt.
"""

from __future__ import annotations

import weakref
from dataclasses import dataclass
from types import FunctionType
from typing import TYPE_CHECKING, cast

from trader.admin.ctl.market_source import (
    _CONTRACT_SOURCE_CONTEXT,
    _CONTRACT_SOURCE_CONTEXT_ROLE,
    BinanceMarketSource,
)
from trader.admin.ctl.paper_clock_binding import (
    _NATIVE_PAPER_MARKET_CLOSED_ROLES,
)
from trader.marketdata.candle_store import _CONTRACT_CANDLE_PUBLISHED_ROLE
from trader.risk.market_source import _CONTRACT_FENCE_ORIGINALS
from trader_domain.candles import Timeframe
from trader_domain.clock import SystemClock
from trader_domain.market_quality import LinkPhase
from trader_domain.market_source import (
    _CONTRACT_SERIES_SLOTS,
    MarketSeriesSource,
    _SourceFamily,
)
from trader_domain.paper_ports import PaperContractPrint
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from types import MemberDescriptorType
    from typing import Any

    from trader.admin.ctl.market_source import _ContractSourceContext
    from trader.risk.market_source import _OwnedMarket
    from trader.sys.service.paper_clock import NativePaperClockBundle
    from trader_domain.market_source import OwnedContractPrice


class PaperContractPriceUnavailableError(ValueError):
    """The actual original graph or price consumer has been replaced/retired."""


@dataclass(frozen=True, slots=True, weakref_slot=True)
class _Origin:
    source: BinanceMarketSource
    bundle: NativePaperClockBundle
    source_fields: dict[str, object]
    hub_fields: dict[str, object]
    repository: dict[str, object]
    clock: SystemClock


_CONSTRUCTED: weakref.WeakSet[NativePaperContractPrices] = weakref.WeakSet()
_ISSUED: weakref.WeakKeyDictionary[NativePaperContractPrices, weakref.ReferenceType[_Origin]] = (
    weakref.WeakKeyDictionary()
)
_PRICE_STORAGE = cast(
    "MemberDescriptorType",
    next(descriptor for name, descriptor in _CONTRACT_SERIES_SLOTS if name == "contract_price"),
)
_SERIES_KIND = _PRICE_STORAGE.__objclass__


def _context(source: BinanceMarketSource) -> _ContractSourceContext:
    _clock_binding()
    operation, code, namespace = _CONTRACT_SOURCE_CONTEXT_ROLE
    if (
        operation is not _CONTRACT_SOURCE_CONTEXT
        or operation.__code__ is not code
        or operation.__globals__ is not namespace
        or namespace.get("_CONTRACT_SOURCE_CONTEXT") is not operation
    ):
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    context = operation(source)
    if context is None:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_SOURCE_REQUIRED")
    return cast("_ContractSourceContext", context)


def _clock_binding() -> None:
    for name, operation, code, namespace, closure, contents in _NATIVE_PAPER_MARKET_CLOSED_ROLES:
        if (
            namespace.get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
            or operation.__closure__ is not closure
            or any(
                cell.cell_contents is not original
                for cell, original in zip(closure or (), contents, strict=True)
            )
        ):
            raise PaperContractPriceUnavailableError(
                "PAPER_CONTRACT_ORIGINAL_CLOCK_BINDING_REQUIRED"
            )


def _bundle_values(bundle: object) -> dict[str, Any]:
    _clock_binding()
    operation = next(
        row[1]
        for row in _NATIVE_PAPER_MARKET_CLOSED_ROLES
        if row[0] == "_original_native_paper_market_bundle_values"
    )
    return cast("dict[str, Any]", operation(bundle))


def _blocked(market: object, family: _SourceFamily, key: tuple[str, ...]) -> bool:
    for name, operation, code, namespace in _CONTRACT_FENCE_ORIGINALS:
        if (
            namespace.get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not namespace
        ):
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_FENCE_REQUIRED")
    return bool(_CONTRACT_FENCE_ORIGINALS[0][1](market, family, key))


def _price_scope(
    market: _OwnedMarket | None, key: InstrumentKey, price: OwnedContractPrice
) -> bool:
    if (
        market is None
        or market.observations.series_source is not MarketSeriesSource.NATIVE
        or price.key != key
        or price.connection is None
        or price.generation is None
    ):
        return False
    row = market.observations.series.get((key, Timeframe.M1))
    if row is None:
        return False
    if (
        type(row) is not _SERIES_KIND
        or vars(_SERIES_KIND).get("contract_price") is not _PRICE_STORAGE
    ):
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_SERIES_REQUIRED")
    actual_price = _PRICE_STORAGE.__get__(row, _SERIES_KIND)
    connection = market.observations.connections.get(price.connection)
    instrument = market.observations.instruments.get(key)
    if (
        actual_price is not price
        or instrument is None
        or connection is None
        or connection.generation != price.generation
        or connection.facts.phase is not LinkPhase.LIVE
    ):
        return False
    scopes = (
        (_SourceFamily.CANDLE_BINDING, ("SOURCE",)),
        (_SourceFamily.CANDLE_BINDING, ("HANDLER",)),
        (_SourceFamily.SERIES, (key.symbol, "CONTRACT_PRICE")),
        (_SourceFamily.INSTRUMENT, (key.symbol,)),
        (_SourceFamily.CONNECTION, (price.connection,)),
    )
    return not any(_blocked(market, family, scope) for family, scope in scopes)


class NativePaperContractPrices:
    """One completed same-owner reader; constructor-shaped shells grant nothing."""

    __slots__ = ("__weakref__", "_origin")

    def __init__(
        self, source: BinanceMarketSource, *, clock_bundle: NativePaperClockBundle
    ) -> None:
        for name, operation, code, namespace in _READER_FUNCTIONS:
            if (
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not namespace
            ):
                raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
        _owner_class(self)
        if type(self) is not NativePaperContractPrices or self in _CONSTRUCTED:
            raise PaperContractPriceUnavailableError(
                "PAPER_CONTRACT_ORIGINAL_CONSTRUCTION_REQUIRED"
            )
        context = _context(source)
        _clock_binding()
        values = _bundle_values(clock_bundle)
        if (
            context.source.get("_bundle") is not clock_bundle
            or context.repository_owner is not values["_repository"]
            or type(values["_clock"]) is not SystemClock
            or context.hub.get("_clock") is not values["_clock"]
        ):
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ONE_NATIVE_CLOCK_REQUIRED")
        origin = _Origin(
            source,
            clock_bundle,
            context.source,
            context.hub,
            context.repository,
            cast("SystemClock", values["_clock"]),
        )
        self._origin: _Origin | None = origin
        _CONSTRUCTED.add(self)
        _ISSUED[self] = weakref.ref(origin)

    def latest(self, key: InstrumentKey) -> PaperContractPrint | None:
        for name, operation, code, namespace in _READER_FUNCTIONS:
            if (
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not namespace
            ):
                raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
        origin = _require(self)
        if type(key) is not InstrumentKey:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_EXACT_KEY_REQUIRED")
        context = _current(origin)
        read, code, namespace = _CONTRACT_CANDLE_PUBLISHED_ROLE
        if read.__code__ is not code or read.__globals__ is not namespace:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_CANDLE_REQUIRED")
        witness = read(context.candles, key.symbol)
        if witness is None or context.binding_stamp != witness[2]:
            return None
        price = witness[0]
        if not _price_scope(context.repository["_root"].market, key, price):
            return None
        final = _current(origin)
        if (
            final.binding_stamp != witness[2]
            or not _price_scope(final.repository["_root"].market, key, price)
            or read(final.candles, key.symbol) is not witness
        ):
            return None
        return PaperContractPrint(
            key=key,
            price=price.price,
            event_ms=price.event_ms,
            received_mono_ns=price.received_mono_ns,
        )

    def require_source(
        self, source: BinanceMarketSource, *, clock_bundle: NativePaperClockBundle
    ) -> None:
        for name, operation, code, namespace in _READER_FUNCTIONS:
            if (
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not namespace
            ):
                raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
        origin = _require(self)
        if origin.source is not source or origin.bundle is not clock_bundle:
            raise PaperContractPriceUnavailableError("PAPER_CONTRACT_EXPECTED_SOURCE_REQUIRED")
        _current(origin)

    def close(self) -> None:
        for name, operation, code, namespace in _READER_FUNCTIONS:
            if (
                namespace.get(name) is not operation
                or operation.__code__ is not code
                or operation.__globals__ is not namespace
            ):
                raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
        _require(self)
        self._origin = None
        _ISSUED.pop(self, None)


def _current(origin: _Origin) -> _ContractSourceContext:
    context = _context(origin.source)
    _clock_binding()
    values = _bundle_values(origin.bundle)
    if (
        context.source is not origin.source_fields
        or context.hub is not origin.hub_fields
        or context.repository is not origin.repository
        or not context.current()
        or context.source.get("_bundle") is not origin.bundle
        or context.repository_owner is not values["_repository"]
        or values["_clock"] is not origin.clock
        or context.hub.get("_clock") is not origin.clock
    ):
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_GRAPH_CHANGED")
    return context


_OWNER_LAYOUT = tuple(vars(NativePaperContractPrices).items())
_OWNER_MRO = NativePaperContractPrices.__mro__
_OWNER_ORIGIN = vars(NativePaperContractPrices)["_origin"]
_OWNER_CODES = tuple(
    (operation, operation.__code__, operation.__globals__)
    for _name, operation in _OWNER_LAYOUT
    if isinstance(operation, FunctionType)
)
_OWNER_LOOKUPS = tuple(
    (base, name, vars(base).get(name))
    for base in _OWNER_MRO
    for name in ("__getattribute__", "__getattr__", "__hash__", "__eq__")
)


def _owner_class(owner: NativePaperContractPrices) -> None:
    if (
        type(owner) is not NativePaperContractPrices
        or NativePaperContractPrices.__mro__ != _OWNER_MRO
        or any(
            vars(NativePaperContractPrices).get(name) is not value for name, value in _OWNER_LAYOUT
        )
        or any(
            operation.__code__ is not code or operation.__globals__ is not namespace
            for operation, code, namespace in _OWNER_CODES
        )
        or any(vars(base).get(name) is not value for base, name, value in _OWNER_LOOKUPS)
    ):
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")


def _require(owner: NativePaperContractPrices) -> _Origin:
    _owner_class(owner)
    issued = _ISSUED.get(owner)
    if issued is None:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
    try:
        origin = _OWNER_ORIGIN.__get__(owner, NativePaperContractPrices)
    except AttributeError:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED") from None
    if issued() is not origin or type(origin) is not _Origin:
        raise PaperContractPriceUnavailableError("PAPER_CONTRACT_ORIGINAL_OWNER_REQUIRED")
    return origin


_READER_FUNCTIONS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in (
        "_context",
        "_clock_binding",
        "_bundle_values",
        "_blocked",
        "_price_scope",
        "_current",
        "_owner_class",
        "_require",
    )
    for operation in (globals()[name],)
)
_NATIVE_CONTRACT_PRICE_METHODS = tuple(
    (name, operation, operation.__code__, operation.__globals__)
    for name in ("__init__", "latest", "require_source", "close")
    for operation in (vars(NativePaperContractPrices)[name],)
)
_NATIVE_CONTRACT_PRICE_KIND = NativePaperContractPrices
_NATIVE_CONTRACT_PRICE_LAYOUT = (_OWNER_MRO, _OWNER_LAYOUT, _OWNER_LOOKUPS)
