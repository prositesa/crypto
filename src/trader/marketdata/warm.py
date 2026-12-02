"""Latest original partial snapshots for a finite, explicitly supplied interest set.

No queue, clock, timer or universe lives here. The original strict decoder runs
only on a requested fresh entry. Source GAP metadata survives invalidation; it
never certifies historical continuity or financial admission.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

from trader.marketdata.events import NativeDataKey, NativeDataKind, NativeGap, NativeGapReason
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import to_decimal
from trader_domain.market_models import MAX_INT64
from trader_domain.market_ports import PartialDepthEvent
from trader_domain.risk_inputs import depth_sample

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.marketdata.events import NativeFrameOrigin
    from trader.marketdata.ingest import IngestSource
    from trader_domain.clock import ClockOffsetSnapshot, OffsetEstimate
    from trader_domain.market_ports import StreamCatalog, StreamDecoder
    from trader_domain.risk_inputs import DepthSample


@dataclass(slots=True)
class _Entry:
    stream: str
    origin: NativeFrameOrigin
    event: PartialDepthEvent | None
    valid: bool = True


def _coordinate(value: int, label: str) -> None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError(f"{label} must be a nonnegative integer clock coordinate")


def _positive_decimal(value: object, label: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{label} must be a positive finite Decimal")
    to_decimal(value)


def _terms(band: Decimal, size: Decimal | None, value: Decimal | None) -> None:
    _positive_decimal(band, "band_fraction")
    if band >= 1:
        raise ValueError("band_fraction must lie in (0, 1)")
    if size is not None:
        _positive_decimal(size, "contract_size")
    if value is not None:
        _positive_decimal(value, "contract_value")
    if size is not None and value is not None:
        raise ValueError("a contract has a size or a value, not both")


def _estimate(
    snapshot: ClockOffsetSnapshot | None, utc_ns: int, mono_ns: int
) -> OffsetEstimate | None:
    if snapshot is None:
        return None
    estimate = snapshot.project(host_utc_ns=utc_ns, monotonic_ns=mono_ns).estimate
    if not estimate.usable_for_signing:
        return None
    return estimate


def _interest_symbols(values: object) -> frozenset[str]:
    if isinstance(values, str | bytes) or not isinstance(values, Sequence):
        raise TypeError("interest is a finite sequence of symbols, not text")
    symbols: set[str] = set()
    for symbol in values:
        if not isinstance(symbol, str):
            raise TypeError("interest symbols must be text")
        symbols.add(symbol)
    return frozenset(symbols)


class WarmBooks:
    def __init__(
        self,
        *,
        catalog: StreamCatalog,
        decoder: StreamDecoder,
        max_age_ns: int,
        on_gap: Callable[[NativeGap], None],
    ) -> None:
        if type(max_age_ns) is not int or max_age_ns <= 0:
            raise ValueError("max_age_ns must be an explicit positive integer")
        self._catalog, self._decoder = catalog, decoder
        self._max_age_ns, self._on_gap = max_age_ns, on_gap
        self._streams: dict[str, str] = {}
        self._selected: dict[str, str] = {}
        self._hot: frozenset[str] = frozenset()
        self._entries: dict[str, _Entry] = {}

    @property
    def has_interest(self) -> bool:
        """Whether the actual finite stream-interest map is nonempty."""
        return bool(self._streams)

    def set_interest(
        self, *, warm_symbols: Sequence[str], hot_symbols: Sequence[str], at_mono_ns: int
    ) -> None:
        _coordinate(at_mono_ns, "at_mono_ns")
        hot, warm = _interest_symbols(hot_symbols), _interest_symbols(warm_symbols)
        selected = {
            symbol: self._catalog.build_partial_depth(symbol, 100 if symbol in hot else 500)
            for symbol in hot | warm
        }
        streams = {stream: symbol for symbol, stream in selected.items()}
        if len(streams) != len(selected):
            raise ValueError("distinct interest symbols must have distinct catalog names")
        previous_hot = self._hot
        self._streams, self._selected, self._hot = streams, selected, hot
        demoted: list[tuple[str, _Entry]] = []
        for symbol, entry in tuple(self._entries.items()):
            if symbol in previous_hot and symbol not in hot:
                entry.valid = False
                demoted.append((symbol, entry))
            if symbol not in selected:
                del self._entries[symbol]
            elif selected[symbol] != entry.stream:
                entry.valid = False
        # Complete the finite-map retirement before a notification can fail.
        for symbol, entry in demoted:
            self._gap(symbol, entry, at_mono_ns, NativeGapReason.HOT_DEMOTED)

    def raw_symbol(self, stream: str | None) -> str | None:
        return None if stream is None else self._streams.get(stream)

    def latest_origin(self, symbol: str) -> NativeFrameOrigin | None:
        """Actual retained coordinate, including invalidated metadata; never a healthy read."""
        entry = self._entries.get(symbol)
        return None if entry is None else entry.origin

    def accept_raw(self, stream: str, origin: NativeFrameOrigin) -> None:
        symbol = self.raw_symbol(stream)
        if symbol is not None:
            self._put(symbol, _Entry(stream, origin, None))

    def accept(self, event: PartialDepthEvent, origin: NativeFrameOrigin) -> None:
        symbol = self.raw_symbol(event.stream)
        if symbol is None:
            return
        entry = _Entry(event.stream, origin, event)
        if event.snapshot.symbol != symbol:
            self._put(symbol, entry)
            self._drop(symbol, entry)
            return
        self._put(symbol, entry)

    def _put(self, symbol: str, entry: _Entry) -> None:
        old = self._entries.get(symbol)
        if old is not None and entry.origin.receipt.mono_ns < old.origin.receipt.mono_ns:
            return
        if old is not None and (old.origin.connection, old.origin.generation) != (
            entry.origin.connection,
            entry.origin.generation,
        ):
            old.valid = False
            self._gap(
                symbol,
                entry,
                entry.origin.receipt.mono_ns,
                NativeGapReason.SOURCE_REPLACED,
                origin=entry.origin,
            )
        self._entries[symbol] = entry

    def _fresh(
        self,
        entry: _Entry,
        now_mono_ns: int,
        now_utc_ns: int,
        current_clock: ClockOffsetSnapshot | None,
        event_ms: int,
    ) -> bool:
        original = entry.origin
        receipt = original.receipt
        if now_mono_ns < receipt.mono_ns:
            return False
        if _estimate(original.clock, receipt.utc_ns, receipt.mono_ns) is None:
            return False
        current = _estimate(current_clock, now_utc_ns, now_mono_ns)
        if current is None or current.offset_ns is None or current.uncertainty_ns is None:
            return False
        upper = now_utc_ns + current.offset_ns + current.uncertainty_ns
        event_ns = event_ms * NS_PER_MS
        if event_ns > upper:
            return False
        return max(now_mono_ns - receipt.mono_ns, upper - event_ns) <= self._max_age_ns

    def _event(self, symbol: str, entry: _Entry) -> PartialDepthEvent | None:
        event = entry.event
        if event is None:
            decoded = self._decoder.decode(entry.origin.frame.text)
            if not isinstance(decoded, PartialDepthEvent):
                self._drop(symbol, entry)
                return None
            event = decoded
        if event.stream != entry.stream or event.snapshot.symbol != symbol:
            self._drop(symbol, entry)
            return None
        entry.event = event
        return event

    def read(
        self,
        symbol: str,
        *,
        now_mono_ns: int,
        now_utc_ns: int,
        current_clock: ClockOffsetSnapshot | None,
        band_fraction: Decimal,
        contract_size: Decimal | None,
        contract_value: Decimal | None,
    ) -> DepthSample | None:
        _coordinate(now_mono_ns, "now_mono_ns")
        _coordinate(now_utc_ns, "now_utc_ns")
        _terms(band_fraction, contract_size, contract_value)
        entry = self._entries.get(symbol)
        if entry is None or not entry.valid:
            return None
        event = self._event(symbol, entry)
        if event is None or not self._fresh(
            entry, now_mono_ns, now_utc_ns, current_clock, event.snapshot.event_ms
        ):
            return None
        snapshot = event.snapshot
        try:
            sample = depth_sample(
                symbol,
                snapshot.event_ms * NS_PER_MS,
                snapshot.bids,
                snapshot.asks,
                bids_whole=False,
                asks_whole=False,
                band_fraction=band_fraction,
                contract_size=contract_size,
                contract_value=contract_value,
            )
        except ValueError:
            self._drop(symbol, entry)
            return None
        if sample is None:
            self._drop(symbol, entry)
        return sample

    def _drop(self, symbol: str, entry: _Entry) -> None:
        entry.valid = False
        self._gap(
            symbol,
            entry,
            entry.origin.receipt.mono_ns,
            NativeGapReason.DECODE_DROP,
            origin=entry.origin,
        )

    def _gap(
        self,
        symbol: str,
        entry: _Entry,
        at_mono_ns: int,
        reason: NativeGapReason,
        *,
        origin: NativeFrameOrigin | None = None,
        generation: int | None = None,
    ) -> None:
        self._on_gap(
            NativeGap(
                key=NativeDataKey(NativeDataKind.PARTIAL_DEPTH, symbol),
                reason=reason,
                at_mono_ns=at_mono_ns,
                connection=entry.origin.connection,
                generation=entry.origin.generation if generation is None else generation,
                origin=origin,
            )
        )

    def source_keys(self, connection: str, generation: int | None) -> set[NativeDataKey]:
        return {
            NativeDataKey(NativeDataKind.PARTIAL_DEPTH, symbol)
            for symbol, entry in self._entries.items()
            if entry.origin.connection == connection
            and (generation is None or entry.origin.generation == generation)
        }

    def invalidate_symbol(self, symbol: str, at_mono_ns: int, reason: NativeGapReason) -> None:
        _coordinate(at_mono_ns, "at_mono_ns")
        entry = self._entries.get(symbol)
        if entry is not None:
            entry.valid = False
            self._gap(symbol, entry, at_mono_ns, reason)

    def invalidate_source(
        self, connection: str, generation: int | None, at_mono_ns: int, reason: NativeGapReason
    ) -> None:
        _coordinate(at_mono_ns, "at_mono_ns")
        selected = sorted(self.source_keys(connection, generation), key=lambda key: key.symbol)
        for key in selected:
            self._entries[key.symbol].valid = False
        for key in selected:
            self._gap(key.symbol, self._entries[key.symbol], at_mono_ns, reason)

    def lost(self, connection: str, generation: int, at_mono_ns: int) -> None:
        self.invalidate_source(connection, generation, at_mono_ns, NativeGapReason.SOURCE_LOST)

    def stopped(self, connection: str, at_mono_ns: int) -> None:
        self.invalidate_source(connection, None, at_mono_ns, NativeGapReason.SOURCE_LOST)

    def adopted(self, connection: str, generation: int, at_mono_ns: int) -> None:
        _coordinate(at_mono_ns, "at_mono_ns")
        selected = [
            key
            for key in sorted(self.source_keys(connection, None), key=lambda key: key.symbol)
            if self._entries[key.symbol].origin.generation < generation
        ]
        for key in selected:
            self._entries[key.symbol].valid = False
        for key in selected:
            self._gap(
                key.symbol,
                self._entries[key.symbol],
                at_mono_ns,
                NativeGapReason.SOURCE_REPLACED,
                generation=generation,
            )

    def failed(self, source: IngestSource, at_mono_ns: int) -> None:
        self.invalidate_source(
            source.name, source.generation, at_mono_ns, NativeGapReason.SINK_FAILURE
        )
