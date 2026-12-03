"""Bounded keyless Scout state, reusing the original numerical producers.

Each listing segment owns one original ScanProjection. Only the final shortlist
is merged, with one global top_n. Clock observations are supplied separately for
every venue and for publication; none is borrowed across venues.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from trader.intel.scan_projection import ScanProjection
from trader.sys.scout.link import (
    AlarmBody,
    BreadthData,
    Component,
    Coverage,
    FamilyData,
    HealthBody,
    RankedRow,
    Ratio,
    ScanNumbers,
    ScoutHealth,
    SnapshotBody,
    VenueClock,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.scan_features import (
    PushOutcome,
    market_breadth,
    scan_decimal,
)
from trader_domain.scan_rank import AttentionComponent, attention_score, rank, scan_components
from trader_domain.scan_vocab import FeatureState, ScanFamily, ValueLabel
from trader_domain.surge import SurgeDetector
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from collections.abc import Mapping
    from decimal import Decimal
    from fractions import Fraction

    from trader.marketdata.state import Receipt
    from trader_domain.clock import ClockOffsetSnapshot, OffsetObservation
    from trader_domain.market_ports import KlineEvent
    from trader_domain.scan_features import (
        Breadth,
        KlineFeatures,
        MarkFeatures,
        OpenInterestChange,
        ScanFeatureParams,
        ScanRow,
        TickerFeatures,
    )
    from trader_domain.scan_rank import AttentionScore
    from trader_domain.surge import SurgeContext, SurgeObservation, SurgeParams


@dataclass(frozen=True, slots=True, kw_only=True)
class ScanInputs:
    """Actual optional public producers; absence stays missing in original components."""

    ticker: TickerFeatures | None
    mark: MarkFeatures | None
    open_interest: OpenInterestChange | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoutCoordinates:
    """Detached coordinates from the serving owner, not a clock/configuration lookup."""

    publication: OffsetObservation
    venues: Mapping[ContractVenue, OffsetObservation]

    def __post_init__(self) -> None:
        object.__setattr__(self, "venues", MappingProxyType(dict(self.venues)))


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoutPush:
    outcome: PushOutcome | None
    alarm: AlarmBody | None
    observation: SurgeObservation | None
    surge_context_missing: bool


def exchange_ms(clock: OffsetObservation) -> int | None:
    """Use the same explicit usable-offset rule as ScanProjection.read."""

    estimate = clock.estimate
    if not estimate.usable_for_signing or estimate.offset_ns is None:
        return None
    return (clock.host_utc_ns + estimate.offset_ns) // NS_PER_MS


def _ordering(key: InstrumentKey) -> str:
    # Internal rank key only. Inverse lookup retains the original InstrumentKey.
    return key.symbol + "\0" + key.segment.value


def _ratio(value: Fraction) -> Ratio:
    return Ratio(numerator=value.numerator, denominator=value.denominator)


def _breadth(value: Breadth) -> BreadthData:
    return BreadthData(
        rising=value.rising,
        falling=value.falling,
        known=value.known,
        share_rising=None if value.share_rising is None else _ratio(value.share_rising),
    )


def _number(value: float | None) -> Decimal | None:
    return None if value is None else scan_decimal(value)


def _numbers(value: KlineFeatures) -> ScanNumbers:
    return ScanNumbers(
        r_1s=_number(value.r_1s),
        r_5s=_number(value.r_5s),
        r_60s=_number(value.r_60s),
        r_5m=_number(value.r_5m),
        r_15m=_number(value.r_15m),
        vr_5s=_number(value.vr_5s),
        vr_60=_number(value.vr_60),
        ti_60=_number(value.ti_60),
        sigma_1m=_number(value.sigma_1m),
        z_5s=_number(value.z_5s),
        z_60=_number(value.z_60),
    )


class ScoutState:
    """Single synchronous owner; public feed/subscription/storage are external owners."""

    def __init__(
        self,
        *,
        universe: Mapping[InstrumentKey, ScanFamily],
        max_symbols: int,
        top_n: int,
        max_age_ms: int,
        feature_params: ScanFeatureParams,
        surge_params: SurgeParams,
        attention_weights: Mapping[AttentionComponent, Decimal],
    ) -> None:
        if type(max_symbols) is not int or max_symbols <= 0:
            raise ValueError("max_symbols must be positive")
        if type(top_n) is not int or not 0 <= top_n <= max_symbols:
            raise ValueError("top_n must fit the single global universe bound")
        # The original scoring constructor validates every supplied weight.
        attention_score({}, attention_weights)
        self._weights = MappingProxyType(dict(attention_weights))
        self._max_symbols = max_symbols
        self._top_n = top_n
        self._max_age_ms = max_age_ms
        self._feature_params = feature_params
        self._surge_params = surge_params
        self._universe: dict[InstrumentKey, ScanFamily] = {}
        self._projections: dict[ContractVenue, ScanProjection] = {}
        self._detectors: dict[InstrumentKey, SurgeDetector] = {}
        self._surge_context: set[InstrumentKey] = set()
        self.replace_universe(universe)

    @property
    def universe(self) -> Mapping[InstrumentKey, ScanFamily]:
        return MappingProxyType(dict(self._universe))

    def replace_universe(self, universe: Mapping[InstrumentKey, ScanFamily]) -> None:
        checked = dict(universe)
        if len(checked) > self._max_symbols:
            raise ValueError("universe exceeds max_symbols")
        for key, family in checked.items():
            supplied_key: object = key
            supplied_family: object = family
            if not isinstance(supplied_key, InstrumentKey):
                raise TypeError("universe requires original InstrumentKeys")
            if not isinstance(supplied_family, ScanFamily):
                raise TypeError("universe requires original ScanFamilies")
            if key.segment is ContractVenue.COIN_M:
                raise ValueError("cancelled COIN-M has no Scout universe")
        removed = self._universe.keys() - checked.keys()
        for key in removed:
            self._detectors.pop(key, None)
            self._surge_context.discard(key)
        by_segment: dict[ContractVenue, set[str]] = {}
        for key in checked:
            by_segment.setdefault(key.segment, set()).add(key.symbol)
        for segment in self._projections.keys() - by_segment.keys():
            del self._projections[segment]
        for segment, symbols in by_segment.items():
            projection = self._projections.get(segment)
            if projection is None:
                self._projections[segment] = ScanProjection(
                    symbols=frozenset(symbols),
                    params=self._feature_params,
                    max_age_ms=self._max_age_ms,
                )
            else:
                projection.replace_universe(frozenset(symbols))
        self._universe = checked

    def invalidate(self, keys: frozenset[InstrumentKey]) -> None:
        """Only an actual serving owner's continuity-loss decision clears state."""

        for key in keys & self._universe.keys():
            self._projections[key.segment].invalidate(frozenset({key.symbol}))
            self._detectors.pop(key, None)
            self._surge_context.discard(key)

    def seed(
        self,
        key: InstrumentKey,
        event: KlineEvent,
        receipt: Receipt,
        clock: ClockOffsetSnapshot,
    ) -> bool:
        if key.symbol != event.symbol:
            raise ValueError("warmup event does not match the supplied instrument")
        if key not in self._universe:
            return False
        return self._projections[key.segment].seed(event, receipt, clock)

    def push(
        self,
        key: InstrumentKey,
        event: KlineEvent,
        receipt: Receipt,
        clock: ClockOffsetSnapshot,
        *,
        surge_context: SurgeContext | None,
    ) -> ScoutPush:
        """Apply one original event; an actual original alarm is returned immediately."""

        if key.symbol != event.symbol:
            raise ValueError("live event does not match the supplied instrument")
        if key not in self._universe:
            return ScoutPush(
                outcome=None,
                alarm=None,
                observation=None,
                surge_context_missing=surge_context is None,
            )
        projection = self._projections[key.segment]
        outcome = projection.push(event, receipt, clock)
        observation = None
        alarm = None
        if outcome is PushOutcome.ACCEPTED:
            if surge_context is None:
                self._surge_context.discard(key)
            else:
                self._surge_context.add(key)
                # This bounded public read preserves the same producer/venue coordinates.
                received = clock.project(host_utc_ns=receipt.utc_ns, monotonic_ns=receipt.mono_ns)
                snapshot = projection.read(received).snapshot
                if snapshot is not None:
                    features = next(
                        row.features for row in snapshot.rows if row.symbol == key.symbol
                    )
                    detector = self._detectors.get(key)
                    if detector is None:
                        detector = SurgeDetector(self._surge_params)
                        self._detectors[key] = detector
                    observation = detector.observe(features, surge_context)
                    if observation.alarm is not None:
                        original = observation.alarm
                        alarm = AlarmBody(
                            key=key,
                            kind=original.kind,
                            tier=original.tier,
                            event_ms=original.event_ms,
                            bar_close_ms=original.bar_close_ms,
                            z_60=original.z_60,
                            vr_60=original.vr_60,
                            r_60s=original.r_60s,
                            label=ValueLabel.SCAN_GRADE,
                        )
        return ScoutPush(
            outcome=outcome,
            alarm=alarm,
            observation=observation,
            surge_context_missing=surge_context is None,
        )

    def snapshot(
        self,
        coordinates: ScoutCoordinates,
        *,
        inputs: Mapping[InstrumentKey, ScanInputs],
    ) -> SnapshotBody | HealthBody:
        """One global shortlist; full coverage/breadth is independent of that cap."""

        coverage: list[Coverage] = []
        venues: list[VenueClock] = []
        live: dict[InstrumentKey, ScanRow] = {}
        for segment, projection in sorted(self._projections.items()):
            clock = coordinates.venues.get(segment)
            read = None if clock is None else projection.read(clock)
            as_of = None if read is None or read.snapshot is None else read.snapshot.as_of_ms
            venues.append(
                VenueClock(
                    segment=segment,
                    as_of_exch_ms=as_of,
                    health=ScoutHealth.UNKNOWN if as_of is None else ScoutHealth.AVAILABLE,
                )
            )
            for key in sorted(self._universe, key=_ordering):
                if key.segment is not segment:
                    continue
                coverage.append(
                    Coverage(
                        key=key,
                        family=self._universe[key],
                        feature_state=(
                            FeatureState.MISSING if read is None else read.coverage[key.symbol]
                        ),
                        clock_known=as_of is not None,
                        surge_context_known=key in self._surge_context,
                    )
                )
            if read is not None and read.snapshot is not None:
                by_symbol = {key.symbol: key for key in self._universe if key.segment is segment}
                for row in read.snapshot.rows:
                    if row.fresh:
                        # Restore the actual composite key, never a chosen trade venue.
                        live[by_symbol[row.symbol]] = row
        if exchange_ms(coordinates.publication) is None:
            return HealthBody(
                health=ScoutHealth.UNKNOWN,
                reason="PUBLICATION_CLOCK_UNKNOWN",
                coverage=tuple(coverage),
                venues=tuple(venues),
            )
        scores: dict[str, AttentionScore] = {}
        rows: dict[str, RankedRow] = {}
        for key, row in live.items():
            extra = inputs.get(key)
            components = scan_components(
                row.features,
                fresh=row.fresh,
                ticker=None if extra is None else extra.ticker,
                mark=None if extra is None else extra.mark,
                open_interest=None if extra is None else extra.open_interest,
            )
            score = attention_score(components, self._weights)
            ordering = _ordering(key)
            scores[ordering] = score
            rows[ordering] = RankedRow(
                key=key,
                venue=key.venue,
                family=self._universe[key],
                event_ms=row.features.as_of_ms,
                bar_close_ms=row.features.bar_close_ms,
                age_ms=row.age_ms,
                close=row.features.close,
                numbers=_numbers(row.features),
                components=tuple(
                    Component(name=name, value=components[name]) for name in AttentionComponent
                ),
                score=_ratio(score.value),
                score_label=ValueLabel.UNCALIBRATED,
                label=ValueLabel.SCAN_GRADE,
            )
        families = tuple(
            FamilyData(
                family=family,
                members=sum(value is family for value in self._universe.values()),
                fresh=sum(self._universe[key] is family for key in live),
                breadth=_breadth(
                    market_breadth(
                        row.features for key, row in live.items() if self._universe[key] is family
                    )
                ),
            )
            for family in ScanFamily
        )
        return SnapshotBody(
            top_n=self._top_n,
            rows=tuple(rows[key] for key in rank(scores)[: self._top_n]),
            coverage=tuple(coverage),
            venues=tuple(venues),
            breadth=_breadth(market_breadth(row.features for row in live.values())),
            families=families,
        )
