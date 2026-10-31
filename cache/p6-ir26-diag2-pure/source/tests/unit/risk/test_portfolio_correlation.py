"""Correlated positions are one bet (Phase 4 plan, task R7; RISK_PORTFOLIO RK-61, RK-62).

CR-03: LONG BTC, ETH, SOL and AVAX at 0.25% of equity each fill the 1% cluster cap; a fifth
crypto long is rejected (nothing left) or clipped (some left) with ``RISK.LIMIT_CORRELATION``.
CR-04: an opposite position frees no cluster risk (no hedge credit). The clusters are task R5's,
over a correlation matrix with the plan's LIVE crypto correlations (``book_support``); the cap
values are the registry defaults. Expected amounts are written out or computed with
``fractions.Fraction``.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.risk.book_support import (
    CLUSTERS,
    EQUITY,
    LIMITS,
    LONG,
    PRICE,
    SHORT,
    book_inputs,
    coin_spec,
    held,
    make_terms,
)
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_book import (
    BookMetrics,
    BookTerms,
    CapCandidate,
    CapHeadroom,
    RiskScope,
    book_exposures,
    book_metrics,
    cap_candidate,
    cap_headroom,
    equity_for_sizing,
    tightest,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import HeldPosition, InstrumentRiskSpec
from trader_domain.risk_intent import OrderKind
from trader_domain.venues import VenueId

TERMS: Final = make_terms()
BINANCE: Final = RiskScope.of_venue(VenueId.BINANCE)
SPECS: Final = {coin: coin_spec(coin) for coin in ("BTC", "ETH", "SOL", "AVAX", "XRP")}
GOLD: Final = coin_spec("XAU")
UNIT_LOSS: Final = Decimal(5)
"""The loss of one unit of a candidate at 100 with its stop at 95 (no fee in these books)."""
CLUSTER_CAP: Final = Fraction(LIMITS.max_cluster_risk_fraction) * Fraction(EQUITY)
"""The cluster cap in USD: 1% of the 10,000 USD paper equity."""


def metrics_of(positions: list[HeldPosition], *extra: InstrumentRiskSpec) -> BookMetrics:
    specs = [*SPECS.values(), *extra]
    inputs = book_inputs(specs, positions=positions)
    equity = equity_for_sizing(inputs, BINANCE, TERMS)
    return book_metrics(scope=BINANCE, equity=equity, exposures=book_exposures(inputs, TERMS))


def candidate_of(
    spec: InstrumentRiskSpec, side: PositionDirection = LONG, terms: BookTerms = TERMS
) -> CapCandidate:
    """An entry of ``spec`` at 100 whose unit loses 5 USD at its stop, ISOLATED at leverage 5."""
    inputs = book_inputs([*SPECS.values(), GOLD])
    return cap_candidate(
        inputs,
        spec,
        terms,
        side=side,
        order_kind=OrderKind.LIMIT,
        entry_price=PRICE,
        unit_loss=UNIT_LOSS,
        margin_type=MarginType.ISOLATED,
        leverage=5,
    )


def cluster_cap(rows: tuple[CapHeadroom, ...]) -> CapHeadroom:
    (found,) = [row for row in rows if row.code is RiskCode.LIMIT_CORRELATION]
    return found


def four_longs() -> list[HeldPosition]:
    return [held(SPECS[coin]) for coin in ("BTC", "ETH", "SOL", "AVAX")]


def test_the_test_clusters_are_the_crypto_coins_and_gold_alone() -> None:
    assert CLUSTERS == (("AVAX", "BTC", "ETH", "SOL", "XRP"), ("XAU",))


def test_cr03_four_longs_fill_the_cluster_and_a_fifth_long_is_rejected() -> None:
    metrics = metrics_of(four_longs())
    # 4 x 5 units x (100 - 95) = 100 USD = 1% of 10,000: the cap, exactly.
    assert metrics.clusters == {"AVAX": Decimal(100)}
    assert Fraction(metrics.clusters["AVAX"]) == CLUSTER_CAP
    assert metrics.fraction(metrics.clusters["AVAX"]) == LIMITS.max_cluster_risk_fraction
    rows = cap_headroom(metrics, candidate_of(SPECS["XRP"]), LIMITS, base_equity=metrics.equity)
    assert cluster_cap(rows).max_quantity == 0
    binding = tightest(rows)
    assert binding is not None
    assert binding.code is RiskCode.LIMIT_CORRELATION
    assert binding.max_quantity == 0
    # The open-risk cap alone would still allow 10 units: (150 - 100) / 5.
    (open_risk,) = [row for row in rows if row.code is RiskCode.LIMIT_OPEN_RISK]
    assert open_risk.max_quantity == 10


def test_cr03_three_longs_leave_room_and_a_fifth_long_is_clipped_by_the_cluster() -> None:
    metrics = metrics_of(four_longs()[:3])
    rows = cap_headroom(metrics, candidate_of(SPECS["XRP"]), LIMITS, base_equity=metrics.equity)
    binding = tightest(rows)
    assert binding is not None
    assert binding.code is RiskCode.LIMIT_CORRELATION
    # (100 - 75) / 5 = 5 units, on the 0.001 step.
    expected = (CLUSTER_CAP - 75) / Fraction(UNIT_LOSS)
    assert binding.max_quantity == Decimal(5)
    assert Fraction(binding.max_quantity) == expected


def test_cr04_an_opposite_position_frees_no_cluster_risk() -> None:
    positions = [*four_longs()[:3], held(SPECS["AVAX"], direction=SHORT, stop_price=Decimal(105))]
    metrics = metrics_of(positions)
    # The short's 25 USD adds to the longs' 75: no hedge credit.
    assert metrics.clusters == {"AVAX": Decimal(100)}
    assert metrics.net == Decimal(1000)
    for side in (LONG, SHORT):
        rows = cap_headroom(
            metrics, candidate_of(SPECS["XRP"], side), LIMITS, base_equity=metrics.equity
        )
        assert cluster_cap(rows).max_quantity == 0


def test_a_short_candidate_is_not_given_room_by_the_longs_of_its_cluster() -> None:
    metrics = metrics_of(four_longs()[:2])
    long_rows = cap_headroom(metrics, candidate_of(SPECS["XRP"], LONG), LIMITS, base_equity=EQUITY)
    short_rows = cap_headroom(
        metrics, candidate_of(SPECS["XRP"], SHORT), LIMITS, base_equity=EQUITY
    )
    assert cluster_cap(long_rows).max_quantity == cluster_cap(short_rows).max_quantity == 10


def test_the_cluster_is_one_bucket_for_every_coin_of_it_not_one_per_symbol() -> None:
    metrics = metrics_of(four_longs())
    assert set(metrics.clusters) == {"AVAX"}
    assert {row.cluster for row in metrics.exposures} == {"AVAX"}
    assert len(metrics.underlyings) == 4


def test_a_coin_of_another_cluster_is_not_bound_by_the_full_crypto_cluster() -> None:
    metrics = metrics_of(four_longs(), GOLD)
    rows = cap_headroom(metrics, candidate_of(GOLD), LIMITS, base_equity=metrics.equity)
    gold = cluster_cap(rows)
    assert gold.used == 0
    assert gold.max_quantity == Decimal(20)
    binding = tightest(rows)
    assert binding is not None
    assert binding.code is not RiskCode.LIMIT_CORRELATION


def test_a_coin_of_no_cluster_is_stats_unavailable() -> None:
    terms = make_terms(clusters=(("AVAX", "BTC", "ETH", "SOL"),))
    inputs = book_inputs(list(SPECS.values()), positions=[held(SPECS["XRP"])])
    with pytest.raises(ValueError, match="STATS_UNAVAILABLE") as caught:
        book_exposures(inputs, terms)
    assert getattr(caught.value, "code", None) is RiskCode.STATS_UNAVAILABLE


def test_a_coin_without_a_stress_move_is_stats_unavailable() -> None:
    terms = make_terms(stress_moves={("BTC", LONG): Decimal("0.30")})
    inputs = book_inputs(list(SPECS.values()), positions=[held(SPECS["ETH"])])
    with pytest.raises(ValueError, match="STATS_UNAVAILABLE"):
        book_exposures(inputs, terms)


def test_the_sector_cap_binds_on_a_shared_label_and_skips_a_symbol_without_one() -> None:
    labelled = {
        coin: coin_spec(coin, underlying_sub_types=("Layer-1", "Crypto"))
        for coin in ("BTC", "ETH", "SOL", "XRP")
    }
    specs = [*labelled.values(), SPECS["AVAX"]]
    inputs = book_inputs(specs, positions=[held(labelled[coin]) for coin in ("BTC", "ETH", "SOL")])
    equity = equity_for_sizing(inputs, BINANCE, TERMS)
    metrics = book_metrics(scope=BINANCE, equity=equity, exposures=book_exposures(inputs, TERMS))
    # "Crypto" names no sector; 3 x 25 = 75 USD = the 0.75% sector cap.
    assert metrics.sectors == {"Layer-1": Decimal(75)}
    candidate = cap_candidate(
        inputs,
        labelled["XRP"],
        TERMS,
        side=LONG,
        order_kind=OrderKind.LIMIT,
        entry_price=PRICE,
        unit_loss=UNIT_LOSS,
        margin_type=MarginType.ISOLATED,
        leverage=5,
    )
    rows = cap_headroom(metrics, candidate, LIMITS, base_equity=equity)
    (sector,) = [row for row in rows if row.code is RiskCode.LIMIT_SECTOR]
    assert sector.max_quantity == 0
    unlabelled = cap_candidate(
        inputs,
        SPECS["AVAX"],
        TERMS,
        side=LONG,
        order_kind=OrderKind.LIMIT,
        entry_price=PRICE,
        unit_loss=UNIT_LOSS,
        margin_type=MarginType.ISOLATED,
        leverage=5,
    )
    assert not [
        row
        for row in cap_headroom(metrics, unlabelled, LIMITS, base_equity=equity)
        if row.code is RiskCode.LIMIT_SECTOR
    ]
