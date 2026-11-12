"""BT19a: the L0 fill-calibration kernel (buckets, signed residual, haircut, guarded lowering,
labels, ahead factor, maker rule, markouts). Every control runs its subject on a concrete input;
the mutants that turn each RED are listed in the commit that added this file."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal

import pytest

from trader_domain import fill_calibration as fc
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import Side
from trader_domain.fill_calibration import (
    CalibBucket,
    CalibrationLabel,
    CalibRefusal,
    CalibSample,
    CalibThresholds,
    CostAction,
    CostChange,
    FillCalibrationError,
    LoweringEvidence,
    MakerModelVerdict,
    OrderKind,
    SizeShare,
    Tercile,
)

D = Decimal
LIMITS = CalibThresholds(
    min_fills=30, lower_min_fills=200, lower_max_step=D("0.10"), lower_period_days=7
)
WEEK_MS = 7 * 86_400_000
T0 = 1_800_000_000_000
BUCKET = CalibBucket(
    ContractFamily.CRYPTO_PERPETUAL,
    Tercile.HIGH,
    OrderKind.TAKER,
    SizeShare.UNDER_1_PCT,
    Tercile.LOW,
)


def refused(reason: CalibRefusal) -> pytest.RaisesExc[FillCalibrationError]:
    return pytest.raises(FillCalibrationError, match=rf"^{reason.value}: ")


def evidence(
    n_fills: int = 200,
    cs_upper: str = "4.9",
    model: str = "5",
    now_ms: int = T0 + WEEK_MS,
    last_ms: int | None = T0,
) -> LoweringEvidence:
    return LoweringEvidence(n_fills, D(cs_upper), D(model), now_ms, last_ms)


# --- closed vocabularies ---------------------------------------------------------------------


def test_vocabularies_are_closed_and_exact() -> None:
    assert [m.value for m in OrderKind] == ["TAKER", "MAKER", "STOP_TRIGGER", "TAKE_PROFIT"]
    assert [m.value for m in SizeShare] == ["UNDER_1_PCT", "FROM_1_TO_5_PCT", "FROM_5_TO_10_PCT"]
    assert [m.value for m in Tercile] == ["LOW", "MID", "HIGH"]
    assert [m.value for m in CalibrationLabel] == [
        "UNCALIBRATED",
        "CALIBRATED_PRELIVE",
        "CALIBRATED_LIVE",
    ]
    assert fc.MARKOUT_HORIZONS_S == (1, 10, 60, 300)
    assert (
        D("0.01"),
        D("0.05"),
        D("0.10"),
    ) == (fc.SIZE_SHARE_LOW, fc.SIZE_SHARE_MID, fc.SIZE_SHARE_LIMIT)


# --- thresholds ------------------------------------------------------------------------------


def test_thresholds_have_no_defaults_and_are_frozen() -> None:
    with pytest.raises(TypeError):
        CalibThresholds()  # type: ignore[call-arg]
    with pytest.raises(FrozenInstanceError):
        LIMITS.min_fills = 1  # type: ignore[misc]
    assert LIMITS.lower_period_ms == WEEK_MS


@pytest.mark.parametrize(
    "change",
    [
        {"min_fills": 0},
        {"min_fills": True},
        {"min_fills": 30.0},
        {"lower_min_fills": 0},
        {"lower_min_fills": 29},
        {"lower_max_step": D(0)},
        {"lower_max_step": D(1)},
        {"lower_max_step": D("-0.1")},
        {"lower_max_step": 0.1},
        {"lower_max_step": D("NaN")},
        {"lower_period_days": 0},
        {"lower_period_days": 2**62},
    ],
)
def test_thresholds_refuse_a_value_outside_its_domain(change: dict[str, object]) -> None:
    fields = {
        "min_fills": 30,
        "lower_min_fills": 200,
        "lower_max_step": D("0.10"),
        "lower_period_days": 7,
    } | change
    with refused(CalibRefusal.BAD_INPUT):
        CalibThresholds(**fields)  # type: ignore[arg-type]


def test_a_tampered_thresholds_record_is_refused_at_use() -> None:
    tampered = CalibThresholds(30, 200, D("0.10"), 7)
    object.__setattr__(tampered, "lower_min_fills", 1)
    with refused(CalibRefusal.BAD_INPUT):
        fc.haircut_bps(30, D(1), tampered)
    with refused(CalibRefusal.BAD_INPUT):
        fc.haircut_bps(30, D(1), (30, 200, D("0.10"), 7))  # type: ignore[arg-type]


# --- size share ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("size", "depth", "expected"),
    [
        ("0.0099999999", "1", SizeShare.UNDER_1_PCT),
        ("0.01", "1", SizeShare.FROM_1_TO_5_PCT),
        ("0.0100000001", "1", SizeShare.FROM_1_TO_5_PCT),
        ("0.0499999999", "1", SizeShare.FROM_1_TO_5_PCT),
        ("0.05", "1", SizeShare.FROM_5_TO_10_PCT),
        ("0.0500000001", "1", SizeShare.FROM_5_TO_10_PCT),
        ("0.10", "1", SizeShare.FROM_5_TO_10_PCT),
        ("3", "300", SizeShare.FROM_1_TO_5_PCT),
        ("2.99", "300", SizeShare.UNDER_1_PCT),
        ("15", "300", SizeShare.FROM_5_TO_10_PCT),
        ("30", "300", SizeShare.FROM_5_TO_10_PCT),
        # a depth that has no finite decimal third: the comparison still needs no quotient
        ("1", "33.333333333333333333333333333", SizeShare.FROM_1_TO_5_PCT),
    ],
)
def test_size_share_boundaries_are_exact(size: str, depth: str, expected: SizeShare) -> None:
    assert fc.classify_size_share(D(size), D(depth)) is expected


@pytest.mark.parametrize(("size", "depth"), [("0.1000000001", "1"), ("30.01", "300"), ("5", "1")])
def test_a_share_above_ten_percent_is_refused_never_bucketed(size: str, depth: str) -> None:
    with refused(CalibRefusal.SIZE_SHARE_ABOVE_LIMIT):
        fc.classify_size_share(D(size), D(depth))


def test_size_share_refuses_no_depth_and_bad_numbers() -> None:
    with refused(CalibRefusal.NO_DEPTH):
        fc.classify_size_share(D(1), D(0))
    for size, depth in (
        (D(0), D(1)),
        (D(-1), D(1)),
        (D(1), D(-1)),
        (1, D(1)),
        (D(1), 1.0),
        (D("Infinity"), D(1)),
        (D(1), D("NaN")),
        (D("1E31"), D(1)),
        (D("1." + "1" * 40), D(1)),
    ):
        with refused(CalibRefusal.BAD_INPUT):
            fc.classify_size_share(size, depth)  # type: ignore[arg-type]


# --- bucket ----------------------------------------------------------------------------------


def test_bucket_key_is_canonical_and_covers_every_field() -> None:
    assert BUCKET.canonical() == (
        b'{"family":"CRYPTO_PERPETUAL","liquidity":"HIGH","order_kind":"TAKER",'
        b'"size_share":"UNDER_1_PCT","v":1,"volatility":"LOW"}'
    )
    assert BUCKET.key == canonical_sha256(
        {
            "family": "CRYPTO_PERPETUAL",
            "liquidity": "HIGH",
            "order_kind": "TAKER",
            "size_share": "UNDER_1_PCT",
            "v": 1,
            "volatility": "LOW",
        }
    )
    others = [
        replace(BUCKET, family=ContractFamily.COIN_M_PERPETUAL),
        replace(BUCKET, liquidity=Tercile.MID),
        replace(BUCKET, order_kind=OrderKind.MAKER),
        replace(BUCKET, size_share=SizeShare.FROM_1_TO_5_PCT),
        replace(BUCKET, volatility=Tercile.MID),
        # liquidity and volatility are not interchangeable
        replace(BUCKET, liquidity=Tercile.LOW, volatility=Tercile.HIGH),
    ]
    keys = {BUCKET.key} | {other.key for other in others}
    assert len(keys) == 7
    assert replace(BUCKET).key == BUCKET.key


@pytest.mark.parametrize(
    "change",
    [
        {"family": ContractFamily.UNKNOWN},
        {"family": "CRYPTO_PERPETUAL"},
        {"liquidity": "HIGH"},
        {"volatility": None},
        {"order_kind": "TAKER"},
        {"size_share": "UNDER_1_PCT"},
        {"size_share": Tercile.LOW},
    ],
)
def test_bucket_refuses_a_field_that_is_not_the_closed_member(change: dict[str, object]) -> None:
    with refused(CalibRefusal.BAD_INPUT):
        replace(BUCKET, **change)  # type: ignore[arg-type]


def test_a_tampered_bucket_has_no_key() -> None:
    tampered = replace(BUCKET)
    object.__setattr__(tampered, "family", ContractFamily.UNKNOWN)
    with refused(CalibRefusal.BAD_INPUT):
        _ = tampered.key
    with refused(CalibRefusal.BAD_INPUT):
        tampered.canonical()


# --- signed residual -------------------------------------------------------------------------


def test_residual_is_signed_reference_minus_model() -> None:
    assert fc.signed_residual_bps(D("7.5"), D("5")) == D("2.5")
    assert fc.signed_residual_bps(D("5"), D("7.5")) == D("-2.5")
    assert fc.signed_residual_bps(D("5"), D("5")) == 0
    assert fc.signed_residual_bps(D("-1"), D("2")) == D("-3")
    # exact, far beyond the default 28-digit context
    assert str(fc.signed_residual_bps(D("1E30"), D("1E-30"))) == "9" * 30 + "." + "9" * 30
    with refused(CalibRefusal.BAD_INPUT):
        fc.signed_residual_bps(5, D(1))  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        fc.signed_residual_bps(D(1), D("Infinity"))


def test_a_model_that_is_too_expensive_never_makes_a_haircut() -> None:
    """M13-07 end to end: e = -2.5 with its bound below zero gives a haircut of zero."""
    sample = CalibSample(BUCKET, 3, D("5"), D("7.5"))
    e = fc.admit_sample(BUCKET, 3, sample)
    assert e == D("-2.5")
    assert e == sample.e_bps
    # a caller whose 30 fills all have this residual hands in a bound just above it
    assert fc.haircut_bps(30, e + D("0.4"), LIMITS) == 0


# --- samples and versions --------------------------------------------------------------------


def test_samples_of_another_version_or_bucket_are_never_pooled() -> None:
    sample = CalibSample(BUCKET, 3, D("9"), D("5"))
    assert fc.admit_sample(BUCKET, 3, sample) == D("4")
    with refused(CalibRefusal.VERSION_MISMATCH):
        fc.admit_sample(BUCKET, 4, sample)
    with refused(CalibRefusal.VERSION_MISMATCH):
        fc.admit_sample(BUCKET, 2, sample)
    with refused(CalibRefusal.BUCKET_MISMATCH):
        fc.admit_sample(replace(BUCKET, order_kind=OrderKind.MAKER), 3, sample)
    with refused(CalibRefusal.BAD_INPUT):
        fc.admit_sample(BUCKET, 3, (BUCKET, 3, D("9"), D("5")))  # type: ignore[arg-type]
    for bad in (0, True, "3"):
        with refused(CalibRefusal.BAD_INPUT):
            CalibSample(BUCKET, bad, D("9"), D("5"))  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        CalibSample(BUCKET, 3, 9, D("5"))  # type: ignore[arg-type]


# --- haircut ---------------------------------------------------------------------------------


def test_haircut_starts_at_min_fills_and_is_never_negative() -> None:
    assert fc.haircut_bps(0, None, LIMITS) is None
    assert fc.haircut_bps(29, None, LIMITS) is None
    assert fc.haircut_bps(29, D("12"), LIMITS) is None
    assert fc.haircut_bps(30, D("12"), LIMITS) == D("12")
    assert fc.haircut_bps(31, D("0.0001"), LIMITS) == D("0.0001")
    assert fc.haircut_bps(30, D("-3"), LIMITS) == 0
    assert fc.haircut_bps(10_000, D("-0.0001"), LIMITS) == 0
    assert fc.haircut_bps(30, D(0), LIMITS) == 0
    other = CalibThresholds(5, 200, D("0.10"), 7)
    assert fc.haircut_bps(5, D("2"), other) == D("2")
    assert fc.haircut_bps(4, D("2"), other) is None


def test_haircut_refuses_a_missing_bound_and_bad_inputs() -> None:
    with refused(CalibRefusal.UCB_MISSING):
        fc.haircut_bps(30, None, LIMITS)
    for fills, bound in ((-1, D(1)), (True, D(1)), (30.0, D(1)), (30, 1.5), (30, D("NaN"))):
        with refused(CalibRefusal.BAD_INPUT):
            fc.haircut_bps(fills, bound, LIMITS)  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        fc.haircut_bps(3, D("sNaN"), LIMITS)


# --- raising and lowering --------------------------------------------------------------------


def test_a_raise_applies_at_once_without_evidence() -> None:
    assert fc.decide_cost_change(D("5"), D("50"), None, LIMITS) == CostChange(
        CostAction.RAISED, D("50"), None
    )
    # even with evidence that would refuse every lowering
    bad = evidence(n_fills=0, cs_upper="9", now_ms=T0, last_ms=T0)
    assert fc.decide_cost_change(D("5"), D("5.0001"), bad, LIMITS).action is CostAction.RAISED
    assert fc.decide_cost_change(D("5"), D("5.0"), None, LIMITS) == CostChange(
        CostAction.UNCHANGED, D("5"), None
    )
    assert fc.decide_cost_change(D(0), D(0), None, LIMITS).action is CostAction.UNCHANGED


def test_a_lowering_is_allowed_only_when_every_rule_holds() -> None:
    assert fc.decide_cost_change(D("5"), D("4.5"), evidence(), LIMITS) == CostChange(
        CostAction.LOWERED, D("4.5"), None
    )
    # the first lowering of a bucket has no earlier one to wait for
    first = evidence(last_ms=None, now_ms=0)
    assert fc.decide_cost_change(D("5"), D("4.5"), first, LIMITS).action is CostAction.LOWERED


@pytest.mark.parametrize(
    ("proposed", "change", "reason"),
    [
        ("4.5", {"n_fills": 199}, CalibRefusal.TOO_FEW_FILLS),
        ("4.5", {"n_fills": 0}, CalibRefusal.TOO_FEW_FILLS),
        ("4.5", {"cs_upper": "5"}, CalibRefusal.BOUND_NOT_BELOW_MODEL),
        ("4.5", {"cs_upper": "5.1"}, CalibRefusal.BOUND_NOT_BELOW_MODEL),
        ("4.4999", {}, CalibRefusal.STEP_TOO_LARGE),
        ("0", {}, CalibRefusal.STEP_TOO_LARGE),
        ("4.5", {"now_ms": T0 + WEEK_MS - 1}, CalibRefusal.INSIDE_PERIOD),
        ("4.5", {"now_ms": T0}, CalibRefusal.INSIDE_PERIOD),
        ("4.5", {"now_ms": T0 - 1}, CalibRefusal.CLOCK_REGRESSED),
    ],
)
def test_a_lowering_that_breaks_one_rule_is_refused_and_keeps_the_value(
    proposed: str, change: dict[str, object], reason: CalibRefusal
) -> None:
    result = fc.decide_cost_change(D("5"), D(proposed), evidence(**change), LIMITS)  # type: ignore[arg-type]
    assert result == CostChange(CostAction.REFUSED, D("5"), reason)


def test_lowering_edges_are_inclusive_where_the_plan_says_so() -> None:
    # exactly 200 fills, exactly a 10% step, exactly 7 days: allowed
    edge = evidence(n_fills=200, now_ms=T0 + WEEK_MS)
    assert fc.decide_cost_change(D("5"), D("4.5"), edge, LIMITS).action is CostAction.LOWERED
    # the step is a fraction of the CURRENT value, not of the proposed one or an absolute number
    assert fc.decide_cost_change(D("100"), D("90"), edge, LIMITS).action is CostAction.LOWERED
    assert fc.decide_cost_change(D("100"), D("89.99"), edge, LIMITS).refusal is (
        CalibRefusal.STEP_TOO_LARGE
    )
    assert fc.decide_cost_change(D("0.2"), D("0.1"), edge, LIMITS).refusal is (
        CalibRefusal.STEP_TOO_LARGE
    )
    # other thresholds move the edges with them
    loose = CalibThresholds(30, 50, D("0.5"), 1)
    day = evidence(n_fills=50, now_ms=T0 + 86_400_000)
    assert fc.decide_cost_change(D("5"), D("2.5"), day, loose).action is CostAction.LOWERED
    assert fc.decide_cost_change(D("5"), D("2.5"), evidence(n_fills=49), loose).refusal is (
        CalibRefusal.TOO_FEW_FILLS
    )


def test_a_lowering_without_evidence_or_with_bad_numbers_is_bad_input() -> None:
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(D("5"), D("4.5"), None, LIMITS)
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(D("5"), D("-1"), evidence(), LIMITS)
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(D("-5"), D("1"), None, LIMITS)
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(5, D("1"), None, LIMITS)  # type: ignore[arg-type]
    for fields in (
        (True, D(1), D(2), 0, None),
        (200, 1, D(2), 0, None),
        (200, D(1), D("NaN"), 0, None),
        (200, D(1), D(2), -1, None),
        (200, D(1), D(2), 0, -1),
        (200, D(1), D(2), 2**63, None),
    ):
        with refused(CalibRefusal.BAD_INPUT):
            LoweringEvidence(*fields)


# --- labels ----------------------------------------------------------------------------------

UNCAL = CalibrationLabel.UNCALIBRATED
PRELIVE = CalibrationLabel.CALIBRATED_PRELIVE
LIVE = CalibrationLabel.CALIBRATED_LIVE


def label(
    current: CalibrationLabel,
    requested: CalibrationLabel,
    *,
    versions: tuple[int, int] = (1, 1),
    n_fills: int = 30,
    live: bool = True,
) -> CalibrationLabel:
    return fc.next_label(
        current,
        requested,
        current_version=versions[0],
        requested_version=versions[1],
        n_fills=n_fills,
        live=live,
        thresholds=LIMITS,
    )


def test_label_moves_one_step_up_or_stays() -> None:
    assert label(UNCAL, PRELIVE) is PRELIVE
    assert label(PRELIVE, LIVE) is LIVE
    assert label(UNCAL, PRELIVE, live=False) is PRELIVE
    for same in CalibrationLabel:
        assert label(same, same, n_fills=0, live=False) is same


@pytest.mark.parametrize(
    ("current", "requested", "kwargs", "reason"),
    [
        (UNCAL, LIVE, {}, CalibRefusal.LABEL_SKIPPED),
        (PRELIVE, UNCAL, {}, CalibRefusal.LABEL_DOWNGRADE),
        (LIVE, PRELIVE, {}, CalibRefusal.LABEL_DOWNGRADE),
        (LIVE, UNCAL, {}, CalibRefusal.LABEL_DOWNGRADE),
        (UNCAL, PRELIVE, {"n_fills": 29}, CalibRefusal.TOO_FEW_FILLS),
        (PRELIVE, LIVE, {"n_fills": 29}, CalibRefusal.TOO_FEW_FILLS),
        (PRELIVE, LIVE, {"live": False}, CalibRefusal.LABEL_NOT_LIVE),
        (LIVE, UNCAL, {"versions": (2, 1)}, CalibRefusal.VERSION_REGRESSED),
        (LIVE, LIVE, {"versions": (1, 2)}, CalibRefusal.VERSION_BUMP_WITHOUT_RESET),
        (UNCAL, PRELIVE, {"versions": (1, 2)}, CalibRefusal.VERSION_BUMP_WITHOUT_RESET),
        (PRELIVE, PRELIVE, {"versions": (1, 2)}, CalibRefusal.VERSION_BUMP_WITHOUT_RESET),
    ],
)
def test_label_refuses_a_skip_a_downgrade_and_a_carried_version(
    current: CalibrationLabel,
    requested: CalibrationLabel,
    kwargs: dict[str, object],
    reason: CalibRefusal,
) -> None:
    with refused(reason):
        label(current, requested, **kwargs)  # type: ignore[arg-type]


def test_a_version_bump_is_the_only_way_down_and_resets_to_uncalibrated() -> None:
    for current in CalibrationLabel:
        assert label(current, UNCAL, versions=(1, 2), n_fills=0, live=False) is UNCAL
        assert label(current, UNCAL, versions=(4, 9)) is UNCAL


def test_label_refuses_inputs_that_are_not_exact() -> None:
    with refused(CalibRefusal.BAD_INPUT):
        label("UNCALIBRATED", PRELIVE)  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        label(UNCAL, PRELIVE, versions=(0, 1))
    with refused(CalibRefusal.BAD_INPUT):
        label(UNCAL, PRELIVE, n_fills=-1)
    with refused(CalibRefusal.BAD_INPUT):
        label(PRELIVE, LIVE, live=1)  # type: ignore[arg-type]


# --- queue ahead factor ----------------------------------------------------------------------


def test_ahead_factor_only_rises_before_live() -> None:
    assert fc.decide_ahead_factor(D("1"), D("1.5"), live=False) == D("1.5")
    assert fc.decide_ahead_factor(D("1"), D("1"), live=False) == D("1")
    with refused(CalibRefusal.AHEAD_FACTOR_LOWERED_BEFORE_LIVE):
        fc.decide_ahead_factor(D("1"), D("0.9999"), live=False)
    # after GO LIVE this rule does not bind
    assert fc.decide_ahead_factor(D("1"), D("0.5"), live=True) == D("0.5")
    assert fc.decide_ahead_factor(D("1"), D("2"), live=True) == D("2")
    for current, proposed, live in (
        (D(0), D(1), False),
        (D(1), D(0), True),
        (D(1), D(-1), True),
        (1, D(1), False),
        (D(1), D(2), 0),
    ):
        with refused(CalibRefusal.BAD_INPUT):
            fc.decide_ahead_factor(current, proposed, live=live)  # type: ignore[arg-type]


# --- maker rule ------------------------------------------------------------------------------


def test_maker_fill_rate_below_stress_breaks_the_model_and_zeroes_maker_m_exec() -> None:
    broken = fc.maker_model_verdict(D("0.29"), D("0.30"))
    held = fc.maker_model_verdict(D("0.30"), D("0.30"))
    assert broken is MakerModelVerdict.MODEL_BROKEN
    assert held is MakerModelVerdict.MODEL_OK
    assert fc.maker_model_verdict(D("0.9"), D("0.3")) is MakerModelVerdict.MODEL_OK
    assert fc.maker_model_verdict(D(0), D(0)) is MakerModelVerdict.MODEL_OK
    assert fc.effective_m_exec(OrderKind.MAKER, broken, D("0.8")) == 0
    assert fc.effective_m_exec(OrderKind.MAKER, held, D("0.8")) == D("0.8")
    for kind in (OrderKind.TAKER, OrderKind.STOP_TRIGGER, OrderKind.TAKE_PROFIT):
        assert fc.effective_m_exec(kind, broken, D("0.8")) == D("0.8")
    for observed, predicted in ((D("1.01"), D(1)), (D("-0.1"), D(1)), (D(1), D(2)), (0.5, D(1))):
        with refused(CalibRefusal.BAD_INPUT):
            fc.maker_model_verdict(observed, predicted)  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        fc.effective_m_exec(OrderKind.MAKER, broken, D("-1"))
    with refused(CalibRefusal.BAD_INPUT):
        fc.effective_m_exec("MAKER", broken, D(1))  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        fc.effective_m_exec(OrderKind.MAKER, "MODEL_BROKEN", D(1))  # type: ignore[arg-type]


# --- markouts --------------------------------------------------------------------------------


def test_markout_times_follow_the_four_horizons() -> None:
    assert fc.markout_times_ms(T0) == (T0 + 1_000, T0 + 10_000, T0 + 60_000, T0 + 300_000)
    with refused(CalibRefusal.BAD_INPUT):
        fc.markout_times_ms(2**63 - 1)
    with refused(CalibRefusal.BAD_INPUT):
        fc.markout_times_ms(-1)


def test_markout_is_signed_by_side() -> None:
    assert fc.signed_markout_bps(Side.BUY, D("100"), D("101")) == D("100")
    assert fc.signed_markout_bps(Side.BUY, D("100"), D("99")) == D("-100")
    assert fc.signed_markout_bps(Side.SELL, D("100"), D("101")) == D("-100")
    assert fc.signed_markout_bps(Side.SELL, D("100"), D("99")) == D("100")
    assert fc.signed_markout_bps(Side.BUY, D("100"), D("100")) == 0
    # relative to the FILL price, cut half even at 1E-8 bps
    assert fc.signed_markout_bps(Side.BUY, D("3"), D("4")) == D("3333.33333333")
    assert fc.signed_markout_bps(Side.SELL, D("3"), D("5")) == D("-6666.66666667")
    assert fc.signed_markout_bps(Side.BUY, D("4"), D("3")) == D("-2500")
    assert fc.signed_markout_bps(Side.BUY, D("1"), D("1.000000000005")) == D("0.00000005")
    assert fc.signed_markout_bps(Side.BUY, D("1"), D("1.000000000015")) == D("0.00000015")
    assert fc.signed_markout_bps(Side.BUY, D("1"), D("1.0000000000025")) == D("0.00000002")
    for side, fill, later in (
        (Side.UNKNOWN, D(1), D(1)),
        ("BUY", D(1), D(1)),
        (Side.BUY, D(0), D(1)),
        (Side.BUY, D(1), D(0)),
        (Side.BUY, 1, D(1)),
    ):
        with refused(CalibRefusal.BAD_INPUT):
            fc.signed_markout_bps(side, fill, later)  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        fc.signed_markout_bps(Side.BUY, D("1E-30"), D("1E30"))
