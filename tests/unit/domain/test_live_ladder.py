"""BT21b: the live ladder proposal kernel and the BACKTEST consistency z (L0, pure).

Every threshold is the plan's literal (45 days, 100 trades, 0.10, 0.25, z -2.33, n_eff 100), never a
module constant, so a changed kernel is caught. The kernel only proposes: the static tests at the
end pin that it names no limits key and has no writer.
"""

import ast
import math
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from typing import Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import live_ladder
from trader_domain.live_ladder import (
    BACKTEST_HAIRCUT,
    MS_PER_DAY,
    ConsistencyAction,
    ConsistencyReason,
    ConsistencyThresholds,
    ConsistencyVerdict,
    DemotionCondition,
    LadderError,
    LadderProposal,
    LadderReason,
    LadderThresholds,
    LadderVerdict,
    LineageStart,
    SampleSummary,
    StepFacts,
    backtest_consistency,
    base_fraction,
    consistency_z,
    lineage_multiplier,
    lineage_start_active,
    propose_step,
    whole_days,
)

_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "live_ladder.py"
_DAY_MS: Final = 86_400_000
_START_MS: Final = 1_800_000_000_000
_LADDER: Final = (Decimal("0.10"), Decimal("0.25"), Decimal("0.50"), Decimal("1.00"))
_THRESHOLDS: Final = LadderThresholds(
    ladder=_LADDER,
    step_min_days=45,
    step_min_trades=100,
    step_max_dd_of_base=Decimal("0.10"),
    step_slip_model_error_max=Decimal("0.25"),
)
# Every fact exactly AT its passing boundary: 45 whole days, 100 trades, LCB95 0, drawdown 0.10,
# slippage model error 0.25, no incident, no loss event.
_AT_BOUNDARY: Final = StepFacts(
    current_fraction=Decimal("0.10"),
    step_started_exchange_ms=_START_MS,
    now_exchange_ms=_START_MS + 45 * _DAY_MS,
    live_trades=100,
    live_lcb95=Decimal(0),
    drawdown_of_base=Decimal("0.10"),
    slip_model_error=Decimal("0.25"),
    incidents=0,
    loss_event=False,
)
_Z: Final = ConsistencyThresholds(z_min=-2.33, min_n_eff=100)


# ---------------------------------------------------------------------------------------------
# The ladder record
# ---------------------------------------------------------------------------------------------


def test_ms_per_day_is_the_literal_day() -> None:
    assert MS_PER_DAY == _DAY_MS


@pytest.mark.parametrize(
    "ladder",
    [
        (),
        [Decimal("0.10"), Decimal("0.25")],
        (Decimal(0), Decimal("0.25")),
        (Decimal("0.10"), Decimal("1.01")),
        (Decimal("0.25"), Decimal("0.10")),
        (Decimal("0.10"), Decimal("0.10")),
        (0.10, 0.25),
        (Decimal("NaN"),),
        (Decimal("Infinity"),),
        (Decimal("-0.10"),),
    ],
)
def test_a_malformed_ladder_is_refused(ladder: object) -> None:
    with pytest.raises(LadderError):
        replace(_THRESHOLDS, ladder=ladder)  # type: ignore[arg-type]


def test_a_ladder_may_end_at_one_and_have_one_step() -> None:
    assert replace(_THRESHOLDS, ladder=(Decimal(1),)).ladder == (Decimal(1),)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("step_min_days", 0),
        ("step_min_days", True),
        ("step_min_days", 45.0),
        ("step_min_trades", 0),
        ("step_min_trades", "100"),
        ("step_max_dd_of_base", Decimal(0)),
        ("step_max_dd_of_base", Decimal("1.5")),
        ("step_max_dd_of_base", 0.10),
        ("step_slip_model_error_max", Decimal(0)),
        ("step_slip_model_error_max", Decimal("NaN")),
        ("step_slip_model_error_max", 0.25),
    ],
)
def test_a_malformed_threshold_is_refused(field: str, value: object) -> None:
    with pytest.raises(LadderError):
        replace(_THRESHOLDS, **{field: value})  # type: ignore[arg-type]


def test_thresholds_have_no_default() -> None:
    for record in (LadderThresholds, LineageStart, ConsistencyThresholds):
        with pytest.raises(TypeError):
            record()  # type: ignore[call-arg]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("current_fraction", Decimal(0)),
        ("current_fraction", 0.10),
        ("step_started_exchange_ms", -1),
        ("now_exchange_ms", _START_MS - 1),
        ("now_exchange_ms", float(_START_MS)),
        ("live_trades", -1),
        ("live_trades", True),
        ("live_lcb95", 0.0),
        ("live_lcb95", Decimal("NaN")),
        ("drawdown_of_base", Decimal("-0.01")),
        ("slip_model_error", Decimal("-0.01")),
        ("incidents", -1),
        ("loss_event", 0),
    ],
)
def test_a_malformed_fact_is_refused(field: str, value: object) -> None:
    with pytest.raises(LadderError):
        replace(_AT_BOUNDARY, **{field: value})  # type: ignore[arg-type]


def test_the_records_are_frozen() -> None:
    with pytest.raises(FrozenInstanceError):
        _AT_BOUNDARY.live_trades = 1  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        _THRESHOLDS.step_min_days = 1  # type: ignore[misc]


# ---------------------------------------------------------------------------------------------
# E_base as a fraction
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("equity_share", "expected"),
    [
        (Decimal("0.05"), Decimal("0.05")),
        (Decimal("0.10"), Decimal("0.10")),
        (Decimal("0.60"), Decimal("0.10")),
        (Decimal(3), Decimal("0.10")),
    ],
)
def test_base_fraction_is_the_smaller_of_equity_and_the_first_step(
    equity_share: Decimal, expected: Decimal
) -> None:
    assert base_fraction(_LADDER, equity_share) == expected


@pytest.mark.parametrize("equity_share", [Decimal(0), Decimal(-1), 0.5, Decimal("NaN")])
def test_base_fraction_refuses_a_malformed_equity_share(equity_share: object) -> None:
    with pytest.raises(LadderError):
        base_fraction(_LADDER, equity_share)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# Days from the exchange clock
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("elapsed_ms", "days"),
    [
        (0, 0),
        (_DAY_MS - 1, 0),
        (_DAY_MS, 1),
        (45 * _DAY_MS - 1, 44),
        (45 * _DAY_MS, 45),
        (45 * _DAY_MS + 1, 45),
    ],
)
def test_days_are_whole_exchange_clock_days(elapsed_ms: int, days: int) -> None:
    assert whole_days(_START_MS, _START_MS + elapsed_ms) == days
    facts = replace(_AT_BOUNDARY, now_exchange_ms=_START_MS + elapsed_ms)
    assert facts.days_at_step == days


def test_a_now_before_the_start_is_refused() -> None:
    with pytest.raises(LadderError):
        whole_days(_START_MS, _START_MS - 1)


# ---------------------------------------------------------------------------------------------
# The proposal
# ---------------------------------------------------------------------------------------------


def test_every_condition_at_its_boundary_proposes_the_step_above() -> None:
    assert propose_step(_THRESHOLDS, _AT_BOUNDARY) == LadderProposal(
        verdict=LadderVerdict.PROPOSE_STEP,
        current_fraction=Decimal("0.10"),
        target_fraction=Decimal("0.25"),
        days_at_step=45,
        reasons=(),
        demotion_code=None,
    )


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("now_exchange_ms", _START_MS + 45 * _DAY_MS - 1, LadderReason.DAYS_BELOW_MIN),
        ("live_trades", 99, LadderReason.TRADES_BELOW_MIN),
        ("live_lcb95", Decimal("-0.000001"), LadderReason.LCB95_NEGATIVE),
        ("drawdown_of_base", Decimal("0.100001"), LadderReason.DRAWDOWN_ABOVE_MAX),
        ("slip_model_error", Decimal("0.250001"), LadderReason.SLIP_MODEL_ERROR_ABOVE_MAX),
        ("incidents", 1, LadderReason.INCIDENTS_PRESENT),
        ("loss_event", True, LadderReason.LOSS_EVENT),
    ],
)
def test_one_condition_just_past_its_boundary_gives_no_proposal(
    field: str, value: object, reason: LadderReason
) -> None:
    facts = replace(_AT_BOUNDARY, **{field: value})  # type: ignore[arg-type]
    proposal = propose_step(_THRESHOLDS, facts)
    assert proposal.verdict is LadderVerdict.NO_PROPOSAL
    assert proposal.target_fraction is None
    assert proposal.reasons == (reason,)
    assert proposal.demotion_code is None


def test_every_failing_reason_is_reported_in_order() -> None:
    facts = StepFacts(
        current_fraction=Decimal("0.25"),
        step_started_exchange_ms=_START_MS,
        now_exchange_ms=_START_MS + 44 * _DAY_MS,
        live_trades=99,
        live_lcb95=Decimal("-0.2"),
        drawdown_of_base=Decimal("0.11"),
        slip_model_error=Decimal("0.26"),
        incidents=2,
        loss_event=True,
    )
    proposal = propose_step(_THRESHOLDS, facts)
    assert proposal.verdict is LadderVerdict.NO_PROPOSAL
    assert proposal.reasons == (
        LadderReason.DAYS_BELOW_MIN,
        LadderReason.TRADES_BELOW_MIN,
        LadderReason.LCB95_NEGATIVE,
        LadderReason.DRAWDOWN_ABOVE_MAX,
        LadderReason.SLIP_MODEL_ERROR_ABOVE_MAX,
        LadderReason.INCIDENTS_PRESENT,
        LadderReason.LOSS_EVENT,
    )
    assert proposal.days_at_step == 44


@pytest.mark.parametrize(
    ("current", "above"),
    [
        (Decimal("0.10"), Decimal("0.25")),
        (Decimal("0.25"), Decimal("0.50")),
        (Decimal("0.50"), Decimal("1.00")),
    ],
)
def test_a_step_is_never_skipped(current: Decimal, above: Decimal) -> None:
    # Far beyond every threshold: still only the step directly above.
    facts = replace(
        _AT_BOUNDARY,
        current_fraction=current,
        now_exchange_ms=_START_MS + 4_000 * _DAY_MS,
        live_trades=100_000,
        live_lcb95=Decimal(5),
        drawdown_of_base=Decimal(0),
        slip_model_error=Decimal(0),
    )
    proposal = propose_step(_THRESHOLDS, facts)
    assert proposal.verdict is LadderVerdict.PROPOSE_STEP
    assert proposal.target_fraction == above
    assert proposal.current_fraction == current


def test_nothing_is_proposed_above_the_top_step() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("1.00"))
    proposal = propose_step(_THRESHOLDS, facts)
    assert proposal.verdict is LadderVerdict.NO_PROPOSAL
    assert proposal.target_fraction is None
    assert proposal.reasons == (LadderReason.TOP_STEP,)


def test_a_failing_top_step_reports_its_conditions_and_the_top() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("1.00"), incidents=1)
    assert propose_step(_THRESHOLDS, facts).reasons == (
        LadderReason.INCIDENTS_PRESENT,
        LadderReason.TOP_STEP,
    )


def test_a_fraction_off_the_ladder_is_refused() -> None:
    with pytest.raises(LadderError, match=r"not a step of the ladder"):
        propose_step(_THRESHOLDS, replace(_AT_BOUNDARY, current_fraction=Decimal("0.30")))


def test_the_step_is_found_by_value_not_by_spelling() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("0.1"))
    assert propose_step(_THRESHOLDS, facts).target_fraction == Decimal("0.25")


def test_propose_step_refuses_other_argument_types() -> None:
    with pytest.raises(LadderError):
        propose_step(object(), _AT_BOUNDARY)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        propose_step(_THRESHOLDS, object())  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        propose_step(_THRESHOLDS, _AT_BOUNDARY, "INCIDENT")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# Demotion
# ---------------------------------------------------------------------------------------------


def test_a_demotion_is_immediate_even_when_every_condition_holds() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("0.50"))
    assert propose_step(_THRESHOLDS, facts, DemotionCondition("PROTECTION_INCIDENT")) == (
        LadderProposal(
            verdict=LadderVerdict.DEMOTE,
            current_fraction=Decimal("0.50"),
            target_fraction=Decimal("0.25"),
            days_at_step=45,
            reasons=(),
            demotion_code="PROTECTION_INCIDENT",
        )
    )


def test_a_demotion_does_not_wait_for_days_or_trades() -> None:
    facts = replace(
        _AT_BOUNDARY, current_fraction=Decimal("1.00"), now_exchange_ms=_START_MS, live_trades=0
    )
    proposal = propose_step(_THRESHOLDS, facts, DemotionCondition("LOSS_EVENT"))
    assert proposal.verdict is LadderVerdict.DEMOTE
    assert proposal.target_fraction == Decimal("0.50")
    assert proposal.days_at_step == 0


def test_a_demotion_at_the_first_step_has_no_target() -> None:
    proposal = propose_step(_THRESHOLDS, _AT_BOUNDARY, DemotionCondition("DRAWDOWN"))
    assert proposal.verdict is LadderVerdict.DEMOTE
    assert proposal.target_fraction is None


@pytest.mark.parametrize("code", ["", "lower", "HAS SPACE", "9LEADING", "A" * 65, 7])
def test_a_malformed_demotion_code_is_refused(code: object) -> None:
    with pytest.raises(LadderError):
        DemotionCondition(code)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The per-lineage start
# ---------------------------------------------------------------------------------------------

_LINEAGE: Final = LineageStart(multiplier=Decimal("0.5"), min_trades=100, min_days=14)


@pytest.mark.parametrize(
    ("trades", "days", "active"),
    [
        (0, 0, True),
        (99, 14, True),
        (100, 13, True),
        (99, 13, True),
        (100, 14, False),
        (5_000, 13, True),
        (99, 500, True),
        (101, 15, False),
    ],
)
def test_the_lineage_start_lasts_for_the_longer_of_trades_and_days(
    trades: int, days: int, active: bool
) -> None:
    assert lineage_start_active(_LINEAGE, trades, days) is active
    expected = Decimal("0.5") if active else Decimal(1)
    assert lineage_multiplier(_LINEAGE, trades, days) == expected


@pytest.mark.parametrize(
    ("field", "value"),
    [("multiplier", Decimal(0)), ("multiplier", 0.5), ("min_trades", 0), ("min_days", 0)],
)
def test_a_malformed_lineage_start_is_refused(field: str, value: object) -> None:
    with pytest.raises(LadderError):
        replace(_LINEAGE, **{field: value})  # type: ignore[arg-type]


def test_lineage_counts_are_validated() -> None:
    with pytest.raises(LadderError):
        lineage_start_active(_LINEAGE, -1, 14)
    with pytest.raises(LadderError):
        lineage_start_active(_LINEAGE, 100, lineage_days=True)
    with pytest.raises(LadderError):
        lineage_start_active(object(), 100, 14)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# BACKTEST consistency
# ---------------------------------------------------------------------------------------------


def test_the_haircut_is_the_plan_literal() -> None:
    assert BACKTEST_HAIRCUT == 0.5


def test_the_z_golden_computed_by_hand() -> None:
    # m_f 0.10, s_f 1.0, n_f 100; m_b 0.60, s_b 1.2, n_b 400.
    # numerator   = 0.10 - 0.5 * 0.60                 = -0.20
    # variance    = 1.0^2 / 100 + (0.5 * 1.2)^2 / 400 = 0.01 + 0.0009 = 0.0109
    # z           = -0.20 / sqrt(0.0109)              = -1.9156525704423...
    forward = SampleSummary(mean=0.10, deviation=1.0, count=100)
    backtest = SampleSummary(mean=0.60, deviation=1.2, count=400)
    by_hand = (0.10 - 0.5 * 0.60) / math.sqrt(1.0 * 1.0 / 100 + (0.5 * 1.2) * (0.5 * 1.2) / 400)
    z = consistency_z(forward, backtest)
    assert z is not None
    assert z == pytest.approx(by_hand, rel=1e-15)
    assert z == pytest.approx(-1.9156525704423, abs=1e-12)
    result = backtest_consistency(_Z, forward, backtest, 100)
    assert result.verdict is ConsistencyVerdict.CONSISTENT
    assert result.action is ConsistencyAction.NONE
    assert result.reason is ConsistencyReason.Z_AT_OR_ABOVE_MIN
    assert result.z == z


def test_a_forward_far_below_half_the_backtest_is_inconsistent_and_throttles() -> None:
    # numerator = -0.05 - 0.30 = -0.35; z = -0.35 / sqrt(0.0109) = -3.3523919982740...
    forward = SampleSummary(mean=-0.05, deviation=1.0, count=100)
    backtest = SampleSummary(mean=0.60, deviation=1.2, count=400)
    result = backtest_consistency(_Z, forward, backtest, 100)
    assert result.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
    assert result.action is ConsistencyAction.THROTTLE
    assert result.reason is ConsistencyReason.Z_BELOW_MIN
    assert result.z == pytest.approx(-3.352391998274, abs=1e-12)


def test_the_z_boundary_is_strict() -> None:
    # s_f 2, n_f 4 and s_b 0 make the variance exactly 1, so z is exactly m_f - 0.5 m_b.
    backtest = SampleSummary(mean=0.0, deviation=0.0, count=4)
    at = SampleSummary(mean=-2.33, deviation=2.0, count=4)
    below = SampleSummary(mean=math.nextafter(-2.33, -math.inf), deviation=2.0, count=4)
    assert consistency_z(at, backtest) == -2.33
    assert backtest_consistency(_Z, at, backtest, 100).verdict is ConsistencyVerdict.CONSISTENT
    assert (
        backtest_consistency(_Z, below, backtest, 100).verdict
        is ConsistencyVerdict.BACKTEST_INCONSISTENT
    )


def test_the_n_eff_boundary_is_99_against_100() -> None:
    forward = SampleSummary(mean=-0.05, deviation=1.0, count=100)
    backtest = SampleSummary(mean=0.60, deviation=1.2, count=400)
    under = backtest_consistency(_Z, forward, backtest, 99)
    assert under.verdict is ConsistencyVerdict.UNKNOWN
    assert under.action is ConsistencyAction.NONE
    assert under.reason is ConsistencyReason.N_EFF_BELOW_MIN
    assert under.z == pytest.approx(-3.352391998274, abs=1e-12)
    almost = backtest_consistency(_Z, forward, backtest, 99.999)
    assert almost.verdict is ConsistencyVerdict.UNKNOWN
    at = backtest_consistency(_Z, forward, backtest, 100)
    assert at.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
    assert at.action is ConsistencyAction.THROTTLE


def test_a_good_z_below_min_n_eff_is_unknown_never_a_pass() -> None:
    forward = SampleSummary(mean=0.50, deviation=1.0, count=100)
    backtest = SampleSummary(mean=0.60, deviation=1.2, count=400)
    result = backtest_consistency(_Z, forward, backtest, 99)
    assert result.verdict is ConsistencyVerdict.UNKNOWN
    assert result.reason is ConsistencyReason.N_EFF_BELOW_MIN
    assert backtest_consistency(_Z, forward, backtest, 100).verdict is (
        ConsistencyVerdict.CONSISTENT
    )


def test_zero_variance_is_unknown() -> None:
    forward = SampleSummary(mean=-5.0, deviation=0.0, count=100)
    backtest = SampleSummary(mean=0.60, deviation=0.0, count=400)
    assert consistency_z(forward, backtest) is None
    result = backtest_consistency(_Z, forward, backtest, 500)
    assert result.verdict is ConsistencyVerdict.UNKNOWN
    assert result.action is ConsistencyAction.NONE
    assert result.reason is ConsistencyReason.ZERO_VARIANCE
    assert result.z is None


@pytest.mark.parametrize(("n_f", "n_b"), [(0, 400), (1, 400), (100, 0), (100, 1)])
def test_a_sample_under_two_observations_is_unknown(n_f: int, n_b: int) -> None:
    forward = SampleSummary(mean=-5.0, deviation=1.0, count=n_f)
    backtest = SampleSummary(mean=0.60, deviation=1.2, count=n_b)
    result = backtest_consistency(_Z, forward, backtest, 500)
    assert result.verdict is ConsistencyVerdict.UNKNOWN
    assert result.reason is ConsistencyReason.SAMPLE_TOO_SMALL
    assert result.z is None


def test_an_overflowing_variance_is_unknown() -> None:
    forward = SampleSummary(mean=0.0, deviation=1e200, count=2)
    backtest = SampleSummary(mean=0.0, deviation=1.0, count=2)
    result = backtest_consistency(_Z, forward, backtest, 500)
    assert result.verdict is ConsistencyVerdict.UNKNOWN
    assert result.reason is ConsistencyReason.NOT_FINITE


@pytest.mark.parametrize(
    ("mean", "deviation", "count"),
    [
        (math.nan, 1.0, 10),
        (math.inf, 1.0, 10),
        (0.0, -1.0, 10),
        (0.0, math.nan, 10),
        (0.0, 1.0, -1),
        (0.0, 1.0, 10.0),
        (True, 1.0, 10),
        ("0", 1.0, 10),
    ],
)
def test_a_malformed_sample_is_refused(mean: object, deviation: object, count: object) -> None:
    with pytest.raises(LadderError):
        SampleSummary(mean=mean, deviation=deviation, count=count)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("z_min", "min_n_eff"),
    [(0.01, 100), (math.nan, 100), (-math.inf, 100), (-2.33, 0), (-2.33, True), ("-2.33", 100)],
)
def test_a_malformed_consistency_threshold_is_refused(z_min: object, min_n_eff: object) -> None:
    with pytest.raises(LadderError):
        ConsistencyThresholds(z_min=z_min, min_n_eff=min_n_eff)  # type: ignore[arg-type]


@pytest.mark.parametrize("n_eff", [-1, math.nan, math.inf, True, "100"])
def test_a_malformed_n_eff_is_refused(n_eff: object) -> None:
    sample = SampleSummary(mean=0.0, deviation=1.0, count=10)
    with pytest.raises(LadderError):
        backtest_consistency(_Z, sample, sample, n_eff)  # type: ignore[arg-type]


def test_backtest_consistency_refuses_other_argument_types() -> None:
    sample = SampleSummary(mean=0.0, deviation=1.0, count=10)
    with pytest.raises(LadderError):
        backtest_consistency(object(), sample, sample, 100)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        backtest_consistency(_Z, object(), sample, 100)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        backtest_consistency(_Z, sample, object(), 100)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The kernel only proposes (static)
# ---------------------------------------------------------------------------------------------


def _source() -> str:
    return _SOURCE.read_text(encoding="utf-8")


def test_the_module_names_no_limits_key() -> None:
    text = _source()
    assert "risk.limits" not in text
    assert "controlled_live_capital_fraction" not in text


def test_the_static_scan_reads_the_real_module() -> None:
    # Positive control of the scan above: the same text does contain what the kernel defines.
    text = _source()
    assert "def propose_step(" in text
    assert _SOURCE.samefile(str(live_ladder.__file__))


def test_the_module_imports_only_the_standard_library_and_the_domain_clock() -> None:
    imported: set[str] = set()
    for node in ast.walk(ast.parse(_source())):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            imported.add(str(node.module))
    assert imported == {
        "math",
        "re",
        "dataclasses",
        "decimal",
        "enum",
        "itertools",
        "typing",
        "trader_domain.clock",
    }


def test_no_function_returns_a_settings_row_or_takes_a_writer() -> None:
    tree = ast.parse(_source())
    functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
    assert {function.name for function in functions} >= {"propose_step", "backtest_consistency"}
    forbidden = ("human", "writer", "write", "setting", "row", "store", "journal", "audit")
    for function in functions:
        names = [function.name, *(argument.arg for argument in function.args.args)]
        returned = ast.unparse(function.returns) if function.returns is not None else ""
        for name in (*names, returned):
            assert not any(word in name.lower() for word in forbidden), (function.name, name)


def test_the_proposal_carries_no_key_actor_or_value_field() -> None:
    assert [field.name for field in fields(LadderProposal)] == [
        "verdict",
        "current_fraction",
        "target_fraction",
        "days_at_step",
        "reasons",
        "demotion_code",
    ]
