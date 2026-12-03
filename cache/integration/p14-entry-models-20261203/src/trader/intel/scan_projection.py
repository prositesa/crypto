"""Single-owner scan state over original typed market facts.

Core and Scout may drive this same engine. The caller owns source continuity,
universe changes and publication cadence; this module owns no clock, I/O, queue
or subscription. A read carries a real ScanSnapshot plus full-universe coverage:
an unseen pair has no invented KlineFeatures or price. This is advisory DATA,
never financial admission or evidence that a producer is attached.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader_domain.clock import NS_PER_MS
from trader_domain.scan_features import KlinePush, PushOutcome, SymbolScan, scan_snapshot
from trader_domain.scan_vocab import FeatureState

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.marketdata.state import Receipt
    from trader_domain.clock import ClockOffsetSnapshot, OffsetObservation
    from trader_domain.market_ports import KlineEvent
    from trader_domain.scan_features import KlineFeatures, ScanFeatureParams, ScanSnapshot


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanOriginal:
    """The accepted producer originals, including their original receive clock."""

    event: KlineEvent
    receipt: Receipt
    clock: ClockOffsetSnapshot
    received: OffsetObservation


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanProjectionRead:
    """Detached state at one supplied clock observation; no offset means no snapshot.

    Coverage includes every current universe member, including pairs without a
    first live event. Originals are never restamped by a read. A clock alarm is
    retained in ``clock`` and grants no entry permission.
    """

    snapshot: ScanSnapshot | None
    clock: OffsetObservation
    coverage: Mapping[str, FeatureState]
    originals: Mapping[str, ScanOriginal]
    warmup_originals: Mapping[str, ScanOriginal]


def _universe(symbols: object) -> frozenset[str]:
    if not isinstance(symbols, frozenset):
        raise TypeError("universe must be a frozenset of nonempty symbols")
    checked: set[str] = set()
    for symbol in symbols:
        if not isinstance(symbol, str) or not symbol:
            raise ValueError("universe must be a frozenset of nonempty symbols")
        checked.add(symbol)
    return frozenset(checked)


class ScanProjection:
    """One venue's bounded universe, driven synchronously by its serving owner.

    The composition owner must keep venues separate because ScanSnapshot uses
    symbol keys. Parameters and freshness bounds are explicit caller inputs.
    Retired generations and actual feed loss must call ``invalidate`` before
    subsequent data. Merely skipping control/display frames is not a gap.
    """

    def __init__(
        self,
        *,
        symbols: frozenset[str],
        params: ScanFeatureParams,
        max_age_ms: int,
    ) -> None:
        if type(max_age_ms) is not int or max_age_ms < 0:
            raise ValueError("max_age_ms must be a non-negative integer")
        self._symbols = _universe(symbols)
        self._params = params
        self._max_age_ms = max_age_ms
        self._scans: dict[str, SymbolScan] = {}
        self._latest: dict[str, KlineFeatures] = {}
        self._originals: dict[str, ScanOriginal] = {}
        self._warmup_originals: dict[str, ScanOriginal] = {}

    def replace_universe(self, symbols: frozenset[str]) -> None:
        """Retain continuing pairs and remove all state of delisted pairs."""
        current = _universe(symbols)
        self.invalidate(self._symbols - current)
        self._symbols = current

    def invalidate(self, symbols: frozenset[str]) -> None:
        """Discard affected continuity; a reconnect must warm those pairs again.

        This accepts an actual owner's loss decision, not an inferred timeout or
        sequence gap from a coalesced consumer. Other pairs remain unchanged.
        """
        for symbol in _universe(symbols) & self._symbols:
            self._scans.pop(symbol, None)
            self._latest.pop(symbol, None)
            self._originals.pop(symbol, None)
            self._warmup_originals.pop(symbol, None)

    def _scan(self, symbol: str) -> SymbolScan:
        scan = self._scans.get(symbol)
        if scan is None:
            scan = SymbolScan(symbol, self._params)
            self._scans[symbol] = scan
        return scan

    @staticmethod
    def _original(event: KlineEvent, receipt: Receipt, clock: ClockOffsetSnapshot) -> ScanOriginal:
        return ScanOriginal(
            event=event,
            receipt=receipt,
            clock=clock,
            received=clock.project(host_utc_ns=receipt.utc_ns, monotonic_ns=receipt.mono_ns),
        )

    def seed(self, event: KlineEvent, receipt: Receipt, clock: ClockOffsetSnapshot) -> bool:
        """Warm from an original closed 1m event before this pair's first live push.

        The event must already have closed at its original E. Its real quote
        volume is used, never Candle.volume (base volume). Seeding does not
        publish a live E or a snapshot row. A later gap-fill integration needs
        its own original closed-bar producer contract.
        """
        if event.symbol not in self._symbols or event.interval != "1m":
            return False
        if not event.closed or event.bar.close_time_ms > event.event_ms:
            raise ValueError("warmup requires an already closed original event")
        if event.symbol in self._latest:
            raise ValueError("warmup must precede the first live event")
        original = self._original(event, receipt, clock)
        accepted = self._scan(event.symbol).closed_bar(
            event.bar.open_time_ms, event.bar.close, event.bar.quote_volume
        )
        if accepted:
            self._warmup_originals[event.symbol] = original
        return accepted

    def push(
        self, event: KlineEvent, receipt: Receipt, clock: ClockOffsetSnapshot
    ) -> PushOutcome | None:
        """Apply an original typed 1m event; unrelated pairs/intervals allocate nothing."""
        if event.symbol not in self._symbols or event.interval != "1m":
            return None
        push = KlinePush(
            symbol=event.symbol,
            event_ms=event.event_ms,
            open_ms=event.bar.open_time_ms,
            close=event.bar.close,
            quote_volume=event.bar.quote_volume,
            taker_buy_quote=event.bar.taker_buy_quote_volume,
            trades=event.bar.trades,
            closed=event.closed,
        )
        original = self._original(event, receipt, clock)
        scan = self._scan(event.symbol)
        outcome = scan.push(push)
        if outcome is PushOutcome.ACCEPTED:
            features = scan.features()
            if features is None:
                raise RuntimeError("accepted live push must have features")
            self._latest[event.symbol] = features
            self._originals[event.symbol] = original
        return outcome

    def read(self, clock: OffsetObservation) -> ScanProjectionRead:
        """Project age from the supplied corrected exchange clock, without a clock read.

        Signing usability is the existing correction rule: an offset alarm alone
        does not stop reads. Missing/uncertain correction stays explicit. Row
        age follows original E, including the existing future-E clamp to zero.
        """
        estimate = clock.estimate
        snapshot = None
        if estimate.usable_for_signing and estimate.offset_ns is not None:
            now_ms = (clock.host_utc_ns + estimate.offset_ns) // NS_PER_MS
            snapshot = scan_snapshot(self._latest, now_ms, self._max_age_ms)
        coverage = dict.fromkeys(sorted(self._symbols), FeatureState.MISSING)
        for symbol, features in self._latest.items():
            coverage[symbol] = features.state
        if snapshot is not None:
            for row in snapshot.rows:
                coverage[row.symbol] = (
                    row.features.state if row.age_ms <= self._max_age_ms else FeatureState.STALE
                )
        return ScanProjectionRead(
            snapshot=snapshot,
            clock=clock,
            coverage=MappingProxyType(coverage),
            originals=MappingProxyType(dict(sorted(self._originals.items()))),
            warmup_originals=MappingProxyType(dict(sorted(self._warmup_originals.items()))),
        )
