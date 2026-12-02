"""BT19a: the L0 fill-calibration kernel (buckets, signed residual, haircut, guarded lowering,
labels, ahead factor, maker rule, markouts). Every control runs its subject on a concrete input;
the mutants that turn each RED are listed in the commit that added this file.

The r4d guards (the r1b review) carry their mutants in this file: the step to CALIBRATED_LIVE
counts only LIVE real-fill reference fills and the step to CALIBRATED_PRELIVE only pre-live
book-walk fills; a lowering is read against the model IN FORCE and never goes below the evidence
bound. Round 4 (P12 AMENDMENT 1): UNCALIBRATED -> CALIBRATED_LIVE is granted on the live rule
alone (GO LIVE and ``min_fills`` live real-fill reference fills) and is a skip otherwise. Each
control runs against the real kernel AND against a mutant recompiled from the real source with one
expression replaced, which must turn it RED while its sibling controls hold.

r5a (the r4d reviews): lowering evidence is bound to the ``cost_model_version`` in force
(``VERSION_MISMATCH``, the v1 -> v2 -> v3 case), with its own mutant. Every mutant target is
compared in the exact form ``ast.unparse`` writes and must name exactly one node: the r4d GO LIVE
target was spelt ``to_live and not live``, which unparses as ``to_live and (not live)``, so it
matched nothing and its mutant test could never pass. A census test now pins every target."""

import ast
import inspect
import types
from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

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
    ReferenceFills,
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


VERSION = 3
"""The cost-model version in force in the lowering tests: v3 of the review case (v1 at 5 bps,
raised to 5.5 bps as v2, lowered to 5 bps as v3), with a neighbour on each side."""


def evidence(
    n_fills: int = 200,
    cs_upper: str = "4.5",
    model: str = "5",
    now_ms: int = T0 + WEEK_MS,
    last_ms: int | None = T0,
    version: int = VERSION,
) -> LoweringEvidence:
    """Evidence that allows the lowering of 5 bps (in force at ``VERSION``) to 4.5 bps: 200
    fills, a bound of 4.5 bps below the model of 5 bps in force, formed under the version in
    force, 7 days after the last lowering."""
    return LoweringEvidence(
        n_fills=n_fills,
        cs_upper_bound_bps=D(cs_upper),
        model_bps=D(model),
        cost_model_version=version,
        now_ms=now_ms,
        last_lowering_ms=last_ms,
    )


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
    assert fc.decide_cost_change(
        D("5"), D("50"), None, LIMITS, current_version=VERSION
    ) == CostChange(CostAction.RAISED, D("50"), None)
    # even with evidence that would refuse every lowering (another version included)
    bad = evidence(n_fills=0, cs_upper="9", now_ms=T0, last_ms=T0, version=1)
    raised = fc.decide_cost_change(D("5"), D("5.0001"), bad, LIMITS, current_version=VERSION)
    assert raised.action is CostAction.RAISED
    assert fc.decide_cost_change(
        D("5"), D("5.0"), None, LIMITS, current_version=VERSION
    ) == CostChange(CostAction.UNCHANGED, D("5"), None)
    unchanged = fc.decide_cost_change(D(0), D(0), None, LIMITS, current_version=VERSION)
    assert unchanged.action is CostAction.UNCHANGED


def test_a_lowering_is_allowed_only_when_every_rule_holds() -> None:
    assert fc.decide_cost_change(
        D("5"), D("4.5"), evidence(), LIMITS, current_version=VERSION
    ) == CostChange(CostAction.LOWERED, D("4.5"), None)
    # the first lowering of a bucket has no earlier one to wait for
    first = evidence(last_ms=None, now_ms=0)
    lowered = fc.decide_cost_change(D("5"), D("4.5"), first, LIMITS, current_version=VERSION)
    assert lowered.action is CostAction.LOWERED


@pytest.mark.parametrize(
    ("proposed", "change", "reason"),
    [
        ("4.5", {"n_fills": 199}, CalibRefusal.TOO_FEW_FILLS),
        ("4.5", {"n_fills": 0}, CalibRefusal.TOO_FEW_FILLS),
        ("4.5", {"version": VERSION - 1}, CalibRefusal.VERSION_MISMATCH),
        ("4.5", {"version": VERSION + 1}, CalibRefusal.VERSION_MISMATCH),
        ("4.5", {"version": 1}, CalibRefusal.VERSION_MISMATCH),
        # the rule order: the fill count before the version, the version before the value
        ("4.5", {"n_fills": 199, "version": 1}, CalibRefusal.TOO_FEW_FILLS),
        ("4.5", {"version": 1, "model": "100"}, CalibRefusal.VERSION_MISMATCH),
        ("4.5", {"model": "100"}, CalibRefusal.MODEL_NOT_IN_FORCE),
        ("4.5", {"model": "4.9"}, CalibRefusal.MODEL_NOT_IN_FORCE),
        ("4.5", {"model": "5.0000001"}, CalibRefusal.MODEL_NOT_IN_FORCE),
        ("4.5", {"cs_upper": "5"}, CalibRefusal.BOUND_NOT_BELOW_MODEL),
        ("4.5", {"cs_upper": "5.1"}, CalibRefusal.BOUND_NOT_BELOW_MODEL),
        ("4.5", {"cs_upper": "4.6"}, CalibRefusal.PROPOSED_BELOW_BOUND),
        ("4.5", {"cs_upper": "4.5000001"}, CalibRefusal.PROPOSED_BELOW_BOUND),
        ("4.4999", {"cs_upper": "4"}, CalibRefusal.STEP_TOO_LARGE),
        ("0", {"cs_upper": "0"}, CalibRefusal.STEP_TOO_LARGE),
        ("4.5", {"now_ms": T0 + WEEK_MS - 1}, CalibRefusal.INSIDE_PERIOD),
        ("4.5", {"now_ms": T0}, CalibRefusal.INSIDE_PERIOD),
        ("4.5", {"now_ms": T0 - 1}, CalibRefusal.CLOCK_REGRESSED),
    ],
)
def test_a_lowering_that_breaks_one_rule_is_refused_and_keeps_the_value(
    proposed: str, change: dict[str, object], reason: CalibRefusal
) -> None:
    given = evidence(**change)  # type: ignore[arg-type]
    result = fc.decide_cost_change(D("5"), D(proposed), given, LIMITS, current_version=VERSION)
    assert result == CostChange(CostAction.REFUSED, D("5"), reason)


def test_lowering_edges_are_inclusive_where_the_plan_says_so() -> None:
    def change(
        current: str, proposed: str, given: LoweringEvidence, limits: CalibThresholds
    ) -> CostChange:
        return fc.decide_cost_change(
            D(current), D(proposed), given, limits, current_version=VERSION
        )

    # exactly 200 fills, exactly a 10% step, exactly 7 days, exactly at the bound: allowed
    edge = evidence(n_fills=200, now_ms=T0 + WEEK_MS)
    assert change("5", "4.5", edge, LIMITS).action is CostAction.LOWERED
    # the step is a fraction of the CURRENT value, not of the proposed one or an absolute number
    hundred = evidence(model="100", cs_upper="80")
    assert change("100", "90", hundred, LIMITS).action is CostAction.LOWERED
    assert change("100", "89.99", hundred, LIMITS).refusal is CalibRefusal.STEP_TOO_LARGE
    tenth = evidence(model="0.2", cs_upper="0.1")
    assert change("0.2", "0.1", tenth, LIMITS).refusal is CalibRefusal.STEP_TOO_LARGE
    # other thresholds move the edges with them
    loose = CalibThresholds(30, 50, D("0.5"), 1)
    day = evidence(n_fills=50, cs_upper="2.5", now_ms=T0 + 86_400_000)
    assert change("5", "2.5", day, loose).action is CostAction.LOWERED
    assert change("5", "2.5", evidence(n_fills=49), loose).refusal is CalibRefusal.TOO_FEW_FILLS


def test_the_model_in_force_is_compared_by_value() -> None:
    # 5.00 is the model of 5 bps in force, spelled with another exponent.
    same = evidence(model="5.00")
    lowered = fc.decide_cost_change(D("5"), D("4.5"), same, LIMITS, current_version=VERSION)
    assert lowered.action is CostAction.LOWERED


def test_the_r1b_case_is_refused() -> None:
    """The r1b review case: 5 bps in force, evidence formed against a model of 100 bps with a
    bound of 50 bps. Before r4d it lowered to 4.5 bps; now the model is not the one in force."""
    case = evidence(model="100", cs_upper="50")
    assert fc.decide_cost_change(
        D("5"), D("4.5"), case, LIMITS, current_version=VERSION
    ) == CostChange(CostAction.REFUSED, D("5"), CalibRefusal.MODEL_NOT_IN_FORCE)


def test_evidence_of_another_version_with_the_value_in_force_is_refused() -> None:
    """The r4d review case (MINOR 2): v1 at 5 bps, raised to 5.5 bps (v2), lowered to 5 bps
    (v3). The evidence of v1 has the value now in force but not its version: versions are never
    pooled, and an equal value does not identify the model in force."""
    # v1 -> v2: the raise applies at once and needs no evidence.
    assert fc.decide_cost_change(D("5"), D("5.5"), None, LIMITS, current_version=1) == CostChange(
        CostAction.RAISED, D("5.5"), None
    )
    # v2 -> v3: 5.5 bps lowered to 5 bps on evidence formed under v2.
    of_v2 = evidence(model="5.5", cs_upper="4.9", version=2)
    assert fc.decide_cost_change(D("5.5"), D("5"), of_v2, LIMITS, current_version=2) == CostChange(
        CostAction.LOWERED, D("5"), None
    )
    # v3 in force at 5 bps: the evidence of v1, formed against 5 bps, is refused ...
    of_v1 = evidence(model="5", cs_upper="4.5", version=1)
    assert fc.decide_cost_change(D("5"), D("4.5"), of_v1, LIMITS, current_version=3) == CostChange(
        CostAction.REFUSED, D("5"), CalibRefusal.VERSION_MISMATCH
    )
    # ... and the same numbers formed under v3 lower it: the version is the only difference.
    of_v3 = replace(of_v1, cost_model_version=3)
    assert fc.decide_cost_change(D("5"), D("4.5"), of_v3, LIMITS, current_version=3) == CostChange(
        CostAction.LOWERED, D("4.5"), None
    )
    # Evidence of a version newer than the one in force is refused as well.
    of_v4 = replace(of_v1, cost_model_version=4)
    newer = fc.decide_cost_change(D("5"), D("4.5"), of_v4, LIMITS, current_version=3)
    assert newer == CostChange(CostAction.REFUSED, D("5"), CalibRefusal.VERSION_MISMATCH)


def test_the_version_in_force_is_explicit_keyword_only_and_exact() -> None:
    parameters = inspect.signature(fc.decide_cost_change).parameters
    assert parameters["current_version"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["current_version"].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        fc.decide_cost_change(D("5"), D("4.5"), evidence(), LIMITS)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        LoweringEvidence(  # type: ignore[call-arg]
            n_fills=200,
            cs_upper_bound_bps=D("4.5"),
            model_bps=D("5"),
            now_ms=T0,
            last_lowering_ms=None,
        )
    # A version that is not a whole number of at least 1 is refused, a raise included.
    for bad in (0, -1, True, "3", None, 3.0, 2**63):
        with refused(CalibRefusal.BAD_INPUT):
            fc.decide_cost_change(D("5"), D("50"), None, LIMITS, current_version=bad)  # type: ignore[arg-type]
        with refused(CalibRefusal.BAD_INPUT):
            fc.decide_cost_change(D("5"), D("4.5"), evidence(), LIMITS, current_version=bad)  # type: ignore[arg-type]


def test_a_lowering_without_evidence_or_with_bad_numbers_is_bad_input() -> None:
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(D("5"), D("4.5"), None, LIMITS, current_version=VERSION)
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(D("5"), D("-1"), evidence(), LIMITS, current_version=VERSION)
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(D("-5"), D("1"), None, LIMITS, current_version=VERSION)
    with refused(CalibRefusal.BAD_INPUT):
        fc.decide_cost_change(5, D("1"), None, LIMITS, current_version=VERSION)  # type: ignore[arg-type]
    for fields in (
        (True, D(1), D(2), VERSION, 0, None),
        (200, 1, D(2), VERSION, 0, None),
        (200, D(1), D("NaN"), VERSION, 0, None),
        (200, D(1), D(2), 0, 0, None),
        (200, D(1), D(2), True, 0, None),
        (200, D(1), D(2), "3", 0, None),
        (200, D(1), D(2), 2**63, 0, None),
        (200, D(1), D(2), VERSION, -1, None),
        (200, D(1), D(2), VERSION, 0, -1),
        (200, D(1), D(2), VERSION, 2**63, None),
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
    prelive: int = 30,
    live_fills: int = 30,
    live: bool = True,
) -> CalibrationLabel:
    """``next_label`` on the plan thresholds; the count defaults belong to this helper only."""
    return fc.next_label(
        current,
        requested,
        current_version=versions[0],
        requested_version=versions[1],
        reference_fills=ReferenceFills(prelive=prelive, live=live_fills),
        live=live,
        thresholds=LIMITS,
    )


def test_label_moves_one_step_up_or_stays() -> None:
    assert label(UNCAL, PRELIVE) is PRELIVE
    assert label(PRELIVE, LIVE) is LIVE
    assert label(UNCAL, PRELIVE, live=False) is PRELIVE
    for same in CalibrationLabel:
        assert label(same, same, prelive=0, live_fills=0, live=False) is same


@pytest.mark.parametrize(
    ("current", "requested", "kwargs", "reason"),
    [
        (UNCAL, LIVE, {"live_fills": 29}, CalibRefusal.LABEL_SKIPPED),
        (UNCAL, LIVE, {"live": False}, CalibRefusal.LABEL_SKIPPED),
        (UNCAL, LIVE, {"live_fills": 29, "live": False}, CalibRefusal.LABEL_SKIPPED),
        (UNCAL, LIVE, {"prelive": 500, "live_fills": 0}, CalibRefusal.LABEL_SKIPPED),
        (PRELIVE, UNCAL, {}, CalibRefusal.LABEL_DOWNGRADE),
        (LIVE, PRELIVE, {}, CalibRefusal.LABEL_DOWNGRADE),
        (LIVE, UNCAL, {}, CalibRefusal.LABEL_DOWNGRADE),
        (UNCAL, PRELIVE, {"prelive": 29}, CalibRefusal.TOO_FEW_FILLS),
        (UNCAL, PRELIVE, {"prelive": 0, "live_fills": 500}, CalibRefusal.TOO_FEW_FILLS),
        (PRELIVE, LIVE, {"live_fills": 29}, CalibRefusal.TOO_FEW_LIVE_FILLS),
        (PRELIVE, LIVE, {"prelive": 500, "live_fills": 0}, CalibRefusal.TOO_FEW_LIVE_FILLS),
        (PRELIVE, LIVE, {"live": False}, CalibRefusal.LABEL_NOT_LIVE),
        (PRELIVE, LIVE, {"live_fills": 29, "live": False}, CalibRefusal.TOO_FEW_LIVE_FILLS),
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
        assert label(current, UNCAL, versions=(1, 2), prelive=0, live_fills=0, live=False) is UNCAL
        assert label(current, UNCAL, versions=(4, 9)) is UNCAL


def test_label_refuses_inputs_that_are_not_exact() -> None:
    with refused(CalibRefusal.BAD_INPUT):
        label("UNCALIBRATED", PRELIVE)  # type: ignore[arg-type]
    with refused(CalibRefusal.BAD_INPUT):
        label(UNCAL, PRELIVE, versions=(0, 1))
    with refused(CalibRefusal.BAD_INPUT):
        label(UNCAL, PRELIVE, prelive=-1)
    with refused(CalibRefusal.BAD_INPUT):
        label(PRELIVE, LIVE, live_fills=-1)
    with refused(CalibRefusal.BAD_INPUT):
        label(PRELIVE, LIVE, live=1)  # type: ignore[arg-type]


# --- the two reference counts (r4d) ----------------------------------------------------------


def test_pre_live_samples_never_carry_a_bucket_to_calibrated_live() -> None:
    """The r1b case: 30 pre-live book-walk fills and GO LIVE done, but no real fill yet."""
    assert label(UNCAL, PRELIVE, prelive=30, live_fills=0) is PRELIVE
    with refused(CalibRefusal.TOO_FEW_LIVE_FILLS):
        label(PRELIVE, LIVE, prelive=30, live_fills=0)
    with refused(CalibRefusal.TOO_FEW_LIVE_FILLS):
        label(PRELIVE, LIVE, prelive=10_000, live_fills=29)
    assert label(PRELIVE, LIVE, prelive=30, live_fills=30) is LIVE
    assert label(PRELIVE, LIVE, prelive=0, live_fills=30) is LIVE


def test_live_samples_never_carry_a_bucket_to_calibrated_prelive() -> None:
    with refused(CalibRefusal.TOO_FEW_FILLS):
        label(UNCAL, PRELIVE, prelive=29, live_fills=10_000)
    assert label(UNCAL, PRELIVE, prelive=30, live_fills=0) is PRELIVE


# --- UNCALIBRATED -> CALIBRATED_LIVE on the live rule (r4d round 4, P12 AMENDMENT 1) -----------


def test_go_live_on_day_one_calibrates_from_the_first_real_fills() -> None:
    """(a) GO LIVE with no paper period: the version has no pre-live fill, and its first
    ``min_fills`` real fills carry the bucket from UNCALIBRATED to CALIBRATED_LIVE."""
    assert label(UNCAL, LIVE, prelive=0, live_fills=30) is LIVE
    assert label(UNCAL, LIVE, prelive=0, live_fills=500) is LIVE
    assert label(UNCAL, LIVE, prelive=29, live_fills=30) is LIVE
    # The live fills still never make the bucket CALIBRATED_PRELIVE.
    with refused(CalibRefusal.TOO_FEW_FILLS):
        label(UNCAL, PRELIVE, prelive=0, live_fills=500)


def test_a_version_bumped_after_go_live_calibrates_on_its_live_fills() -> None:
    """(b) A change after GO LIVE (the TIGHTEN raise at 30 fills included) bumps the version and
    resets the label; the new version has no pre-live fill, because its reference is the real
    fill, and 30 live fills of it reach CALIBRATED_LIVE again."""
    assert label(LIVE, UNCAL, versions=(1, 2), prelive=0, live_fills=0) is UNCAL
    with refused(CalibRefusal.LABEL_SKIPPED):
        label(UNCAL, LIVE, versions=(2, 2), prelive=0, live_fills=29)
    assert label(UNCAL, LIVE, versions=(2, 2), prelive=0, live_fills=30) is LIVE
    assert label(LIVE, LIVE, versions=(2, 2), prelive=0, live_fills=30) is LIVE


def test_uncalibrated_to_live_without_the_live_rule_is_still_a_skip() -> None:
    """(c) Before GO LIVE, or with 29 live fills, the step skips CALIBRATED_PRELIVE; pre-live
    fills never stand in for the live ones."""
    with refused(CalibRefusal.LABEL_SKIPPED):
        label(UNCAL, LIVE, prelive=0, live_fills=30, live=False)
    with refused(CalibRefusal.LABEL_SKIPPED):
        label(UNCAL, LIVE, prelive=0, live_fills=29)
    with refused(CalibRefusal.LABEL_SKIPPED):
        label(UNCAL, LIVE, prelive=0, live_fills=29, live=False)
    with refused(CalibRefusal.LABEL_SKIPPED):
        label(UNCAL, LIVE, prelive=10_000, live_fills=0)
    with refused(CalibRefusal.LABEL_SKIPPED):
        label(UNCAL, LIVE, prelive=10_000, live_fills=29)


def test_reference_fills_are_explicit_and_exact() -> None:
    with pytest.raises(TypeError):
        ReferenceFills()  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        ReferenceFills(30)  # type: ignore[call-arg]
    fills = ReferenceFills(prelive=30, live=0)
    with pytest.raises(FrozenInstanceError):
        fills.live = 30  # type: ignore[misc]
    for prelive, live in (
        (-1, 0),
        (0, -1),
        (True, 0),
        (0, False),
        (30.0, 0),
        (0, "30"),
        (2**63, 0),
    ):
        with refused(CalibRefusal.BAD_INPUT):
            ReferenceFills(prelive, live)  # type: ignore[arg-type]


def test_next_label_takes_the_reference_fills_record_only() -> None:
    parameters = inspect.signature(fc.next_label).parameters
    assert "n_fills" not in parameters
    assert parameters["reference_fills"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["reference_fills"].default is inspect.Parameter.empty
    common: dict[str, Any] = {
        "current_version": 1,
        "requested_version": 1,
        "live": True,
        "thresholds": LIMITS,
    }
    with refused(CalibRefusal.BAD_INPUT):
        fc.next_label(PRELIVE, LIVE, reference_fills=(30, 30), **common)  # type: ignore[arg-type]
    tampered = ReferenceFills(prelive=30, live=30)
    object.__setattr__(tampered, "live", -1)
    with refused(CalibRefusal.BAD_INPUT):
        fc.next_label(PRELIVE, LIVE, reference_fills=tampered, **common)


def test_the_refusal_vocabulary_is_closed_and_pinned() -> None:
    assert [member.value for member in CalibRefusal] == [
        "BAD_INPUT",
        "SIZE_SHARE_ABOVE_LIMIT",
        "NO_DEPTH",
        "UCB_MISSING",
        "VERSION_MISMATCH",
        "BUCKET_MISMATCH",
        "TOO_FEW_FILLS",
        "BOUND_NOT_BELOW_MODEL",
        "STEP_TOO_LARGE",
        "INSIDE_PERIOD",
        "CLOCK_REGRESSED",
        "LABEL_SKIPPED",
        "LABEL_DOWNGRADE",
        "LABEL_NOT_LIVE",
        "VERSION_REGRESSED",
        "VERSION_BUMP_WITHOUT_RESET",
        "AHEAD_FACTOR_LOWERED_BEFORE_LIVE",
        "TOO_FEW_LIVE_FILLS",
        "MODEL_NOT_IN_FORCE",
        "PROPOSED_BELOW_BOUND",
    ]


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


# --- the r4d guards: controls and the mutants that turn each RED ------------------------------

_SOURCE: Final = Path(str(fc.__file__))
_VERSION_CHECK: Final = "evidence.cost_model_version != version"
_MODEL_CHECK: Final = "evidence.model_bps != current"
_BOUND_CHECK: Final = "proposed < evidence.cs_upper_bound_bps"
_SKIP_CHECK: Final = "step > 1 and broken is not None"
_LIVE_COUNT_CHECK: Final = "fills.live < limit"
_GO_LIVE_CHECK: Final = "to_live and (not live)"
"""``ast.unparse`` writes a ``not`` operand of a BoolOp in parentheses: the rule spelt
``to_live and not live`` in the source is this node."""

_TARGETS: Final = (
    ("_evidence_refusal", _VERSION_CHECK),
    ("_evidence_refusal", _MODEL_CHECK),
    ("_evidence_refusal", _BOUND_CHECK),
    ("_label_refusal", _SKIP_CHECK),
    ("_label_refusal", _LIVE_COUNT_CHECK),
    ("_label_refusal", _GO_LIVE_CHECK),
    ("_label_refusal", "fills.live"),
    ("_label_refusal", "fills.prelive"),
)
"""Every (helper, target) a mutant in this file swaps."""


def _normalised(target: str) -> str:
    """``target`` in the one form ``ast.unparse`` writes for it (``a and not b`` is
    ``a and (not b)``), so a target is compared with a node's own spelling and a different
    spelling of the same expression can never silently match zero nodes."""
    return ast.unparse(ast.parse(target, mode="eval").body)


class _Swap(ast.NodeTransformer):
    """Replaces every expression whose source is ``target`` with ``replacement`` and counts."""

    def __init__(self, target: str, replacement: str) -> None:
        self._target = target
        self._replacement = replacement
        self.replaced = 0

    def visit(self, node: ast.AST) -> ast.AST:
        if isinstance(node, ast.expr) and ast.unparse(node) == self._target:
            self.replaced += 1
            return ast.copy_location(ast.parse(self._replacement, mode="eval").body, node)
        visited: ast.AST = super().visit(node)
        return visited


def _mutant(entry: str, helper: str, *swaps: tuple[str, str]) -> Callable[..., Any]:
    """The module function ``entry`` over a copy of the module namespace in which the module
    function ``helper`` is recompiled from its real source with each ``(target, replacement)``
    expression swapped (each target, normalised by ``_normalised``, must occur exactly once).

    Every other module function is rebound to the same copy, so a call chain such as
    ``decide_cost_change`` -> ``_lowering_refusal`` -> ``_evidence_refusal`` reaches the mutant
    and nothing else differs from the real kernel.
    """
    assert _SOURCE.samefile(str(fc.__file__))
    tree = ast.parse(_SOURCE.read_text(encoding="utf-8"), filename=str(_SOURCE))
    definition = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == helper
    )
    original = ast.unparse(definition)
    mutated: ast.AST = definition
    for target, replacement in swaps:
        swap = _Swap(_normalised(target), replacement)
        mutated = swap.visit(mutated)
        assert swap.replaced == 1, (helper, target, swap.replaced)
    assert isinstance(mutated, ast.FunctionDef)
    assert ast.unparse(mutated) != original
    module = ast.fix_missing_locations(ast.Module(body=[mutated], type_ignores=[]))
    compiled = compile(module, str(_SOURCE), "exec")
    code = next(
        constant
        for constant in compiled.co_consts
        if isinstance(constant, types.CodeType) and constant.co_name == helper
    )
    namespace = dict(vars(fc))
    for name, value in vars(fc).items():
        own = isinstance(value, types.FunctionType) and value.__module__ == fc.__name__
        if own and not name.startswith("__"):
            rebound = types.FunctionType(
                value.__code__, namespace, name, value.__defaults__, value.__closure__
            )
            rebound.__kwdefaults__ = value.__kwdefaults__
            namespace[name] = rebound
    namespace[helper] = types.FunctionType(code, namespace, helper)
    function: Callable[..., Any] = namespace[entry]
    return function


def _lowers_only_on_the_version_in_force(decide: Callable[..., CostChange]) -> bool:
    """Control: evidence formed under v1 against 5 bps cannot lower the 5 bps in force at v3
    (the review case), although every other rule holds (200 fills, the value in force, bound
    4.5 below 5, 4.5 at the bound, a 10% step, 7 days)."""
    result = decide(D("5"), D("4.5"), evidence(version=1), LIMITS, current_version=VERSION)
    return result == CostChange(CostAction.REFUSED, D("5"), CalibRefusal.VERSION_MISMATCH)


def _lowers_only_against_the_model_in_force(decide: Callable[..., CostChange]) -> bool:
    """Control: evidence formed against a model of 100 bps cannot lower the 5 bps in force,
    although every other rule holds (200 fills, the version in force, bound 4.5 below 100, 4.5
    at the bound, a 10% step, 7 days)."""
    result = decide(D("5"), D("4.5"), evidence(model="100"), LIMITS, current_version=VERSION)
    return result == CostChange(CostAction.REFUSED, D("5"), CalibRefusal.MODEL_NOT_IN_FORCE)


def _never_lowers_below_the_bound(decide: Callable[..., CostChange]) -> bool:
    """Control: a bound of 4.8 bps refuses the lowering of 5 to 4.5 bps that every other rule
    allows (200 fills, the model in force, 4.8 below 5, a 10% step, 7 days)."""
    result = decide(D("5"), D("4.5"), evidence(cs_upper="4.8"), LIMITS, current_version=VERSION)
    return result == CostChange(CostAction.REFUSED, D("5"), CalibRefusal.PROPOSED_BELOW_BOUND)


def _labelled(next_label: Callable[..., CalibrationLabel], **fields: Any) -> CalibrationLabel:
    """``next_label`` at one version; ``fields`` names the step and the counts, and GO LIVE is
    done unless ``golive`` is False."""
    return next_label(
        fields["current"],
        fields["requested"],
        current_version=1,
        requested_version=1,
        reference_fills=ReferenceFills(prelive=fields["prelive"], live=fields["live"]),
        live=fields.get("golive", True),
        thresholds=LIMITS,
    )


def _refusal_of(next_label: Callable[..., CalibrationLabel], **fields: Any) -> CalibRefusal | None:
    """The refusal of one label step, or None when the step is granted."""
    try:
        _labelled(next_label, **fields)
    except FillCalibrationError as error:
        return error.reason
    return None


def _prelive_cannot_carry_to_live(next_label: Callable[..., CalibrationLabel]) -> bool:
    """Control: 30 pre-live fills and no live fill never reach CALIBRATED_LIVE."""
    reason = _refusal_of(next_label, current=PRELIVE, requested=LIVE, prelive=30, live=0)
    return reason is CalibRefusal.TOO_FEW_LIVE_FILLS


def _live_cannot_carry_to_prelive(next_label: Callable[..., CalibrationLabel]) -> bool:
    """Control: 30 live fills and no pre-live fill never reach CALIBRATED_PRELIVE."""
    reason = _refusal_of(next_label, current=UNCAL, requested=PRELIVE, prelive=0, live=30)
    return reason is CalibRefusal.TOO_FEW_FILLS


def _uncalibrated_reaches_live_on_live_fills(next_label: Callable[..., CalibrationLabel]) -> bool:
    """Control (a): GO LIVE done, no pre-live fill and 30 live fills reach CALIBRATED_LIVE from
    UNCALIBRATED."""
    if _refusal_of(next_label, current=UNCAL, requested=LIVE, prelive=0, live=30) is not None:
        return False
    return _labelled(next_label, current=UNCAL, requested=LIVE, prelive=0, live=30) is LIVE


def _uncalibrated_needs_live_fills(next_label: Callable[..., CalibrationLabel]) -> bool:
    """Control (c): 29 live fills with GO LIVE done do not reach CALIBRATED_LIVE from
    UNCALIBRATED."""
    reason = _refusal_of(next_label, current=UNCAL, requested=LIVE, prelive=0, live=29)
    return reason is CalibRefusal.LABEL_SKIPPED


def _uncalibrated_needs_go_live(next_label: Callable[..., CalibrationLabel]) -> bool:
    """Control (c): 30 live fills before GO LIVE do not reach CALIBRATED_LIVE from
    UNCALIBRATED."""
    reason = _refusal_of(
        next_label, current=UNCAL, requested=LIVE, prelive=0, live=30, golive=False
    )
    return reason is CalibRefusal.LABEL_SKIPPED


def _prelive_cannot_carry_uncalibrated_to_live(
    next_label: Callable[..., CalibrationLabel],
) -> bool:
    """Control: 30 pre-live fills and no live fill never reach CALIBRATED_LIVE from
    UNCALIBRATED."""
    reason = _refusal_of(next_label, current=UNCAL, requested=LIVE, prelive=30, live=0)
    return reason is CalibRefusal.LABEL_SKIPPED


def test_every_mutant_target_is_in_unparse_form_and_names_exactly_one_node() -> None:
    """The census of the targets: each is spelt as ``ast.unparse`` writes it and names exactly
    one expression of its helper in the real source (read as text, nothing executed)."""
    tree = ast.parse(_SOURCE.read_text(encoding="utf-8"), filename=str(_SOURCE))
    helpers = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for helper, target in _TARGETS:
        assert _normalised(target) == target, target
        found = [
            node
            for node in ast.walk(helpers[helper])
            if isinstance(node, ast.expr) and ast.unparse(node) == target
        ]
        assert len(found) == 1, (helper, target, len(found))


def test_a_target_that_names_no_node_is_refused_never_silently_unused() -> None:
    # The r4d defect: the GO LIVE target, compared without normalising, matched zero nodes.
    assert _normalised("to_live and not live") == _GO_LIVE_CHECK
    with pytest.raises(AssertionError, match=r"'to_live and not_live', 0\)"):
        _mutant("next_label", "_label_refusal", ("to_live and not_live", "False"))
    # The r4d spelling, normalised, now reaches the same node as the fixed target.
    old_spelling = _mutant("next_label", "_label_refusal", ("to_live and not live", "False"))
    assert not _uncalibrated_needs_go_live(old_spelling)


def test_the_r4d_controls_hold_on_the_real_kernel() -> None:
    assert _lowers_only_on_the_version_in_force(fc.decide_cost_change)
    assert _lowers_only_against_the_model_in_force(fc.decide_cost_change)
    assert _never_lowers_below_the_bound(fc.decide_cost_change)
    assert _prelive_cannot_carry_to_live(fc.next_label)
    assert _live_cannot_carry_to_prelive(fc.next_label)
    assert _uncalibrated_reaches_live_on_live_fills(fc.next_label)
    assert _uncalibrated_needs_live_fills(fc.next_label)
    assert _uncalibrated_needs_go_live(fc.next_label)
    assert _prelive_cannot_carry_uncalibrated_to_live(fc.next_label)


def test_the_version_control_turns_red_when_the_version_in_force_is_not_checked() -> None:
    mutant = _mutant("decide_cost_change", "_evidence_refusal", (_VERSION_CHECK, "False"))
    assert not _lowers_only_on_the_version_in_force(mutant)
    assert mutant(
        D("5"), D("4.5"), evidence(version=1), LIMITS, current_version=VERSION
    ) == CostChange(CostAction.LOWERED, D("4.5"), None)
    # Only the version check is broken: the same mutant still reads the value in force and
    # still refuses a value below the bound.
    assert _lowers_only_against_the_model_in_force(mutant)
    assert _never_lowers_below_the_bound(mutant)


def test_the_model_control_turns_red_when_the_model_in_force_is_not_checked() -> None:
    mutant = _mutant("decide_cost_change", "_evidence_refusal", (_MODEL_CHECK, "False"))
    assert not _lowers_only_against_the_model_in_force(mutant)
    assert mutant(
        D("5"), D("4.5"), evidence(model="100"), LIMITS, current_version=VERSION
    ) == CostChange(CostAction.LOWERED, D("4.5"), None)
    # Only the model check is broken: the same mutant still reads the version in force and
    # still refuses a value below the bound.
    assert _lowers_only_on_the_version_in_force(mutant)
    assert _never_lowers_below_the_bound(mutant)


def test_the_bound_control_turns_red_when_a_value_below_the_bound_is_allowed() -> None:
    mutant = _mutant("decide_cost_change", "_evidence_refusal", (_BOUND_CHECK, "False"))
    assert not _never_lowers_below_the_bound(mutant)
    assert mutant(
        D("5"), D("4.5"), evidence(cs_upper="4.8"), LIMITS, current_version=VERSION
    ) == CostChange(CostAction.LOWERED, D("4.5"), None)
    # Only the bound check is broken: the same mutant still reads the model in force.
    assert _lowers_only_on_the_version_in_force(mutant)
    assert _lowers_only_against_the_model_in_force(mutant)


def test_the_r1b_case_needs_both_guards_removed_to_lower() -> None:
    """The two guards overlap on the r1b case (lesson 46): each single mutant still refuses it
    through the other guard, and only the combined mutant lowers it."""
    case = evidence(model="100", cs_upper="50")
    no_model = _mutant("decide_cost_change", "_evidence_refusal", (_MODEL_CHECK, "False"))
    no_bound = _mutant("decide_cost_change", "_evidence_refusal", (_BOUND_CHECK, "False"))
    neither = _mutant(
        "decide_cost_change",
        "_evidence_refusal",
        (_MODEL_CHECK, "False"),
        (_BOUND_CHECK, "False"),
    )
    in_force = {"current_version": VERSION}
    assert no_model(D("5"), D("4.5"), case, LIMITS, **in_force).refusal is (
        CalibRefusal.PROPOSED_BELOW_BOUND
    )
    assert no_bound(D("5"), D("4.5"), case, LIMITS, **in_force).refusal is (
        CalibRefusal.MODEL_NOT_IN_FORCE
    )
    assert neither(D("5"), D("4.5"), case, LIMITS, **in_force) == CostChange(
        CostAction.LOWERED, D("4.5"), None
    )


def test_the_live_count_control_turns_red_when_pre_live_fills_are_counted() -> None:
    # The r1b defect: the step to CALIBRATED_LIVE reads the pre-live count.
    mutant = _mutant("next_label", "_label_refusal", ("fills.live", "fills.prelive"))
    assert not _prelive_cannot_carry_to_live(mutant)
    assert _labelled(mutant, current=PRELIVE, requested=LIVE, prelive=30, live=0) is LIVE
    # The same defect on the two-rank step: pre-live fills carry UNCALIBRATED to CALIBRATED_LIVE.
    assert not _prelive_cannot_carry_uncalibrated_to_live(mutant)
    assert _labelled(mutant, current=UNCAL, requested=LIVE, prelive=30, live=0) is LIVE
    # Only the live count is broken: the same mutant still counts the pre-live step correctly.
    assert _live_cannot_carry_to_prelive(mutant)


def test_the_prelive_count_control_turns_red_when_live_fills_are_counted() -> None:
    mutant = _mutant("next_label", "_label_refusal", ("fills.prelive", "fills.live"))
    assert not _live_cannot_carry_to_prelive(mutant)
    assert _labelled(mutant, current=UNCAL, requested=PRELIVE, prelive=0, live=30) is PRELIVE
    # Only the pre-live count is broken: the same mutant still counts the live step correctly.
    assert _prelive_cannot_carry_to_live(mutant)
    assert _prelive_cannot_carry_uncalibrated_to_live(mutant)


def test_the_live_rule_control_turns_red_when_the_skip_refusal_is_unconditional() -> None:
    # (d) The r4d round-3 defect: every UNCALIBRATED -> CALIBRATED_LIVE step is a skip, so 30
    # real fills of a version with no pre-live fill never lift the label.
    mutant = _mutant("next_label", "_label_refusal", (_SKIP_CHECK, "step > 1"))
    assert not _uncalibrated_reaches_live_on_live_fills(mutant)
    reason = _refusal_of(mutant, current=UNCAL, requested=LIVE, prelive=0, live=30)
    assert reason is CalibRefusal.LABEL_SKIPPED
    # Only the live rule of the two-rank step is broken: the (c) refusals and the one-step
    # rules still hold on the same mutant.
    assert _uncalibrated_needs_live_fills(mutant)
    assert _uncalibrated_needs_go_live(mutant)
    assert _prelive_cannot_carry_uncalibrated_to_live(mutant)
    assert _prelive_cannot_carry_to_live(mutant)
    assert _live_cannot_carry_to_prelive(mutant)


def test_the_live_fills_control_turns_red_when_the_live_count_is_not_checked() -> None:
    mutant = _mutant("next_label", "_label_refusal", (_LIVE_COUNT_CHECK, "False"))
    assert not _uncalibrated_needs_live_fills(mutant)
    assert _labelled(mutant, current=UNCAL, requested=LIVE, prelive=0, live=29) is LIVE
    # Only the live count is broken: GO LIVE is still required and the live rule still grants.
    assert _uncalibrated_needs_go_live(mutant)
    assert _uncalibrated_reaches_live_on_live_fills(mutant)


def test_the_go_live_control_turns_red_when_go_live_is_not_checked() -> None:
    mutant = _mutant("next_label", "_label_refusal", (_GO_LIVE_CHECK, "False"))
    assert not _uncalibrated_needs_go_live(mutant)
    granted = _labelled(mutant, current=UNCAL, requested=LIVE, prelive=0, live=30, golive=False)
    assert granted is LIVE
    # Only the GO LIVE check is broken: the live count is still required.
    assert _uncalibrated_needs_live_fills(mutant)
    assert _uncalibrated_reaches_live_on_live_fills(mutant)
