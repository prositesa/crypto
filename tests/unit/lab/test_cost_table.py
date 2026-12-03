"""BT9 CostTable builder (pure L0): point-in-time quantiles, source rank, fixed grid, estimators.

Every control below runs the real builder on a concrete input. The mutant that turns each new
control RED is named in its docstring (lessons 46/81); none was run on the Windows host.
"""

from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from typing import cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.cost_model import (
    BUCKET_NS,
    DAY_NS,
    CostPolicy,
    CostRequest,
    CostSource,
    estimate_cost,
)
from trader_domain.cost_table import (
    BAND_EDGES_BPS,
    MAX_OBSERVATIONS,
    SOURCE_RANK,
    AggTradePrint,
    Bar,
    CostRowSpec,
    CostTableError,
    CostTableRefusal,
    CrossSectionSample,
    DepthBandSample,
    ObservationOrigin,
    SpreadEvidence,
    Tercile,
    TercilePrior,
    TercileTable,
    TickerSample,
    build_cost_row,
    build_tercile_priors,
    depth_bands_from_levels,
    effective_spreads,
)
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_stats import MAX_SERIES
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
PROXY = LiquiditySource.LIQUIDITY_PROXY
# Labelled prior INPUTS, not derived goldens: .cache/p12-design/sim-fidelity/probe_costs.out.json
# holds only per-tercile aggregates (spread_snapshot.<tercile>.n and spread_bps_p10_p50_p90_max:
# low [1.68, 4.27, 8.31, 25.51] n 189, mid [1.12, 3.39, 7.76, 14.56] n 189, high [0.39, 1.8,
# 5.76, 13.45] n 190), no per-instrument spreads, so the builder cannot derive these values from
# it (measured 2026-11-12). They are supplied as each tercile's prior and must pass through.
LIVE_PRIOR_INPUTS = {
    Tercile.LOW: ("4.27", "8.31", 189),
    Tercile.MID: ("3.39", "7.76", 189),
    Tercile.HIGH: ("1.80", "5.76", 190),
}


def _epoch(*, listed_from_ns: int = 0) -> InstrumentEpoch:
    return InstrumentEpoch(
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        epoch_id=EPOCH_ID,
        listed_from_ns=listed_from_ns,
        listed_to_ns=None,
        contract_multiplier=D(1),
        source_ref="synthetic-only",
        source_sha256="a" * 64,
    )


def _spec(
    *,
    min_samples: int = 1,
    window_ns: int = 30 * DAY_NS,
    listed_from_ns: int = 0,
    as_of_ns: int = AS_OF,
) -> CostRowSpec:
    return CostRowSpec(
        model_version="cost-v1",
        row_ref="synthetic-row",
        epoch=_epoch(listed_from_ns=listed_from_ns),
        quote_currency="USDT",
        bucket_utc=BUCKET,
        as_of_ns=as_of_ns,
        available_ns=as_of_ns,
        window_ns=window_ns,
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


def _prior(*, tercile: Tercile = Tercile.LOW, available_ns: int = AS_OF - DAY_NS) -> TercilePrior:
    p50, p90, count = LIVE_PRIOR_INPUTS[tercile]
    return TercilePrior(
        prior_ref="probe-costs-2026-10",
        tercile=tercile,
        sample_count=count,
        measurement_end_ns=available_ns,
        available_ns=available_ns,
        spread_p50_bps=D(p50),
        spread_p90_bps=D(p90),
    )


def _table(own: TercilePrior, *, member: str = EPOCH_ID) -> TercileTable:
    """A table that names `own` as `member`'s prior; the other terciles are the LIVE inputs."""
    priors = tuple(
        own if tercile is own.tercile else _prior(tercile=tercile) for tercile in Tercile
    )
    return TercileTable(priors, ((member, own.tercile),))


def _cross_section_table() -> TercileTable:
    """The real tercile builder over three instruments: the row's epoch is the LOW one."""
    rows = tuple(
        CrossSectionSample(
            epoch_id=epoch_id,
            timestamp_ns=AS_OF - DAY_NS,
            available_ns=AS_OF - DAY_NS,
            quote_volume=D(volume),
            spread_bps=D(spread),
        )
        for epoch_id, volume, spread in ((EPOCH_ID, 10, 9), ("mid-epoch", 20, 5), ("top", 30, 2))
    )
    return build_tercile_priors(rows, prior_ref="synthetic-terciles", as_of_ns=AS_OF)


def test_source_rank_and_band_grid_are_the_planned_literals() -> None:
    # sim-fidelity section 3 rank: recorder book, archive depth, archive ticker, tercile prior.
    expected = ("RECORDED_BOOK", "ARCHIVE_DEPTH", "ARCHIVE_TICKER", "TERCILE_PRIOR")
    assert tuple(x.value for x in SOURCE_RANK) == expected
    assert tuple(x.value for x in CostSource) == expected
    assert SOURCE_RANK[-1] is CostSource.TERCILE_PRIOR
    assert (D("5"), D("10"), D("25"), D("50"), D("100"), D("200")) == BAND_EDGES_BPS
    # Independent numeric and text literals retain the original Decimal golden.
    band_numbers: tuple[object, ...] = (5, 10, 25, 50, 100, 200)
    assert band_numbers == BAND_EDGES_BPS
    assert tuple(str(edge) for edge in BAND_EDGES_BPS) == ("5", "10", "25", "50", "100", "200")


def test_recorded_spread_quantiles_use_only_past_in_bucket_samples() -> None:
    tickers = tuple(_ticker(k, _at(1, k)) for k in range(1, 11))
    future = _ticker(1000, _at(2, 899), lag=2 * BUCKET_NS)  # measured in time, available later
    other_bucket = _ticker(2000, _at(1, 0) + BUCKET_NS)
    stale = _ticker(3000, _at(0, 0))
    narrow = _spec(window_ns=DAY_NS + BUCKET_NS)
    built = build_cost_row(
        narrow, tickers=(*tickers, future, other_bucket), depths=(), prior=None, terciles=None
    )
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
    assert (built.withheld_spread, built.withheld_depth) == ((), ())
    # The stale day-0 sample is out of the narrow window but inside the 30-day one.
    wide = build_cost_row(_spec(), tickers=(*tickers, stale), depths=(), prior=None, terciles=None)
    assert wide is not None
    assert wide.spread_samples == 11


def test_depth_p50_p10_curves_on_the_fixed_grid() -> None:
    depths = tuple(_depth(k, _at(1, k)) for k in range(1, 11))
    future = _depth(1000, _at(2, 1), lag=2 * BUCKET_NS)
    built = build_cost_row(_spec(), tickers=(), depths=(*depths, future), prior=None, terciles=None)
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
    assert (built.withheld_spread, built.withheld_depth) == ((), ())  # no lower source has a spread


def test_source_rank_recorder_then_archive_depth_then_archive_ticker() -> None:
    rec = (_ticker(2, _at(1, 1)),)
    arc_t = (_ticker(7, _at(1, 2), origin=ARCHIVE),)
    arc_d = (_depth(3, _at(1, 3), origin=ARCHIVE),)
    table = _table(_prior())
    first = build_cost_row(
        _spec(), tickers=(*rec, *arc_t), depths=arc_d, prior=_prior(), terciles=table
    )
    assert first is not None
    assert first.row.source is CostSource.RECORDED_BOOK
    assert first.row.spread_p50_bps == D(2)
    assert first.row.bid_p50 == ()  # archive depth is never mixed into a recorder row
    assert first.withheld_spread == ()
    (withheld,) = first.withheld_depth  # ... and it is reported beside the row instead
    assert withheld.source is CostSource.ARCHIVE_DEPTH
    assert withheld.liquidity_source is PROXY
    assert withheld.labels == (LabLabel.LIQUIDITY_PROXY,)
    assert (withheld.samples, withheld.measurement_end_ns) == (1, _at(1, 3))
    assert tuple(p.cumulative_quote for p in withheld.bid_p50) == tuple(
        D(3 * i) for i in range(1, 7)
    )
    assert tuple(p.cumulative_quote for p in withheld.ask_p10) == tuple(
        D(30 * i) for i in range(1, 7)
    )
    second = build_cost_row(_spec(), tickers=arc_t, depths=arc_d, prior=_prior(), terciles=table)
    assert second is not None
    assert second.row.source is CostSource.ARCHIVE_DEPTH
    assert second.row.liquidity_source is PROXY
    assert second.labels == (LabLabel.LIQUIDITY_PROXY,)
    assert second.row.spread_p50_bps == D(7)
    assert second.row.bid_p50[0].cumulative_quote == D(3)
    assert (second.withheld_spread, second.withheld_depth) == ((), ())
    third = build_cost_row(_spec(), tickers=arc_t, depths=(), prior=_prior(), terciles=table)
    assert third is not None
    assert third.row.source is CostSource.ARCHIVE_TICKER
    assert third.row.ask_p50 == ()
    assert third.row.liquidity_source is PROXY
    assert third.withheld_depth == ()  # no lower-ranked source has depth
    # min_samples: one recorder sample is not enough at 2, so the archive rank decides.
    fallback = build_cost_row(
        _spec(min_samples=2), tickers=(*rec, *arc_t, *arc_t), depths=(), prior=None, terciles=None
    )
    assert fallback is not None
    assert fallback.row.source is CostSource.ARCHIVE_TICKER


def test_missing_spread_of_the_top_source_is_reported_beside_the_row_never_merged() -> None:
    """Review item 1: a component the top-ranked source lacks is never silently dropped.

    Mutants: withheld_spread forced to () turns this RED; filling the recorder row's spread from
    the archive (mixed provenance) turns the row-spread and measurement_end assertions RED.
    """
    rec_depth = tuple(_depth(k, _at(1, k)) for k in range(1, 4))
    arc_tickers = tuple(_ticker(k, _at(1, 10 + k), origin=ARCHIVE) for k in (6, 8))
    arc_depth = (_depth(7, _at(1, 20), origin=ARCHIVE),)
    built = build_cost_row(
        _spec(),
        tickers=arc_tickers,
        depths=(*rec_depth, *arc_depth),
        prior=_prior(),
        terciles=_table(_prior()),
    )
    assert built is not None
    row = built.row
    assert row.source is CostSource.RECORDED_BOOK
    assert row.liquidity_source is LiquiditySource.MARKET_VIEW
    assert (row.spread_p50_bps, row.spread_p90_bps) == (None, None)
    assert row.measurement_end_ns == _at(1, 3)  # recorder samples only
    assert (built.spread_samples, built.depth_samples) == (0, 3)
    assert built.withheld_depth == ()  # the row has its own depth
    archive_spread = SpreadEvidence(
        source=CostSource.ARCHIVE_TICKER,
        liquidity_source=PROXY,
        labels=(LabLabel.LIQUIDITY_PROXY,),
        samples=2,
        measurement_end_ns=_at(1, 18),
        spread_p50_bps=D(6),
        spread_p90_bps=D(8),
    )
    prior_spread = SpreadEvidence(
        source=CostSource.TERCILE_PRIOR,
        liquidity_source=PROXY,
        labels=(LabLabel.ESTIMATE, LabLabel.LIQUIDITY_PROXY),
        samples=189,
        measurement_end_ns=AS_OF - DAY_NS,
        spread_p50_bps=D("4.27"),
        spread_p90_bps=D("8.31"),
    )
    assert built.withheld_spread == (archive_spread, prior_spread)


def test_archive_depth_row_without_spread_reports_the_epoch_prior_beside_it() -> None:
    """Mutant: withheld_spread forced to () (or the prior merged into the row) turns this RED."""
    depth = (_depth(3, _at(1, 3), origin=ARCHIVE),)
    built = build_cost_row(
        _spec(), tickers=(), depths=depth, prior=_prior(), terciles=_table(_prior())
    )
    assert built is not None
    assert built.row.source is CostSource.ARCHIVE_DEPTH
    assert built.row.spread_p50_bps is None
    assert built.row.measurement_end_ns == _at(1, 3)
    (prior,) = built.withheld_spread
    assert prior.source is CostSource.TERCILE_PRIOR
    assert (prior.spread_p50_bps, prior.spread_p90_bps) == (D("4.27"), D("8.31"))
    assert built.withheld_depth == ()


@pytest.mark.parametrize("tercile", tuple(Tercile))
def test_tercile_prior_is_proxy_estimate_with_labelled_live_prior_inputs(tercile: Tercile) -> None:
    """The LIVE values are prior INPUTS (see LIVE_PRIOR_INPUTS); this checks pass-through.

    Mutant: TercileTable.prior_for returning priors[0] for every member turns MID and HIGH RED.
    """
    prior = _prior(tercile=tercile)
    table = TercileTable(tuple(_prior(tercile=t) for t in Tercile), ((EPOCH_ID, tercile),))
    built = build_cost_row(_spec(), tickers=(), depths=(), prior=prior, terciles=table)
    assert built is not None
    row = built.row
    p50, p90, _count = LIVE_PRIOR_INPUTS[tercile]
    assert row.source is CostSource.TERCILE_PRIOR
    assert row.liquidity_source is PROXY
    assert built.labels == (LabLabel.ESTIMATE, LabLabel.LIQUIDITY_PROXY)
    assert (row.spread_p50_bps, row.spread_p90_bps) == (D(p50), D(p90))
    assert row.measurement_end_ns <= row.as_of_ns <= row.available_ns
    assert built.spread_samples == built.depth_samples == 0
    assert (built.withheld_spread, built.withheld_depth) == ((), ())


def test_only_the_epochs_own_tercile_prior_is_accepted() -> None:
    """Review item 2. Mutant: dropping the prior_for equality check turns this RED."""
    table = _cross_section_table()
    own = table.prior_for(EPOCH_ID)
    assert own is not None
    assert own.tercile is Tercile.LOW
    built = build_cost_row(_spec(), tickers=(), depths=(), prior=own, terciles=table)
    assert built is not None
    assert (built.row.spread_p50_bps, built.row.source) == (D(9), CostSource.TERCILE_PRIOR)
    foreign = table.priors[2]
    assert foreign.tercile is Tercile.HIGH
    stranger = TercileTable(table.priors, tuple(m for m in table.membership if m[0] != EPOCH_ID))
    recorded = (_ticker(2, _at(1, 1)),)
    cases: tuple[tuple[tuple[TickerSample, ...], TercilePrior, TercileTable | None], ...] = (
        ((), foreign, table),  # the HIGH prior on a LOW instrument
        (recorded, foreign, table),  # refused even when the recorder decides the row
        ((), own, None),  # no table to prove the prior is the epoch's own
        ((), own, stranger),  # the epoch is not a member of the table
    )
    for tickers, prior, terciles in cases:
        with pytest.raises(CostTableError) as caught:
            build_cost_row(_spec(), tickers=tickers, depths=(), prior=prior, terciles=terciles)
        assert caught.value.reason is CostTableRefusal.PRIOR_NOT_EPOCH_OWN


def test_tercile_table_refuses_a_broken_lookup_contract() -> None:
    """Mutants: dropping the LOW/MID/HIGH order check or the membership order check turns RED."""
    table = _cross_section_table()
    low, mid, high = table.priors
    good = TercileTable((low, mid, high), (("a", Tercile.HIGH), ("b", Tercile.LOW)))
    assert good.prior_for("a") == high
    assert good.prior_for("c") is None
    broken: dict[str, Callable[[], object]] = {
        "reordered_priors": lambda: TercileTable((high, mid, low), table.membership),
        "two_priors": lambda: TercileTable((low, mid), table.membership),
        "duplicate_member": lambda: TercileTable(
            table.priors, (("a", Tercile.LOW), ("a", Tercile.HIGH))
        ),
        "unsorted_members": lambda: TercileTable(
            table.priors, (("b", Tercile.LOW), ("a", Tercile.HIGH))
        ),
        "text_tercile": lambda: TercileTable(
            table.priors, cast("tuple[tuple[str, Tercile], ...]", (("a", "LOW"),))
        ),
    }
    for name, make in broken.items():
        with pytest.raises(CostTableError) as caught:
            make()
        assert caught.value.reason is CostTableRefusal.TERCILES_INVALID, name


def test_future_prior_and_nothing_known_are_refused_or_none() -> None:
    """Mutant: checking only the own prior's available_ns turns the late_other case RED."""
    future = _prior(available_ns=AS_OF + 1)
    old_own = _prior()
    late_other = TercileTable(
        (
            old_own,
            _prior(tercile=Tercile.MID),
            _prior(tercile=Tercile.HIGH, available_ns=AS_OF + 1),
        ),
        ((EPOCH_ID, Tercile.LOW),),
    )
    assert late_other.available_ns == AS_OF + 1
    cases = ((future, _table(future)), (old_own, late_other))
    for tickers in ((), (_ticker(2, _at(1, 1)),)):
        for prior, table in cases:
            with pytest.raises(CostTableError) as caught:
                build_cost_row(_spec(), tickers=tickers, depths=(), prior=prior, terciles=table)
            assert caught.value.reason is CostTableRefusal.PRIOR_FUTURE
    assert build_cost_row(_spec(), tickers=(), depths=(), prior=None, terciles=None) is None
    only_future = (_ticker(3, _at(2, 1), lag=2 * BUCKET_NS),)
    assert (
        build_cost_row(_spec(), tickers=only_future, depths=(), prior=None, terciles=None) is None
    )


def _late_reclassification_rows(t0: int, t2: int) -> tuple[CrossSectionSample, ...]:
    """The r4a review cross-section: A (the row's epoch), B and C at t0; D, E and F at t2."""
    return tuple(
        CrossSectionSample(
            epoch_id=epoch_id,
            timestamp_ns=available,
            available_ns=available,
            quote_volume=D(volume),
            spread_bps=D(spread),
        )
        for epoch_id, volume, available, spread in (
            (EPOCH_ID, 10, t0, 9),
            ("b-epoch", 20, t0, 5),
            ("c-epoch", 30, t0, 2),
            ("d-epoch", 25, t2, 7),
            ("e-epoch", 1, t2, 20),
            ("f-epoch", 2, t2, 15),
        )
    )


def test_a_table_classified_from_rows_after_as_of_is_refused_despite_an_old_own_prior() -> None:
    """Review r4a: the whole TercileTable is point-in-time, not only the epoch's own prior.

    Runs the real build_tercile_priors. Mutant: the own-prior-only check (data.available_ns in
    place of terciles.available_ns) turns the T1 refusal RED, because it then builds a
    TERCILE_PRIOR row with the MID p50 5 although at T1 the epoch is LOW alone with p50 9.
    Mutant: `>=` in place of `>` turns the inclusive T2 control RED.
    """
    t0, t1, t2 = AS_OF - DAY_NS, AS_OF, AS_OF + DAY_NS
    rows = _late_reclassification_rows(t0, t2)
    late = build_tercile_priors(rows, prior_ref="synthetic-terciles", as_of_ns=t2)
    own = late.prior_for(EPOCH_ID)
    assert own is not None
    # The precondition of the defect: the epoch's own group (A, B) is old, its table is not.
    assert (own.tercile, own.available_ns, own.spread_p50_bps) == (Tercile.MID, t0, D(5))
    assert tuple(p.available_ns for p in late.priors) == (t2, t0, t2)
    assert late.available_ns == t2
    for tickers in ((), (_ticker(2, _at(1, 1)),)):
        with pytest.raises(CostTableError) as caught:
            build_cost_row(_spec(as_of_ns=t1), tickers=tickers, depths=(), prior=own, terciles=late)
        assert caught.value.reason is CostTableRefusal.PRIOR_FUTURE
    # The point-in-time table at T1 classifies the epoch LOW alone, with its own p50 9.
    current = build_tercile_priors(rows, prior_ref="synthetic-terciles", as_of_ns=t1)
    pit = current.prior_for(EPOCH_ID)
    assert pit is not None
    assert (pit.tercile, current.available_ns) == (Tercile.LOW, t0)
    built = build_cost_row(_spec(as_of_ns=t1), tickers=(), depths=(), prior=pit, terciles=current)
    assert built is not None
    assert built.row.source is CostSource.TERCILE_PRIOR
    assert (built.row.spread_p50_bps, built.row.spread_p90_bps) == (D(9), D(9))
    # At T2 the late table is itself point-in-time: the bound is inclusive.
    at_t2 = build_cost_row(_spec(as_of_ns=t2), tickers=(), depths=(), prior=own, terciles=late)
    assert at_t2 is not None
    assert (at_t2.row.spread_p50_bps, at_t2.row.spread_p90_bps) == (D(5), D(9))


def test_samples_outside_window_or_bucket_are_ignored_even_outside_the_epoch() -> None:
    """Review item 3. Mutant: the r2c order (listed check before window/bucket) turns this RED."""
    listed_from = _at(1, 100)
    inside = (_ticker(4, _at(1, 200)), _ticker(6, _at(1, 300)))
    before_window = _ticker(900, _at(0, 5))  # outside the epoch and the narrow window
    other_bucket = _ticker(800, DAY_NS + (BUCKET - 1) * BUCKET_NS + 5 * SECOND)
    assert not _epoch(listed_from_ns=listed_from).listed_at(before_window.timestamp_ns)
    assert not _epoch(listed_from_ns=listed_from).listed_at(other_bucket.timestamp_ns)
    narrow = _spec(window_ns=DAY_NS + BUCKET_NS, listed_from_ns=listed_from)
    wide = _spec(listed_from_ns=listed_from)
    for spec, extra in ((narrow, before_window), (wide, other_bucket)):
        built = build_cost_row(spec, tickers=(*inside, extra), depths=(), prior=None, terciles=None)
        assert built is not None
        assert built.spread_samples == 2
        assert (built.row.spread_p50_bps, built.row.spread_p90_bps) == (D(4), D(6))


def test_a_selected_sample_outside_the_epoch_is_a_typed_refusal() -> None:
    """Review item 3. Mutant: dropping the listed_at check turns this RED."""
    spec = _spec(listed_from_ns=_at(1, 100))
    accepted = build_cost_row(
        spec, tickers=(_ticker(4, _at(1, 200)),), depths=(), prior=None, terciles=None
    )
    assert accepted is not None
    outside: tuple[tuple[tuple[TickerSample, ...], tuple[DepthBandSample, ...]], ...] = (
        ((_ticker(4, _at(1, 5)),), ()),
        ((), (_depth(2, _at(1, 5)),)),
    )
    for tickers, depths in outside:
        with pytest.raises(CostTableError) as caught:
            build_cost_row(spec, tickers=tickers, depths=depths, prior=None, terciles=None)
        assert caught.value.reason is CostTableRefusal.OUTSIDE_EPOCH


def test_bars_follow_the_same_selection_and_epoch_rule() -> None:
    """Mutants: no listed check on bars, or the listed check before window/bucket, turn RED."""
    spec = _spec(listed_from_ns=_at(1, 100))
    pair = (_bar(120, "101"), _bar(180, "100"))
    other_bucket = Bar(
        epoch_id=EPOCH_ID,
        open_ns=DAY_NS + (BUCKET - 1) * BUCKET_NS,
        close_ns=DAY_NS + (BUCKET - 1) * BUCKET_NS + 60 * SECOND,
        available_ns=DAY_NS + (BUCKET - 1) * BUCKET_NS + 60 * SECOND,
        high=D(101),
        low=D(99),
        close=D(100),
    )
    result = effective_spreads(spec, prints=(), bars=(*pair, other_bucket))
    assert result.bar_pairs == 1
    with pytest.raises(CostTableError) as caught:
        effective_spreads(spec, prints=(), bars=(_bar(0, "100"), *pair))
    assert caught.value.reason is CostTableRefusal.OUTSIDE_EPOCH


def test_foreign_epoch_crossed_book_and_bad_grid_are_refused() -> None:
    foreign = _ticker(3, _at(1, 1)).model_copy(update={"epoch_id": "other"})
    with pytest.raises(CostTableError) as caught:
        build_cost_row(_spec(), tickers=(foreign,), depths=(), prior=None, terciles=None)
    assert caught.value.reason is CostTableRefusal.FOREIGN_EPOCH
    # Input records refuse bad DATA at construction (their own pydantic contract).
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


def _cross_rows(count: int) -> tuple[CrossSectionSample, ...]:
    return tuple(
        CrossSectionSample(
            epoch_id=f"e{i:04d}",
            timestamp_ns=AS_OF - SECOND,
            available_ns=AS_OF - SECOND,
            quote_volume=D(i + 1),
            spread_bps=D(3),
        )
        for i in range(count)
    )


def _refusals() -> dict[str, tuple[Callable[[], object], CostTableRefusal]]:
    """Each case is a valid call with ONE field broken; the refusal must be the typed error."""
    good = _ticker(3, _at(1, 1))
    crossed = good.model_copy(update={"bid_price": D(101), "ask_price": D(100)})
    bad_grid = _depth(1, _at(1, 1)).model_copy(update={"bid_quote": (D(1),)})
    print_ = AggTradePrint(
        epoch_id=EPOCH_ID,
        timestamp_ns=_at(1, 1),
        available_ns=_at(1, 2),
        price=D(100),
        quantity=D(1),
        buyer_is_maker=False,
    )
    zero_quantity = print_.model_copy(update={"quantity": D(0)})
    levels = ((D(100), D(1)), (D(101), D(2)))
    wide_digits = ((D("1." + "1" * 59), D("1." + "3" * 59)),)

    def row(**change: object) -> Callable[[], object]:
        call: dict[str, object] = {"tickers": (good,), "prior": None, "terciles": None, **change}
        spec = cast("CostRowSpec", call.pop("spec", _spec()))
        return lambda: build_cost_row(
            spec,
            tickers=cast("tuple[TickerSample, ...]", call["tickers"]),
            depths=cast("tuple[DepthBandSample, ...]", call.get("depths", ())),
            prior=cast("TercilePrior | None", call["prior"]),
            terciles=cast("TercileTable | None", call["terciles"]),
        )

    def bands(value: object, side: object = BookSide.ASK) -> Callable[[], object]:
        return lambda: depth_bands_from_levels(
            cast("tuple[tuple[Decimal, Decimal], ...]", value), side=cast("BookSide", side)
        )

    return {
        "forged_crossed_ticker": (row(tickers=(crossed,)), CostTableRefusal.INPUT_INVALID),
        "forged_depth_grid": (row(depths=(bad_grid,)), CostTableRefusal.INPUT_INVALID),
        "tickers_as_list": (row(tickers=[good]), CostTableRefusal.INPUT_TYPE),
        "depth_record_as_ticker": (row(tickers=(bad_grid,)), CostTableRefusal.INPUT_TYPE),
        "spec_as_dict": (row(spec={"row_ref": "synthetic-row"}), CostTableRefusal.INPUT_TYPE),
        "prior_as_dict": (row(prior=_prior().model_dump()), CostTableRefusal.INPUT_TYPE),
        "terciles_as_text": (row(terciles="LOW"), CostTableRefusal.INPUT_TYPE),
        "bucket_over_series_bound": (
            row(tickers=(good,) * (MAX_SERIES + 1)),
            CostTableRefusal.INPUT_BOUND,
        ),
        "observations_over_bound": (
            row(tickers=(good,) * (MAX_OBSERVATIONS + 1)),
            CostTableRefusal.INPUT_BOUND,
        ),
        "levels_float_price": (bands(((100.0, D(1)),)), CostTableRefusal.INPUT_TYPE),
        "levels_nan_price": (bands(((D("NaN"), D(1)),)), CostTableRefusal.LEVELS_INVALID),
        "levels_text_side": (bands(levels, "ASK"), CostTableRefusal.INPUT_TYPE),
        "levels_triple": (bands(((D(100), D(1), D(2)),)), CostTableRefusal.INPUT_TYPE),
        "levels_empty": (bands(()), CostTableRefusal.LEVELS_INVALID),
        "levels_inward": (bands(levels, BookSide.BID), CostTableRefusal.LEVELS_INVALID),
        "levels_inexact_notional": (bands(wide_digits), CostTableRefusal.ARITHMETIC),
        "terciles_empty_ref": (
            lambda: build_tercile_priors(_cross_rows(3), prior_ref="", as_of_ns=AS_OF),
            CostTableRefusal.INPUT_INVALID,
        ),
        "terciles_too_few": (
            lambda: build_tercile_priors(_cross_rows(2), prior_ref="p", as_of_ns=AS_OF),
            CostTableRefusal.CROSS_SECTION_INVALID,
        ),
        "terciles_repeated_epoch": (
            lambda: build_tercile_priors(
                (*_cross_rows(3), _cross_rows(1)[0]), prior_ref="p", as_of_ns=AS_OF
            ),
            CostTableRefusal.CROSS_SECTION_INVALID,
        ),
        "terciles_bool_as_of": (
            lambda: build_tercile_priors(_cross_rows(3), prior_ref="p", as_of_ns=True),
            CostTableRefusal.INPUT_TYPE,
        ),
        "forged_zero_quantity_print": (
            lambda: effective_spreads(_spec(), prints=(zero_quantity,), bars=()),
            CostTableRefusal.INPUT_INVALID,
        ),
    }


_REFUSAL_NAMES = (
    "forged_crossed_ticker",
    "forged_depth_grid",
    "tickers_as_list",
    "depth_record_as_ticker",
    "spec_as_dict",
    "prior_as_dict",
    "terciles_as_text",
    "bucket_over_series_bound",
    "observations_over_bound",
    "levels_float_price",
    "levels_nan_price",
    "levels_text_side",
    "levels_triple",
    "levels_empty",
    "levels_inward",
    "levels_inexact_notional",
    "terciles_empty_ref",
    "terciles_too_few",
    "terciles_repeated_epoch",
    "terciles_bool_as_of",
    "forged_zero_quantity_print",
)


def test_refusal_case_table_is_complete() -> None:
    assert tuple(_refusals()) == _REFUSAL_NAMES


@pytest.mark.parametrize("name", _REFUSAL_NAMES)
def test_every_refusal_is_the_typed_builder_error(name: str) -> None:
    """Review item 4: never a raw ValueError/TypeError from native_decimal, decimal or pydantic.

    Mutant: removing any one boundary translation (the ValidationError wrap of revalidation, the
    native_decimal wrap, the side check, the DecimalException wrap) turns its case RED.
    """
    call, reason = _refusals()[name]
    with pytest.raises(CostTableError) as caught:
        call()
    assert type(caught.value) is CostTableError
    assert caught.value.reason is reason


def test_the_valid_controls_of_the_refusal_table_build() -> None:
    """The unbroken calls behind the refusal table reach their result (lesson 17)."""
    built = build_cost_row(
        _spec(), tickers=(_ticker(3, _at(1, 1)),), depths=(), prior=None, terciles=None
    )
    assert built is not None
    assert built.row.spread_p50_bps == D(3)
    levels = ((D(100), D(1)), (D(101), D(2)))
    assert depth_bands_from_levels(levels, side=BookSide.ASK)[-1] == D(302)
    assert build_tercile_priors(_cross_rows(3), prior_ref="p", as_of_ns=AS_OF).priors[0] == (
        TercilePrior(
            prior_ref="p",
            tercile=Tercile.LOW,
            sample_count=1,
            measurement_end_ns=AS_OF - SECOND,
            available_ns=AS_OF - SECOND,
            spread_p50_bps=D(3),
            spread_p90_bps=D(3),
        )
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
    with pytest.raises(CostTableError) as caught:
        depth_bands_from_levels(bids, side=BookSide.ASK)
    assert caught.value.reason is CostTableRefusal.LEVELS_INVALID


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
    built = build_cost_row(_spec(), tickers=tickers, depths=depths, prior=None, terciles=None)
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
    built = build_cost_row(_spec(), tickers=tickers, depths=depths, prior=None, terciles=None)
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
