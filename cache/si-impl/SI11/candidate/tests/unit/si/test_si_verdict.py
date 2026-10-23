"""The strict verdict of J3 and the shadow verdict (si-design 4.11, 4.12, 4.16; task SI11,
mutations "skips ignored by the verdict", "INCONCLUSIVE counted as PASS", "VOID_PAUSED counted as
RED")."""

from decimal import Decimal

import pytest

from tests.unit.si.si_builders import shadow, suite, suite_base
from trader_domain.si_model import ChangeClass, ChangeMode, Outcome
from trader_domain.si_verdict import (
    PrimaryBound,
    RunEnd,
    SuiteBase,
    Verdict,
    VerdictReason,
    counts_as_attempt,
    feeds_flake_rule,
    passes,
    shadow_verdict,
    strict_verdict,
)

D = Decimal
F = frozenset


def strict(retirements: int = 0, **changes: object) -> Verdict:
    return strict_verdict(suite(**changes), suite_base(), retirements=retirements)


# ---------------------------------------------------------------------------------------------
# The strict verdict (4.11 J3)
# ---------------------------------------------------------------------------------------------


def test_a_clean_run_passes() -> None:
    assert strict() == Verdict(Outcome.PASS, ())


def test_a_failure_or_an_error_is_red_and_named() -> None:
    assert strict(failed=F({"t::a"})) == Verdict(Outcome.RED, (VerdictReason.FAILED,), F({"t::a"}))
    assert strict(errors=F({"t::b"})).outcome is Outcome.RED


def test_a_failure_that_passes_serially_is_flaky_never_a_pass() -> None:
    verdict = strict(failed=F({"t::a"}), serial_passed=F({"t::a"}))
    assert verdict == Verdict(Outcome.FLAKY, (VerdictReason.FLAKY,), F({"t::a"}))
    assert not passes(verdict.outcome)


def test_one_hard_failure_makes_the_run_red_and_names_only_it() -> None:
    verdict = strict(failed=F({"t::a", "t::b"}), serial_passed=F({"t::a"}))
    assert verdict == Verdict(Outcome.RED, (VerdictReason.FAILED,), F({"t::b"}))


def test_skips_above_the_base_are_red_per_reason() -> None:
    assert strict(skipped={"windows only": 4}).reasons == (VerdictReason.SKIPS_ABOVE_BASE,)
    assert strict(skipped={"windows only": 4}).outcome is Outcome.RED
    assert strict(skipped={"windows only": 3, "new": 1}).outcome is Outcome.RED
    assert strict(skipped={"windows only": 2}).outcome is Outcome.PASS
    assert strict(skipped={}).outcome is Outcome.PASS


def test_a_flaky_run_with_a_new_skip_is_red() -> None:
    verdict = strict(failed=F({"t::a"}), serial_passed=F({"t::a"}), skipped={"windows only": 4})
    assert verdict.outcome is Outcome.RED
    assert verdict.reasons == (VerdictReason.FLAKY, VerdictReason.SKIPS_ABOVE_BASE)


def test_passed_below_the_dynamic_floor_is_red() -> None:
    assert strict(retirements=5, passed=995).outcome is Outcome.PASS
    verdict = strict(retirements=4, passed=995)
    assert verdict == Verdict(Outcome.RED, (VerdictReason.PASSED_BELOW_FLOOR,))
    assert strict(passed=0).outcome is Outcome.RED


def test_a_paused_run_is_void_paused_whatever_it_holds() -> None:
    verdict = strict(end=RunEnd.PAUSED, failed=F({"t::a"}), passed=0, skipped={"windows only": 9})
    assert verdict == Verdict(Outcome.VOID_PAUSED, (VerdictReason.PAUSED,))


def test_a_cap_kill_or_a_missing_report_is_inconclusive_never_red() -> None:
    capped = strict(end=RunEnd.RESOURCE_CAP, failed=F({"t::a"}))
    assert capped == Verdict(Outcome.INCONCLUSIVE, (VerdictReason.RESOURCE_CAP,))
    missing = strict(end=RunEnd.INCOMPLETE)
    assert missing == Verdict(Outcome.INCONCLUSIVE, (VerdictReason.INCOMPLETE,))


def test_strict_verdict_inputs() -> None:
    with pytest.raises(ValueError, match="serial_passed"):
        suite(serial_passed=F({"t::z"}))
    with pytest.raises(ValueError, match="negative"):
        strict(retirements=-1)
    with pytest.raises(TypeError):
        suite(failed={"t::a"})
    with pytest.raises(TypeError):
        suite(end="COMPLETE")
    with pytest.raises(ValueError, match="negative"):
        suite(skipped={"x": -1})
    with pytest.raises(TypeError):
        SuiteBase(passed=1, skipped={3: 1})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        strict_verdict(suite(), suite(), retirements=0)  # type: ignore[arg-type]


def test_the_skip_mapping_is_copied() -> None:
    skipped = {"windows only": 3}
    run = suite(skipped=skipped)
    skipped["windows only"] = 99
    assert strict_verdict(run, suite_base(), retirements=0).outcome is Outcome.PASS


# ---------------------------------------------------------------------------------------------
# Outcome helpers
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("outcome", list(Outcome))
def test_only_pass_passes(outcome: Outcome) -> None:
    assert passes(outcome) is (outcome is Outcome.PASS)


def test_void_paused_and_inconclusive_are_never_attempts_nor_flake_evidence() -> None:
    for outcome in (Outcome.VOID_PAUSED, Outcome.INCONCLUSIVE):
        assert not counts_as_attempt(outcome)
        assert not feeds_flake_rule(outcome)
    for outcome in (Outcome.PASS, Outcome.RED, Outcome.FLAKY):
        assert counts_as_attempt(outcome)
        assert feeds_flake_rule(outcome)
    assert counts_as_attempt(Outcome.FAIL)
    assert not feeds_flake_rule(Outcome.FAIL)


def test_the_outcome_helpers_take_outcomes() -> None:
    for helper in (passes, counts_as_attempt, feeds_flake_rule):
        with pytest.raises(TypeError):
            helper("PASS")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The shadow verdict (4.12)
# ---------------------------------------------------------------------------------------------


def test_a_calm_shadow_passes() -> None:
    assert shadow_verdict(shadow()) == Verdict(Outcome.PASS, ())


def test_a_failed_calibration_is_inconclusive_before_anything_else() -> None:
    verdict = shadow_verdict(shadow(calibration_divergent=11, safety_diffs=2))
    assert verdict.outcome is Outcome.INCONCLUSIVE
    assert verdict.reasons == (VerdictReason.CALIBRATION, VerdictReason.SAFETY_DIFF)
    assert shadow_verdict(shadow(calibration_divergent=10)).outcome is Outcome.PASS


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"safety_diffs": 1}, VerdictReason.SAFETY_DIFF),
        ({"new_exception_signatures": 1}, VerdictReason.NEW_EXCEPTION),
        ({"unexpected_diffs": 11}, VerdictReason.UNEXPECTED_DIFFS),
        ({"cpu_ratio": D("1.26")}, VerdictReason.CPU),
        ({"rss_ratio": D("1.26")}, VerdictReason.RSS),
        ({"primary": PrimaryBound(D("0.2"), D("-0.21"))}, VerdictReason.PRIMARY_INFERIOR),
    ],
)
def test_each_behaviour_failure_fails_the_shadow(
    changes: dict[str, object], reason: VerdictReason
) -> None:
    assert shadow_verdict(shadow(**changes)) == Verdict(Outcome.FAIL, (reason,))


@pytest.mark.parametrize(
    "changes",
    [
        {"unexpected_diffs": 10},
        {"cpu_ratio": D("1.25"), "rss_ratio": D("1.25")},
        {"primary": PrimaryBound(D("0.2"), D("-0.2"))},
        {"primary": None},
        {"canonical_equal": False},
    ],
)
def test_behaviour_limits_are_inclusive_and_byte_equality_is_not_asked(
    changes: dict[str, object],
) -> None:
    assert shadow_verdict(shadow(**changes)).outcome is Outcome.PASS


def test_identity_kinds_are_byte_equal_and_within_ten_percent() -> None:
    identity = {"mode": ChangeMode.IDENTITY, "primary": None}
    assert shadow_verdict(shadow(**identity)).outcome is Outcome.PASS
    assert shadow_verdict(shadow(**identity, canonical_equal=False)) == Verdict(
        Outcome.FAIL, (VerdictReason.NOT_BYTE_EQUAL,)
    )
    assert shadow_verdict(shadow(**identity, cpu_ratio=D("1.11"))).reasons == (VerdictReason.CPU,)
    assert shadow_verdict(shadow(**identity, rss_ratio=D("1.10"))).outcome is Outcome.PASS
    inferior = PrimaryBound(D("0.2"), D("-5"))
    assert shadow_verdict(shadow(**identity | {"primary": inferior})).outcome is Outcome.PASS


def test_too_little_exercise_extends_the_window_then_ends_not_exercised() -> None:
    short = {"exercise": {"trader.risk.engine:evaluate": 19}}
    assert shadow_verdict(shadow(**short, window_h=D(30))) == Verdict(
        Outcome.PENDING, (VerdictReason.EXERCISE,)
    )
    assert shadow_verdict(shadow(**short, window_h=D("71.9"))).outcome is Outcome.PENDING
    assert shadow_verdict(shadow(**short, window_h=D(72))) == Verdict(
        Outcome.NOT_EXERCISED, (VerdictReason.EXERCISE,)
    )


def test_core_needs_20_runs_and_other_classes_one() -> None:
    once = {"exercise": {"f": 1}}
    assert shadow_verdict(shadow(**once)).outcome is Outcome.NOT_EXERCISED
    service = shadow(**once, change_class=ChangeClass.CORE_PROCESS)
    assert shadow_verdict(service).outcome is Outcome.PASS
    never = shadow(exercise={"f": 0, "g": 3}, change_class=ChangeClass.CORE_PROCESS)
    assert shadow_verdict(never).outcome is Outcome.NOT_EXERCISED
    assert shadow_verdict(shadow(exercise={"f": 20})).outcome is Outcome.PASS


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"decision_points": 0}, VerdictReason.NO_DECISIONS),
        ({"exercise": {}}, VerdictReason.NO_CHANGED_FUNCTIONS),
        ({"primary": PrimaryBound(D("0.2"), None)}, VerdictReason.NO_PRIMARY_BOUND),
    ],
)
def test_other_shortfalls_end_inconclusive(
    changes: dict[str, object], reason: VerdictReason
) -> None:
    assert shadow_verdict(shadow(**changes)) == Verdict(Outcome.INCONCLUSIVE, (reason,))
    early = shadow_verdict(shadow(**changes, window_h=D(1)))
    assert early == Verdict(Outcome.PENDING, (reason,))


def test_a_failure_wins_over_a_shortfall_and_lists_it() -> None:
    verdict = shadow_verdict(shadow(safety_diffs=1, exercise={"f": 0}, window_h=D(1)))
    assert verdict.outcome is Outcome.FAIL
    assert verdict.reasons == (VerdictReason.SAFETY_DIFF, VerdictReason.EXERCISE)


def test_unexpected_diffs_without_decision_points_fail() -> None:
    verdict = shadow_verdict(shadow(decision_points=0, unexpected_diffs=1))
    assert verdict.outcome is Outcome.FAIL


def test_shadow_inputs() -> None:
    with pytest.raises(ValueError, match="calibration_divergent"):
        shadow(calibration_divergent=1001)
    with pytest.raises(TypeError):
        shadow(mode="BEHAVIOUR")
    with pytest.raises(TypeError):
        shadow(canonical_equal=1)
    with pytest.raises(ValueError, match="negative"):
        shadow(cpu_ratio=D(-1))
    with pytest.raises(TypeError):
        shadow(primary=(D(1), D(1)))
    with pytest.raises(TypeError):
        PrimaryBound(D(1), 0.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="negative"):
        shadow(exercise={"f": -1})
    with pytest.raises(TypeError):
        shadow_verdict(suite())  # type: ignore[arg-type]
