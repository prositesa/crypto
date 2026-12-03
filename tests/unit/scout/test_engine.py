"""Original market events to one global, venue-safe Scout shortlist."""

from dataclasses import replace
from decimal import Decimal

import pytest

from tests.unit.intel.test_scan_projection import (
    MAX_AGE,
    MINUTE,
    T0,
    event,
    observation,
    offset,
    receipt,
)
from trader.sys.scout.engine import ScoutCoordinates, ScoutState
from trader.sys.scout.link import HealthBody, ScoutHealth, SnapshotBody
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractVenue
from trader_domain.scan_features import PushOutcome, ScanFeatureParams
from trader_domain.scan_rank import DEFAULT_ATTENTION_WEIGHTS, AttentionComponent
from trader_domain.scan_vocab import FeatureState, ScanFamily, SurgeKind, Tier
from trader_domain.surge import SurgeContext, SurgeParams
from trader_domain.venues import InstrumentKey

BINANCE = InstrumentKey(ContractVenue.USD_M, "ALTUSDT")
BYBIT = InstrumentKey(ContractVenue.BYBIT_LINEAR, "ALTUSDT")


def state(
    universe: dict[InstrumentKey, ScanFamily] | None = None,
    *,
    top_n: int = 60,
    max_symbols: int = 100,
) -> ScoutState:
    return ScoutState(
        universe={BINANCE: ScanFamily.CRYPTO} if universe is None else universe,
        max_symbols=max_symbols,
        top_n=top_n,
        max_age_ms=MAX_AGE,
        feature_params=ScanFeatureParams(sigma_half_life_bars=3, sigma_min_bars=2),
        surge_params=SurgeParams(),
        attention_weights=DEFAULT_ATTENTION_WEIGHTS,
    )


def coordinates(*keys: InstrumentKey, at_ms: int = T0) -> ScoutCoordinates:
    return ScoutCoordinates(
        publication=observation(at_ms),
        venues={key.segment: observation(at_ms) for key in keys},
    )


def push(
    scout: ScoutState,
    key: InstrumentKey = BINANCE,
    *,
    at_ms: int = T0,
    price: str = "1",
    quote: str = "60",
    context: SurgeContext | None = None,
) -> None:
    original = event(symbol=key.symbol, at_ms=at_ms, open_ms=at_ms - at_ms % MINUTE, quote=quote)
    bar = replace(
        original.bar,
        open=Decimal(price),
        high=Decimal(price),
        low=Decimal(price),
        close=Decimal(price),
    )
    outcome = scout.push(
        key, replace(original, bar=bar), receipt(at_ms), offset(), surge_context=context
    )
    assert outcome.outcome is PushOutcome.ACCEPTED


def warm(scout: ScoutState, key: InstrumentKey = BINANCE) -> None:
    """The original 60 contiguous quote-volume bars; no replacement feature oracle."""

    for index in range(60):
        opened = T0 - (60 - index) * MINUTE
        original = event(symbol=key.symbol, at_ms=opened + MINUTE - 1, open_ms=opened, closed=True)
        price = Decimal("1.001") if index % 2 == 0 else Decimal(1)
        original = replace(
            original,
            bar=replace(original.bar, open=price, high=price, low=price, close=price),
        )
        assert scout.seed(key, original, receipt(), offset())


def test_one_global_cap_is_not_four_venue_caps() -> None:
    segments = (
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    )
    universe = {
        InstrumentKey(segment, f"X{index:03}USDT"): ScanFamily.CRYPTO
        for segment in segments
        for index in range(20)
    }
    scout = state(universe)
    for key in universe:
        warm(scout, key)
        push(scout, key)
    body = scout.snapshot(coordinates(*universe), inputs={})
    assert isinstance(body, SnapshotBody)
    assert len(body.coverage) == 80
    assert len(body.rows) == 60
    expected = sorted(universe, key=lambda key: (key.symbol, key.segment.value))[:60]
    assert [row.key for row in body.rows] == expected
    assert {row.venue for row in body.rows} == {key.venue for key in expected}
    assert sum(family.members for family in body.families) == 80
    assert sum(family.fresh for family in body.families) == 80


def test_same_symbol_on_two_venues_keeps_both_original_prices() -> None:
    scout = state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.TRADFI}, top_n=2)
    exact = "1.000000000123456789"
    warm(scout, BINANCE)
    push(scout, BINANCE, price=exact)
    warm(scout, BYBIT)
    push(scout, BYBIT, price="2")
    body = scout.snapshot(coordinates(BINANCE, BYBIT), inputs={})
    assert isinstance(body, SnapshotBody)
    assert {(row.key, row.close) for row in body.rows} == {
        (BINANCE, Decimal(exact)),
        (BYBIT, Decimal(2)),
    }
    assert body.rows[0].key == BYBIT
    assert {entry.family for entry in body.coverage} == set(ScanFamily)


def test_a_venue_uses_its_own_offset_and_the_global_breadth_uses_all_fresh_rows() -> None:
    scout = state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.CRYPTO}, top_n=1)
    warm(scout, BINANCE)
    push(scout, BINANCE)
    warm(scout, BYBIT)
    push(scout, BYBIT)
    original = receipt()
    later = offset(offset_ns=2_000 * NS_PER_MS).project(
        host_utc_ns=original.utc_ns, monotonic_ns=original.mono_ns
    )
    body = scout.snapshot(
        ScoutCoordinates(
            publication=observation(),
            venues={BINANCE.segment: observation(), BYBIT.segment: later},
        ),
        inputs={},
    )
    assert isinstance(body, SnapshotBody)
    assert [row.key for row in body.rows] == [BINANCE]
    covered = {entry.key: entry for entry in body.coverage}
    assert covered[BYBIT].feature_state is FeatureState.STALE
    assert covered[BINANCE].clock_known
    assert body.families[0].fresh == 1


def test_missing_venue_clock_never_borrows_publication_or_other_venue_clock() -> None:
    scout = state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.CRYPTO}, top_n=2)
    warm(scout, BINANCE)
    push(scout, BINANCE)
    warm(scout, BYBIT)
    push(scout, BYBIT)
    body = scout.snapshot(coordinates(BINANCE), inputs={})
    assert isinstance(body, SnapshotBody)
    assert [row.key for row in body.rows] == [BINANCE]
    assert (
        next(item for item in body.venues if item.segment is BYBIT.segment).health
        is ScoutHealth.UNKNOWN
    )
    covered = next(item for item in body.coverage if item.key == BYBIT)
    assert not covered.clock_known


def test_missing_publication_clock_is_health_without_a_fabricated_coordinate() -> None:
    scout = state()
    push(scout)
    received = receipt()
    missing = offset(missing=True).project(
        host_utc_ns=received.utc_ns, monotonic_ns=received.mono_ns
    )
    body = scout.snapshot(
        ScoutCoordinates(publication=missing, venues={BINANCE.segment: observation()}), inputs={}
    )
    assert isinstance(body, HealthBody)
    assert body.reason == "PUBLICATION_CLOCK_UNKNOWN"
    assert body.coverage[0].clock_known


def test_actual_warmup_and_live_move_drive_original_alarm_and_rank() -> None:
    scout = state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.CRYPTO}, top_n=1)
    for key in (BINANCE, BYBIT):
        warm(scout, key)
        push(scout, key)
    at = T0 + MINUTE
    original = event(at_ms=at, open_ms=at, quote="600")
    original = replace(
        original,
        bar=replace(
            original.bar,
            open=Decimal("1.02"),
            high=Decimal("1.02"),
            low=Decimal("1.02"),
            close=Decimal("1.02"),
        ),
    )
    context = SurgeContext(
        tier=Tier.UNIVERSE,
        round_trip_cost_fraction=Decimal("0.001"),
        receipt_ms=at,
        offset_uncertainty_ms=1,
        detect_ms=at,
    )
    found = scout.push(BINANCE, original, receipt(at), offset(), surge_context=context)
    assert found.alarm is not None
    assert found.alarm.key == BINANCE
    assert found.alarm.kind is SurgeKind.PUMP
    assert found.alarm.event_ms == at
    assert found.alarm.bar_close_ms == at + MINUTE - 1
    assert found.observation is not None
    assert found.observation.record is not None
    push(scout, BYBIT, at_ms=at)
    body = scout.snapshot(coordinates(BINANCE, BYBIT, at_ms=at), inputs={})
    assert isinstance(body, SnapshotBody)
    assert body.rows[0].key == BINANCE
    components = {component.name: component.value for component in body.rows[0].components}
    assert components[AttentionComponent.VOLUME] == Decimal(1)
    assert components[AttentionComponent.EV] is FeatureState.MISSING
    assert body.breadth.known == 2
    assert body.breadth.rising == 0  # Original breadth reads closed 15m, not live return.
    assert body.breadth.share_rising is not None
    assert body.breadth.share_rising.numerator == 0


def test_missing_surge_context_does_not_invent_an_alarm_or_cost_tier() -> None:
    scout = state()
    warm(scout)
    push(scout)
    push(scout, at_ms=T0 + MINUTE, price="1.02", quote="600")
    body = scout.snapshot(coordinates(BINANCE, at_ms=T0 + MINUTE), inputs={})
    assert isinstance(body, SnapshotBody)
    assert not body.coverage[0].surge_context_known
    assert body.rows[0].numbers.vr_60 is not None
    assert body.rows[0].numbers.vr_60 >= 5


def test_actual_gap_and_universe_retirement_clear_only_their_own_venue() -> None:
    universe = {BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.CRYPTO}
    scout = state(universe, top_n=2)
    for key in universe:
        warm(scout, key)
        push(scout, key)
    scout.invalidate(frozenset({BINANCE}))
    body = scout.snapshot(coordinates(BINANCE, BYBIT), inputs={})
    assert isinstance(body, SnapshotBody)
    assert [row.key for row in body.rows] == [BYBIT]
    scout.replace_universe({BINANCE: ScanFamily.CRYPTO})
    body = scout.snapshot(coordinates(BINANCE), inputs={})
    assert isinstance(body, SnapshotBody)
    assert not body.rows
    assert body.coverage[0].feature_state is FeatureState.MISSING


def test_universe_and_coordinates_detach_caller_owned_mappings() -> None:
    universe = {BINANCE: ScanFamily.CRYPTO}
    scout = state(universe)
    universe.clear()
    clocks = {BINANCE.segment: observation()}
    supplied = ScoutCoordinates(publication=observation(), venues=clocks)
    clocks.clear()
    warm(scout)
    push(scout)
    body = scout.snapshot(supplied, inputs={})
    assert isinstance(body, SnapshotBody)
    assert len(body.rows) == 1
    assert scout.universe == {BINANCE: ScanFamily.CRYPTO}


def test_unseen_members_remain_coverage_without_invented_price_or_breadth() -> None:
    scout = state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.TRADFI}, top_n=1)
    push(scout)
    body = scout.snapshot(coordinates(BINANCE, BYBIT), inputs={})
    assert isinstance(body, SnapshotBody)
    assert body.breadth.known == 0
    assert body.breadth.share_rising is None
    assert not body.rows
    assert (
        next(row for row in body.coverage if row.key == BINANCE).feature_state
        is FeatureState.INSUFFICIENT_DATA
    )
    assert (
        next(row for row in body.coverage if row.key == BYBIT).feature_state is FeatureState.MISSING
    )


@pytest.mark.parametrize("top_n", [-1, 101, True])
def test_global_cap_refuses_invalid_external_configuration(top_n: int) -> None:
    with pytest.raises(ValueError, match="top_n"):
        state(top_n=top_n)


def test_universe_capacity_and_cancelled_segment_are_real_input_bounds() -> None:
    with pytest.raises(ValueError, match="max_symbols"):
        state({BINANCE: ScanFamily.CRYPTO, BYBIT: ScanFamily.CRYPTO}, top_n=1, max_symbols=1)
    with pytest.raises(ValueError, match="COIN-M"):
        state({InstrumentKey(ContractVenue.COIN_M, "BTCUSD_PERP"): ScanFamily.CRYPTO})


def test_an_event_cannot_be_assigned_to_a_different_instrument() -> None:
    scout = state()
    with pytest.raises(ValueError, match="instrument"):
        scout.push(BINANCE, event(symbol="BTCUSDT"), receipt(), offset(), surge_context=None)
