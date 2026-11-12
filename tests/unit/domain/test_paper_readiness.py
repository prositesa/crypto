"""BT21a: the informational readiness and fill-realism kernel passes only on measured facts.

P12 PLAN AMENDMENT 1: no item judges a paper period, the reconciliation is judged clean NOW, and
the verdict is DATA that unlocks nothing.
"""

import inspect
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from typing import Any

import pytest

from trader_domain import paper_readiness
from trader_domain.fill_calibration import CalibrationLabel
from trader_domain.paper_readiness import (
    EXCHANGE_DAY_MS,
    READINESS_ITEMS,
    UNCALIBRATED_FILLS_LABEL,
    FillBucket,
    FillCalibrationLabel,
    ReadinessFacts,
    ReadinessItem,
    ReadinessItemResult,
    ReadinessReason,
    ReadinessStatus,
    ReadinessThresholds,
    ReadinessVerdict,
    bucket_error_tolerance_bps,
    count_weekends,
    evaluate_readiness,
    exchange_day_index,
    overall_status,
)

PASS, FAIL, UNKNOWN = ReadinessStatus.PASS, ReadinessStatus.FAIL, ReadinessStatus.UNKNOWN
MET, NOT_MET = ReadinessReason.MET, ReadinessReason.NOT_MET
NOT_MEASURED = ReadinessReason.NOT_MEASURED
T0 = 1_700_000_000_000
DAY = EXCHANGE_DAY_MS
# Day 2 is Saturday 1970-01-03: days 2..15 are 14 days with the weekends (2, 3) and (9, 10).
FOURTEEN_DAYS = tuple(range(2, 16))

THRESHOLDS = ReadinessThresholds(
    min_fills_per_bucket=200,
    min_taker_fills=200,
    min_symbols=20,
    min_stress_days=1,
    min_maker_orders=50,
    slip_ratio_max=Decimal("1.5"),
)

LOW = FillBucket("LOW", 200, Decimal(1), Decimal(5))  # tolerance max(1, 1.00) = the 1 bp floor
HIGH = FillBucket("HIGH", 200, Decimal(-4), Decimal(20))  # tolerance 20% of 20 = 4 bps

# Every judged fact sits exactly AT its threshold, so each item passes with no slack. The paper
# period is three days: it is reported, never judged (AMENDMENT 1).
AT_THRESHOLD = ReadinessFacts(
    fill_calibration=FillCalibrationLabel.UNCALIBRATED,
    live_eligible_lineages=1,
    first_paper_activity_exchange_ms=T0,
    last_paper_activity_exchange_ms=T0 + 3 * DAY,
    portfolio_lcb95_r=Decimal(0),
    max_drawdown_r=Decimal(5),
    drawdown_limit_r=Decimal(10),
    unresolved_protection_incidents=0,
    unresolved_liquidation_incidents=0,
    recon_clean_now=True,
    taker_fills=200,
    taker_symbols=20,
    taker_liquidity_terciles=2,
    fill_buckets=(LOW, HIGH),
    reject_rate_paper=Decimal("0.15"),
    reject_rate_backtest=Decimal("0.10"),
    partial_rate_paper=Decimal("0.10"),
    partial_rate_backtest=Decimal("0.20"),
    paper_slippage_bps=Decimal("3.0"),
    model_slippage_bps=Decimal("2.0"),
    activity_day_indexes=FOURTEEN_DAYS,
    stress_day_indexes=(5,),
    has_maker_strategy=True,
    maker_orders_with_base_and_stress=50,
)

# The two facts that only feed the reported ``paper_days``; no item reads them.
REPORTED_ONLY = ("first_paper_activity_exchange_ms", "last_paper_activity_exchange_ms")
ALL_MET: list[tuple[ReadinessItem, ReadinessStatus, ReadinessReason]] = [
    (item, PASS, MET) for item in READINESS_ITEMS
]


def status_of(verdict: ReadinessVerdict, item: ReadinessItem) -> ReadinessStatus:
    (result,) = (row for row in verdict.items if row.item is item)
    return result.status


def judged(**changes: Any) -> ReadinessVerdict:
    return evaluate_readiness(replace(AT_THRESHOLD, **changes), THRESHOLDS)


def test_every_item_passes_exactly_at_its_threshold() -> None:
    verdict = evaluate_readiness(AT_THRESHOLD, THRESHOLDS)

    assert tuple(row.item for row in verdict.items) == READINESS_ITEMS
    assert len(READINESS_ITEMS) == 11
    assert [(row.status, row.reason) for row in verdict.items] == [(PASS, MET)] * 11
    assert verdict.overall is PASS
    assert verdict.paper_days == 3


JUST_SHORT: list[tuple[ReadinessItem, dict[str, Any]]] = [
    (ReadinessItem.LINEAGE_LIVE_ELIGIBLE, {"live_eligible_lineages": 0}),
    (ReadinessItem.PORTFOLIO_LCB95, {"portfolio_lcb95_r": Decimal("-0.0001")}),
    (ReadinessItem.MAX_DRAWDOWN, {"max_drawdown_r": Decimal("5.0001")}),
    (ReadinessItem.MAX_DRAWDOWN, {"drawdown_limit_r": Decimal("9.9999")}),
    (ReadinessItem.INCIDENTS, {"unresolved_protection_incidents": 1}),
    (ReadinessItem.INCIDENTS, {"unresolved_liquidation_incidents": 1}),
    (ReadinessItem.RECON_CLEAN_NOW, {"recon_clean_now": False}),
    (ReadinessItem.FILL_TAKER_COVERAGE, {"taker_fills": 199}),
    (ReadinessItem.FILL_TAKER_COVERAGE, {"taker_symbols": 19}),
    (ReadinessItem.FILL_TAKER_COVERAGE, {"taker_liquidity_terciles": 1}),
    (
        ReadinessItem.FILL_BUCKET_ERROR,
        {"fill_buckets": (replace(LOW, median_model_minus_reference_bps=Decimal("1.0001")), HIGH)},
    ),
    (
        ReadinessItem.FILL_BUCKET_ERROR,
        {"fill_buckets": (LOW, replace(HIGH, median_model_minus_reference_bps=Decimal("4.0001")))},
    ),
    (
        ReadinessItem.FILL_BUCKET_ERROR,
        {"fill_buckets": (LOW, replace(HIGH, median_model_minus_reference_bps=Decimal("-4.0001")))},
    ),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, {"reject_rate_paper": Decimal("0.1501")}),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, {"reject_rate_paper": Decimal("0.0499")}),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, {"partial_rate_paper": Decimal("0.0999")}),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, {"partial_rate_paper": Decimal("0.3001")}),
    (ReadinessItem.FILL_SLIPPAGE, {"paper_slippage_bps": Decimal("3.0001")}),
    (ReadinessItem.FILL_OBSERVATION_DAYS, {"activity_day_indexes": FOURTEEN_DAYS[:-1]}),
    (ReadinessItem.FILL_OBSERVATION_DAYS, {"stress_day_indexes": ()}),
    (ReadinessItem.FILL_MAKER_COVERAGE, {"maker_orders_with_base_and_stress": 49}),
]


@pytest.mark.parametrize(("item", "changes"), JUST_SHORT)
def test_one_step_below_a_threshold_fails_that_item_and_the_page(
    item: ReadinessItem, changes: dict[str, Any]
) -> None:
    verdict = judged(**changes)

    failed = [row.item for row in verdict.items if row.status is not PASS]
    assert failed == [item]
    assert status_of(verdict, item) is FAIL
    assert verdict.overall is FAIL


MISSING: list[tuple[ReadinessItem, str]] = [
    (ReadinessItem.LINEAGE_LIVE_ELIGIBLE, "live_eligible_lineages"),
    (ReadinessItem.PORTFOLIO_LCB95, "portfolio_lcb95_r"),
    (ReadinessItem.MAX_DRAWDOWN, "max_drawdown_r"),
    (ReadinessItem.MAX_DRAWDOWN, "drawdown_limit_r"),
    (ReadinessItem.INCIDENTS, "unresolved_protection_incidents"),
    (ReadinessItem.INCIDENTS, "unresolved_liquidation_incidents"),
    (ReadinessItem.RECON_CLEAN_NOW, "recon_clean_now"),
    (ReadinessItem.FILL_TAKER_COVERAGE, "taker_fills"),
    (ReadinessItem.FILL_TAKER_COVERAGE, "taker_symbols"),
    (ReadinessItem.FILL_TAKER_COVERAGE, "taker_liquidity_terciles"),
    (ReadinessItem.FILL_BUCKET_ERROR, "fill_buckets"),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, "reject_rate_paper"),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, "reject_rate_backtest"),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, "partial_rate_paper"),
    (ReadinessItem.FILL_REJECT_PARTIAL_RATES, "partial_rate_backtest"),
    (ReadinessItem.FILL_SLIPPAGE, "paper_slippage_bps"),
    (ReadinessItem.FILL_SLIPPAGE, "model_slippage_bps"),
    (ReadinessItem.FILL_OBSERVATION_DAYS, "activity_day_indexes"),
    (ReadinessItem.FILL_OBSERVATION_DAYS, "stress_day_indexes"),
    (ReadinessItem.FILL_MAKER_COVERAGE, "has_maker_strategy"),
    (ReadinessItem.FILL_MAKER_COVERAGE, "maker_orders_with_base_and_stress"),
]


def test_the_missing_table_names_every_judged_optional_fact() -> None:
    optional = {field.name for field in fields(ReadinessFacts)} - {"fill_calibration"}
    assert set(REPORTED_ONLY) <= optional
    assert {name for _, name in MISSING} == optional - set(REPORTED_ONLY)


@pytest.mark.parametrize(("item", "name"), MISSING)
def test_a_fact_that_was_not_measured_is_unknown_and_never_passes(
    item: ReadinessItem, name: str
) -> None:
    changes: dict[str, Any] = {name: None}
    if name == "activity_day_indexes":
        changes["stress_day_indexes"] = ()  # a stress day must be an activity day

    verdict = judged(**changes)

    assert [row.item for row in verdict.items if row.status is not PASS] == [item]
    (row,) = (row for row in verdict.items if row.item is item)
    assert (row.status, row.reason) == (UNKNOWN, NOT_MEASURED)
    assert verdict.overall is UNKNOWN


def test_a_failure_outranks_an_unknown_and_one_failure_is_enough() -> None:
    verdict = judged(portfolio_lcb95_r=None, live_eligible_lineages=0)

    assert status_of(verdict, ReadinessItem.PORTFOLIO_LCB95) is UNKNOWN
    assert status_of(verdict, ReadinessItem.LINEAGE_LIVE_ELIGIBLE) is FAIL
    assert verdict.overall is FAIL
    assert overall_status(()) is UNKNOWN


def test_a_known_incident_fails_even_when_the_other_count_is_missing() -> None:
    verdict = judged(unresolved_protection_incidents=None, unresolved_liquidation_incidents=2)

    assert status_of(verdict, ReadinessItem.INCIDENTS) is FAIL


# --- AMENDMENT 1: no paper period, reconciliation clean NOW -------------------------------------


def test_no_item_judges_a_paper_period_and_no_threshold_accepts_one() -> None:
    assert "PAPER_DAYS" not in ReadinessItem.__members__
    assert "RECON_CLEAN" not in ReadinessItem.__members__
    assert not any("PAPER" in item or "PERIOD" in item for item in READINESS_ITEMS)
    assert [field.name for field in fields(ReadinessThresholds)] == [
        "min_fills_per_bucket", "min_taker_fills", "min_symbols", "min_stress_days",
        "min_maker_orders", "slip_ratio_max",
    ]  # fmt: skip
    given: dict[str, Any] = {
        field.name: getattr(THRESHOLDS, field.name) for field in fields(ReadinessThresholds)
    }
    for removed in ("min_paper_days", "recon_clean_days"):
        period: dict[str, Any] = {removed: 30}
        with pytest.raises(TypeError):
            replace(THRESHOLDS, **period)
        with pytest.raises(TypeError):
            ReadinessThresholds(**given, **period)
    for removed in ("recon_clean_since_exchange_ms", "recon_last_clean_exchange_ms"):
        clean_run: dict[str, Any] = {removed: T0}
        with pytest.raises(TypeError):
            replace(AT_THRESHOLD, **clean_run)


@pytest.mark.parametrize(
    ("first", "last", "days"),
    [
        (T0, T0, 0),
        (T0, T0 + DAY - 1, 0),
        (T0, T0 + 1 * DAY, 1),
        (T0, T0 + 29 * DAY, 29),
        (T0, T0 + 400 * DAY, 400),
        (None, None, None),
        (T0, None, None),
        (None, T0, None),
    ],
)
def test_paper_days_are_reported_and_never_judged(
    first: int | None, last: int | None, days: int | None
) -> None:
    verdict = judged(first_paper_activity_exchange_ms=first, last_paper_activity_exchange_ms=last)

    assert verdict.paper_days == days
    assert [(row.item, row.status, row.reason) for row in verdict.items] == ALL_MET
    assert verdict.overall is PASS


@pytest.mark.parametrize(
    ("clean", "status", "reason"),
    [(True, PASS, MET), (False, FAIL, NOT_MET), (None, UNKNOWN, NOT_MEASURED)],
)
def test_reconciliation_is_judged_clean_now_from_one_instantaneous_fact(
    clean: bool | None, status: ReadinessStatus, reason: ReadinessReason
) -> None:
    # A single instant of paper activity: there is no clean run of days to wait for.
    verdict = judged(
        recon_clean_now=clean,
        first_paper_activity_exchange_ms=T0,
        last_paper_activity_exchange_ms=T0,
    )

    (row,) = (row for row in verdict.items if row.item is ReadinessItem.RECON_CLEAN_NOW)
    assert (row.status, row.reason) == (status, reason)
    others = [row for row in verdict.items if row.item is not ReadinessItem.RECON_CLEAN_NOW]
    assert all((row.status, row.reason) == (PASS, MET) for row in others)
    assert verdict.overall is status
    assert verdict.paper_days == 0


@pytest.mark.parametrize("value", [1, 0, "True", T0, Decimal(1)])
def test_recon_clean_now_is_a_bool_fact_not_a_time_or_a_count(value: Any) -> None:
    with pytest.raises(ValueError, match="recon_clean_now"):
        replace(AT_THRESHOLD, recon_clean_now=value)


def test_a_verdict_with_every_item_passing_is_informational_data_with_no_unlock() -> None:
    verdict = evaluate_readiness(AT_THRESHOLD, THRESHOLDS)

    assert [(row.item, row.status, row.reason) for row in verdict.items] == ALL_MET
    assert verdict.overall is PASS
    assert [field.name for field in fields(ReadinessVerdict)] == [
        "items", "overall", "paper_days", "fill_calibration", "label",
    ]  # fmt: skip
    unlock_words = (
        "unlock", "lock", "locked", "live", "go", "golive", "permit", "permission", "allow",
        "grant", "enable", "press", "phrase", "screen", "consent", "authority", "ready",
    )  # fmt: skip
    for record in (ReadinessVerdict, ReadinessItemResult):
        for field in fields(record):
            assert not any(word in field.name.split("_") for word in unlock_words), field.name
    doc = paper_readiness.__doc__ or ""
    assert "It is an informational page" in doc
    assert "It is never a lock and never a" in doc
    assert "AND this readiness passes" not in doc


# --- paper days come from the exchange clock only (M13-08) --------------------------------------


def test_paper_days_use_only_the_two_exchange_times() -> None:
    assert list(inspect.signature(evaluate_readiness).parameters) == ["facts", "thresholds"]
    clock_words = ("now", "host", "wall", "today", "utc_ns", "monotonic")
    for record in (ReadinessFacts, ReadinessThresholds):
        for field in fields(record):
            if field.name == "recon_clean_now":
                # The one name with a clock word is a bool fact, never a time value.
                assert field.type == (bool | None)
                continue
            assert not any(word in field.name for word in clock_words), field.name
    for banned in ("time", "datetime"):
        assert not hasattr(paper_readiness, banned)

    short = replace(AT_THRESHOLD, last_paper_activity_exchange_ms=T0 + 29 * DAY)
    host_like_later_ms = T0 + 45 * DAY
    with pytest.raises(TypeError):
        evaluate_readiness(short, THRESHOLDS, host_like_later_ms)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        evaluate_readiness(short, THRESHOLDS, now_ms=host_like_later_ms)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        replace(short, now_ms=host_like_later_ms)  # type: ignore[call-arg]

    assert evaluate_readiness(short, THRESHOLDS).paper_days == 29


@pytest.mark.parametrize("scale", [1_000, 1_000_000])
def test_a_microsecond_or_nanosecond_reading_is_not_taken_as_milliseconds(scale: int) -> None:
    with pytest.raises(ValueError, match="paper activity end"):
        replace(AT_THRESHOLD, last_paper_activity_exchange_ms=(T0 + 30 * DAY) * scale)


def test_whole_days_are_floored_and_a_span_cannot_run_backwards() -> None:
    assert judged(last_paper_activity_exchange_ms=T0 + 31 * DAY - 1).paper_days == 30
    assert judged(last_paper_activity_exchange_ms=T0).paper_days == 0
    with pytest.raises(ValueError, match="ends before it starts"):
        replace(AT_THRESHOLD, last_paper_activity_exchange_ms=T0 - 1)
    assert exchange_day_index(2 * DAY) == 2
    assert exchange_day_index(2 * DAY - 1) == 1


# --- fill realism -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cost", "tolerance"),
    [("0", "1"), ("4.99", "1"), ("5", "1.00"), ("5.01", "1.002"), ("20", "4.00")],
)
def test_bucket_tolerance_is_the_larger_of_one_bp_and_a_fifth_of_the_cost(
    cost: str, tolerance: str
) -> None:
    assert bucket_error_tolerance_bps(Decimal(cost)) == Decimal(tolerance)


@pytest.mark.parametrize("sign", [1, -1])
def test_a_bucket_error_exactly_at_the_tolerance_passes_on_either_side(sign: int) -> None:
    at = (
        replace(LOW, median_model_minus_reference_bps=Decimal(sign)),
        replace(HIGH, median_model_minus_reference_bps=Decimal(4 * sign)),
    )
    beyond = (replace(LOW, median_model_minus_reference_bps=Decimal("1.0001") * sign), HIGH)

    assert status_of(judged(fill_buckets=at), ReadinessItem.FILL_BUCKET_ERROR) is PASS
    assert status_of(judged(fill_buckets=beyond), ReadinessItem.FILL_BUCKET_ERROR) is FAIL


def test_a_thin_bucket_is_not_judged_and_cannot_pass() -> None:
    thin = replace(LOW, fills=199)
    thin_and_wrong = replace(thin, median_model_minus_reference_bps=Decimal(9))

    verdict = judged(fill_buckets=(thin, HIGH))
    (row,) = (row for row in verdict.items if row.item is ReadinessItem.FILL_BUCKET_ERROR)
    assert (row.status, row.reason) == (UNKNOWN, ReadinessReason.SAMPLE_TOO_SMALL)
    assert verdict.overall is UNKNOWN
    assert (
        status_of(judged(fill_buckets=(thin_and_wrong, HIGH)), ReadinessItem.FILL_BUCKET_ERROR)
        is UNKNOWN
    )
    assert status_of(judged(fill_buckets=()), ReadinessItem.FILL_BUCKET_ERROR) is UNKNOWN


def test_a_wrong_rate_fails_even_when_the_other_rate_is_missing() -> None:
    verdict = judged(reject_rate_paper=Decimal("0.5"), partial_rate_paper=None)

    assert status_of(verdict, ReadinessItem.FILL_REJECT_PARTIAL_RATES) is FAIL


def test_a_predicted_rate_of_zero_allows_only_zero() -> None:
    zero = Decimal(0)
    item = ReadinessItem.FILL_REJECT_PARTIAL_RATES
    assert status_of(judged(reject_rate_backtest=zero, reject_rate_paper=zero), item) is PASS
    assert (
        status_of(judged(reject_rate_backtest=zero, reject_rate_paper=Decimal("0.0001")), item)
        is FAIL
    )


def test_slippage_uses_the_ratio_it_is_given() -> None:
    tighter = replace(THRESHOLDS, slip_ratio_max=Decimal("1.4999"))

    verdict = evaluate_readiness(AT_THRESHOLD, tighter)

    assert status_of(verdict, ReadinessItem.FILL_SLIPPAGE) is FAIL
    assert status_of(judged(paper_slippage_bps=Decimal(-1)), ReadinessItem.FILL_SLIPPAGE) is PASS


def test_weekends_are_whole_saturday_sunday_pairs() -> None:
    assert count_weekends(FOURTEEN_DAYS) == 2
    assert count_weekends((2, 3)) == 1
    assert count_weekends((2,)) == 0  # a Saturday alone
    assert count_weekends((3, 4)) == 0  # Sunday and Monday
    assert count_weekends((1, 2)) == 0  # Friday and Saturday
    assert count_weekends((3, 9)) == 0  # a Sunday and the NEXT Saturday
    assert count_weekends(()) == 0


def test_fourteen_days_need_two_whole_weekends_and_the_stress_days() -> None:
    item = ReadinessItem.FILL_OBSERVATION_DAYS
    # 14 days from Monday day 4: the weekends (9, 10) and (16, 17).
    assert status_of(judged(activity_day_indexes=tuple(range(4, 18))), item) is PASS
    # 14 days from Sunday day 3: only (9, 10) is whole; day 16 is a Saturday alone.
    one_weekend = tuple(range(3, 17))
    assert len(one_weekend) == 14
    assert status_of(judged(activity_day_indexes=one_weekend), item) is FAIL
    # 14 of the days 2..17 without Saturday 9 and Saturday 16: only (2, 3) is whole.
    no_second = tuple(day for day in range(2, 18) if day not in (9, 16))
    assert len(no_second) == 14
    assert status_of(judged(activity_day_indexes=no_second), item) is FAIL

    two_stress = replace(THRESHOLDS, min_stress_days=2)
    assert status_of(evaluate_readiness(AT_THRESHOLD, two_stress), item) is FAIL
    both = replace(AT_THRESHOLD, stress_day_indexes=(5, 6))
    assert status_of(evaluate_readiness(both, two_stress), item) is PASS


def test_maker_criteria_are_skipped_only_when_there_is_no_maker_strategy() -> None:
    item = ReadinessItem.FILL_MAKER_COVERAGE
    for orders in (None, 0, 49):
        verdict = judged(has_maker_strategy=False, maker_orders_with_base_and_stress=orders)
        (row,) = (row for row in verdict.items if row.item is item)
        assert (row.status, row.reason) == (PASS, ReadinessReason.NOT_REQUIRED)
        assert verdict.overall is PASS
    assert status_of(judged(maker_orders_with_base_and_stress=0), item) is FAIL
    assert status_of(judged(maker_orders_with_base_and_stress=None), item) is UNKNOWN
    assert status_of(judged(has_maker_strategy=None), item) is UNKNOWN


# --- thresholds are arguments -------------------------------------------------------------------


def test_thresholds_have_no_default_and_are_used_as_given() -> None:
    with pytest.raises(TypeError):
        ReadinessThresholds()  # type: ignore[call-arg]
    stricter: dict[str, tuple[Any, ReadinessItem]] = {
        "min_fills_per_bucket": (201, ReadinessItem.FILL_BUCKET_ERROR),
        "min_taker_fills": (201, ReadinessItem.FILL_TAKER_COVERAGE),
        "min_symbols": (21, ReadinessItem.FILL_TAKER_COVERAGE),
        "min_stress_days": (2, ReadinessItem.FILL_OBSERVATION_DAYS),
        "min_maker_orders": (51, ReadinessItem.FILL_MAKER_COVERAGE),
        "slip_ratio_max": (Decimal("1.49"), ReadinessItem.FILL_SLIPPAGE),
    }
    assert set(stricter) == {field.name for field in fields(ReadinessThresholds)}
    for name, (value, item) in stricter.items():
        verdict = evaluate_readiness(AT_THRESHOLD, replace(THRESHOLDS, **{name: value}))
        assert [row.item for row in verdict.items if row.status is not PASS] == [item], name


@pytest.mark.parametrize(
    "changes",
    [
        {"min_taker_fills": -1},
        {"min_stress_days": True},
        {"min_symbols": 20.0},
        {"min_maker_orders": None},
        {"slip_ratio_max": 1.5},
        {"slip_ratio_max": None},
        {"slip_ratio_max": Decimal(0)},
        {"slip_ratio_max": Decimal("NaN")},
    ],
)
def test_thresholds_are_validated(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=next(iter(changes))):
        replace(THRESHOLDS, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"fill_calibration": "UNCALIBRATED"},
        {"live_eligible_lineages": True},
        {"live_eligible_lineages": -1},
        {"portfolio_lcb95_r": 0.0},
        {"portfolio_lcb95_r": Decimal("Infinity")},
        {"max_drawdown_r": Decimal(-1)},
        {"drawdown_limit_r": Decimal(0)},
        {"recon_clean_now": "False"},
        {"taker_liquidity_terciles": 4},
        {"reject_rate_paper": Decimal("1.01")},
        {"partial_rate_backtest": Decimal("-0.01")},
        {"model_slippage_bps": Decimal(-1)},
        {"fill_buckets": [LOW]},
        {"fill_buckets": (LOW, LOW)},
        {"fill_buckets": ("LOW",)},
        {"activity_day_indexes": (3, 2)},
        {"activity_day_indexes": [2, 3]},
        {"stress_day_indexes": (40,)},
        {"has_maker_strategy": 1},
    ],
)
def test_facts_are_validated(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match=next(iter(changes))):
        replace(AT_THRESHOLD, **changes)


def test_the_kernel_takes_only_its_own_records() -> None:
    with pytest.raises(TypeError):
        evaluate_readiness(AT_THRESHOLD, None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        evaluate_readiness(None, THRESHOLDS)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="bucket_id"):
        FillBucket("", 200, Decimal(1), Decimal(5))
    with pytest.raises(ValueError, match="modelled_cost_bps"):
        FillBucket("LOW", 200, Decimal(1), Decimal(-5))


# --- the calibration label ----------------------------------------------------------------------


def test_the_readiness_label_enum_is_the_fill_calibration_enum_not_a_copy() -> None:
    assert FillCalibrationLabel is CalibrationLabel
    for label in CalibrationLabel:
        verdict = judged(fill_calibration=label)  # the calibration kernel's own member
        assert verdict.fill_calibration is label


@pytest.mark.parametrize(
    ("calibration", "label"),
    [
        (FillCalibrationLabel.UNCALIBRATED, "fills not yet calibrated against real orders"),
        (FillCalibrationLabel.CALIBRATED_PRELIVE, "fills not yet calibrated against real orders"),
        (FillCalibrationLabel.CALIBRATED_LIVE, None),
    ],
)
def test_the_label_is_carried_until_fills_are_calibrated_live(
    calibration: FillCalibrationLabel, label: str | None
) -> None:
    verdict = judged(fill_calibration=calibration)

    assert verdict.label == label
    assert verdict.fill_calibration is calibration
    assert verdict.overall is PASS  # the label is carried; it is not a twelfth item
    assert UNCALIBRATED_FILLS_LABEL == "fills not yet calibrated against real orders"


# --- the result: a label, no screen line, no unlock ---------------------------------------------


def test_the_result_has_no_screen_line_no_unlock_and_no_money_field() -> None:
    assert [field.name for field in fields(ReadinessVerdict)] == [
        "items", "overall", "paper_days", "fill_calibration", "label",
    ]  # fmt: skip
    assert [field.name for field in fields(ReadinessItemResult)] == ["item", "status", "reason"]
    assert [name for name in dir(ReadinessVerdict) if not name.startswith("__")] == sorted(
        field.name for field in fields(ReadinessVerdict)
    )
    banned = ("usd", "usdt", "equity", "pct", "percent", "notional", "balance")
    for record in (ReadinessVerdict, ReadinessItemResult, ReadinessFacts, FillBucket):
        for field in fields(record):
            assert not any(word in field.name.split("_") for word in banned), field.name
    verdict = evaluate_readiness(AT_THRESHOLD, THRESHOLDS)
    with pytest.raises(FrozenInstanceError):
        verdict.overall = FAIL  # type: ignore[misc]
    with pytest.raises((AttributeError, TypeError)):
        verdict.screen_line = "x"  # type: ignore[attr-defined]


def test_a_verdict_cannot_claim_more_than_its_items_give() -> None:
    passing = evaluate_readiness(AT_THRESHOLD, THRESHOLDS)
    failing = judged(live_eligible_lineages=0)

    with pytest.raises(ValueError, match="overall verdict"):
        replace(failing, overall=PASS)
    with pytest.raises(ValueError, match="every readiness item"):
        replace(passing, items=passing.items[1:])
    with pytest.raises(ValueError, match="every readiness item"):
        replace(passing, items=passing.items[::-1])
    with pytest.raises(ValueError, match="every readiness item"):
        replace(passing, items=())
    forged = ReadinessItemResult(ReadinessItem.LINEAGE_LIVE_ELIGIBLE, PASS, NOT_MEASURED)
    with pytest.raises(ValueError, match="reason"):
        replace(failing, items=(forged, *failing.items[1:]), overall=PASS)
    with pytest.raises(ValueError, match="label"):
        replace(passing, label=None)
    with pytest.raises(ValueError, match="label"):
        replace(passing, fill_calibration=FillCalibrationLabel.CALIBRATED_LIVE)
