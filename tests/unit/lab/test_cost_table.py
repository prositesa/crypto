"""BT9 CostTable builder: point-in-time quantiles, source rank, fixed grid and estimators."""

from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from trader.labdata.cost_table import (
    BAND_EDGES_BPS,
    SOURCE_RANK,
    AggTradePrint,
    Bar,
    CostRowSpec,
    CrossSectionSample,
    DepthBandSample,
    ObservationOrigin,
    Tercile,
    TercilePrior,
    TickerSample,
    build_cost_row,
    build_tercile_priors,
    depth_bands_from_levels,
    effective_spreads,
)
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_model import (
    BUCKET_NS,
    DAY_NS,
    CostPolicy,
    CostRequest,
    CostSource,
    estimate_cost,
)
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_vocab import LabLabel
from trader_domain.latency_model import Profile
from trader_domain.order_book import BookSide
from trader_domain.risk_inputs import LiquiditySource
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey

D = Decimal
SECOND = 1_000_000_000
BUCKET = 10
AS_OF = 2 * DAY_NS + (BUCKET + 1) * BUCKET_NS
EPOCH_ID = "synthetic-epoch"
RECORDER = ObservationOrigin.RECORDER
ARCHIVE = ObservationOrigin.ARCHIVE


def _epoch() -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id=EPOCH_ID,
        listed_from_ns=0,
        listed_to_ns=None,
        contract_multiplier=D(1),
        source_ref="synthetic-only",
        source_sha256="a" * 64,
    )


def _spec(*, min_samples: int = 1) -> CostRowSpec:
    return CostRowSpec(
        model_version="cost-v1",
        row_ref="synthetic-row",
        epoch=_epoch(),
        quote_currency="USDT",
        bucket_utc=BUCKET,
        as_of_ns=AS_OF,
        available_ns=AS_OF,
        window_ns=30 * DAY_NS,
        min_samples=min_samples,
    )


def _at(day: int, offset_s: int) -> int:
    return day * DAY_NS + BUCKET * BUCKET_NS + offset_s * SECOND


def _ticker(
    spread_bps: int, ts: int, *, origin: ObservationOrigin = RECORDER, lag: int = SECOND
) -> TickerSample:
    # mid 100: ask - bid = spread/100 gives exactly `spread_bps` bps of the mid.
    half = D(spread_bps) / 200
    return TickerSample(
        epoch_id=EPOCH_ID,
        timestamp_ns=ts,
        available_ns=ts + lag,
        origin=origin,
        bid_price=D(100) - half,
        ask_price=D(100) + half,
    )


def _depth(
    k: int, ts: int, *, origin: ObservationOrigin = RECORDER, lag: int = SECOND
) -> DepthBandSample:
    return DepthBandSample(
        epoch_id=EPOCH_ID,
        timestamp_ns=ts,
        available_ns=ts + lag,
        origin=origin,
        bid_quote=tuple(D(k * i) for i in range(1, 7)),
        ask_quote=tuple(D(10 * k * i) for i in range(1, 7)),
    )


def _prior(*, available_ns: int = AS_OF - DAY_NS) -> TercilePrior:
    # LIVE-capture golden: .cache/p12-design/sim-fidelity/probe_costs.out.json
    # spread_snapshot.low.spread_bps_p10_p50_p90_max = [1.68, 4.27, 8.31, 25.51] (n = 189).
    return TercilePrior(
        prior_ref="probe-costs-2026-10",
        tercile=Tercile.LOW,
        sample_count=189,
        measurement_end_ns=available_ns,
        available_ns=available_ns,
        spread_p50_bps=D("4.27"),
        spread_p90_bps=D("8.31"),
    )


def test_source_rank_and_band_grid_are_the_planned_literals() -> None:
    # sim-fidelity section 3 rank: recorder book, archive depth, archive ticker, tercile prior.
    expected = ("RECORDED_BOOK", "ARCHIVE_DEPTH", "ARCHIVE_TICKER", "TERCILE_PRIOR")
    assert tuple(x.value for x in SOURCE_RANK) == expected
    assert tuple(x.value for x in CostSource) == expected
    assert SOURCE_RANK[-1] is CostSource.TERCILE_PRIOR
    assert tuple(BAND_EDGES_BPS) == tuple(D(x) for x in (5, 10, 25, 50, 100, 200))


def test_recorded_spread_quantiles_use_only_past_in_bucket_samples() -> None:
    tickers = tuple(_ticker(k, _at(1, k)) for k in range(1, 11))
    future = _ticker(1000, _at(2, 899), lag=2 * BUCKET_NS)  # measured in time, available later
    other_bucket = _ticker(2000, _at(1, 0) + BUCKET_NS)
    stale = _ticker(3000, _at(0, 0))
    spec = _spec()
    narrow = spec.model_copy(update={"window_ns": DAY_NS + BUCKET_NS})
    built = build_cost_row(narrow, tickers=(*tickers, future, other_bucket), depths=(), prior=None)
    assert built is not None
    row = built.row
    # empirical_quantile nearest rank over 1..10 bps: p50 -> 5, p90 -> 9.
    assert (row.spread_p50_bps, row.spread_p90_bps) == (D(5), D(9))
    assert built.spread_samples == 10
    assert row.measurement_end_ns == _at(1, 10)
    assert row.measurement_end_ns <= row.as_of_ns <= row.available_ns
    assert row.source is CostSource.RECORDED_BOOK
    assert row.liquidity_source is LiquiditySource.MARKET_VIEW
    assert built.labels == ()
    assert row.bid_p50 == row.ask_p10 == ()
    # The stale day-0 sample is out of the narrow window but inside the 30-day one.
    wide = build_cost_row(spec, tickers=(*tickers, stale), depths=(), prior=None)
    assert wide is not None
    assert wide.spread_samples == 11


def test_depth_p50_p10_curves_on_the_fixed_grid() -> None:
    depths = tuple(_depth(k, _at(1, k)) for k in range(1, 11))
    future = _depth(1000, _at(2, 1), lag=2 * BUCKET_NS)
    built = build_cost_row(_spec(), tickers=(), depths=(*depths, future), prior=None)
    assert built is not None
    row = built.row
    assert row.source is CostSource.RECORDED_BOOK
    assert row.spread_p50_bps is None
    assert row.spread_p90_bps is None
    for curve in (row.bid_p50, row.ask_p50, row.bid_p10, row.ask_p10):
        assert tuple(p.edge_bps for p in curve) == BAND_EDGES_BPS
    # p50 -> k = 5, p10 -> k = 1 (nearest rank over k = 1..10).
    assert tuple(p.cumulative_quote for p in row.bid_p50) == tuple(D(5 * i) for i in range(1, 7))
    assert tuple(p.cumulative_quote for p in row.bid_p10) == tuple(D(i) for i in range(1, 7))
    assert tuple(p.cumulative_quote for p in row.ask_p50) == tuple(D(50 * i) for i in range(1, 7))
    assert tuple(p.cumulative_quote for p in row.ask_p10) == tuple(D(10 * i) for i in range(1, 7))
    assert built.depth_samples == 10


def test_source_rank_recorder_then_archive_depth_then_archive_ticker() -> None:
    rec = (_ticker(2, _at(1, 1)),)
    arc_t = (_ticker(7, _at(1, 2), origin=ARCHIVE),)
    arc_d = (_depth(3, _at(1, 3), origin=ARCHIVE),)
    first = build_cost_row(_spec(), tickers=(*rec, *arc_t), depths=arc_d, prior=_prior())
    assert first is not None
    assert first.row.source is CostSource.RECORDED_BOOK
    assert first.row.spread_p50_bps == D(2)
    assert first.row.bid_p50 == ()  # archive depth is never mixed into a recorder row
    second = build_cost_row(_spec(), tickers=arc_t, depths=arc_d, prior=_prior())
    assert second is not None
    assert second.row.source is CostSource.ARCHIVE_DEPTH
    assert second.row.liquidity_source is LiquiditySource.LIQUIDITY_PROXY
    assert second.labels == (LabLabel.LIQUIDITY_PROXY,)
    assert second.row.spread_p50_bps == D(7)
    assert second.row.bid_p50[0].cumulative_quote == D(3)
    third = build_cost_row(_spec(), tickers=arc_t, depths=(), prior=_prior())
    assert third is not None
    assert third.row.source is CostSource.ARCHIVE_TICKER
    assert third.row.ask_p50 == ()
    assert third.row.liquidity_source is LiquiditySource.LIQUIDITY_PROXY
    # min_samples: one recorder sample is not enough at 2, so the archive rank decides.
    fallback = build_cost_row(
        _spec(min_samples=2), tickers=(*rec, *arc_t, *arc_t), depths=(), prior=None
    )
    assert fallback is not None
    assert fallback.row.source is CostSource.ARCHIVE_TICKER


@pytest.mark.parametrize(("p50", "p90"), [("4.27", "8.31"), ("3.39", "7.76"), ("1.80", "5.76")])
def test_tercile_prior_is_proxy_estimate_with_live_capture_goldens(p50: str, p90: str) -> None:
    # LIVE-capture goldens: probe_costs.out.json spread_snapshot low/mid/high
    # spread_bps_p10_p50_p90_max p50 and p90 (568 perpetuals with volume).
    prior = _prior().model_copy(update={"spread_p50_bps": D(p50), "spread_p90_bps": D(p90)})
    built = build_cost_row(_spec(), tickers=(), depths=(), prior=prior)
    assert built is not None
    row = built.row
    assert row.source is CostSource.TERCILE_PRIOR
    assert row.liquidity_source is LiquiditySource.LIQUIDITY_PROXY
    assert LabLabel.ESTIMATE in built.labels
    assert LabLabel.LIQUIDITY_PROXY in built.labels
    assert (row.spread_p50_bps, row.spread_p90_bps) == (D(p50), D(p90))
    assert row.measurement_end_ns <= row.as_of_ns <= row.available_ns


def test_future_prior_and_nothing_known_are_refused_or_none() -> None:
    with pytest.raises(ValueError, match="after as_of"):
        build_cost_row(_spec(), tickers=(), depths=(), prior=_prior(available_ns=AS_OF + 1))
    assert build_cost_row(_spec(), tickers=(), depths=(), prior=None) is None
    only_future = (_ticker(3, _at(2, 1), lag=2 * BUCKET_NS),)
    assert build_cost_row(_spec(), tickers=only_future, depths=(), prior=None) is None


def test_foreign_epoch_crossed_book_and_bad_grid_are_refused() -> None:
    foreign = _ticker(3, _at(1, 1)).model_copy(update={"epoch_id": "other"})
    with pytest.raises(ValueError, match="exact instrument epoch"):
        build_cost_row(_spec(), tickers=(foreign,), depths=(), prior=None)
    with pytest.raises(ValidationError, match="crossed"):
        TickerSample(
            epoch_id=EPOCH_ID,
            timestamp_ns=1,
            available_ns=1,
            origin=RECORDER,
            bid_price=D(101),
            ask_price=D(100),
        )
    with pytest.raises(ValidationError, match="fixed grid"):
        DepthBandSample(
            epoch_id=EPOCH_ID,
            timestamp_ns=1,
            available_ns=1,
            origin=RECORDER,
            bid_quote=tuple(D(i) for i in range(5)),
            ask_quote=tuple(D(i) for i in range(6)),
        )


def test_tercile_split_matches_the_568_perpetual_live_capture_sizes() -> None:
    # probe_costs.out.json: n_perpetuals_with_volume 568 -> low 189, mid 189, high 190.
    samples = tuple(
        CrossSectionSample(
            epoch_id=f"e{i:04d}",
            timestamp_ns=AS_OF - SECOND,
            available_ns=AS_OF - SECOND,
            quote_volume=D(i + 1),
            spread_bps=D(30 - 10 * (3 * i // 568)),
        )
        for i in range(568)
    )
    future = CrossSectionSample(
        epoch_id="future",
        timestamp_ns=AS_OF,
        available_ns=AS_OF + 1,
        quote_volume=D(10**9),
        spread_bps=D(0),
    )
    table = build_tercile_priors((*samples, future), prior_ref="p", as_of_ns=AS_OF)
    assert tuple(p.sample_count for p in table.priors) == (189, 189, 190)
    assert tuple(p.tercile for p in table.priors) == tuple(Tercile)
    assert tuple(p.spread_p50_bps for p in table.priors) == (D(30), D(20), D(10))
    low = table.prior_for("e0000")
    assert low is not None
    assert low.tercile is Tercile.LOW
    assert table.prior_for("future") is None


def test_depth_bands_from_levels_are_touch_relative_and_inclusive() -> None:
    asks = (
        (D(100), D(1)),
        (D("100.04"), D(2)),
        (D("100.08"), D(1)),
        (D(101), D(1)),
        (D(103), D(1)),
    )
    assert depth_bands_from_levels(asks, side=BookSide.ASK) == (
        D("300.08"),
        D("400.16"),
        D("400.16"),
        D("400.16"),
        D("501.16"),
        D("501.16"),
    )
    bids = ((D(100), D(1)), (D("99.95"), D(1)), (D(99), D(2)))
    assert depth_bands_from_levels(bids, side=BookSide.BID) == (
        D("199.95"),
        D("199.95"),
        D("199.95"),
        D("199.95"),
        D("397.95"),
        D("397.95"),
    )
    with pytest.raises(ValueError, match="outward"):
        depth_bands_from_levels(bids, side=BookSide.ASK)


def _ln_ratio_101_99() -> Fraction:
    # Independent oracle: ln((1+u)/(1-u)) = 2 * sum u^(2j+1)/(2j+1), u = 1/100.
    u = Fraction(1, 100)
    return 2 * sum((u ** (2 * j + 1) / (2 * j + 1) for j in range(20)), Fraction(0))


def _bar(open_s: int, close: str) -> Bar:
    start = _at(1, open_s)
    return Bar(
        epoch_id=EPOCH_ID,
        open_ns=start,
        close_ns=start + 60 * SECOND,
        available_ns=start + 60 * SECOND,
        high=D(101),
        low=D(99),
        close=D(close),
    )


def test_effective_spread_estimators_match_closed_form_oracles() -> None:
    def trade(price: str, qty: int, *, sell: bool, lag: int = SECOND) -> AggTradePrint:
        ts = _at(1, 5)
        return AggTradePrint(
            epoch_id=EPOCH_ID,
            timestamp_ns=ts,
            available_ns=ts + lag,
            price=D(price),
            quantity=D(qty),
            buyer_is_maker=sell,
        )

    prints = (
        trade("100.02", 1, sell=False),
        trade("100.02", 3, sell=False),
        trade("99.98", 2, sell=True),
        trade("200", 9, sell=False, lag=2 * DAY_NS),  # future: excluded
    )
    bars = (_bar(0, "101"), _bar(60, "100"), _bar(600, "100"))  # third bar is not contiguous
    result = effective_spreads(_spec(), prints=prints, bars=bars)
    assert result.aggtrade_prints == 3
    assert result.aggtrade_bps == D(4)
    assert result.bar_pairs == 1
    assert result.corwin_schultz_bps is not None
    assert result.abdi_ranaldo_bps is not None
    # Equal H/L on both bars: Corwin-Schultz alpha = ln(H/L), S = 2(H-L)/(H+L) = 0.02.
    assert abs(result.corwin_schultz_bps - D(200)) < D("1e-25")
    # close = H: 4 (c - eta)^2 = ln(H/L)^2, so Abdi-Ranaldo S = ln(101/99).
    oracle = _ln_ratio_101_99() * 10_000
    assert abs(Fraction(result.abdi_ranaldo_bps) - oracle) < Fraction(1, 10**25)
    assert result.labels == (LabLabel.ESTIMATE,)
    empty = effective_spreads(_spec(), prints=prints[:2], bars=bars[2:])
    assert empty.aggtrade_bps is None
    assert empty.corwin_schultz_bps is None
    assert empty.abdi_ranaldo_bps is None


_increments = st.lists(st.integers(min_value=0, max_value=10**6), min_size=6, max_size=6)


@settings(max_examples=60, deadline=None)
@given(
    vectors=st.lists(st.tuples(_increments, _increments), min_size=1, max_size=25),
    spreads=st.lists(st.integers(min_value=0, max_value=5000), min_size=1, max_size=25),
)
def test_stress_curve_never_exceeds_base_curve(
    vectors: list[tuple[list[int], list[int]]], spreads: list[int]
) -> None:
    def cumulative(xs: list[int]) -> tuple[Decimal, ...]:
        total, out = 0, []
        for x in xs:
            total += x
            out.append(D(total))
        return tuple(out)

    depths = tuple(
        DepthBandSample(
            epoch_id=EPOCH_ID,
            timestamp_ns=_at(1, i),
            available_ns=_at(1, i),
            origin=RECORDER,
            bid_quote=cumulative(b),
            ask_quote=cumulative(a),
        )
        for i, (b, a) in enumerate(vectors)
    )
    tickers = tuple(_ticker(s, _at(1, i)) for i, s in enumerate(spreads))
    built = build_cost_row(_spec(), tickers=tickers, depths=depths, prior=None)
    assert built is not None
    row = built.row
    assert row.spread_p50_bps is not None
    assert row.spread_p90_bps is not None
    assert row.spread_p90_bps >= row.spread_p50_bps
    for base, stress in ((row.bid_p50, row.bid_p10), (row.ask_p50, row.ask_p10)):
        assert tuple(p.edge_bps for p in base) == tuple(p.edge_bps for p in stress)
        assert all(
            s.cumulative_quote <= b.cumulative_quote for b, s in zip(base, stress, strict=True)
        )


def test_built_row_feeds_estimate_cost_with_stress_at_least_base() -> None:
    tickers = tuple(_ticker(k, _at(1, k)) for k in range(1, 11))
    depths = tuple(_depth(100 * k, _at(1, k)) for k in range(1, 11))
    built = build_cost_row(_spec(), tickers=tickers, depths=depths, prior=None)
    assert built is not None
    policy = CostPolicy(
        policy_ref="explicit-planned-method",
        stress_multiple=D(2),
        max_row_age_ns=30 * DAY_NS,
        own_decay_ns=10 * SECOND,
        impact_y=D(1),
    )
    order = CostRequest(
        epoch=_epoch(),
        quote_currency="USDT",
        decision_ns=3 * DAY_NS + BUCKET * BUCKET_NS + SECOND,
        side=PositionDirection.LONG,
        book=RiskBook.BACKTEST,
        profile=Profile.BASE,
        reference_price=D(100),
        quote_notional=D(500),
        fee_rate=D("0.0005"),
        funding_quote_cost=D(0),
        latency_drift_bps=D(0),
        fallback=None,
    )
    base = estimate_cost(built.row, order, policy, prior_consumptions=())
    stress = estimate_cost(
        built.row,
        order.model_copy(update={"profile": Profile.STRESS}),
        policy,
        prior_consumptions=(),
    )
    assert base.status == stress.status == "ESTIMATE"
    assert base.source is CostSource.RECORDED_BOOK
    assert base.terms is not None
    assert stress.terms is not None
    assert base.terms.half_spread_bps == D("2.5")
    assert stress.terms.model_total_quote.fraction() >= base.terms.model_total_quote.fraction()
