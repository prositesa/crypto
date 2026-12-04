"""Synchronous original-RAW capture; no clock, Store, history or matching authority.

Native mark/top/contract origins are optional audit joins. Their absence does not
invalidate the original DTOs' own reception stamps. A book has no such stamp in
BookView, so its actual receipt and serving-visible coordinate are required.
Quality assessment time is preserved, not treated as market-fact availability.
The service owner must inject the original finite all-engine key provider and
readers; the existing broker/caller hooks remain a separate composition duty.

Owner document: docs/spec/master-prompt.md and docs/spec/readme-answers.md
    (Phase 10 OP4 original RAW observations and capture).
Filled in: Phase 10, read side only.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal, Protocol

from trader.marketdata.events import NativeData, NativeDataKind
from trader_domain.order_book import BookView, DepthDelta, DepthSnapshot

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from trader.marketdata.state import Receipt
    from trader_domain.market_models import BookTop, MarkPriceTick
    from trader_domain.market_ports import MarketView
    from trader_domain.market_source import OwnedContractPrice
    from trader_domain.paper_capture import CapturedMarketInputs
    from trader_domain.paper_ports import PaperContractPrices, PaperContractPrint
    from trader_domain.venues import InstrumentKey


type CaptureRead = Literal[
    "keys",
    "snapshot",
    "book",
    "contract",
    "verdict",
    "book_origin",
    "mark_origin",
    "top_origin",
    "contract_origin",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class BookOrigin:
    """Read-only source metadata for this exact serving book coordinate.

    receipt is the actual stream/owned REST completion receipt supplied by its
    owner, not a verification time. Missing legacy facts remain None. original
    optionally preserves the actual depth E/T/id operands without inventing them.
    connection/generation are diagnostic and may be absent for legitimate REST.
    """

    key: InstrumentKey
    book_version: int
    last_update_id: int
    receipt: Receipt | None
    serving_visible_at_mono_ns: int | None
    connection: str | None
    generation: int | None
    original: DepthDelta | DepthSnapshot | None


class PaperCaptureOrigins(Protocol):
    """Borrow originals from the existing keeper/publisher; never fetch or wait."""

    def book_origin(self, key: InstrumentKey, book: BookView) -> BookOrigin | None:
        """Return the existing book origin without fetching or waiting."""
        ...

    def native_origin(self, key: InstrumentKey, kind: NativeDataKind) -> NativeData | None:
        """Return the existing native series origin without fetching or waiting."""
        ...

    def contract_origin(self, key: InstrumentKey) -> OwnedContractPrice | None:
        """Return the existing contract-price origin without fetching or waiting."""
        ...


@dataclass(frozen=True, slots=True)
class InputOrigins:
    """Optional original book, mark, top and contract facts retained with one capture."""

    book: BookOrigin | None
    mark: NativeData | None
    top: NativeData | None
    contract: OwnedContractPrice | None


@dataclass(frozen=True, slots=True)
class CaptureReadError:
    """An original reader failure and the affected capture coordinate."""

    key: InstrumentKey | None
    read: CaptureRead
    error: Exception


@dataclass(frozen=True, slots=True)
class RawPaperCapture:
    """One bounded immutable map beside the unchanged original RAW value/origin.

    Read failures remain visible; the RAW print is never suppressed. No field
    represents continuity, readiness or permission to match or trade.
    """

    raw: NativeData
    inputs: Mapping[InstrumentKey, CapturedMarketInputs]
    origins: Mapping[InstrumentKey, InputOrigins]
    errors: tuple[CaptureReadError, ...]


def _read[T](
    key: InstrumentKey | None,
    name: CaptureRead,
    reader: Callable[[], T],
    errors: list[CaptureReadError],
) -> T | None:
    try:
        return reader()
    except Exception as error:  # noqa: BLE001 -- Preserve each actual read error without dropping the original RAW print.
        errors.append(CaptureReadError(key, name, error))
        return None


def _book_at_raw(key: InstrumentKey, book: BookView, origin: BookOrigin | None, at: int) -> bool:
    if (
        origin is None
        or origin.key != key
        or book.symbol != key.symbol
        or origin.book_version != book.version
        or origin.last_update_id != book.last_update_id
        or origin.receipt is None
        or origin.serving_visible_at_mono_ns is None
        or type(origin.serving_visible_at_mono_ns) is not int
        or not 0 <= origin.receipt.mono_ns <= origin.serving_visible_at_mono_ns <= at
    ):
        return False
    original = origin.original
    if isinstance(original, DepthDelta):
        return original.symbol == key.symbol and original.last_id == book.last_update_id
    if isinstance(original, DepthSnapshot):
        return original.last_update_id == book.last_update_id
    return original is None


def _native_audit(
    key: InstrumentKey,
    kind: NativeDataKind,
    value: BookTop | MarkPriceTick | None,
    received: int | None,
    native: NativeData | None,
) -> NativeData | None:
    if (
        native is None
        or value is None
        or native.key.kind is not kind
        or native.key.symbol != key.symbol
        or native.value != value
        or native.origin.receipt.mono_ns != received
    ):
        return None
    return native


def _contract_audit(
    key: InstrumentKey, value: PaperContractPrint | None, original: OwnedContractPrice | None
) -> OwnedContractPrice | None:
    if (
        value is None
        or original is None
        or original.key != key
        or original.price != value.price
        or original.event_ms != value.event_ms
        or original.received_mono_ns != value.received_mono_ns
    ):
        return None
    return original


class RawPaperCollector:
    """Capture original all-engine operands once, synchronously before RAW queueing."""

    def __init__(
        self,
        view: MarketView,
        contract_prices: PaperContractPrices,
        observation_keys: Callable[[], tuple[InstrumentKey, ...]],
        *,
        max_keys: int,
        origins: PaperCaptureOrigins | None,
    ) -> None:
        """Retain explicit original readers and the finite key allocation."""
        if type(max_keys) is not int or max_keys < 1:
            raise ValueError("an explicit positive key allocation is required")
        self._view = view
        self._prices = contract_prices
        self._keys = observation_keys
        self._max_keys = max_keys
        self._origins = origins

    def _scope(self) -> tuple[InstrumentKey, ...]:
        from trader_domain.venues import InstrumentKey  # noqa: PLC0415 -- Runtime validation of the original key, no service/Store import.

        keys = self._keys()
        if (
            type(keys) is not tuple
            or len(keys) > self._max_keys
            or any(not isinstance(key, InstrumentKey) for key in keys)
            or len(set(keys)) != len(keys)
        ):
            raise ValueError("original unique immutable keys within the allocation are required")
        return keys

    def _one(
        self, key: InstrumentKey, at: int, errors: list[CaptureReadError]
    ) -> tuple[CapturedMarketInputs, InputOrigins]:
        snapshot = _read(key, "snapshot", lambda: self._view.symbol(key.symbol), errors)
        book = _read(key, "book", lambda: self._view.book(key.symbol, None), errors)
        contract = _read(key, "contract", lambda: self._prices.latest(key), errors)
        verdict = _read(key, "verdict", lambda: self._view.verdict(key.symbol), errors)
        original_snapshot = snapshot
        origins = self._origins
        captured_book = book
        book_origin = (
            None
            if origins is None or captured_book is None
            else _read(key, "book_origin", lambda: origins.book_origin(key, captured_book), errors)
        )
        mark_origin = top_origin = contract_origin = None
        if origins is not None:
            mark_origin = _read(
                key, "mark_origin", lambda: origins.native_origin(key, NativeDataKind.MARK), errors
            )
            top_origin = _read(
                key,
                "top_origin",
                lambda: origins.native_origin(key, NativeDataKind.BOOK_TOP),
                errors,
            )
            contract_origin = _read(
                key, "contract_origin", lambda: origins.contract_origin(key), errors
            )
        if snapshot is not None and (
            snapshot.record.venue is not key.segment
            or snapshot.record.symbol != key.symbol
            or any(
                stamp is not None and stamp > at
                for stamp in (
                    snapshot.mark_received_mono_ns,
                    snapshot.top_received_mono_ns,
                )
            )
        ):
            snapshot = None
        if book is not None and not _book_at_raw(key, book, book_origin, at):
            book = None
        if contract is not None and (contract.key != key or contract.received_mono_ns > at):
            contract = None
        if verdict is not None and verdict.symbol != key.symbol:
            verdict = None
        # A later quality assessment is not a new source-data receipt. Leave all
        # original quality/freshness policy decisions to the existing consumer.
        if original_snapshot is not None:
            mark_origin = _native_audit(
                key,
                NativeDataKind.MARK,
                original_snapshot.mark,
                original_snapshot.mark_received_mono_ns,
                mark_origin,
            )
            top_origin = _native_audit(
                key,
                NativeDataKind.BOOK_TOP,
                original_snapshot.top,
                original_snapshot.top_received_mono_ns,
                top_origin,
            )
        else:
            mark_origin = top_origin = None
        metadata = InputOrigins(
            book_origin, mark_origin, top_origin, _contract_audit(key, contract, contract_origin)
        )
        return (snapshot, book, contract, verdict), metadata

    def capture(self, raw: NativeData) -> RawPaperCapture:
        """Capture per-key original operands and read errors beside the aggregate RAW event."""
        if raw.key.kind is not NativeDataKind.AGGREGATE_TRADE:
            raise ValueError("capture requires the original aggregate-trade RAW event")
        errors: list[CaptureReadError] = []
        keys = _read(None, "keys", self._scope, errors)
        inputs: dict[InstrumentKey, CapturedMarketInputs] = {}
        origins: dict[InstrumentKey, InputOrigins] = {}
        if keys is not None:
            for key in keys:
                inputs[key], origins[key] = self._one(key, raw.origin.receipt.mono_ns, errors)
        return RawPaperCapture(
            raw, MappingProxyType(inputs), MappingProxyType(origins), tuple(errors)
        )
