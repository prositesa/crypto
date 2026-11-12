"""BT13 crash-day selector: synthetic goldens, refusals and the frozen hash.

Synthetic closed 1d bars only; no archive, dataset or calibration claim. Each mutant of the slice
turns a named test RED:

* a mandatory day dropped: ``test_fixed_days_are_the_plan_and_q17_days`` and
  ``test_uncovered_mandatory_day_is_kept_and_labelled``;
* the signed BTC return instead of |return|: ``test_btc_top_ten_golden_ranks_absolute_returns``;
* the mean instead of the median: ``test_alt_top_ten_golden_ranks_the_cross_sectional_median``;
* for an even cross-section, the lower middle value (-0.1 on 2023-01-02), the upper middle value
  (0.1) or another rounding of the half (half-up 3e-12 on 2023-01-04, half-down, down or floor
  1e-12 on 2023-01-03) instead of the half-even mean of the middle pair:
  ``test_even_cross_section_median_is_the_half_even_mean_of_the_middle_pair``;
* another segment in the alt cross-section or the record: ``test_alt_segment_table_is_total``,
  ``test_cross_section_keeps_later_delisted_alts_only`` (a Bybit epoch) and
  ``test_frozen_record_refuses_another_alt_segment``;
* a day at or after ``as_of`` admitted: ``test_as_of_admits_only_bars_available_before_it``;
* ties broken by input order: ``test_btc_top_ten_golden_ranks_absolute_returns`` (reversed input,
  ties at rank 7/8 and at the cut 9/10) and the SplitMix64 permutation test;
* alts delisted later excluded: ``test_cross_section_keeps_later_delisted_alts_only``.
"""

from collections.abc import Callable
from datetime import date
from decimal import Context, Decimal, Inexact, localcontext
from itertools import accumulate
from typing import Any

import pytest
from pydantic import ValidationError

from tests.unit.lab import HASH_A
from trader_domain import lab_crash
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_MS
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.data_manifest import DataManifest, InstrumentEpoch, ManifestFile
from trader_domain.lab_crash import (
    ALT_FAMILY,
    ALT_MEDIAN_RANKING,
    ALT_SEGMENT,
    BTC_KEY,
    MANDATORY_CRASH_DAYS,
    Q17_CRASH_DAYS,
    TOP_DAYS_PER_CLAUSE,
    AltMedianRanking,
    Coverage,
    CrashDay,
    CrashDayList,
    CrashReason,
    CrashSelectionCode,
    CrashSelectionError,
    select_crash_days,
)
from trader_domain.lab_rng import SplitMix64Stream
from trader_domain.lab_vocab import LabLabel
from trader_domain.replay_events import BarClosed, CandleData
from trader_domain.risk_records import plain_object
from trader_domain.risk_stats import CRASH_DAYS
from trader_domain.venues import InstrumentKey

type Case = tuple[Any, Any, Any]

DAY_MS = Timeframe.D1.milliseconds
DAY_NS = DAY_MS * NS_PER_MS
UNIX = date(1970, 1, 1)
BASE = date(2023, 1, 1)
AS_OF_NS = (date(2026, 1, 1) - UNIX).days * DAY_NS
EXACT = Context(prec=40, traps=[Inexact])
PERPETUAL = ContractFamily.CRYPTO_PERPETUAL
ALT_A = InstrumentKey(ContractVenue.USD_M, "AAAUSDT")
ALT_B = InstrumentKey(ContractVenue.USD_M, "BBBUSDT")
ALT_C = InstrumentKey(ContractVenue.USD_M, "CCCUSDT")
ALT_D = InstrumentKey(ContractVenue.USD_M, "DDDUSDT")
GOLD = InstrumentKey(ContractVenue.USD_M, "XAUUSDT")
BYBIT_ETH = InstrumentKey(ContractVenue.BYBIT_LINEAR, "ETHUSDT")
FIXED_DAYS = (
    "2020-03-12",
    "2020-03-13",
    "2021-05-19",
    "2021-12-04",
    "2022-05-09",
    "2022-05-10",
    "2022-05-11",
    "2022-05-12",
    "2022-06-13",
    "2022-11-08",
    "2022-11-09",
    "2022-11-10",
    "2024-08-05",
    "2025-10-10",
    "2025-10-11",
)
MANDATORY = {"2020-03-12", "2020-03-13", "2021-05-19", "2025-10-10", "2025-10-11"}

# A golden series starts on BASE, so its first return falls on 2023-01-02.
BTC_RETURNS: tuple[str, ...] = (
    "0.01",
    "-0.3",
    "0.2",
    "-0.05",
    "0.05",
    "-0.1",
    "0.4",
    "-0.03",
    "0.15",
    "-0.25",
    "0.03",
    "-0.03",
)
EXPECTED_BTC_TOP = {
    "2023-01-08": (1, "0.4"),
    "2023-01-03": (2, "-0.3"),
    "2023-01-11": (3, "-0.25"),
    "2023-01-04": (4, "0.2"),
    "2023-01-10": (5, "0.15"),
    "2023-01-07": (6, "-0.1"),
    "2023-01-05": (7, "-0.05"),
    "2023-01-06": (8, "0.05"),
    "2023-01-09": (9, "-0.03"),
    "2023-01-12": (10, "0.03"),
}
ALT_RETURNS: tuple[str, ...] = (
    "0.02",
    "-0.2",
    "0.1",
    "-0.4",
    "0.3",
    "-0.1",
    "0.05",
    "-0.25",
    "0.15",
    "-0.08",
    "0.04",
)
ALT_C_RETURNS = ("0.5", *ALT_RETURNS[1:])
EXPECTED_ALT_TOP = {
    "2023-01-05": (1, "-0.4"),
    "2023-01-06": (2, "0.3"),
    "2023-01-09": (3, "-0.25"),
    "2023-01-03": (4, "-0.2"),
    "2023-01-10": (5, "0.15"),
    "2023-01-04": (6, "0.1"),
    "2023-01-07": (7, "-0.1"),
    "2023-01-11": (8, "-0.08"),
    "2023-01-08": (9, "0.05"),
    "2023-01-12": (10, "0.04"),
}
EXPECTED_SIGNED_ALT_RANKS = {
    "2023-01-05": 1,
    "2023-01-09": 2,
    "2023-01-03": 3,
    "2023-01-07": 4,
    "2023-01-11": 5,
    "2023-01-02": 6,
    "2023-01-12": 7,
    "2023-01-08": 8,
    "2023-01-04": 9,
    "2023-01-10": 10,
}
# Four alts listed all day: the median of an even cross-section is the mean of its middle pair,
# quantized to 1e-12 half-even. 2023-01-02: (-0.1 + 0.1) / 2 = 0. 2023-01-03: (1e-12 + 2e-12) / 2
# = 1.5e-12 -> 2e-12. 2023-01-04: (2e-12 + 3e-12) / 2 = 2.5e-12 -> 2e-12, which ties 2023-01-03
# (ranked by day ascending).
EVEN_ALT_SERIES: tuple[tuple[InstrumentKey, str, tuple[str, ...]], ...] = (
    (ALT_A, "alt-a", ("-0.3", "-0.2", "-0.25")),
    (ALT_B, "alt-b", ("-0.1", "0.000000000001", "0.000000000002")),
    (ALT_C, "alt-c", ("0.1", "0.000000000002", "0.000000000003")),
    (ALT_D, "alt-d", ("0.4", "0.3", "0.35")),
)
EXPECTED_EVEN_ALT_TOP = {
    "2023-01-03": (1, "0.000000000002"),
    "2023-01-04": (2, "0.000000000002"),
    "2023-01-02": (3, "0"),
}


def day_number(day: date) -> int:
    return (day - UNIX).days


D0 = day_number(BASE)


def make_bar(
    key: InstrumentKey,
    epoch_id: str,
    day: int,
    close: Decimal,
    *,
    timeframe: Timeframe = Timeframe.D1,
    kind: CandleKind = CandleKind.TRADE,
    family: ContractFamily = PERPETUAL,
) -> BarClosed:
    open_ms = day * DAY_MS
    close_ms = open_ms + timeframe.milliseconds - 1
    candle = Candle(
        symbol=key.symbol,
        timeframe=timeframe,
        kind=kind,
        source=CandleSource.REST,
        open_time_ms=open_ms,
        close_time_ms=close_ms,
        open=close,
        high=close,
        low=close,
        close=close,
        volume=Decimal(0),
        quote_volume=Decimal(0),
        trades=0,
        taker_buy_volume=Decimal(0),
        taker_buy_quote_volume=Decimal(0),
        closed=True,
    )
    return BarClosed(
        exchange_ns=close_ms * NS_PER_MS,
        available_ns=(close_ms + 1) * NS_PER_MS,
        key=key,
        family=family,
        epoch_id=epoch_id,
        source_ref="synthetic crash fixture",
        seq=0,
        candle=CandleData.from_candle(candle),
    )


def make_series(
    key: InstrumentKey,
    epoch_id: str,
    first: int,
    returns: tuple[str, ...],
    *,
    family: ContractFamily = PERPETUAL,
) -> list[BarClosed]:
    """Closes built by exact multiplication, so every return reads back exactly."""
    with localcontext(EXACT):
        closes = list(
            accumulate(
                (Decimal(value) for value in returns),
                lambda close, value: close * (1 + value),
                initial=Decimal(100),
            )
        )
    return [
        make_bar(key, epoch_id, first + offset, close, family=family)
        for offset, close in enumerate(closes)
    ]


def make_epoch(
    key: InstrumentKey,
    epoch_id: str,
    *,
    family: ContractFamily = PERPETUAL,
    listed_from_ns: int = 0,
    listed_to_ns: int | None = None,
) -> InstrumentEpoch:
    return InstrumentEpoch(
        key=key,
        family=family,
        epoch_id=epoch_id,
        listed_from_ns=listed_from_ns,
        listed_to_ns=listed_to_ns,
        contract_multiplier=Decimal(1),
        source_ref="synthetic crash epochs",
        source_sha256=HASH_A,
    )


def make_manifest(*epochs: InstrumentEpoch, labels: tuple[LabLabel, ...] = ()) -> DataManifest:
    ordered = tuple(sorted(epochs, key=lambda item: item.epoch_id))
    listing = ManifestFile(
        name="bars/crash-1d.csv",
        sha256=HASH_A,
        size_bytes=1,
        epoch_ids=tuple(item.epoch_id for item in ordered),
        start_ns=0,
        end_ns=AS_OF_NS,
    )
    return DataManifest(epochs=ordered, files=(listing,), universes=(), labels=labels)


def btc_golden_bars() -> list[BarClosed]:
    return make_series(BTC_KEY, "btc", D0, BTC_RETURNS)


def alt_golden_bars() -> list[BarClosed]:
    return [
        *make_series(ALT_A, "alt-a", D0, ALT_RETURNS),
        *make_series(ALT_B, "alt-b", D0, ALT_RETURNS),
        *make_series(ALT_C, "alt-c", D0, ALT_C_RETURNS),
    ]


def golden_manifest() -> DataManifest:
    return make_manifest(
        make_epoch(BTC_KEY, "btc"),
        make_epoch(ALT_A, "alt-a"),
        make_epoch(ALT_B, "alt-b"),
        make_epoch(ALT_C, "alt-c"),
    )


def btc_ranks(result: CrashDayList) -> dict[str, tuple[int | None, Decimal | None]]:
    return {
        item.day: (item.btc_rank, item.btc_return)
        for item in result.days
        if item.btc_rank is not None
    }


def alt_ranks(result: CrashDayList) -> dict[str, tuple[int | None, Decimal | None]]:
    return {
        item.day: (item.alt_rank, item.alt_median_return)
        for item in result.days
        if item.alt_rank is not None
    }


def expected(table: dict[str, tuple[int, str]]) -> dict[str, tuple[int | None, Decimal | None]]:
    return {day: (rank, Decimal(value)) for day, (rank, value) in table.items()}


def shuffled(items: list[BarClosed], seed: int) -> tuple[BarClosed, ...]:
    """Fisher-Yates over a SplitMix64 counter stream: no host entropy."""
    stream = SplitMix64Stream.for_trial(
        seed=seed, experiment="bt13-crash", trial="permutation", purpose="input-order"
    )
    result = list(items)
    for index in range(len(result) - 1, 0, -1):
        other = stream.next_uint64() % (index + 1)
        result[index], result[other] = result[other], result[index]
    return tuple(result)


def test_fixed_days_are_the_plan_and_q17_days() -> None:
    assert MANDATORY_CRASH_DAYS == (
        "2020-03-12",
        "2020-03-13",
        "2021-05-19",
        "2025-10-10",
        "2025-10-11",
    )
    assert Q17_CRASH_DAYS == (
        "2021-12-04",
        "2022-05-09",
        "2022-05-10",
        "2022-05-11",
        "2022-05-12",
        "2022-06-13",
        "2022-11-08",
        "2022-11-09",
        "2022-11-10",
        "2024-08-05",
    )
    assert set(CRASH_DAYS) <= set(MANDATORY_CRASH_DAYS)
    assert not set(MANDATORY_CRASH_DAYS) & set(Q17_CRASH_DAYS)
    assert tuple(sorted((*MANDATORY_CRASH_DAYS, *Q17_CRASH_DAYS))) == FIXED_DAYS
    assert InstrumentKey(ContractVenue.USD_M, "BTCUSDT") == BTC_KEY
    assert (ALT_SEGMENT, ALT_FAMILY) == (ContractVenue.USD_M, PERPETUAL)
    assert TOP_DAYS_PER_CLAUSE == 10
    assert ALT_MEDIAN_RANKING is AltMedianRanking.ABS_MEDIAN


def test_alt_segment_table_is_total() -> None:
    table = lab_crash._ALT_SEGMENT_RULE
    assert set(table) == set(ContractVenue)
    assert [segment for segment, member in table.items() if member] == [ALT_SEGMENT]


def test_btc_top_ten_golden_ranks_absolute_returns() -> None:
    bars = tuple(reversed(btc_golden_bars()))
    result = select_crash_days(bars, make_manifest(make_epoch(BTC_KEY, "btc")), as_of_ns=AS_OF_NS)
    assert btc_ranks(result) == expected(EXPECTED_BTC_TOP)
    days = tuple(item.day for item in result.days)
    assert days == tuple(sorted((*FIXED_DAYS, *EXPECTED_BTC_TOP)))
    assert "2023-01-13" not in days
    assert "2023-01-02" not in days
    for item in result.days:
        if item.day in EXPECTED_BTC_TOP:
            assert item.reasons == (CrashReason.TOP_ABS_BTC_RETURN,)
            assert item.coverage is Coverage.COVERED
        else:
            assert item.coverage is Coverage.UNCOVERED
        assert (item.alt_rank, item.alt_median_return, item.alt_listed_count) == (None, None, 0)


def test_alt_top_ten_golden_ranks_the_cross_sectional_median() -> None:
    manifest = make_manifest(
        make_epoch(ALT_A, "alt-a"), make_epoch(ALT_B, "alt-b"), make_epoch(ALT_C, "alt-c")
    )
    result = select_crash_days(tuple(alt_golden_bars()), manifest, as_of_ns=AS_OF_NS)
    assert result.alt_ranking is AltMedianRanking.ABS_MEDIAN
    assert alt_ranks(result) == expected(EXPECTED_ALT_TOP)
    days = tuple(item.day for item in result.days)
    assert days == tuple(sorted((*FIXED_DAYS, *EXPECTED_ALT_TOP)))
    assert "2023-01-02" not in days
    assert btc_ranks(result) == {}
    for item in result.days:
        if item.day in EXPECTED_ALT_TOP:
            assert item.reasons == (CrashReason.TOP_ALT_MEDIAN_RETURN,)
            assert (item.alt_listed_count, item.alt_return_count) == (3, 3)
            assert item.coverage is Coverage.UNCOVERED


def test_signed_median_reading_is_the_recorded_alternative(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = make_manifest(
        make_epoch(ALT_A, "alt-a"), make_epoch(ALT_B, "alt-b"), make_epoch(ALT_C, "alt-c")
    )
    absolute = select_crash_days(tuple(alt_golden_bars()), manifest, as_of_ns=AS_OF_NS)
    monkeypatch.setattr(lab_crash, "ALT_MEDIAN_RANKING", AltMedianRanking.SIGNED_MEDIAN_LOW)
    signed = select_crash_days(tuple(alt_golden_bars()), manifest, as_of_ns=AS_OF_NS)
    assert signed.alt_ranking is AltMedianRanking.SIGNED_MEDIAN_LOW
    assert {day: rank for day, (rank, _) in alt_ranks(signed).items()} == (
        EXPECTED_SIGNED_ALT_RANKS
    )
    assert "2023-01-06" not in {item.day for item in signed.days}
    assert signed.crash_days_hash != absolute.crash_days_hash


def test_even_cross_section_median_is_the_half_even_mean_of_the_middle_pair() -> None:
    manifest = make_manifest(*(make_epoch(key, epoch_id) for key, epoch_id, _ in EVEN_ALT_SERIES))
    bars = tuple(
        bar
        for key, epoch_id, returns in EVEN_ALT_SERIES
        for bar in make_series(key, epoch_id, D0, returns)
    )
    result = select_crash_days(bars, manifest, as_of_ns=AS_OF_NS)
    assert alt_ranks(result) == expected(EXPECTED_EVEN_ALT_TOP)
    days = tuple(item.day for item in result.days)
    assert days == tuple(sorted((*FIXED_DAYS, *EXPECTED_EVEN_ALT_TOP)))
    for item in result.days:
        if item.day in EXPECTED_EVEN_ALT_TOP:
            assert item.reasons == (CrashReason.TOP_ALT_MEDIAN_RETURN,)
            assert (item.alt_listed_count, item.alt_return_count) == (4, 4)


def test_cross_section_keeps_later_delisted_alts_only() -> None:
    target = day_number(date(2023, 3, 1))
    bars = (
        *make_series(BTC_KEY, "btc", target - 1, ("0.5",)),
        *make_series(ALT_A, "alt-a", target - 1, ("-0.1",)),
        *make_series(ALT_B, "alt-b", target - 1, ("-0.2",)),
        *make_series(ALT_C, "alt-c", target - 1, ("-0.3",)),
        *make_series(ALT_D, "alt-d", target - 1, ("0.4",)),
        *make_series(GOLD, "gold", target - 1, ("0.6",), family=ContractFamily.TRADIFI_PERPETUAL),
        *make_series(BYBIT_ETH, "bybit-eth", target - 1, ("0.7",)),
    )
    manifest = make_manifest(
        make_epoch(BTC_KEY, "btc"),
        make_epoch(ALT_A, "alt-a"),
        make_epoch(ALT_B, "alt-b"),
        make_epoch(ALT_C, "alt-c", listed_to_ns=(target + 3) * DAY_NS),
        make_epoch(ALT_D, "alt-d", listed_to_ns=target * DAY_NS + DAY_NS // 2),
        make_epoch(GOLD, "gold", family=ContractFamily.TRADIFI_PERPETUAL),
        make_epoch(BYBIT_ETH, "bybit-eth"),
    )
    result = select_crash_days(bars, manifest, as_of_ns=AS_OF_NS)
    day = next(item for item in result.days if item.day == "2023-03-01")
    assert day.alt_median_return == Decimal("-0.2")
    assert (day.alt_listed_count, day.alt_return_count, day.alt_rank) == (3, 3, 1)
    assert (day.btc_return, day.btc_rank) == (Decimal("0.5"), 1)
    assert day.reasons == (CrashReason.TOP_ABS_BTC_RETURN, CrashReason.TOP_ALT_MEDIAN_RETURN)
    assert day.coverage is Coverage.COVERED
    assert "2023-02-28" not in {item.day for item in result.days}


def test_as_of_admits_only_bars_available_before_it() -> None:
    bars = tuple(make_series(BTC_KEY, "btc", D0, ("0.1", "-0.2", "0.9")))
    manifest = make_manifest(make_epoch(BTC_KEY, "btc"))
    cut = (D0 + 4) * DAY_NS
    assert bars[-1].available_ns == cut
    before = select_crash_days(bars, manifest, as_of_ns=cut)
    assert btc_ranks(before) == expected({"2023-01-03": (1, "-0.2"), "2023-01-02": (2, "0.1")})
    assert "2023-01-04" not in {item.day for item in before.days}
    assert before.as_of_ns == cut
    after = select_crash_days(bars, manifest, as_of_ns=cut + 1)
    assert btc_ranks(after) == expected(
        {"2023-01-04": (1, "0.9"), "2023-01-03": (2, "-0.2"), "2023-01-02": (3, "0.1")}
    )


def test_missing_previous_day_gives_no_return() -> None:
    bars = (
        make_bar(BTC_KEY, "btc", D0, Decimal(100)),
        make_bar(BTC_KEY, "btc", D0 + 1, Decimal(110)),
        make_bar(BTC_KEY, "btc", D0 + 3, Decimal(990)),
    )
    result = select_crash_days(bars, make_manifest(make_epoch(BTC_KEY, "btc")), as_of_ns=AS_OF_NS)
    assert btc_ranks(result) == expected({"2023-01-02": (1, "0.1")})
    assert "2023-01-04" not in {item.day for item in result.days}


def test_uncovered_mandatory_day_is_kept_and_labelled() -> None:
    first = day_number(date(2020, 3, 11))
    manifest = make_manifest(make_epoch(BTC_KEY, "btc"))
    bars = tuple(make_series(BTC_KEY, "btc", first, ("-0.4",)))
    result = select_crash_days(bars, manifest, as_of_ns=AS_OF_NS)
    assert tuple(item.day for item in result.days) == FIXED_DAYS
    by_day = {item.day: item for item in result.days}
    covered = by_day["2020-03-12"]
    assert covered.reasons == (CrashReason.MANDATORY, CrashReason.TOP_ABS_BTC_RETURN)
    assert (covered.coverage, covered.btc_return, covered.btc_rank) == (
        Coverage.COVERED,
        Decimal("-0.4"),
        1,
    )
    uncovered = by_day["2020-03-13"]
    assert (uncovered.reasons, uncovered.coverage, uncovered.btc_return) == (
        (CrashReason.MANDATORY,),
        Coverage.UNCOVERED,
        None,
    )
    assert {item.day for item in result.days if CrashReason.MANDATORY in item.reasons} == MANDATORY
    assert {item.day for item in result.days if CrashReason.Q17 in item.reasons} == (
        set(FIXED_DAYS) - MANDATORY
    )
    assert {item.day for item in result.days if item.coverage is Coverage.UNCOVERED} == (
        set(FIXED_DAYS) - {"2020-03-12"}
    )
    empty = select_crash_days((), manifest, as_of_ns=AS_OF_NS)
    assert tuple(item.day for item in empty.days) == FIXED_DAYS
    assert all(item.coverage is Coverage.UNCOVERED for item in empty.days)


def test_hash_is_invariant_under_input_permutation() -> None:
    bars = [*btc_golden_bars(), *alt_golden_bars()]
    manifest = golden_manifest()
    baseline = select_crash_days(tuple(bars), manifest, as_of_ns=AS_OF_NS)
    assert btc_ranks(baseline) == expected(EXPECTED_BTC_TOP)
    assert alt_ranks(baseline) == expected(EXPECTED_ALT_TOP)
    orders = [tuple(reversed(bars)), *(shuffled(bars, seed) for seed in range(4))]
    assert all(order != tuple(bars) for order in orders)
    for order in orders:
        result = select_crash_days(order, manifest, as_of_ns=AS_OF_NS)
        assert result == baseline
        assert result.crash_days_hash == baseline.crash_days_hash


def test_record_binds_manifest_as_of_and_canonical_sha256() -> None:
    bars = tuple(btc_golden_bars())
    manifest = make_manifest(make_epoch(BTC_KEY, "btc"))
    result = select_crash_days(bars, manifest, as_of_ns=AS_OF_NS)
    assert result.data_manifest_hash == manifest.data_manifest_hash
    assert result.crash_days_hash == canonical_sha256(plain_object(result.model_dump()))
    assert result.crash_days_hash == result.digest()
    copy = CrashDayList.from_bytes(result.canonical_bytes())
    assert copy == result
    assert copy.crash_days_hash == result.crash_days_hash
    relabelled = make_manifest(make_epoch(BTC_KEY, "btc"), labels=(LabLabel.ESTIMATE,))
    other_data = select_crash_days(bars, relabelled, as_of_ns=AS_OF_NS)
    assert other_data.days == result.days
    assert other_data.crash_days_hash != result.crash_days_hash
    later = select_crash_days(bars, manifest, as_of_ns=AS_OF_NS + 1)
    assert later.days == result.days
    assert later.crash_days_hash != result.crash_days_hash


def test_frozen_record_refuses_a_dropped_fixed_day_and_a_misordered_rank() -> None:
    bars = tuple(btc_golden_bars())
    result = select_crash_days(bars, make_manifest(make_epoch(BTC_KEY, "btc")), as_of_ns=AS_OF_NS)
    assert CrashDayList.model_validate(result) == result
    dropped = result.model_copy(
        update={"days": tuple(item for item in result.days if item.day != "2020-03-13")}
    )
    with pytest.raises(ValidationError, match="every MANDATORY"):
        CrashDayList.model_validate(dropped)
    swap = {"2023-01-08": 2, "2023-01-03": 1}
    swapped = tuple(
        item.model_copy(update={"btc_rank": swap[item.day]}) if item.day in swap else item
        for item in result.days
    )
    with pytest.raises(ValidationError, match="follow the ranked value"):
        CrashDayList.model_validate(result.model_copy(update={"days": swapped}))
    top = next(item for item in result.days if item.btc_rank == 1)
    with pytest.raises(ValidationError, match="COVERED exactly"):
        CrashDay.model_validate(top.model_copy(update={"coverage": Coverage.UNCOVERED}))


@pytest.mark.parametrize("segment", sorted(set(ContractVenue) - {ALT_SEGMENT}))
def test_frozen_record_refuses_another_alt_segment(segment: ContractVenue) -> None:
    bars = tuple(btc_golden_bars())
    result = select_crash_days(bars, make_manifest(make_epoch(BTC_KEY, "btc")), as_of_ns=AS_OF_NS)
    assert result.alt_segment is ALT_SEGMENT
    assert CrashDayList.model_validate(result) == result
    foreign = result.model_copy(update={"alt_segment": segment})
    with pytest.raises(ValidationError, match="alt scope"):
        CrashDayList.model_validate(foreign)


def base_bars() -> list[BarClosed]:
    return make_series(BTC_KEY, "btc", D0, ("0.1", "-0.2"))


def base_manifest(btc_epoch: InstrumentEpoch | None = None) -> DataManifest:
    btc = make_epoch(BTC_KEY, "btc") if btc_epoch is None else btc_epoch
    return make_manifest(btc, make_epoch(ALT_A, "alt-a"))


def with_last(replacement: BarClosed) -> Case:
    return (*base_bars()[:-1], replacement), base_manifest(), AS_OF_NS


def with_extra(extra: BarClosed) -> Case:
    return (*base_bars(), extra), base_manifest(), AS_OF_NS


def invalid_bar() -> BarClosed:
    return make_bar(BTC_KEY, "btc", D0 + 2, Decimal(80)).model_copy(update={"available_ns": 0})


TRADIFI = ContractFamily.TRADIFI_PERPETUAL
REFUSALS: dict[str, tuple[Callable[[], Case], CrashSelectionCode]] = {
    "timeframe": (
        lambda: with_last(make_bar(BTC_KEY, "btc", D0 + 2, Decimal(80), timeframe=Timeframe.H1)),
        CrashSelectionCode.WRONG_TIMEFRAME,
    ),
    "kind": (
        lambda: with_last(make_bar(BTC_KEY, "btc", D0 + 2, Decimal(80), kind=CandleKind.MARK)),
        CrashSelectionCode.WRONG_KIND,
    ),
    "duplicate_day": (
        lambda: with_extra(make_bar(BTC_KEY, "btc", D0 + 1, Decimal(111))),
        CrashSelectionCode.DUPLICATE_DAY,
    ),
    "unknown_epoch": (
        lambda: with_last(make_bar(BTC_KEY, "absent", D0 + 2, Decimal(80))),
        CrashSelectionCode.FOREIGN_EPOCH,
    ),
    "other_key": (
        lambda: with_extra(make_bar(ALT_B, "btc", D0 + 2, Decimal(80))),
        CrashSelectionCode.FOREIGN_EPOCH,
    ),
    "other_family": (
        lambda: with_last(make_bar(BTC_KEY, "btc", D0 + 2, Decimal(80), family=TRADIFI)),
        CrashSelectionCode.FOREIGN_EPOCH,
    ),
    "btc_not_perpetual": (
        lambda: (
            tuple(make_series(BTC_KEY, "btc", D0, ("0.1",), family=TRADIFI)),
            base_manifest(make_epoch(BTC_KEY, "btc", family=TRADIFI)),
            AS_OF_NS,
        ),
        CrashSelectionCode.FOREIGN_EPOCH,
    ),
    "out_of_epoch": (
        lambda: (
            tuple(base_bars()),
            base_manifest(make_epoch(BTC_KEY, "btc", listed_from_ns=(D0 + 1) * DAY_NS)),
            AS_OF_NS,
        ),
        CrashSelectionCode.OUT_OF_EPOCH,
    ),
    "zero_close": (
        lambda: with_last(make_bar(BTC_KEY, "btc", D0 + 2, Decimal(0))),
        CrashSelectionCode.ZERO_CLOSE,
    ),
    "return_range": (
        lambda: (
            (
                make_bar(BTC_KEY, "btc", D0, Decimal("1E-20")),
                make_bar(BTC_KEY, "btc", D0 + 1, Decimal("1E+10")),
            ),
            base_manifest(),
            AS_OF_NS,
        ),
        CrashSelectionCode.RETURN_OUT_OF_RANGE,
    ),
    "invalid_bar": (lambda: with_last(invalid_bar()), CrashSelectionCode.MALFORMED),
    "bars_list": (lambda: (base_bars(), base_manifest(), AS_OF_NS), CrashSelectionCode.MALFORMED),
    "not_a_bar": (lambda: (("bar",), base_manifest(), AS_OF_NS), CrashSelectionCode.MALFORMED),
    "as_of_bool": (
        lambda: (tuple(base_bars()), base_manifest(), True),
        CrashSelectionCode.MALFORMED,
    ),
    "as_of_negative": (
        lambda: (tuple(base_bars()), base_manifest(), -1),
        CrashSelectionCode.MALFORMED,
    ),
    "manifest_type": (
        lambda: (tuple(base_bars()), "manifest", AS_OF_NS),
        CrashSelectionCode.MALFORMED,
    ),
}


def test_refusal_base_request_is_valid() -> None:
    result = select_crash_days(tuple(base_bars()), base_manifest(), as_of_ns=AS_OF_NS)
    assert btc_ranks(result) == expected({"2023-01-03": (1, "-0.2"), "2023-01-02": (2, "0.1")})


@pytest.mark.parametrize("name", sorted(REFUSALS))
def test_malformed_input_is_a_typed_refusal(name: str) -> None:
    build, code = REFUSALS[name]
    bars, manifest, as_of = build()
    with pytest.raises(CrashSelectionError) as caught:
        select_crash_days(bars, manifest, as_of_ns=as_of)
    assert caught.value.code is code
