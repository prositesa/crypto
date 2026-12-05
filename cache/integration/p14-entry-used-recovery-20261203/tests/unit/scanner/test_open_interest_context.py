"""B4-R04 exact DATA on the supported perpetual tape, without clocks, polls or trade authority.

Hand controls and independent reference comparisons cover the real contract edges. Mutants:
START treated as END / a bucket used before end -> test_start_and_end_stamps_are_declared;
receipt ignored / future correction leaked -> test_receipt_edge_and_future_leakage;
symbol/segment/underlying discarded -> test_visible_foreign_identity_is_refused;
missing buckets forward-filled -> test_gaps_and_stale_current_bucket_withhold;
rank includes current / ties not mid-ranked / strict class edges -> test_rank_class_edges;
historical distribution ignores 90d -> test_reference_window_is_ninety_days;
missing first required OI/forceOrder bucket accepted after clipping ->
test_missing_reference_lower_bound_is_a_gap_not_initial_warmup;
single OI snapshot used as trend / first-close EMA seed -> test_exact_multi_bar_ema;
listing edge <=14d -> test_listing_exclusion_edge;
LIQ at equality / current LIQ in its reference -> test_liquidation_exceeds_prior_q99;
native contract quantity treated as base -> test_native_linear_units_and_exact_notional.

No inverse or dated feature is added: the existing native records are used only to prove their
refusal. Every analysis window is explicit test DATA, not a proposed production calibration.
"""

from collections.abc import Sequence
from dataclasses import fields, replace
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.domain.market_support import make_coin_m_record, make_record
from tests.unit.scanner.oracles.oi_reference import reference
from trader_domain import clock
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.scan_features import (
    OI_BUCKET_MS,
    OI_CONTEXT_VERSION,
    OI_NEW_LISTING_MS,
    OI_REFERENCE_MS,
    OiContextParams,
    OiLiquidation,
    OiSample,
    OpenInterestContext,
    open_interest_base,
    open_interest_context,
    open_interest_notional,
)
from trader_domain.scan_vocab import (
    BarDirection,
    OiBucketStamp,
    OiChangeClass,
    OiExclusion,
    OiReadingState,
    OiScope,
    ValueLabel,
)

FIRST: Final = 1_800_000_000_000
STEP: Final = 300_000
DAY: Final = 86_400_000
PARAMS: Final = OiContextParams(window_buckets=1, ema_period=3, slope_bars=2, minimum_history=5)


@pytest.fixture(autouse=True)
def _no_host_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> int:
        raise AssertionError("OI DATA read a host clock")

    for name in ("now_utc_ns", "now_utc", "monotonic_ns"):
        monkeypatch.setattr(clock.SystemClock, name, refuse)


def _listing(**kw: object) -> ContractRecord:
    return make_record(onboard_ms=FIRST - 30 * DAY, **kw)


def _sample(
    value: Decimal, index: int, *, listing: ContractRecord, stamp: OiBucketStamp = OiBucketStamp.END
) -> OiSample:
    end = FIRST + index * STEP
    return OiSample(
        symbol=listing.symbol,
        segment=listing.venue,
        underlying=listing.base_asset,
        stamp_ms=end - (STEP if stamp is OiBucketStamp.START else 0),
        receive_ms=end,
        quantity=value,
    )


def _forced(value: Decimal, index: int, *, listing: ContractRecord) -> OiLiquidation:
    end = FIRST + index * STEP
    return OiLiquidation(
        symbol=listing.symbol,
        segment=listing.venue,
        underlying=listing.base_asset,
        end_ms=end,
        receive_ms=end,
        notional=value,
    )


def _tapes(
    values: Sequence[Decimal],
    *,
    listing: ContractRecord | None = None,
    stamp: OiBucketStamp = OiBucketStamp.END,
) -> tuple[ContractRecord, list[OiSample], list[OiLiquidation]]:
    record = listing if listing is not None else _listing()
    samples = [_sample(value, i, listing=record, stamp=stamp) for i, value in enumerate(values)]
    forced = [_forced(Decimal(i + 1), i, listing=record) for i in range(len(values))]
    return record, samples, forced


def _read(
    listing: ContractRecord,
    samples: Sequence[OiSample],
    forced: Sequence[OiLiquidation],
    *,
    at: int,
    close: int | None = None,
    stamp: OiBucketStamp = OiBucketStamp.END,
    params: OiContextParams = PARAMS,
) -> OpenInterestContext:
    return open_interest_context(
        listing,
        samples,
        forced,
        scope=OiScope.PERP_ONLY,
        bucket_stamp=stamp,
        at_ms=at,
        bar_close_ms=at if close is None else close,
        params=params,
    )


def _plain(value: object) -> object:
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, frozenset):
        return tuple(sorted(str(item) for item in value))
    return value


def _compare(
    listing: ContractRecord,
    samples: Sequence[OiSample],
    forced: Sequence[OiLiquidation],
    *,
    at: int,
    close: int,
    params: OiContextParams,
    stamp: OiBucketStamp = OiBucketStamp.END,
) -> OpenInterestContext:
    result = _read(listing, samples, forced, at=at, close=close, params=params, stamp=stamp)
    unit = Fraction(listing.contract_value) if listing.contract_value is not None else Fraction(1)
    expected = reference(
        [(row.stamp_ms, row.receive_ms, Fraction(row.quantity) * unit) for row in samples],
        [(row.end_ms, row.receive_ms, Fraction(row.notional)) for row in forced],
        at=at,
        close=close,
        stamp=stamp.value,
        onboard=listing.onboard_ms,
        window=params.window_buckets,
        period=params.ema_period,
        slope=params.slope_bars,
        minimum=params.minimum_history,
    )
    measured = {part.name: _plain(getattr(result, part.name)) for part in fields(result)}
    assert {name: measured[name] for name in expected} == expected
    return result


def test_closed_vocabulary_version_and_data_label() -> None:
    assert [value.value for value in OiScope] == ["PERP_ONLY"]
    assert [value.value for value in OiBucketStamp] == ["START", "END"]
    assert [value.value for value in OiReadingState] == ["OK", "NO_TRADE", "INSUFFICIENT"]
    assert [value.value for value in OiChangeClass] == ["RISING", "FALLING", "FLAT"]
    assert [value.value for value in OiExclusion] == ["NEW_LISTING", "LIQ"]
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    result = _read(listing, samples, forced, at=FIRST + 6 * STEP)
    assert result.version == OI_CONTEXT_VERSION == "oi-context/1"
    assert (result.label, result.scope, result.params) == (
        ValueLabel.SAMPLE,
        OiScope.PERP_ONLY,
        PARAMS,
    )
    assert result.change == 0
    assert result.rank == Fraction(1, 2)
    assert result.ema_sign is BarDirection.UNCHANGED


@pytest.mark.parametrize(
    "segment",
    [
        ContractVenue.USD_M,
        ContractVenue.BYBIT_LINEAR,
        ContractVenue.OKX_SWAP,
        ContractVenue.KRAKEN_PF,
    ],
)
def test_native_linear_units_and_exact_notional(segment: ContractVenue) -> None:
    listing = _listing(
        venue=segment,
        contract_value=Decimal("0.01") if segment is ContractVenue.OKX_SWAP else None,
        quote_asset="USD" if segment is ContractVenue.KRAKEN_PF else "USDT",
        margin_asset="USD" if segment is ContractVenue.KRAKEN_PF else "USDT",
    )
    quantity, mark = Decimal("123.456"), Decimal("9876.54321")
    with localcontext() as context:
        context.prec = 3
        base = open_interest_base(listing, quantity)
        notional = open_interest_notional(base, mark)
    multiplier = Fraction(1, 100) if segment is ContractVenue.OKX_SWAP else Fraction(1)
    assert base == Fraction("123.456") * multiplier
    assert notional == Fraction("123.456") * multiplier * Fraction("9876.54321")
    assert base == Fraction(listing.coin_value(mark, quantity))


def test_unsupported_products_have_no_conversion_or_aggregate_path() -> None:
    for listing in (
        make_coin_m_record(),
        _listing(symbol="BTCUSDT_261225", contract_type_raw="CURRENT_QUARTER"),
        _listing(contract_type_raw="NO_SUCH_PRODUCT"),
    ):
        with pytest.raises(ValueError, match="linear crypto perpetuals"):
            open_interest_base(listing, Decimal(1))
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    with pytest.raises(ValueError, match="PERP_ONLY"):
        open_interest_context(
            listing,
            samples,
            forced,
            scope="AGG",  # type: ignore[arg-type]
            bucket_stamp=OiBucketStamp.END,
            at_ms=FIRST + 6 * STEP,
            bar_close_ms=FIRST + 6 * STEP,
            params=PARAMS,
        )


def test_start_and_end_stamps_are_declared() -> None:
    listing, ended, forced = _tapes([Decimal(100 + i) for i in range(7)])
    started = [replace(row, stamp_ms=row.stamp_ms - STEP) for row in ended]
    at = FIRST + 6 * STEP
    end = _read(listing, ended, forced, at=at)
    start = _read(listing, started, forced, at=at, stamp=OiBucketStamp.START)
    assert replace(start, bucket_stamp=OiBucketStamp.END) == end
    assert _read(listing, started, forced, at=at).state is OiReadingState.NO_TRADE
    with pytest.raises(ValueError, match="has not ended"):
        _read(listing, ended, forced, at=at, close=at - 1)
    with pytest.raises(TypeError, match="declared bucket"):
        _read(listing, ended, forced, at=at, stamp="END")  # type: ignore[arg-type]


def test_receipt_edge_and_future_leakage() -> None:
    listing, samples, forced = _tapes([Decimal(100 + i) for i in range(7)])
    at = FIRST + 6 * STEP
    expected = _read(listing, samples, forced, at=at)
    assert expected.state is OiReadingState.OK  # current receipt exactly at the close joins
    late = [*samples[:-1], replace(samples[-1], receive_ms=at + 1)]
    assert _read(listing, late, forced, at=at).state is OiReadingState.NO_TRADE
    late_force = [*forced[:-1], replace(forced[-1], receive_ms=at + 1)]
    assert _read(listing, samples, late_force, at=at).state is OiReadingState.NO_TRADE
    # A later historical correction, a later force observation and future buckets change nothing.
    future = [
        replace(samples[-2], quantity=Decimal(99999), receive_ms=at + 1),
        replace(samples[-1], stamp_ms=at + STEP, receive_ms=at, quantity=Decimal(88888)),
        replace(samples[-1], receive_ms=at + 1, symbol="ETHUSDT", underlying="ETH"),
    ]
    future_force = [replace(forced[-2], receive_ms=at + 1, notional=Decimal(99999))]
    assert _read(listing, [*samples, *future], [*forced, *future_force], at=at) == expected


@pytest.mark.parametrize(
    ("symbol", "segment", "underlying"),
    [
        ("ETHUSDT", ContractVenue.USD_M, "BTC"),
        ("BTCUSDT", ContractVenue.BYBIT_LINEAR, "BTC"),
        ("BTCUSDT", ContractVenue.USD_M, "ETH"),
    ],
)
def test_visible_foreign_identity_is_refused(
    symbol: str, segment: ContractVenue, underlying: str
) -> None:
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    foreign = replace(samples[-1], symbol=symbol, segment=segment, underlying=underlying)
    with pytest.raises(ValueError, match="another listing or underlying"):
        _read(listing, [*samples[:-1], foreign], forced, at=FIRST + 6 * STEP)
    foreign_force = replace(forced[-1], symbol=symbol, segment=segment, underlying=underlying)
    with pytest.raises(ValueError, match="another listing or underlying"):
        _read(listing, samples, [*forced[:-1], foreign_force], at=FIRST + 6 * STEP)


@pytest.mark.parametrize("missing", [6, 5, 3])
def test_gaps_and_stale_current_bucket_withhold(missing: int) -> None:
    listing, samples, forced = _tapes([Decimal(100 + i) for i in range(7)])
    params = replace(PARAMS, window_buckets=1 if missing != 3 else 3)
    result = _read(
        listing,
        [row for i, row in enumerate(samples) if i != missing],
        forced,
        at=FIRST + 6 * STEP,
        params=params,
    )
    assert result.state is OiReadingState.NO_TRADE
    assert result.change is None
    assert result.rank is None


def test_reference_warmup_zero_base_and_unknown_listing_are_explicit() -> None:
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    at = FIRST + 6 * STEP
    assert _read(listing, samples[-3:], forced, at=at).state is OiReadingState.INSUFFICIENT
    assert _read(
        listing, samples, forced, at=at, params=replace(PARAMS, minimum_history=6)
    ).state is (OiReadingState.INSUFFICIENT)
    zero_base = [
        replace(row, quantity=Decimal(0)) if i == 5 else row for i, row in enumerate(samples)
    ]
    assert _read(listing, zero_base, forced, at=at).state is OiReadingState.NO_TRADE
    assert _read(replace_record(listing, onboard_ms=None), samples, forced, at=at).state is (
        OiReadingState.NO_TRADE
    )


def replace_record(listing: ContractRecord, **changes: object) -> ContractRecord:
    return ContractRecord.model_validate({**listing.model_dump(), **changes})


@pytest.mark.parametrize(
    ("current_step", "rank", "kind"),
    [
        ("0", Fraction(3, 10), OiChangeClass.FALLING),
        ("0.1", Fraction(1, 2), OiChangeClass.FLAT),
        ("0.2", Fraction(7, 10), OiChangeClass.RISING),
    ],
)
def test_rank_class_edges(current_step: str, rank: Fraction, kind: OiChangeClass) -> None:
    # Five preceding changes: -0.1, 0, 0.1, 0.2, 0.3. Equal values take half their rank mass.
    values = [Decimal(100)]
    for change in ("-0.1", "0", "0.1", "0.2", "0.3", current_step):
        values.append(values[-1] * (1 + Decimal(change)))
    listing, samples, forced = _tapes(values)
    result = _compare(
        listing, samples, forced, at=FIRST + 6 * STEP, close=FIRST + 6 * STEP, params=PARAMS
    )
    assert (result.change, result.rank, result.change_class) == (Fraction(current_step), rank, kind)
    assert result.reference_changes == 5


@pytest.mark.parametrize(
    ("values", "before", "last", "sign"),
    [
        ([10, 20, 30, 40, 50], Fraction(20), Fraction(40), BarDirection.UP),
        ([50, 40, 30, 20, 10], Fraction(40), Fraction(20), BarDirection.DOWN),
        ([30, 30, 30, 30, 30], Fraction(30), Fraction(30), BarDirection.UNCHANGED),
    ],
)
def test_exact_multi_bar_ema(
    values: list[int], before: Fraction, last: Fraction, sign: BarDirection
) -> None:
    # The last five values seed EMA3 by their first three, then two half-weight steps.
    listing, samples, forced = _tapes([Decimal(100), Decimal(100), *(Decimal(v) for v in values)])
    result = _read(listing, samples, forced, at=FIRST + 6 * STEP)
    assert (result.ema_before, result.ema_level, result.ema_sign) == (before, last, sign)


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_listing_exclusion_edge(offset: int) -> None:
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    at = FIRST + 6 * STEP
    listing = replace_record(listing, onboard_ms=at - 14 * DAY + offset)
    result = _read(listing, samples, forced, at=at)
    assert (OiExclusion.NEW_LISTING in result.tags) is (offset > 0)
    assert OI_NEW_LISTING_MS == 14 * DAY


@pytest.mark.parametrize("current", ["10", "10.0001"])
def test_liquidation_exceeds_prior_q99(current: str) -> None:
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    forced = [replace(row, notional=Decimal(10)) for row in forced]
    forced[-1] = replace(forced[-1], notional=Decimal(current))
    at = FIRST + 6 * STEP
    result = _compare(listing, samples, forced, at=at, close=at, params=PARAMS)
    assert (OiExclusion.LIQ in result.tags) is (current != "10")
    # Missing a recorded zero-flow slot would also make LIQ unknowable, not zero.
    assert _read(listing, samples, forced[1:3] + forced[4:], at=at).state is OiReadingState.NO_TRADE


def test_reference_window_is_ninety_days() -> None:
    assert OI_BUCKET_MS == STEP
    assert OI_REFERENCE_MS == 90 * DAY
    count = 90 * DAY // STEP
    listing, samples, forced = _tapes([Decimal(100)] * (count + 3))
    at = FIRST + (count + 2) * STEP
    result = _read(listing, samples, forced, at=at)
    assert result.reference_changes == result.reference_liquidations == count
    # The two earliest buckets cannot enter either trailing distribution.
    older = [
        replace(row, quantity=Decimal(99999)) if i == 0 else row for i, row in enumerate(samples)
    ]
    assert _read(listing, older, forced, at=at) == result


@pytest.mark.parametrize("missing_tape", ["OI", "forceOrder"])
def test_missing_reference_lower_bound_is_a_gap_not_initial_warmup(missing_tape: str) -> None:
    """The tape extends before both requested starts. Deleting exactly that boundary must
    withhold instead of silently shortening the distribution to a contiguous suffix."""
    count = 90 * DAY // STEP
    listing, samples, forced = _tapes([Decimal(100)] * (count + 3))
    at = FIRST + (count + 2) * STEP
    complete = _compare(listing, samples, forced, at=at, close=at, params=PARAMS)
    assert complete.state is OiReadingState.OK
    assert complete.reference_changes == complete.reference_liquidations == count
    if missing_tape == "OI":
        # The first dOI reference is t-90d-W (index1), with older index0 retained.
        samples = [sample for i, sample in enumerate(samples) if i != 1]
    else:
        # The first forceOrder reference is t-90d (index2), with indices0/1 retained.
        forced = [sample for i, sample in enumerate(forced) if i != 2]
    result = _compare(listing, samples, forced, at=at, close=at, params=PARAMS)
    assert result.state is OiReadingState.NO_TRADE
    assert result.rank is None
    assert result.change_class is None


def test_a_genuine_initial_reference_prefix_remains_usable() -> None:
    """A newly started recording can supply the caller's declared complete-history minimum;
    absence before its actual first row is distinct from deletion after older known rows."""
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    at = FIRST + 6 * STEP
    result = _compare(listing, samples, forced, at=at, close=at, params=PARAMS)
    assert result.state is OiReadingState.OK
    assert (result.reference_changes, result.reference_liquidations) == (5, 6)


def test_receipt_corrections_are_deterministic_and_conflicts_refused() -> None:
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    at = FIRST + 6 * STEP
    corrected = replace(samples[-2], quantity=Decimal(110), receive_ms=at - 1)
    rows = [*samples, corrected]
    result = _read(listing, rows, forced, at=at)
    assert _read(listing, list(reversed(rows)), list(reversed(forced)), at=at) == result
    assert result.change == Fraction(-1, 11)
    conflicting = replace(corrected, quantity=Decimal(120))
    with pytest.raises(ValueError, match="conflicting OI"):
        _read(listing, [*rows, conflicting], forced, at=at)
    old_conflict = replace(samples[-2], quantity=Decimal(90))
    for ordered in ([*samples, corrected, old_conflict], [corrected, old_conflict, *samples]):
        with pytest.raises(ValueError, match="conflicting OI"):
            _read(listing, ordered, forced, at=at)


@pytest.mark.parametrize("current", ["0", "0.0001"])
def test_recorded_zero_liquidation_buckets_are_real_data(current: str) -> None:
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    forced = [replace(row, notional=Decimal(0)) for row in forced]
    forced[-1] = replace(forced[-1], notional=Decimal(current))
    result = _read(listing, samples, forced, at=FIRST + 6 * STEP)
    assert result.state is OiReadingState.OK
    assert (OiExclusion.LIQ in result.tags) is (current != "0")


@pytest.mark.parametrize("seed", [1, 7])
def test_generated_tapes_match_independent_reference(seed: int) -> None:
    # A deterministic integer path and receipts; no random module or reference import of product.
    values = [Decimal(100 + (i * 17 + seed * 13) % 31) for i in range(46)]
    listing, samples, forced = _tapes(values)
    samples = [
        replace(row, receive_ms=row.receive_ms + (i * 7 + seed) % 5)
        for i, row in enumerate(samples)
    ]
    forced = [replace(row, notional=Decimal((i * 11 + seed) % 19)) for i, row in enumerate(forced)]
    for window in (1, 3):
        params = OiContextParams(
            window_buckets=window, ema_period=4, slope_bars=3, minimum_history=5
        )
        for index in range(3, 46, 4):
            at = FIRST + index * STEP
            _compare(listing, samples, forced, at=at, close=at + 5, params=params)
            gap = [row for i, row in enumerate(samples) if i != index - 2]
            _compare(listing, gap, forced, at=at, close=at + 5, params=params)
    started = [replace(row, stamp_ms=row.stamp_ms - STEP) for row in samples]
    at = FIRST + 45 * STEP
    _compare(
        listing, started, forced, at=at, close=at + 5, params=PARAMS, stamp=OiBucketStamp.START
    )


@pytest.mark.parametrize("bad", [Decimal("NaN"), Decimal("Infinity"), Decimal(-1), Decimal("1e31")])
def test_source_numbers_and_coordinates_are_validated(bad: Decimal) -> None:
    listing = _listing()
    with pytest.raises(ValueError, match="quantity"):
        _sample(bad, 0, listing=listing)
    with pytest.raises(ValueError, match="notional"):
        _forced(bad, 0, listing=listing)


def test_explicit_analysis_parameters_and_boundary_validation() -> None:
    for name in ("window_buckets", "ema_period", "slope_bars", "minimum_history"):
        with pytest.raises(ValueError, match="int"):
            replace(PARAMS, **{name: 0})
    listing, samples, forced = _tapes([Decimal(100)] * 7)
    with pytest.raises(ValueError, match="boundary"):
        _read(listing, samples, forced, at=FIRST + 6 * STEP + 1)
    with pytest.raises(ValueError, match="boundary"):
        replace(samples[0], stamp_ms=FIRST + 1)
    with pytest.raises(ValueError, match="int"):
        replace(samples[0], receive_ms=True)
    with pytest.raises(ValueError, match="Fraction"):
        open_interest_notional(Decimal(1), Decimal(1))  # type: ignore[arg-type]
