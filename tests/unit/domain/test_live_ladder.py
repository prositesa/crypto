"""BT21b: the automatic live ladder kernel and the BACKTEST consistency z (L0, pure).

Every threshold is the plan's literal (45 days, 100 trades, 0.10, 0.25, z -2.33, n_eff 100), never a
module constant, so a changed kernel is caught. The ladder is automatic (P12 AMENDMENT 1 Q15, P4
AMENDMENT 4): the kernel decides, the brains' review and the Freeze switch only withhold a step
up, steps down are immediate and a DRAWDOWN restart lands on the first step. The brains' review is
the closed BrainsReview: only NO_OBJECTION lets a step up through, and an absent, failed or
timed-out discussion (UNAVAILABLE) withholds it (readme-answers lines 195-197). Each of those
controls runs against the real kernel AND against a mutant recompiled from the real source with
one expression replaced (frozen ignored, objection ignored, unavailable ignored, restart to one
step below), which must turn it RED. The static tests at the end pin that the kernel's code names
no limits key (only the module docstring's debt note does) and that it has no writer.

r5a (the r1d review): an int too large for a float (10**400) is a LadderError, never a leaked
OverflowError, and an n_eff above the forward count is read as the forward count. The first r5a
version refused that n_eff on an n_eff <= n_f bound the learning plan does not give (section 5.2
floors only DEFF_hat at 1; HAC_factor has no floor and is below 1 on net negative
autocorrelation), so a plan-legal n_eff lost the lineage's consistency result, THROTTLE included
(the r5a re-review). Each rule has a control and a mutant (the wrap dropped, the clamp dropped,
the first r5a refusal restored, the sample-size rule dropped). Every expression and statement
selector is compared in the exact form ``ast.unparse`` writes and a census pins that each one
names exactly one node.
"""

import ast
import inspect
import math
import types
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from typing import Any, Final, cast

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import live_ladder
from trader_domain.live_ladder import (
    BACKTEST_HAIRCUT,
    MS_PER_DAY,
    BrainsReview,
    ConsistencyAction,
    ConsistencyReason,
    ConsistencyResult,
    ConsistencyThresholds,
    ConsistencyVerdict,
    DemotionCondition,
    DemotionKind,
    LadderDecision,
    LadderError,
    LadderReason,
    LadderThresholds,
    LadderVerdict,
    LineageStart,
    SampleSummary,
    StepFacts,
    backtest_consistency,
    base_fraction,
    consistency_z,
    decide_step,
    lineage_multiplier,
    lineage_start_active,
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
_ONE_STEP: Final = DemotionCondition(code="PROTECTION_INCIDENT", kind=DemotionKind.ONE_STEP)
_RESTART: Final = DemotionCondition(code="DRAWDOWN_RESUME", kind=DemotionKind.DRAWDOWN_RESTART)
# Each condition just past its passing boundary, alone, with the reason it reports.
_ONE_FAILING: Final = (
    ("now_exchange_ms", _START_MS + 45 * _DAY_MS - 1, LadderReason.DAYS_BELOW_MIN),
    ("live_trades", 99, LadderReason.TRADES_BELOW_MIN),
    ("live_lcb95", Decimal("-0.000001"), LadderReason.LCB95_NEGATIVE),
    ("drawdown_of_base", Decimal("0.100001"), LadderReason.DRAWDOWN_ABOVE_MAX),
    ("slip_model_error", Decimal("0.250001"), LadderReason.SLIP_MODEL_ERROR_ABOVE_MAX),
    ("incidents", 1, LadderReason.INCIDENTS_PRESENT),
    ("loss_event", True, LadderReason.LOSS_EVENT),
)
_NO_OBJECTION: Final = BrainsReview.NO_OBJECTION
_OBJECTS: Final = BrainsReview.OBJECTS
_UNAVAILABLE: Final = BrainsReview.UNAVAILABLE
# (brains_review, frozen) with the reasons they add, in the fixed order.
_WITHHOLDING_GATES: Final = (
    (_OBJECTS, False, (LadderReason.BRAINS_OBJECT,)),
    (_UNAVAILABLE, False, (LadderReason.BRAINS_UNAVAILABLE,)),
    (_NO_OBJECTION, True, (LadderReason.FROZEN,)),
    (_OBJECTS, True, (LadderReason.BRAINS_OBJECT, LadderReason.FROZEN)),
    (_UNAVAILABLE, True, (LadderReason.BRAINS_UNAVAILABLE, LadderReason.FROZEN)),
)
_EVERY_GATE: Final = ((_NO_OBJECTION, False, ()), *_WITHHOLDING_GATES)

_Decide = Callable[..., LadderDecision]
_Consistency = Callable[..., ConsistencyResult]


def _decide(
    facts: StepFacts,
    *,
    demotion: DemotionCondition | None = None,
    brains_review: BrainsReview = _NO_OBJECTION,
    frozen: bool = False,
) -> LadderDecision:
    """``decide_step`` on the plan thresholds. The defaults (no demotion, no objection, not
    frozen) belong to this test helper only: the kernel itself has none."""
    return decide_step(
        _THRESHOLDS, facts, demotion=demotion, brains_review=brains_review, frozen=frozen
    )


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
# The decision: step up or hold
# ---------------------------------------------------------------------------------------------


def test_every_condition_at_its_boundary_steps_up() -> None:
    assert _decide(_AT_BOUNDARY) == LadderDecision(
        verdict=LadderVerdict.STEP_UP,
        current_fraction=Decimal("0.10"),
        target_fraction=Decimal("0.25"),
        days_at_step=45,
        reasons=(),
        demotion_code=None,
        demotion_kind=None,
    )


@pytest.mark.parametrize(("field", "value", "reason"), _ONE_FAILING)
def test_one_condition_just_past_its_boundary_holds(
    field: str, value: object, reason: LadderReason
) -> None:
    facts = replace(_AT_BOUNDARY, **{field: value})  # type: ignore[arg-type]
    decision = _decide(facts)
    assert decision.verdict is LadderVerdict.HOLD
    assert decision.target_fraction is None
    assert decision.reasons == (reason,)
    assert decision.demotion_code is None
    assert decision.demotion_kind is None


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
    decision = _decide(facts)
    assert decision.verdict is LadderVerdict.HOLD
    assert decision.reasons == (
        LadderReason.DAYS_BELOW_MIN,
        LadderReason.TRADES_BELOW_MIN,
        LadderReason.LCB95_NEGATIVE,
        LadderReason.DRAWDOWN_ABOVE_MAX,
        LadderReason.SLIP_MODEL_ERROR_ABOVE_MAX,
        LadderReason.INCIDENTS_PRESENT,
        LadderReason.LOSS_EVENT,
    )
    assert decision.days_at_step == 44


@pytest.mark.parametrize(
    ("review", "reported", "excluded"),
    [
        (_OBJECTS, LadderReason.BRAINS_OBJECT, LadderReason.BRAINS_UNAVAILABLE),
        (_UNAVAILABLE, LadderReason.BRAINS_UNAVAILABLE, LadderReason.BRAINS_OBJECT),
    ],
)
def test_every_reason_at_once_follows_the_declaration_order(
    review: BrainsReview, reported: LadderReason, excluded: LadderReason
) -> None:
    # The top step, every criterion failing, the brains' review withholding and the switch on.
    # The two review reasons exclude each other: one review has one outcome.
    facts = StepFacts(
        current_fraction=Decimal("1.00"),
        step_started_exchange_ms=_START_MS,
        now_exchange_ms=_START_MS,
        live_trades=0,
        live_lcb95=Decimal(-1),
        drawdown_of_base=Decimal("0.5"),
        slip_model_error=Decimal(1),
        incidents=1,
        loss_event=True,
    )
    decision = _decide(facts, brains_review=review, frozen=True)
    assert decision.verdict is LadderVerdict.HOLD
    assert decision.reasons == tuple(reason for reason in LadderReason if reason is not excluded)
    assert decision.reasons[-3:] == (reported, LadderReason.FROZEN, LadderReason.TOP_STEP)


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
    decision = _decide(facts)
    assert decision.verdict is LadderVerdict.STEP_UP
    assert decision.target_fraction == above
    assert decision.current_fraction == current


def test_nothing_lies_above_the_top_step() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("1.00"))
    decision = _decide(facts)
    assert decision.verdict is LadderVerdict.HOLD
    assert decision.target_fraction is None
    assert decision.reasons == (LadderReason.TOP_STEP,)


def test_a_held_top_step_reports_its_conditions_and_the_top_last() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("1.00"), incidents=1)
    assert _decide(facts, frozen=True).reasons == (
        LadderReason.INCIDENTS_PRESENT,
        LadderReason.FROZEN,
        LadderReason.TOP_STEP,
    )


def test_a_fraction_off_the_ladder_is_refused() -> None:
    with pytest.raises(LadderError, match=r"not a step of the ladder"):
        _decide(replace(_AT_BOUNDARY, current_fraction=Decimal("0.30")))


def test_the_step_is_found_by_value_not_by_spelling() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("0.1"))
    assert _decide(facts).target_fraction == Decimal("0.25")


def test_decide_step_refuses_other_argument_types() -> None:
    gates = {"demotion": None, "brains_review": _NO_OBJECTION, "frozen": False}
    with pytest.raises(LadderError):
        decide_step(object(), _AT_BOUNDARY, **gates)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        decide_step(_THRESHOLDS, object(), **gates)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        _decide(_AT_BOUNDARY, demotion="INCIDENT")  # type: ignore[arg-type]


@pytest.mark.parametrize("review", [False, True, None, 0, "NO_OBJECTION", "OBJECTS", "UNAVAILABLE"])
def test_a_review_that_is_not_a_brains_review_is_refused(review: object) -> None:
    # The old bool, a missing value or the member's spelling never stands in for the closed type.
    with pytest.raises(LadderError, match=r"a brains review is a BrainsReview"):
        decide_step(_THRESHOLDS, _AT_BOUNDARY, demotion=None, brains_review=review, frozen=False)  # type: ignore[arg-type]


@pytest.mark.parametrize("frozen", [0, 1, None, "no"])
def test_a_switch_that_is_not_a_bool_is_refused(frozen: object) -> None:
    with pytest.raises(LadderError, match=r"frozen is a bool"):
        decide_step(
            _THRESHOLDS,
            _AT_BOUNDARY,
            demotion=None,
            brains_review=_NO_OBJECTION,
            frozen=frozen,  # type: ignore[arg-type]
        )


def test_the_gate_inputs_are_explicit_keyword_only_and_have_no_default() -> None:
    parameters = inspect.signature(decide_step).parameters
    assert list(parameters) == ["thresholds", "facts", "demotion", "brains_review", "frozen"]
    for name in ("demotion", "brains_review", "frozen"):
        assert parameters[name].kind is inspect.Parameter.KEYWORD_ONLY
        assert parameters[name].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        DemotionCondition("DRAWDOWN")  # type: ignore[call-arg]


def test_the_verdicts_reasons_reviews_and_demotion_kinds_are_pinned() -> None:
    assert [verdict.value for verdict in LadderVerdict] == ["STEP_UP", "HOLD", "DEMOTE"]
    assert [kind.value for kind in DemotionKind] == ["ONE_STEP", "DRAWDOWN_RESTART"]
    assert [review.value for review in BrainsReview] == [
        "NO_OBJECTION",
        "OBJECTS",
        "UNAVAILABLE",
    ]
    assert [reason.value for reason in LadderReason] == [
        "DAYS_BELOW_MIN",
        "TRADES_BELOW_MIN",
        "LCB95_NEGATIVE",
        "DRAWDOWN_ABOVE_MAX",
        "SLIP_MODEL_ERROR_ABOVE_MAX",
        "INCIDENTS_PRESENT",
        "LOSS_EVENT",
        "BRAINS_OBJECT",
        "BRAINS_UNAVAILABLE",
        "FROZEN",
        "TOP_STEP",
    ]


# ---------------------------------------------------------------------------------------------
# The brains' review and the Freeze switch only withhold a step up
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("brains_review", "frozen", "added"), _WITHHOLDING_GATES)
def test_a_review_or_the_switch_withholds_a_step_up_whose_criteria_hold(
    brains_review: BrainsReview, frozen: bool, added: tuple[LadderReason, ...]
) -> None:
    decision = _decide(_AT_BOUNDARY, brains_review=brains_review, frozen=frozen)
    assert decision.verdict is LadderVerdict.HOLD
    assert decision.target_fraction is None
    assert decision.reasons == added
    # The same facts step up with no objection and the switch off (the gates are the only
    # difference).
    assert _decide(_AT_BOUNDARY).verdict is LadderVerdict.STEP_UP


@pytest.mark.parametrize(("brains_review", "frozen", "added"), _EVERY_GATE)
@pytest.mark.parametrize(("field", "value", "reason"), _ONE_FAILING)
def test_no_gate_input_forces_a_step_up_when_a_criterion_fails(
    field: str,
    value: object,
    reason: LadderReason,
    brains_review: BrainsReview,
    frozen: bool,
    added: tuple[LadderReason, ...],
) -> None:
    facts = replace(_AT_BOUNDARY, **{field: value})  # type: ignore[arg-type]
    decision = _decide(facts, brains_review=brains_review, frozen=frozen)
    # Verdict and reasons are those of the failing criterion, plus only the added reasons.
    assert decision.verdict is LadderVerdict.HOLD
    assert decision.target_fraction is None
    assert decision.reasons == (reason, *added)
    assert decision.demotion_code is None
    assert decision.demotion_kind is None


def test_only_no_objection_lets_a_step_up_through() -> None:
    verdicts = {
        review: _decide(_AT_BOUNDARY, brains_review=review).verdict for review in BrainsReview
    }
    assert verdicts == {
        _NO_OBJECTION: LadderVerdict.STEP_UP,
        _OBJECTS: LadderVerdict.HOLD,
        _UNAVAILABLE: LadderVerdict.HOLD,
    }


def _frozen_withholds(decide: _Decide) -> bool:
    """Control: every criterion holds and the brains do not object, but the switch is on."""
    decision = decide(
        _THRESHOLDS, _AT_BOUNDARY, demotion=None, brains_review=_NO_OBJECTION, frozen=True
    )
    return (
        decision.verdict is LadderVerdict.HOLD
        and decision.target_fraction is None
        and decision.reasons == (LadderReason.FROZEN,)
    )


def _objection_withholds(decide: _Decide) -> bool:
    """Control: every criterion holds and the switch is off, but the brains object."""
    decision = decide(
        _THRESHOLDS, _AT_BOUNDARY, demotion=None, brains_review=_OBJECTS, frozen=False
    )
    return (
        decision.verdict is LadderVerdict.HOLD
        and decision.target_fraction is None
        and decision.reasons == (LadderReason.BRAINS_OBJECT,)
    )


def _unavailable_withholds(decide: _Decide) -> bool:
    """Control: every criterion holds and the switch is off, but the brains' discussion is
    absent, failed or timed out (UNAVAILABLE)."""
    decision = decide(
        _THRESHOLDS, _AT_BOUNDARY, demotion=None, brains_review=_UNAVAILABLE, frozen=False
    )
    return (
        decision.verdict is LadderVerdict.HOLD
        and decision.target_fraction is None
        and decision.reasons == (LadderReason.BRAINS_UNAVAILABLE,)
    )


def test_the_switch_withholds_a_step_up() -> None:
    assert _frozen_withholds(decide_step)


def test_the_objection_withholds_a_step_up() -> None:
    assert _objection_withholds(decide_step)


def test_an_unavailable_review_withholds_a_step_up() -> None:
    assert _unavailable_withholds(decide_step)


# ---------------------------------------------------------------------------------------------
# Demotion
# ---------------------------------------------------------------------------------------------


def test_a_demotion_is_immediate_even_when_every_condition_holds() -> None:
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("0.50"))
    assert _decide(facts, demotion=_ONE_STEP) == LadderDecision(
        verdict=LadderVerdict.DEMOTE,
        current_fraction=Decimal("0.50"),
        target_fraction=Decimal("0.25"),
        days_at_step=45,
        reasons=(),
        demotion_code="PROTECTION_INCIDENT",
        demotion_kind=DemotionKind.ONE_STEP,
    )


def test_a_demotion_does_not_wait_for_days_or_trades() -> None:
    facts = replace(
        _AT_BOUNDARY, current_fraction=Decimal("1.00"), now_exchange_ms=_START_MS, live_trades=0
    )
    decision = _decide(facts, demotion=DemotionCondition("LOSS_EVENT", DemotionKind.ONE_STEP))
    assert decision.verdict is LadderVerdict.DEMOTE
    assert decision.target_fraction == Decimal("0.50")
    assert decision.days_at_step == 0


def test_a_one_step_demotion_at_the_first_step_has_no_target() -> None:
    decision = _decide(_AT_BOUNDARY, demotion=DemotionCondition("DRAWDOWN", DemotionKind.ONE_STEP))
    assert decision.verdict is LadderVerdict.DEMOTE
    assert decision.target_fraction is None
    assert decision.demotion_kind is DemotionKind.ONE_STEP


@pytest.mark.parametrize(
    ("current", "below"),
    [
        (Decimal("0.10"), None),
        (Decimal("0.25"), Decimal("0.10")),
        (Decimal("0.50"), Decimal("0.25")),
        (Decimal("1.00"), Decimal("0.50")),
    ],
)
def test_a_one_step_demotion_lands_directly_below(current: Decimal, below: Decimal | None) -> None:
    decision = _decide(replace(_AT_BOUNDARY, current_fraction=current), demotion=_ONE_STEP)
    assert decision.verdict is LadderVerdict.DEMOTE
    assert decision.target_fraction == below
    assert decision.demotion_kind is DemotionKind.ONE_STEP


@pytest.mark.parametrize("current", _LADDER)
def test_a_drawdown_restart_lands_on_the_first_step_from_every_step(current: Decimal) -> None:
    decision = _decide(replace(_AT_BOUNDARY, current_fraction=current), demotion=_RESTART)
    assert decision == LadderDecision(
        verdict=LadderVerdict.DEMOTE,
        current_fraction=current,
        target_fraction=Decimal("0.10"),
        days_at_step=45,
        reasons=(),
        demotion_code="DRAWDOWN_RESUME",
        demotion_kind=DemotionKind.DRAWDOWN_RESTART,
    )


@pytest.mark.parametrize("frozen", [False, True])
@pytest.mark.parametrize("brains_review", list(BrainsReview))
@pytest.mark.parametrize(
    ("demotion", "target"), [(_ONE_STEP, Decimal("0.25")), (_RESTART, Decimal("0.10"))]
)
def test_neither_the_review_nor_the_switch_delays_a_demotion(
    demotion: DemotionCondition, target: Decimal, brains_review: BrainsReview, frozen: bool
) -> None:
    # UNAVAILABLE and OBJECTS withhold a step up only: a DEMOTE is the same whatever they say.
    facts = replace(_AT_BOUNDARY, current_fraction=Decimal("0.50"))
    decision = _decide(facts, demotion=demotion, brains_review=brains_review, frozen=frozen)
    assert decision == LadderDecision(
        verdict=LadderVerdict.DEMOTE,
        current_fraction=Decimal("0.50"),
        target_fraction=target,
        days_at_step=45,
        reasons=(),
        demotion_code=demotion.code,
        demotion_kind=demotion.kind,
    )


def _restart_lands_on_the_first_step(decide: _Decide) -> bool:
    """Control: a DRAWDOWN restart from every step of the ladder lands on its first step."""
    decisions = [
        decide(
            _THRESHOLDS,
            replace(_AT_BOUNDARY, current_fraction=step),
            demotion=_RESTART,
            brains_review=_NO_OBJECTION,
            frozen=False,
        )
        for step in _LADDER
    ]
    return all(
        decision.verdict is LadderVerdict.DEMOTE
        and decision.target_fraction == _LADDER[0]
        and decision.demotion_kind is DemotionKind.DRAWDOWN_RESTART
        for decision in decisions
    )


def _one_step_lands_directly_below(decide: _Decide) -> bool:
    """Control: a ONE_STEP demotion from every step lands directly below (None at the first)."""
    decisions = [
        decide(
            _THRESHOLDS,
            replace(_AT_BOUNDARY, current_fraction=step),
            demotion=_ONE_STEP,
            brains_review=_NO_OBJECTION,
            frozen=False,
        )
        for step in _LADDER
    ]
    verdicts = {decision.verdict for decision in decisions}
    targets = [decision.target_fraction for decision in decisions]
    return verdicts == {LadderVerdict.DEMOTE} and targets == [None, *_LADDER[:-1]]


def test_the_restart_lands_on_the_first_step() -> None:
    assert _restart_lands_on_the_first_step(decide_step)
    assert _one_step_lands_directly_below(decide_step)


@pytest.mark.parametrize("kind", ["ONE_STEP", None, 0])
def test_a_demotion_kind_that_is_not_a_demotion_kind_is_refused(kind: object) -> None:
    with pytest.raises(LadderError, match=r"a demotion kind is a DemotionKind"):
        DemotionCondition(code="DRAWDOWN", kind=kind)  # type: ignore[arg-type]


@pytest.mark.parametrize("code", ["", "lower", "HAS SPACE", "9LEADING", "A" * 65, 7])
def test_a_malformed_demotion_code_is_refused(code: object) -> None:
    with pytest.raises(LadderError):
        DemotionCondition(code, DemotionKind.ONE_STEP)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The mutants: each control above turns RED on a kernel recompiled with one expression changed
# ---------------------------------------------------------------------------------------------


_OBJECTION_CHECK: Final = "brains_review is BrainsReview.OBJECTS"
_RESTART_CHECK: Final = "kind is DemotionKind.DRAWDOWN_RESTART"
_CLAMP_CHECK: Final = "effective > forward.count"
_CLAMP_STATEMENT: Final = "effective = float(forward.count)"
_TOO_SMALL_CHECK: Final = "forward.count < MIN_SAMPLE"
_EXPRESSION_TARGETS: Final = (
    ("_withheld", _OBJECTION_CHECK),
    ("_demotion_target", _RESTART_CHECK),
    ("backtest_consistency", _CLAMP_CHECK),
    ("_z_or_reason", _TOO_SMALL_CHECK),
)
"""Every (helper, expression) a mutant in this file replaces by False."""
_LOAD_TARGETS: Final = (("_withheld", "frozen"), ("_withheld", "unheard"))
"""Every (helper, name) whose load a mutant in this file replaces by False."""
_STATEMENT_TARGETS: Final = (("backtest_consistency", _CLAMP_STATEMENT),)
"""Every (helper, statement) a mutant in this file replaces by a ``raise LadderError``."""
_FIRST_R5A_REFUSAL: Final = "n_eff must not exceed the forward count"
"""The message of the first r5a refusal, which the re-review found wrong (restored by a mutant)."""


class _FalseFor(ast.NodeTransformer):
    """Replaces each expression ``matches`` selects with the constant False and counts them."""

    def __init__(self, matches: Callable[[ast.expr], bool]) -> None:
        self._matches = matches
        self.replaced = 0

    def visit(self, node: ast.AST) -> ast.AST:
        if isinstance(node, ast.expr) and self._matches(node):
            self.replaced += 1
            return ast.copy_location(ast.Constant(value=False), node)
        visited: ast.AST = super().visit(node)
        return visited


class _Unwrap(ast.NodeTransformer):
    """Replaces each ``try`` statement whose one handler catches ``caught`` (no ``else``, no
    ``finally``) with its own body, so the guarded call runs unguarded, and counts them."""

    def __init__(self, caught: str) -> None:
        self._caught = caught
        self.replaced = 0

    def visit(self, node: ast.AST) -> ast.AST | list[ast.stmt]:
        if isinstance(node, ast.Try) and self._guards(node):
            self.replaced += 1
            return node.body
        visited: ast.AST = super().visit(node)
        return visited

    def _guards(self, node: ast.Try) -> bool:
        handlers = node.handlers
        if len(handlers) != 1 or handlers[0].type is None or node.orelse or node.finalbody:
            return False
        return ast.unparse(handlers[0].type) == self._caught


class _RaiseFor(ast.NodeTransformer):
    """Replaces each statement whose ``ast.unparse`` is ``statement`` (normalised) with
    ``raise LadderError(message)`` and counts them."""

    def __init__(self, statement: str, message: str) -> None:
        self._statement = _normalised_statement(statement)
        self._message = message
        self.replaced = 0

    def visit(self, node: ast.AST) -> ast.AST:
        if isinstance(node, ast.stmt) and ast.unparse(node) == self._statement:
            self.replaced += 1
            refusal = ast.parse(f"raise LadderError({self._message!r})").body[0]
            return ast.copy_location(refusal, node)
        visited: ast.AST = super().visit(node)
        return visited


_Replacer = _FalseFor | _Unwrap | _RaiseFor


def _normalised_statement(text: str) -> str:
    """The one statement ``text`` in the form ``ast.unparse`` writes for it."""
    (statement,) = ast.parse(text).body
    return ast.unparse(statement)


def _load_of(identifier: str) -> Callable[[ast.expr], bool]:
    return lambda node: (
        isinstance(node, ast.Name) and node.id == identifier and isinstance(node.ctx, ast.Load)
    )


def _normalised(text: str) -> str:
    """``text`` in the one form ``ast.unparse`` writes for it (``a and not b`` is
    ``a and (not b)``): the r4d GO LIVE target of the fill-calibration tests was spelt otherwise
    and matched zero nodes."""
    return ast.unparse(ast.parse(text, mode="eval").body)


def _source_is(text: str) -> Callable[[ast.expr], bool]:
    """Selects the expressions whose ``ast.unparse`` is ``text`` normalised, so a different
    spelling of the same expression never silently selects nothing."""
    target = _normalised(text)
    return lambda node: ast.unparse(node) == target


def _recompiled(entry: str, helper: str, replacer: _Replacer) -> Callable[..., Any]:
    """The module function ``entry`` over a copy of the module namespace in which the module
    function ``helper`` is recompiled from its real source with exactly ONE node replaced by
    ``replacer`` (``entry`` may be ``helper`` itself).

    Every module function is rebound to the copy, so a call from ``entry`` reaches the mutant.
    The copy keeps the real classes, so the mutant reads and returns the same records and differs
    from the kernel in that one node only.
    """
    tree = ast.parse(_source(), filename=str(_SOURCE))
    definition = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == helper
    )
    original = ast.unparse(definition)
    mutated = replacer.visit(definition)
    assert replacer.replaced == 1, (helper, replacer.replaced)
    assert isinstance(mutated, ast.FunctionDef)
    assert ast.unparse(mutated) != original
    module = ast.fix_missing_locations(ast.Module(body=[mutated], type_ignores=[]))
    compiled = compile(module, str(_SOURCE), "exec")
    code = next(
        constant
        for constant in compiled.co_consts
        if isinstance(constant, types.CodeType) and constant.co_name == helper
    )
    namespace = dict(vars(live_ladder))
    for name, value in vars(live_ladder).items():
        if isinstance(value, types.FunctionType) and value.__module__ == live_ladder.__name__:
            rebound = types.FunctionType(
                value.__code__, namespace, name, value.__defaults__, value.__closure__
            )
            rebound.__kwdefaults__ = value.__kwdefaults__
            namespace[name] = rebound
    namespace[helper] = types.FunctionType(code, namespace, helper)
    function: Callable[..., Any] = namespace[entry]
    return function


def _mutant(helper: str, matches: Callable[[ast.expr], bool]) -> _Decide:
    """``decide_step`` with exactly ONE expression of ``helper`` replaced by False."""
    return cast("_Decide", _recompiled("decide_step", helper, _FalseFor(matches)))


def _consistency_mutant(helper: str, replacer: _Replacer) -> _Consistency:
    """``backtest_consistency`` with exactly ONE node of ``helper`` replaced by ``replacer``."""
    return cast("_Consistency", _recompiled("backtest_consistency", helper, replacer))


def _decided_by(decide: _Decide, review: BrainsReview, *, frozen: bool) -> LadderDecision:
    """``decide`` on the facts at every boundary, no demotion, with this review and switch."""
    return decide(_THRESHOLDS, _AT_BOUNDARY, demotion=None, brains_review=review, frozen=frozen)


def test_the_switch_control_turns_red_when_frozen_is_ignored() -> None:
    mutant = _mutant("_withheld", _load_of("frozen"))
    assert not _frozen_withholds(mutant)
    # Only the switch is broken: the same mutant still honours both review outcomes.
    assert _objection_withholds(mutant)
    assert _unavailable_withholds(mutant)
    assert _decided_by(mutant, _NO_OBJECTION, frozen=True).verdict is LadderVerdict.STEP_UP


def test_the_objection_control_turns_red_when_the_objection_is_ignored() -> None:
    mutant = _mutant("_withheld", _source_is(_OBJECTION_CHECK))
    assert not _objection_withholds(mutant)
    # Only the objection is broken: the same mutant still honours UNAVAILABLE and the switch.
    assert _unavailable_withholds(mutant)
    assert _frozen_withholds(mutant)
    assert _decided_by(mutant, _OBJECTS, frozen=False).verdict is LadderVerdict.STEP_UP


def test_the_unavailable_control_turns_red_when_an_unheard_discussion_is_ignored() -> None:
    # The r3d finding: a missing, failed or timed-out discussion read as "no objection".
    mutant = _mutant("_withheld", _load_of("unheard"))
    assert not _unavailable_withholds(mutant)
    # Only UNAVAILABLE is broken: the same mutant still honours the objection and the switch.
    assert _objection_withholds(mutant)
    assert _frozen_withholds(mutant)
    assert _decided_by(mutant, _UNAVAILABLE, frozen=False).verdict is LadderVerdict.STEP_UP


def test_the_restart_control_turns_red_when_the_restart_goes_one_step_below() -> None:
    mutant = _mutant("_demotion_target", _source_is(_RESTART_CHECK))
    assert not _restart_lands_on_the_first_step(mutant)
    # Only the restart is broken: the same mutant still demotes one step correctly.
    assert _one_step_lands_directly_below(mutant)
    restart_from_half = mutant(
        _THRESHOLDS,
        replace(_AT_BOUNDARY, current_fraction=Decimal("0.50")),
        demotion=_RESTART,
        brains_review=_NO_OBJECTION,
        frozen=False,
    )
    assert restart_from_half.target_fraction == Decimal("0.25")


def test_every_mutant_selector_names_exactly_one_node() -> None:
    """The census of the selectors (the source read as text, nothing executed): each expression
    and statement target is spelt as ``ast.unparse`` writes it, and every selector, the two
    name loads, the one clamp statement and the one OverflowError wrap included, names exactly
    one node of its helper."""
    tree = ast.parse(_source(), filename=str(_SOURCE))
    helpers = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}

    def count(helper: str, matches: Callable[[ast.expr], bool]) -> int:
        nodes = ast.walk(helpers[helper])
        return sum(1 for node in nodes if isinstance(node, ast.expr) and matches(node))

    for helper, text in _EXPRESSION_TARGETS:
        assert _normalised(text) == text, text
        assert count(helper, _source_is(text)) == 1, (helper, text)
    for helper, name in _LOAD_TARGETS:
        assert count(helper, _load_of(name)) == 1, (helper, name)
    for helper, text in _STATEMENT_TARGETS:
        assert _normalised_statement(text) == text, text
        statements = [
            node
            for node in ast.walk(helpers[helper])
            if isinstance(node, ast.stmt) and ast.unparse(node) == text
        ]
        assert len(statements) == 1, (helper, text)
    wrap = _Unwrap("OverflowError")
    tries = [node for node in ast.walk(helpers["_number"]) if isinstance(node, ast.Try)]
    assert [wrap._guards(node) for node in tries] == [True]


def test_a_selector_that_names_no_node_is_refused_never_silently_unused() -> None:
    with pytest.raises(AssertionError, match=r"\('_withheld', 0\)"):
        _mutant("_withheld", _source_is("brains_review is BrainsReview.OBJECT"))
    with pytest.raises(AssertionError, match=r"\('_number', 0\)"):
        _consistency_mutant("_number", _Unwrap("ValueError"))
    with pytest.raises(AssertionError, match=r"\('backtest_consistency', 0\)"):
        _consistency_mutant("backtest_consistency", _RaiseFor("effective = forward.count", "x"))
    # Another spelling of the same expression is normalised and still selects its one node.
    respelt = "(effective) > (forward.count)"
    assert _normalised(respelt) == _CLAMP_CHECK
    mutant = _consistency_mutant("backtest_consistency", _FalseFor(_source_is(respelt)))
    assert not _n_eff_above_the_count_is_read_as_the_count(mutant)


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
    # s_f 10, n_f 100 and s_b 0 make the variance exactly 1 (10^2 / 100), so z is exactly
    # m_f - 0.5 m_b. n_f is 100 so that the n_eff of 100 is read in full: the kernel reads at
    # most n_f (r5a moved this fixture from s_f 2, n_f 4, whose n_eff of 100 is now read as 4).
    backtest = SampleSummary(mean=0.0, deviation=0.0, count=4)
    at = SampleSummary(mean=-2.33, deviation=10.0, count=100)
    below = SampleSummary(mean=math.nextafter(-2.33, -math.inf), deviation=10.0, count=100)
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
    # n_eff 100 = n_f (an n_eff above n_f is read as n_f; without a z it is not read at all)
    result = backtest_consistency(_Z, forward, backtest, 100)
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
    # n_eff 2 = n_f (an n_eff above n_f is read as n_f; without a z it is not read at all)
    result = backtest_consistency(_Z, forward, backtest, 2)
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
        # ints too large for a float (r1d MINOR 1): LadderError, never OverflowError
        (10**400, 1.0, 10),
        (-(10**400), 1.0, 10),
        (0.0, 10**400, 10),
        (0.0, 1.0, 10**400),
    ],
)
def test_a_malformed_sample_is_refused(mean: object, deviation: object, count: object) -> None:
    with pytest.raises(LadderError):
        SampleSummary(mean=mean, deviation=deviation, count=count)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("mean", "deviation", "count", "name"),
    [(10**400, 1.0, 10, "mean"), (0.0, 10**400, 10, "deviation"), (0.0, 1.0, 10**400, "count")],
)
def test_an_int_too_large_for_a_float_is_refused_by_name(
    mean: object, deviation: object, count: object, name: str
) -> None:
    with pytest.raises(LadderError, match=rf"^{name} must be finite$"):
        SampleSummary(mean=mean, deviation=deviation, count=count)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("z_min", "min_n_eff"),
    [(0.01, 100), (math.nan, 100), (-math.inf, 100), (-2.33, 0), (-2.33, True), ("-2.33", 100)],
)
def test_a_malformed_consistency_threshold_is_refused(z_min: object, min_n_eff: object) -> None:
    with pytest.raises(LadderError):
        ConsistencyThresholds(z_min=z_min, min_n_eff=min_n_eff)  # type: ignore[arg-type]


@pytest.mark.parametrize("n_eff", [-1, math.nan, math.inf, True, "100", 10**400, -(10**400)])
def test_a_malformed_n_eff_is_refused(n_eff: object) -> None:
    sample = SampleSummary(mean=0.0, deviation=1.0, count=10)
    with pytest.raises(LadderError):
        backtest_consistency(_Z, sample, sample, n_eff)  # type: ignore[arg-type]


# The n_eff clamp (r1d MINOR 2, corrected by the r5a re-review). The learning plan's n_eff is
# Kish(weights) / DEFF_hat / HAC_factor (section 5.2, lines 411-413) and floors only DEFF_hat at
# 1. The Newey-West HAC_factor 1 + 2 * sum((1 - k / (L + 1)) * rho_k) has no floor and is below 1
# on net negative autocorrelation (rho_1 -0.3 with L 1 gives 0.7); Kish of the decay weights
# (H 60 days over the 14-day window) is about 0.998 n, so DEFF 1 with HAC 0.98 already gives an
# n_eff of about 1.02 n: plan-legal and above n_f. The kernel reads min(n_eff, n_f): never more
# evidence than the forward sample holds, and never a refusal that would leave the lineage with
# no consistency result. The forward sample below gives z -3.35 against the backtest, a decisive
# BACKTEST_INCONSISTENT once the n_eff read reaches 100.
_N_EFF_FORWARD: Final = SampleSummary(mean=-0.05, deviation=1.0, count=100)
_N_EFF_SHORT: Final = SampleSummary(mean=-0.05, deviation=1.0, count=99)
_N_EFF_BACKTEST: Final = SampleSummary(mean=0.60, deviation=1.2, count=400)
_PLAN_LEGAL_ABOVE_N_F: Final = 101.8
"""About Kish 0.998 n / DEFF 1 / HAC 0.98 at n_f 100 (0.998 * 100 / 0.98 = 101.84)."""


def _below_min(forward: SampleSummary) -> ConsistencyResult:
    """UNKNOWN / N_EFF_BELOW_MIN with the z of ``forward`` against ``_N_EFF_BACKTEST``."""
    z = consistency_z(forward, _N_EFF_BACKTEST)
    assert z is not None
    return ConsistencyResult(
        ConsistencyVerdict.UNKNOWN, ConsistencyAction.NONE, ConsistencyReason.N_EFF_BELOW_MIN, z
    )


@pytest.mark.parametrize(
    ("count", "n_eff"),
    [
        (99, 100),
        (99, 100.000001),
        (99, 500),
        (10, 100),  # the r1d case: 100 effective observations out of 10
        (2, 1_000_000),
    ],
)
def test_an_n_eff_above_a_short_forward_count_is_read_as_the_count(
    count: int, n_eff: float
) -> None:
    # Each n_eff alone meets min_n_eff 100 and the forward count does not: the n_eff read (the
    # count) is below the minimum, so UNKNOWN with its z, never the verdict the n_eff would give.
    forward = SampleSummary(mean=-0.05, deviation=1.0, count=count)
    assert backtest_consistency(_Z, forward, _N_EFF_BACKTEST, n_eff) == _below_min(forward)


@pytest.mark.parametrize("n_eff", [100.000001, _PLAN_LEGAL_ABOVE_N_F, 101, 500])
def test_a_plan_legal_n_eff_above_a_full_forward_count_keeps_its_verdict(n_eff: float) -> None:
    # The r5a re-review: n_f 100 meets min_n_eff 100, so an n_eff above it (a HAC_factor below 1)
    # is read as 100 and keeps the protective THROTTLE, and a good forward stays CONSISTENT. The
    # first r5a version raised LadderError here and left the lineage with no result at all.
    at_count = backtest_consistency(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, 100)
    above = backtest_consistency(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, n_eff)
    assert above == at_count
    assert above.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
    assert above.action is ConsistencyAction.THROTTLE
    assert above.reason is ConsistencyReason.Z_BELOW_MIN
    good = SampleSummary(mean=0.50, deviation=1.0, count=100)
    consistent = backtest_consistency(_Z, good, _N_EFF_BACKTEST, n_eff)
    assert consistent.verdict is ConsistencyVerdict.CONSISTENT
    assert consistent == backtest_consistency(_Z, good, _N_EFF_BACKTEST, 100)


def test_the_n_eff_clamp_boundary_is_the_forward_count() -> None:
    # n_eff 100 is read in full at n_f 100 (decisive) and as 99 at n_f 99 (below min_n_eff).
    for n_eff in (100, 100.0):
        at = backtest_consistency(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, n_eff)
        assert at.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
        assert at.action is ConsistencyAction.THROTTLE
        assert at.reason is ConsistencyReason.Z_BELOW_MIN
        short = backtest_consistency(_Z, _N_EFF_SHORT, _N_EFF_BACKTEST, n_eff)
        assert short == _below_min(_N_EFF_SHORT)
    # below the count and below min_n_eff: read, and UNKNOWN as before
    under = backtest_consistency(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, 99)
    assert under.reason is ConsistencyReason.N_EFF_BELOW_MIN


def test_a_sample_without_a_z_keeps_its_reason_whatever_n_eff() -> None:
    # The clamp is read after the z rules: the paper-gate TOO_SMALL fixture (forward n 1, n_eff
    # 100.0) keeps SAMPLE_TOO_SMALL with no z, and a flat forward sample with an n_eff above its
    # count keeps ZERO_VARIANCE; neither is refused.
    too_small = SampleSummary(mean=0.5, deviation=1.0, count=1)
    assert backtest_consistency(_Z, too_small, _N_EFF_BACKTEST, 100.0) == ConsistencyResult(
        ConsistencyVerdict.UNKNOWN,
        ConsistencyAction.NONE,
        ConsistencyReason.SAMPLE_TOO_SMALL,
        None,
    )
    flat = SampleSummary(mean=-5.0, deviation=0.0, count=100)
    flat_backtest = SampleSummary(mean=0.60, deviation=0.0, count=400)
    assert backtest_consistency(_Z, flat, flat_backtest, 101) == ConsistencyResult(
        ConsistencyVerdict.UNKNOWN,
        ConsistencyAction.NONE,
        ConsistencyReason.ZERO_VARIANCE,
        None,
    )


def _outcome(consistency: _Consistency, forward: SampleSummary, n_eff: object) -> object:
    """``consistency`` of ``forward`` against ``_N_EFF_BACKTEST``; a refusal or a leaked
    OverflowError is returned as ``"<class>: <message>"`` so that a control compares it."""
    try:
        return consistency(_Z, forward, _N_EFF_BACKTEST, n_eff)
    except (LadderError, OverflowError) as error:
        return f"{type(error).__name__}: {error}"


def _n_eff_above_the_count_is_read_as_the_count(consistency: _Consistency) -> bool:
    """Control: n_eff 100 against a forward count of 99 is read as 99, below min_n_eff 100:
    UNKNOWN / N_EFF_BELOW_MIN with its z, never the decisive verdict an n_eff of 100 gives."""
    return _outcome(consistency, _N_EFF_SHORT, 100) == _below_min(_N_EFF_SHORT)


def _plan_legal_n_eff_above_the_count_throttles(consistency: _Consistency) -> bool:
    """Control: the plan-legal n_eff 101.8 against a forward count of 100 is read (as 100) and
    keeps its decisive THROTTLE; it is never refused."""
    result = _outcome(consistency, _N_EFF_FORWARD, _PLAN_LEGAL_ABOVE_N_F)
    return (
        isinstance(result, ConsistencyResult)
        and result.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
        and result.action is ConsistencyAction.THROTTLE
        and result.reason is ConsistencyReason.Z_BELOW_MIN
    )


def _n_eff_at_the_count_is_read(consistency: _Consistency) -> bool:
    """Control: n_eff 100 against a forward count of 100 is read (a decisive THROTTLE)."""
    result = _outcome(consistency, _N_EFF_FORWARD, 100)
    return (
        isinstance(result, ConsistencyResult)
        and result.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
        and result.action is ConsistencyAction.THROTTLE
    )


def _a_too_small_sample_is_unknown_whatever_n_eff(consistency: _Consistency) -> bool:
    """Control: a forward sample of one observation with n_eff 100 is UNKNOWN /
    SAMPLE_TOO_SMALL with no z (the sample-size rule comes before the n_eff read)."""
    too_small = SampleSummary(mean=0.5, deviation=1.0, count=1)
    return _outcome(consistency, too_small, 100.0) == ConsistencyResult(
        ConsistencyVerdict.UNKNOWN,
        ConsistencyAction.NONE,
        ConsistencyReason.SAMPLE_TOO_SMALL,
        None,
    )


def _a_huge_int_n_eff_is_refused(consistency: _Consistency) -> bool:
    """Control: an n_eff of 10**400 (too large for a float) is a LadderError, never a leaked
    OverflowError."""
    return _outcome(consistency, _N_EFF_FORWARD, 10**400) == "LadderError: n_eff must be finite"


def test_the_n_eff_and_overflow_controls_hold_on_the_real_kernel() -> None:
    assert _n_eff_above_the_count_is_read_as_the_count(backtest_consistency)
    assert _plan_legal_n_eff_above_the_count_throttles(backtest_consistency)
    assert _n_eff_at_the_count_is_read(backtest_consistency)
    assert _a_too_small_sample_is_unknown_whatever_n_eff(backtest_consistency)
    assert _a_huge_int_n_eff_is_refused(backtest_consistency)


def test_the_clamp_control_turns_red_when_the_clamp_is_dropped() -> None:
    mutant = _consistency_mutant("backtest_consistency", _FalseFor(_source_is(_CLAMP_CHECK)))
    assert not _n_eff_above_the_count_is_read_as_the_count(mutant)
    # The r1d defect: 100 effective observations out of 99 give a decisive verdict.
    over = mutant(_Z, _N_EFF_SHORT, _N_EFF_BACKTEST, 100)
    assert over.verdict is ConsistencyVerdict.BACKTEST_INCONSISTENT
    # Only the clamp is broken: the same mutant still keeps the plan-legal THROTTLE, reads n_eff
    # at the count, keeps a too small sample UNKNOWN and refuses an int too large for a float.
    assert _plan_legal_n_eff_above_the_count_throttles(mutant)
    assert _n_eff_at_the_count_is_read(mutant)
    assert _a_too_small_sample_is_unknown_whatever_n_eff(mutant)
    assert _a_huge_int_n_eff_is_refused(mutant)


def test_the_plan_legal_control_turns_red_when_the_first_r5a_refusal_is_restored() -> None:
    # The r5a re-review's defect: the clamp statement replaced by the first r5a refusal.
    mutant = _consistency_mutant(
        "backtest_consistency", _RaiseFor(_CLAMP_STATEMENT, _FIRST_R5A_REFUSAL)
    )
    assert not _plan_legal_n_eff_above_the_count_throttles(mutant)
    with pytest.raises(LadderError, match=r"^n_eff must not exceed the forward count$"):
        mutant(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, _PLAN_LEGAL_ABOVE_N_F)
    # Only the clamp body is changed: n_eff at the count is still read, a too small sample is
    # still UNKNOWN (the z rules come first) and an int too large for a float is still refused.
    assert _n_eff_at_the_count_is_read(mutant)
    assert _a_too_small_sample_is_unknown_whatever_n_eff(mutant)
    assert _a_huge_int_n_eff_is_refused(mutant)


def test_the_sample_size_control_turns_red_when_the_sample_size_rule_is_dropped() -> None:
    mutant = _consistency_mutant("_z_or_reason", _FalseFor(_source_is(_TOO_SMALL_CHECK)))
    assert not _a_too_small_sample_is_unknown_whatever_n_eff(mutant)
    # A one-observation forward sample now forms a z and its n_eff of 100 is read as 1.
    too_small = SampleSummary(mean=0.5, deviation=1.0, count=1)
    result = mutant(_Z, too_small, _N_EFF_BACKTEST, 100.0)
    assert result.reason is ConsistencyReason.N_EFF_BELOW_MIN
    assert result.z is not None
    # Only the forward sample-size rule is broken: the clamp, the plan-legal THROTTLE and the
    # read at the count still hold.
    assert _n_eff_above_the_count_is_read_as_the_count(mutant)
    assert _plan_legal_n_eff_above_the_count_throttles(mutant)
    assert _n_eff_at_the_count_is_read(mutant)
    assert _a_huge_int_n_eff_is_refused(mutant)


def test_the_overflow_control_turns_red_when_the_float_conversion_is_not_wrapped() -> None:
    # The r1d defect: float() of an int beyond the float range raises OverflowError.
    mutant = _consistency_mutant("_number", _Unwrap("OverflowError"))
    assert not _a_huge_int_n_eff_is_refused(mutant)
    with pytest.raises(OverflowError):
        mutant(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, 10**400)
    # Only the wrap is broken: the same mutant still refuses a NaN n_eff, still reads an n_eff
    # above the count as the count and still reads one at the count.
    with pytest.raises(LadderError, match=r"^n_eff must be finite$"):
        mutant(_Z, _N_EFF_FORWARD, _N_EFF_BACKTEST, math.nan)
    assert _n_eff_above_the_count_is_read_as_the_count(mutant)
    assert _plan_legal_n_eff_above_the_count_throttles(mutant)
    assert _n_eff_at_the_count_is_read(mutant)
    assert _a_too_small_sample_is_unknown_whatever_n_eff(mutant)


def test_backtest_consistency_refuses_other_argument_types() -> None:
    sample = SampleSummary(mean=0.0, deviation=1.0, count=10)
    with pytest.raises(LadderError):
        backtest_consistency(object(), sample, sample, 100)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        backtest_consistency(_Z, object(), sample, 100)  # type: ignore[arg-type]
    with pytest.raises(LadderError):
        backtest_consistency(_Z, sample, object(), 100)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------------------
# The kernel decides and writes nothing (static)
# ---------------------------------------------------------------------------------------------


def _source() -> str:
    return _SOURCE.read_text(encoding="utf-8")


_LIMITS_KEY_WORDS: Final = ("risk.limits", "controlled_live_capital_fraction")
_CONSUMED_KEY: Final = "risk.limits.controlled_live_capital_fraction"


def _after_the_module_docstring(text: str) -> str:
    """The source text after the module docstring: every line of code and every comment."""
    first = ast.parse(text).body[0]
    assert isinstance(first, ast.Expr)
    assert isinstance(first.value, ast.Constant)
    assert isinstance(first.value.value, str)
    assert first.lineno == 1
    assert first.end_lineno is not None
    return "".join(text.splitlines(keepends=True)[first.end_lineno :])


def _code_names_a_limits_key(text: str) -> bool:
    """True when the code or a comment (anything after the module docstring) names a limits key."""
    rest = _after_the_module_docstring(text)
    return any(word in rest for word in _LIMITS_KEY_WORDS)


def test_the_code_names_no_limits_key() -> None:
    # The kernel never writes or reads the key; only its debt note (the docstring) names it.
    assert not _code_names_a_limits_key(_source())


def test_the_debt_note_names_the_consumed_key_and_its_human_class() -> None:
    # Positive control of the scan above: the key IS in the source, in the module docstring only.
    doc = live_ladder.__doc__
    assert doc is not None
    assert _CONSUMED_KEY in doc
    assert "KeyClass.H" in doc
    assert "RISK_CONTROLLED_LIVE_CAPITAL_FRACTION" in doc
    assert _CONSUMED_KEY in _source()


@pytest.mark.parametrize(
    ("anchor", "insert"),
    [
        ("def decide_step(", f"_KEY = {_CONSUMED_KEY!r}\n\n\n"),
        ("    _check_inputs(thresholds", "    # writes controlled_live_capital_fraction\n"),
        ("    withheld = _withheld(", "    key = 'risk.limits.' + 'x'\n"),
    ],
)
def test_the_limits_key_scan_turns_red_on_a_key_in_the_code(anchor: str, insert: str) -> None:
    # Mutants of the real source: the key as a module constant, in a comment of the kernel and
    # as a built prefix inside the kernel. Each one turns the scan RED.
    text = _source()
    assert text.count(anchor) == 1
    mutated = text.replace(anchor, insert + anchor, 1)
    assert mutated != text
    assert _code_names_a_limits_key(mutated)


def test_the_static_scan_reads_the_real_module() -> None:
    # Positive control of the scan above: the same text does contain what the kernel defines.
    text = _source()
    assert "def decide_step(" in text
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
    assert {function.name for function in functions} >= {"decide_step", "backtest_consistency"}
    forbidden = ("human", "writer", "write", "setting", "row", "store", "journal", "audit")
    for function in functions:
        arguments = function.args
        every = (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
        names = [function.name, *(argument.arg for argument in every)]
        returned = ast.unparse(function.returns) if function.returns is not None else ""
        for name in (*names, returned):
            assert not any(word in name.lower() for word in forbidden), (function.name, name)


def test_the_decision_carries_no_key_actor_or_value_field() -> None:
    assert [field.name for field in fields(LadderDecision)] == [
        "verdict",
        "current_fraction",
        "target_fraction",
        "days_at_step",
        "reasons",
        "demotion_code",
        "demotion_kind",
    ]
