"""The Champion/Challenger verdict kernel (learning plan LE13a): trader_domain.promo_gate.

Synthetic cases with known answers; every oracle is spelled here with fractions.Fraction, never
with the product helpers. The M§37 golden (Sharpe up, return up, drawdown far up: no promotion),
CC3 (a better mean with 3% gap losses of -6R: the CVaR veto), a policy with any key missing or of
another type (SYS.POLICY_INCOMPLETE, nothing promoted), the approval switch, the five no-worse
members (REQUIRED grades the veto; the members cannot be waived, M§37: NOT_REQUIRED on a member is
SYS.POLICY_INCOMPLETE naming it, the LM24 control, and the golden PROMOTED once the drawdown veto
stops biting, the executed LM24 source mutant), the paired primary that refuses the waiver
(the M§37 superiority proof: a challenger only no worse than the champion is held), the veto
boundary at exactly the margin for every metric and both signs of the champion's value, the
paired primary's strict bound, e-BH against its thresholds (60, 30, 20 for three e-values at
level 0.05), its cap and refusals, inadmissible and pre-demotion evidence rows, the loss-event
hold, and a static scan of the module's imports and names.

Tests added or changed in rounds r3a, r4a and r5b are UNRUN-PENDING-LINUX: no test runs on the
Windows host.
"""

import ast
import itertools
import sys
import types
from collections.abc import Callable, Mapping, Sequence
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import pytest

from tests.architecture.rules.scope import LATER_PHASE_CLASSES
from trader_domain import promo_gate
from trader_domain.promo_gate import (
    KEY_CI_LEVEL,
    KEY_MAX_CHALLENGERS,
    KEY_MIN_IMPROVEMENT,
    KEY_NOWORSE_DRAWDOWN,
    KEY_NOWORSE_REGIME_ROBUSTNESS,
    KEY_NOWORSE_STABILITY,
    KEY_NOWORSE_TAIL_CVAR,
    KEY_REQUIRE_APPROVAL,
    KEY_TAIL_Q,
    NOWORSE_MEMBER_KEYS,
    NOWORSE_MEMBERS,
    POLICY_KEYS,
    Criterion,
    CriterionRow,
    EvidenceFlag,
    EvidenceRow,
    GateRefusal,
    NicheMetrics,
    PromoGateError,
    PromoPolicy,
    PromotionCase,
    PromotionVerdict,
    RowOutcome,
    Verdict,
    VerdictCode,
    champion_vetoes,
    cvar_r,
    e_bh,
    paired_primary,
    policy_from_values,
    promotion_verdict,
    tail_cvar,
)

D = Decimal
STEP: Final = D("0.000000000001")
ME: Final = "ch-a"

REQUIRED: Final = "REQUIRED"
WAIVED: Final = "NOT_REQUIRED"
"""The LR-25 waiver text. No key of the verdict kernel accepts it (M§37)."""

DEFAULTS: Final[Mapping[str, object]] = {
    "promo.gate.vs_champion.noworse_metrics": D("0.10"),
    "promo.gate.vs_champion.noworse_metrics.drawdown": REQUIRED,
    "promo.gate.vs_champion.noworse_metrics.tail_cvar": REQUIRED,
    "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag": REQUIRED,
    "promo.gate.vs_champion.noworse_metrics.stability": REQUIRED,
    "promo.gate.vs_champion.noworse_metrics.regime_robustness": REQUIRED,
    "promo.gate.vs_champion.min_improvement": D(0),
    "promo.tail_q": D("0.05"),
    "promo.max_concurrent_challengers": 3,
    "promo.ci_level": D("0.95"),
    "promo.require_user_approval": False,
}
"""The owner's proposed defaults (LR 8.3 as amended by plan 5.9), spelled independently, in the
reading order: the margin, its five members in LR 8.3 order, then the other keys."""

VETO_FIELDS: Final = (
    ("drawdown", Criterion.DRAWDOWN, True),
    ("cvar", Criterion.CVAR, True),
    ("cost_drag", Criterion.COST_DRAG, True),
    ("stability", Criterion.STABILITY, False),
    ("regime_robustness", Criterion.REGIME_ROBUSTNESS, False),
)
"""Field, its criterion row and whether a lower value is better (M§37, LR 8.1)."""

MEMBER_ROWS: Final = (
    ("promo.gate.vs_champion.noworse_metrics.drawdown", "drawdown", Criterion.DRAWDOWN),
    ("promo.gate.vs_champion.noworse_metrics.tail_cvar", "cvar", Criterion.CVAR),
    (
        "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag",
        "cost_drag",
        Criterion.COST_DRAG,
    ),
    ("promo.gate.vs_champion.noworse_metrics.stability", "stability", Criterion.STABILITY),
    (
        "promo.gate.vs_champion.noworse_metrics.regime_robustness",
        "regime_robustness",
        Criterion.REGIME_ROBUSTNESS,
    ),
)
"""Each member key of LR 8.3 (drawdown, tail CVaR, fee/slippage drag, stability, regime
robustness), the metric field it gates and its row, spelled independently of the module."""

WORSE: Final[Mapping[str, Decimal]] = {
    "drawdown": D("0.50"),
    "cvar": D("2.0"),
    "cost_drag": D("0.50"),
    "stability": D("0.10"),
    "regime_robustness": D("-0.50"),
}
"""A value of each metric beyond the 0.10 margin of ``_metrics()`` in its bad direction (bounds
0.11, 1.1, 0.22, 0.63 and 0.045)."""


def _policy(**changed: object) -> PromoPolicy:
    return policy_from_values({**DEFAULTS, **changed})


def _metrics(**changed: Any) -> NicheMetrics:
    base = NicheMetrics(
        drawdown=D("0.10"),
        cvar=D("1.0"),
        cost_drag=D("0.20"),
        stability=D("0.70"),
        regime_robustness=D("0.05"),
        sharpe=D("1.2"),
        net_return=D("0.30"),
    )
    return replace(base, **changed)


def _case(**changed: Any) -> PromotionCase:
    fields: dict[str, Any] = {
        "candidate": ME,
        "challenger": _metrics(),
        "champion": _metrics(),
        "paired_lcb": D("0.02"),
        "e_values": {ME: D(25)},
        "evidence": (EvidenceRow(1_000), EvidenceRow(2_000)),
        "last_demotion_ms": None,
        "loss_event_active": False,
        "raises_allocation": True,
    }
    return PromotionCase(**{**fields, **changed})


def _row(verdict: PromotionVerdict, criterion: Criterion) -> CriterionRow:
    (row,) = (row for row in verdict.rows if row.criterion is criterion)
    return row


def _refusal(error: pytest.ExceptionInfo[PromoGateError]) -> tuple[str, str | None]:
    return error.value.code.value, error.value.key


# --- the healthy control ------------------------------------------------------------------------


def test_a_challenger_that_meets_every_criterion_is_promoted_with_every_row_graded() -> None:
    verdict = promotion_verdict(_policy(), _case())

    assert (verdict.verdict, verdict.code) == (Verdict.PROMOTE, VerdictCode.CRITERIA_PASSED)
    assert verdict.failed == ()
    assert [row.criterion for row in verdict.rows] == [
        Criterion.EVIDENCE_PRESENT,
        Criterion.EVIDENCE_ADMISSIBLE,
        Criterion.EVIDENCE_AFTER_DEMOTION,
        Criterion.DRAWDOWN,
        Criterion.CVAR,
        Criterion.COST_DRAG,
        Criterion.STABILITY,
        Criterion.REGIME_ROBUSTNESS,
        Criterion.PAIRED_PRIMARY,
        Criterion.E_BH,
        Criterion.LOSS_EVENT_INACTIVE,
    ]
    assert {row.outcome for row in verdict.rows} == {RowOutcome.PASSED}


# --- M§37 golden and CC3 ------------------------------------------------------------------------


def test_m37_golden_sharpe_up_return_up_drawdown_far_up_is_not_promoted() -> None:
    champion = _metrics()
    challenger = _metrics(sharpe=D("2.4"), net_return=D("0.90"), drawdown=D("0.35"))

    verdict = promotion_verdict(_policy(), _case(challenger=challenger, champion=champion))

    assert (verdict.verdict, verdict.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert verdict.failed == (Criterion.DRAWDOWN,)
    row = _row(verdict, Criterion.DRAWDOWN)
    assert (row.observed, row.bound) == (D("0.35"), D("0.11"))
    # the same challenger with the champion's drawdown is promoted: the drawdown alone held it
    same_drawdown = replace(challenger, drawdown=champion.drawdown)
    assert promotion_verdict(_policy(), _case(challenger=same_drawdown)).verdict is Verdict.PROMOTE


def _cvar_oracle(outcomes: Sequence[Decimal], q: Fraction) -> Fraction:
    worst = -(-q.numerator * len(outcomes) // q.denominator)
    tail = sorted(Fraction(value) for value in outcomes)[:worst]
    return -sum(tail, Fraction(0)) / worst


def test_cc3_a_better_mean_with_three_percent_gap_losses_of_minus_6r_is_vetoed_on_cvar() -> None:
    champion_r = [D(-1)] * 40 + [D("1.5")] * 60
    challenger_r = [D(-6)] * 3 + [D(-1)] * 37 + [D("1.85")] * 58 + [D("1.35")] * 2
    champion_sum = sum((Fraction(value) for value in champion_r), Fraction(0))
    challenger_sum = sum((Fraction(value) for value in challenger_r), Fraction(0))
    assert (challenger_sum - champion_sum) / 100 == Fraction(5, 100)
    assert sum(1 for value in challenger_r if value == D(-6)) == 3
    policy = _policy()
    champion_cvar = tail_cvar(policy, champion_r)
    challenger_cvar = tail_cvar(policy, challenger_r)
    assert Fraction(champion_cvar) == _cvar_oracle(champion_r, Fraction(5, 100)) == 1
    assert Fraction(challenger_cvar) == _cvar_oracle(challenger_r, Fraction(5, 100)) == 4

    verdict = promotion_verdict(
        policy,
        _case(
            challenger=_metrics(cvar=challenger_cvar, net_return=D("0.55")),
            champion=_metrics(cvar=champion_cvar, net_return=D("0.50")),
            paired_lcb=D("0.01"),
        ),
    )

    assert verdict.verdict is Verdict.HOLD
    assert verdict.failed == (Criterion.CVAR,)


# --- the policy ---------------------------------------------------------------------------------


def test_the_policy_keys_are_exactly_the_eleven_consumed_keys_in_reading_order() -> None:
    """Mutant: a member key dropped from ``POLICY_KEYS`` or listed out of LR 8.3 order."""
    assert tuple(DEFAULTS) == POLICY_KEYS
    assert tuple(DEFAULTS) == (
        "promo.gate.vs_champion.noworse_metrics",
        "promo.gate.vs_champion.noworse_metrics.drawdown",
        KEY_NOWORSE_TAIL_CVAR,
        "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag",
        KEY_NOWORSE_STABILITY,
        KEY_NOWORSE_REGIME_ROBUSTNESS,
        "promo.gate.vs_champion.min_improvement",
        KEY_TAIL_Q,
        "promo.max_concurrent_challengers",
        KEY_CI_LEVEL,
        KEY_REQUIRE_APPROVAL,
    )
    assert tuple(key for key, _, _ in MEMBER_ROWS) == NOWORSE_MEMBER_KEYS
    assert NOWORSE_MEMBERS == (
        "drawdown",
        "tail_cvar",
        "fee_slippage_drag",
        "stability",
        "regime_robustness",
    )


def test_a_complete_policy_is_built_and_other_keys_are_ignored() -> None:
    policy = policy_from_values({**DEFAULTS, "promo.eval_interval_s": 86_400, "x": object()})

    assert policy == PromoPolicy(
        noworse_margin=D("0.10"),
        min_improvement=D(0),
        tail_q=D("0.05"),
        max_concurrent_challengers=3,
        ci_level=D("0.95"),
        require_user_approval=False,
    )
    assert Fraction(policy.alpha) == 1 - Fraction(95, 100)


@pytest.mark.parametrize("missing", list(DEFAULTS))
def test_each_missing_key_is_policy_incomplete_and_nothing_is_built(missing: str) -> None:
    values = {key: value for key, value in DEFAULTS.items() if key != missing}
    assert len(values) == len(DEFAULTS) - 1 == 10

    with pytest.raises(PromoGateError) as error:
        policy_from_values(values)

    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", missing)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("promo.gate.vs_champion.noworse_metrics", 0.10),
        ("promo.gate.vs_champion.noworse_metrics", "0.10"),
        ("promo.gate.vs_champion.noworse_metrics", D("-0.01")),
        ("promo.gate.vs_champion.noworse_metrics", D("NaN")),
        ("promo.gate.vs_champion.noworse_metrics", None),
        # the margin is a number, not a criterion: it is never waived
        ("promo.gate.vs_champion.noworse_metrics", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.noworse_metrics.drawdown", "required"),
        ("promo.gate.vs_champion.noworse_metrics.tail_cvar", "OPTIONAL"),
        ("promo.gate.vs_champion.noworse_metrics.fee_slippage_drag", True),
        ("promo.gate.vs_champion.noworse_metrics.stability", None),
        ("promo.gate.vs_champion.noworse_metrics.regime_robustness", D(1)),
        ("promo.gate.vs_champion.noworse_metrics.drawdown", ""),
        # the members are the M§37 vetoes: none of them is ever waived
        ("promo.gate.vs_champion.noworse_metrics.drawdown", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.noworse_metrics.tail_cvar", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.noworse_metrics.fee_slippage_drag", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.noworse_metrics.stability", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.noworse_metrics.regime_robustness", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.noworse_metrics.stability", "not_required"),
        ("promo.gate.vs_champion.min_improvement", 0),
        ("promo.gate.vs_champion.min_improvement", D("Infinity")),
        ("promo.gate.vs_champion.min_improvement", "REQUIRED"),
        ("promo.gate.vs_champion.min_improvement", "not_required"),
        # the paired primary is the M§37 superiority proof: it is never waived
        ("promo.gate.vs_champion.min_improvement", "NOT_REQUIRED"),
        ("promo.gate.vs_champion.min_improvement", None),
        ("promo.tail_q", D(0)),
        ("promo.tail_q", D(1)),
        ("promo.tail_q", 0.05),
        ("promo.tail_q", "NOT_REQUIRED"),
        ("promo.max_concurrent_challengers", True),
        ("promo.max_concurrent_challengers", D(3)),
        ("promo.max_concurrent_challengers", 0),
        ("promo.max_concurrent_challengers", "NOT_REQUIRED"),
        ("promo.ci_level", D(1)),
        ("promo.ci_level", D(0)),
        ("promo.ci_level", "0.95"),
        ("promo.ci_level", "NOT_REQUIRED"),
        ("promo.require_user_approval", 0),
        ("promo.require_user_approval", "false"),
        ("promo.require_user_approval", None),
        ("promo.require_user_approval", "NOT_REQUIRED"),
    ],
)
def test_a_wrongly_typed_or_out_of_domain_key_is_policy_incomplete(key: str, value: object) -> None:
    with pytest.raises(PromoGateError) as error:
        policy_from_values({**DEFAULTS, key: value})

    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", key)
    assert error.value.code is GateRefusal.POLICY_INCOMPLETE


def test_a_policy_built_directly_is_held_to_the_same_checks() -> None:
    bad: Any = 0.10
    with pytest.raises(PromoGateError) as error:
        replace(_policy(), noworse_margin=bad)

    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", "promo.gate.vs_champion.noworse_metrics")

    with pytest.raises(PromoGateError) as improvement:
        replace(_policy(), min_improvement=bad)
    assert _refusal(improvement) == (
        "SYS.POLICY_INCOMPLETE",
        "promo.gate.vs_champion.min_improvement",
    )
    # the paired primary has no waiver: None is a missing number, refused like any other value
    missing: Any = None
    with pytest.raises(PromoGateError) as absent:
        replace(_policy(), min_improvement=missing)
    assert _refusal(absent) == ("SYS.POLICY_INCOMPLETE", "promo.gate.vs_champion.min_improvement")


def test_the_verdict_refuses_anything_that_is_not_a_built_policy() -> None:
    not_a_policy: Any = dict(DEFAULTS)
    with pytest.raises(PromoGateError) as error:
        promotion_verdict(not_a_policy, _case())

    assert error.value.code is GateRefusal.INPUT


# --- the approval switch ------------------------------------------------------------------------


def test_the_approval_switch_turns_promote_into_await_approval_and_nothing_else() -> None:
    off = promotion_verdict(_policy(), _case())
    on = promotion_verdict(_policy(**{KEY_REQUIRE_APPROVAL: True}), _case())

    assert (off.verdict, off.code) == (Verdict.PROMOTE, VerdictCode.CRITERIA_PASSED)
    assert (on.verdict, on.code) == (Verdict.AWAIT_APPROVAL, VerdictCode.APPROVAL_PENDING)
    assert on.rows == off.rows
    # a held challenger stays held: the switch never upgrades a verdict
    held = _case(challenger=_metrics(drawdown=D("0.35")))
    assert promotion_verdict(_policy(**{KEY_REQUIRE_APPROVAL: True}), held).verdict is Verdict.HOLD


# --- the no-worse members: the M§37 vetoes cannot be waived (LR 8.3; M§37 over LR-25, row 9) --


@pytest.mark.parametrize(("key", "field", "criterion"), MEMBER_ROWS)
def test_a_member_grades_its_veto_and_its_waiver_is_refused_naming_its_key(
    key: str, field: str, criterion: Criterion
) -> None:
    """REQUIRED grades the member's veto row; NOT_REQUIRED on it is SYS.POLICY_INCOMPLETE naming
    exactly that key, so nothing is promoted. Fails on 23cd45a75 (the waived row was NOT_APPLIED
    and the challenger PROMOTED). Mutants: ``_policy_member`` accepting the waiver (the refusal
    half; shown RED by the guard ``waiver_refused`` and by the LM24 source mutant below); the
    veto rows rotated against the member keys (the HOLD half names another row)."""
    challenger = _metrics(**{field: WORSE[field]})
    waived = {**DEFAULTS, key: WAIVED}

    required = promotion_verdict(_policy(), _case(challenger=challenger))
    assert (required.verdict, required.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert required.failed == (criterion,)
    row = _row(required, criterion)
    assert (row.outcome, row.observed) == (RowOutcome.FAILED, WORSE[field])
    assert row.bound is not None

    with pytest.raises(PromoGateError) as error:
        policy_from_values(waived)
    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", key)


def _golden_case(module: types.ModuleType) -> Any:
    """The M§37 golden of plan LE13 built from ``module``'s own classes: Sharpe up, return up,
    drawdown far up (0.35 against the champion's 0.10: bound 0.11 at margin 0.10)."""
    metrics = module.NicheMetrics
    base = {
        "cvar": D("1.0"),
        "cost_drag": D("0.20"),
        "stability": D("0.70"),
        "regime_robustness": D("0.05"),
    }
    champion = metrics(drawdown=D("0.10"), sharpe=D("1.2"), net_return=D("0.30"), **base)
    golden = metrics(drawdown=D("0.35"), sharpe=D("2.4"), net_return=D("0.90"), **base)
    return module.PromotionCase(
        candidate=ME,
        challenger=golden,
        champion=champion,
        paired_lcb=D("0.02"),
        e_values={ME: D(25)},
        evidence=(module.EvidenceRow(1_000), module.EvidenceRow(2_000)),
        last_demotion_ms=None,
        loss_event_active=False,
        raises_allocation=True,
    )


def _lm24_outcome(module: types.ModuleType, member: str) -> tuple[str, str | None]:
    """The M§37 golden on a build of the kernel whose policy sets ``member`` to NOT_REQUIRED: the
    refusal ``(code, key)``, or ``("built", verdict)`` when the policy was built and graded."""
    values = {**DEFAULTS, member: WAIVED}
    try:
        policy = module.policy_from_values(values)
    except module.PromoGateError as error:
        return str(error.code.value), error.key
    return "built", str(module.promotion_verdict(policy, _golden_case(module)).verdict.value)


def test_lm24_a_waived_drawdown_member_is_policy_incomplete_and_the_golden_is_held() -> None:
    """LM24 (plan LE13: "promotion despite the drawdown veto"). NOT_REQUIRED on
    ``promo.gate.vs_champion.noworse_metrics.drawdown`` is SYS.POLICY_INCOMPLETE naming that key,
    so no policy value promotes the M§37 golden, and under the complete policy the golden is HOLD
    on the drawdown row alone. Fails on 23cd45a75, where the same policy was built and the golden
    PROMOTED. Mutants: the member waiver re-admitted (``_policy_member`` accepting
    ``NOT_REQUIRED``), shown RED on the mutated source by the next test (the refusal half); the
    drawdown veto made inert in ``champion_vetoes`` (``DRAWDOWN_VETO_INERT``), shown RED by
    ``test_lm24_goes_red_when_the_drawdown_veto_stops_biting`` (the HOLD half)."""
    expected = ("SYS.POLICY_INCOMPLETE", "promo.gate.vs_champion.noworse_metrics.drawdown")
    assert _lm24_outcome(promo_gate, KEY_NOWORSE_DRAWDOWN) == expected
    held = promotion_verdict(_policy(), _golden_case(promo_gate))
    assert (held.verdict, held.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert held.failed == (Criterion.DRAWDOWN,)


MEMBER_CHECK: Final = "    if type(value) is not str or value != MEMBER_REQUIRED:\n"
"""The exact test line of ``_policy_member`` that refuses every member value but ``REQUIRED``."""
MEMBER_WAIVER_READMITTED: Final = (
    '    if type(value) is not str or value not in {MEMBER_REQUIRED, "NOT_REQUIRED"}:\n'
)
"""The LM24 mutant of that line: the member waiver re-admitted (the reader of 23cd45a75)."""


def test_lm24_goes_red_when_the_member_waiver_is_re_admitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The LM24 control above, run on two builds of the module from the same source: the original
    refuses the waived drawdown member; the mutant builds the policy, so the control's expected
    refusal is not met (RED)."""
    source = MODULE.read_text(encoding="utf-8")
    assert source.count(MEMBER_CHECK) == 1
    original = _module_from(source, "promo_gate_lm24_original", monkeypatch)
    mutant = _module_from(
        source.replace(MEMBER_CHECK, MEMBER_WAIVER_READMITTED),
        "promo_gate_lm24_mutant",
        monkeypatch,
    )

    expected = ("SYS.POLICY_INCOMPLETE", "promo.gate.vs_champion.noworse_metrics.drawdown")
    assert _lm24_outcome(original, KEY_NOWORSE_DRAWDOWN) == expected
    assert _lm24_outcome(mutant, KEY_NOWORSE_DRAWDOWN) == ("built", "HOLD")
    assert _lm24_outcome(mutant, KEY_NOWORSE_DRAWDOWN) != expected


DRAWDOWN_VETO: Final = "            ok = observed <= bound\n"
"""The exact line of ``champion_vetoes`` that grades a lower-is-better veto (drawdown, CVaR and
cost drag) against its bound."""
DRAWDOWN_VETO_INERT: Final = (
    "            ok = observed <= bound or criterion is Criterion.DRAWDOWN\n"
)
"""The LM24 mutant as plan LE13 names it, "promotion despite the drawdown veto": the drawdown row
passes whatever the challenger's drawdown, every other veto still graded."""


def _golden_outcome(module: types.ModuleType) -> tuple[str, str, tuple[str, ...], str]:
    """The M§37 golden graded by ``module`` under the complete policy: (verdict, code, failed
    rows, outcome of the drawdown row)."""
    verdict = module.promotion_verdict(module.policy_from_values(DEFAULTS), _golden_case(module))
    (drawdown,) = (row for row in verdict.rows if row.criterion is module.Criterion.DRAWDOWN)
    failed = tuple(str(criterion.value) for criterion in verdict.failed)
    return str(verdict.verdict.value), str(verdict.code.value), failed, str(drawdown.outcome.value)


def test_lm24_goes_red_when_the_drawdown_veto_stops_biting(monkeypatch: pytest.MonkeyPatch) -> None:
    """LM24 as plan LE13 defines it ("promotion despite the drawdown veto"), executed (review p16
    r4a MINOR 3). The golden is the case of the M§37 test
    ``test_m37_golden_sharpe_up_return_up_drawdown_far_up_is_not_promoted`` (asserted equal
    below), built from each module's own classes. It fails the drawdown row alone: drawdown 0.35
    against the bound 0.11, every other veto equal to the champion's, the paired lower bound 0.02
    above the minimum 0, the e-value 25 selected at level 0.05, no loss event. On the original
    build it is HOLD with ``drawdown_noworse`` FAILED; on the mutant ``DRAWDOWN_VETO_INERT`` the
    drawdown veto no longer bites and the same golden is PROMOTE, so the HOLD half of the golden
    and of the LM24 control above turns RED."""
    golden = _metrics(sharpe=D("2.4"), net_return=D("0.90"), drawdown=D("0.35"))
    assert _golden_case(promo_gate) == _case(challenger=golden, champion=_metrics())
    source = MODULE.read_text(encoding="utf-8")
    assert source.count(DRAWDOWN_VETO) == 1
    mutated = source.replace(DRAWDOWN_VETO, DRAWDOWN_VETO_INERT)
    assert isinstance(compile(mutated, str(MODULE), "exec"), types.CodeType)
    original = _module_from(source, "promo_gate_lm24_veto_original", monkeypatch)
    mutant = _module_from(mutated, "promo_gate_lm24_veto_mutant", monkeypatch)

    held = ("HOLD", "CRITERIA_FAILED", ("drawdown_noworse",), "FAILED")
    assert _golden_outcome(promo_gate) == held
    assert _golden_outcome(original) == held
    assert _golden_outcome(mutant) == ("PROMOTE", "CRITERIA_PASSED", (), "PASSED")
    assert _golden_outcome(mutant) != held


def test_m37_golden_cannot_be_promoted_by_waiving_any_member() -> None:
    """The M§37 golden is held by the drawdown veto, and no member's waiver is read: each
    member's NOT_REQUIRED is refused naming that member before any verdict. Fails on 23cd45a75,
    where the drawdown member's waiver PROMOTED the golden. Mutant: ``_policy_member`` accepting
    the waiver (every outcome becomes "built": RED, shown by the guard ``waiver_refused``)."""
    held = promotion_verdict(_policy(), _golden_case(promo_gate))
    assert (held.verdict, held.failed) == (Verdict.HOLD, (Criterion.DRAWDOWN,))

    outcomes = {key: _lm24_outcome(promo_gate, key) for key in NOWORSE_MEMBER_KEYS}
    assert outcomes == {key: ("SYS.POLICY_INCOMPLETE", key) for key in NOWORSE_MEMBER_KEYS}


def test_every_member_waived_is_refused_at_the_first_member_and_the_vetoes_hold() -> None:
    """A policy waiving all five vetoes is refused naming the first member in reading order
    (drawdown), so no challenger is judged on the paired lower bound and the e-value alone
    (profit signals). Under the complete policy a challenger with drawdown 0.90, cvar 9, cost
    drag 5 and stability 0 fails each veto it breaches. Fails on 23cd45a75 (that challenger
    PROMOTED). Mutant: ``_policy_member`` accepting the waiver (the refusal half; guard
    ``waiver_refused``)."""
    terrible = _metrics(drawdown=D("0.90"), cvar=D(9), cost_drag=D(5), stability=D(0))
    all_waived = {**DEFAULTS, **dict.fromkeys(NOWORSE_MEMBER_KEYS, WAIVED)}

    with pytest.raises(PromoGateError) as error:
        policy_from_values(all_waived)
    assert _refusal(error) == (
        "SYS.POLICY_INCOMPLETE",
        "promo.gate.vs_champion.noworse_metrics.drawdown",
    )

    verdict = promotion_verdict(_policy(), _case(challenger=terrible))
    assert (verdict.verdict, verdict.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert verdict.failed == (
        Criterion.DRAWDOWN,
        Criterion.CVAR,
        Criterion.COST_DRAG,
        Criterion.STABILITY,
    )


def test_the_paired_primary_cannot_be_waived_and_a_merely_no_worse_challenger_is_held() -> None:
    """M§37: "the Challenger must prove superiority before replacing the Champion" (LR-24 b). The
    reader refuses ``NOT_REQUIRED`` on ``min_improvement`` with ``SYS.POLICY_INCOMPLETE`` naming
    the key; with every member waived as well, the first waived key in reading order (the
    drawdown member) is named. A challenger equal to the champion (no improvement) is held on the
    graded paired-primary row. Fails on 0eaf35fba, whose ``_policy_criterion`` read the waiver as
    None and whose ``_paired_row`` then made the row NOT_APPLIED. Mutants: ``min_improvement``
    read with a waivable reader and the field typed ``Decimal | None`` (the refusal half turns
    RED); the paired-primary row made NOT_APPLIED whatever the policy says (the HOLD half)."""
    improvement_waived = {**DEFAULTS, "promo.gate.vs_champion.min_improvement": WAIVED}
    every_waiver = {
        **DEFAULTS,
        **dict.fromkeys(NOWORSE_MEMBER_KEYS, WAIVED),
        "promo.gate.vs_champion.min_improvement": WAIVED,
    }

    with pytest.raises(PromoGateError) as error:
        policy_from_values(improvement_waived)
    assert _refusal(error) == ("SYS.POLICY_INCOMPLETE", "promo.gate.vs_champion.min_improvement")
    with pytest.raises(PromoGateError) as everything:
        policy_from_values(every_waiver)
    assert _refusal(everything) == (
        "SYS.POLICY_INCOMPLETE",
        "promo.gate.vs_champion.noworse_metrics.drawdown",
    )

    verdict = promotion_verdict(_policy(), _case(paired_lcb=D(0)))
    assert (verdict.verdict, verdict.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert verdict.failed == (Criterion.PAIRED_PRIMARY,)
    row = _row(verdict, Criterion.PAIRED_PRIMARY)
    assert (row.outcome, row.observed, row.bound) == (RowOutcome.FAILED, D(0), D(0))
    # the same challenger proving superiority by one step above the minimum is promoted
    better = promotion_verdict(_policy(), _case(paired_lcb=STEP))
    assert (better.verdict, better.failed) == (Verdict.PROMOTE, ())


def _vetoes_refuse_a_waiver_keyword() -> bool:
    """Run ``champion_vetoes`` with the ``waived`` keyword of 23cd45a75: True when it is refused."""
    waiver: dict[str, Any] = {"waived": frozenset({Criterion.DRAWDOWN})}
    challenger = _metrics(drawdown=WORSE["drawdown"])
    try:
        promo_gate.champion_vetoes(challenger, _metrics(), D("0.10"), **waiver)
    except TypeError:
        return True
    return False


def test_no_caller_can_hand_the_kernel_a_member_waiver() -> None:
    """The waiver path of 23cd45a75 is removed, so no caller can re-admit it: ``champion_vetoes``
    refuses a ``waived`` keyword, a ``CriterionRow`` has exactly its four fields, ``PromoPolicy``
    has no member field and a verdict carries no ``waived`` list. Mutants: a waiver-taking
    ``champion_vetoes`` restored (RED, shown by the guard ``no_waiver_keyword``);
    ``CriterionRow.waived`` or ``PromoPolicy.drawdown_required`` restored (the field lists)."""
    assert _vetoes_refuse_a_waiver_keyword()
    assert [field.name for field in fields(CriterionRow)] == [
        "criterion",
        "outcome",
        "observed",
        "bound",
    ]
    assert [field.name for field in fields(PromoPolicy)] == [
        "noworse_margin",
        "min_improvement",
        "tail_q",
        "max_concurrent_challengers",
        "ci_level",
        "require_user_approval",
    ]
    row_waiver: dict[str, Any] = {"waived": True}
    with pytest.raises(TypeError):
        CriterionRow(Criterion.DRAWDOWN, RowOutcome.NOT_APPLIED, **row_waiver)
    assert not hasattr(promotion_verdict(_policy(), _case()), "waived")


def _member_waiver_refused() -> bool:
    """Each member's NOT_REQUIRED is refused naming exactly that member; no policy is built."""
    for key in NOWORSE_MEMBER_KEYS:
        values = {**DEFAULTS, key: WAIVED}
        try:
            policy_from_values(values)
        except PromoGateError as error:
            if (error.code, error.key) != (GateRefusal.POLICY_INCOMPLETE, key):
                return False
        else:
            return False
    return True


def _member_requirement_graded() -> bool:
    """The complete policy is built and a REQUIRED member grades its veto (stability: HOLD)."""
    challenger = _metrics(stability=WORSE["stability"])
    try:
        verdict = promotion_verdict(_policy(), _case(challenger=challenger))
    except PromoGateError:
        return False
    return verdict.failed == (Criterion.STABILITY,)


def _member_reader_accepts_anything(values: Mapping[str, object], key: str) -> None:
    """Mutant of ``_policy_member``: the member waiver re-admitted (any value is read)."""
    del values, key


def _member_reader_refuses_everything(values: Mapping[str, object], key: str) -> None:
    """Mutant of ``_policy_member``: ``REQUIRED`` refused as well (no policy can be built)."""
    del values
    raise PromoGateError(GateRefusal.POLICY_INCOMPLETE, key)


SWAPPED_MEMBER_KEYS: Final = (
    "promo.gate.vs_champion.noworse_metrics.drawdown",
    "promo.gate.vs_champion.noworse_metrics.drawdown",
    "promo.gate.vs_champion.noworse_metrics.fee_slippage_drag",
    KEY_NOWORSE_STABILITY,
    KEY_NOWORSE_REGIME_ROBUSTNESS,
)
"""Mutant of ``NOWORSE_MEMBER_KEYS``: two members read from the same key (tail_cvar unread)."""
NO_WAIVER: Final[frozenset[Criterion]] = frozenset()


def _waiver_taking_vetoes(
    challenger: NicheMetrics,
    champion: NicheMetrics | None,
    margin: Decimal,
    *,
    waived: frozenset[Criterion] = NO_WAIVER,
) -> tuple[CriterionRow, ...]:
    """Mutant of ``champion_vetoes``: the ``waived`` keyword of 23cd45a75 restored."""
    rows = champion_vetoes(challenger, champion, margin)
    return tuple(
        CriterionRow(row.criterion, RowOutcome.NOT_APPLIED, row.observed)
        if row.criterion in waived
        else row
        for row in rows
    )


MEMBER_GUARDS: Final[list[tuple[str, Callable[[], bool], str, object]]] = [
    ("waiver_refused", _member_waiver_refused, "_policy_member", _member_reader_accepts_anything),
    ("own_key", _member_waiver_refused, "NOWORSE_MEMBER_KEYS", SWAPPED_MEMBER_KEYS),
    (
        "requirement_graded",
        _member_requirement_graded,
        "_policy_member",
        _member_reader_refuses_everything,
    ),
    (
        "no_waiver_keyword",
        _vetoes_refuse_a_waiver_keyword,
        "champion_vetoes",
        _waiver_taking_vetoes,
    ),
]
"""Each member control, the module attribute its mutant replaces, and that mutant."""


@pytest.mark.parametrize(("name", "control"), [(guard[0], guard[1]) for guard in MEMBER_GUARDS])
def test_each_member_control_holds_on_the_real_kernel(
    name: str, control: Callable[[], bool]
) -> None:
    assert control(), name


@pytest.mark.parametrize(("name", "control", "attribute", "mutant"), MEMBER_GUARDS)
def test_each_member_control_goes_red_under_its_mutant(
    name: str,
    control: Callable[[], bool],
    attribute: str,
    mutant: object,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert hasattr(promo_gate, attribute), attribute
    monkeypatch.setattr(promo_gate, attribute, mutant)
    assert not control(), name


# --- the vetoes: the boundary at exactly the margin ---------------------------------------------


def _bound_oracle(reference: Decimal, margin: Decimal, *, lower_is_better: bool) -> Fraction:
    slack = Fraction(margin) * abs(Fraction(reference))
    return Fraction(reference) + slack if lower_is_better else Fraction(reference) - slack


@pytest.mark.parametrize(("field", "criterion", "lower_is_better"), VETO_FIELDS)
@pytest.mark.parametrize("reference", [D("0.40"), D("-0.50"), D(0)])
def test_each_veto_passes_at_exactly_the_margin_and_fails_one_step_beyond(
    field: str, criterion: Criterion, lower_is_better: bool, reference: Decimal
) -> None:
    if field == "drawdown" and reference < 0:
        # a drawdown is a non-negative magnitude: a negative champion value is refused, not graded
        with pytest.raises(PromoGateError) as refused:
            _metrics(drawdown=reference)
        assert _refusal(refused) == (GateRefusal.INPUT.value, None)
        return
    margin = D("0.10")
    bound = _bound_oracle(reference, margin, lower_is_better=lower_is_better)
    at_bound = D(bound.numerator) / D(bound.denominator)
    assert Fraction(at_bound) == bound
    beyond = at_bound + STEP if lower_is_better else at_bound - STEP
    champion = _metrics(**{field: reference})

    outcomes = {}
    for label, value in (("at", at_bound), ("beyond", beyond)):
        rows = champion_vetoes(_metrics(**{field: value}), champion, margin)
        assert [row.criterion for row in rows] == [name for _, name, _ in VETO_FIELDS]
        (row,) = (row for row in rows if row.criterion is criterion)
        assert row.bound is not None
        assert (row.observed, Fraction(row.bound)) == (value, bound)
        outcomes[label] = row.outcome
        others = {other.outcome for other in rows if other.criterion is not criterion}
        assert others == {RowOutcome.PASSED}
        verdict = promotion_verdict(
            _policy(), _case(challenger=_metrics(**{field: value}), champion=champion)
        )
        assert verdict.failed == (() if label == "at" else (criterion,))
        assert verdict.verdict is (Verdict.PROMOTE if label == "at" else Verdict.HOLD)

    assert outcomes == {"at": RowOutcome.PASSED, "beyond": RowOutcome.FAILED}


def test_a_negative_regime_robustness_is_held_to_a_bound_below_the_champion() -> None:
    champion = _metrics(regime_robustness=D("-0.50"))

    def outcome(value: str) -> RowOutcome:
        rows = champion_vetoes(_metrics(regime_robustness=D(value)), champion, D("0.10"))
        return rows[-1].outcome

    # -0.50 - 0.10 * |-0.50| = -0.55: a signed margin (-0.50 * 0.90) would put the bound at
    # -0.45 and refuse the champion's own value
    assert outcome("-0.50") is RowOutcome.PASSED
    assert outcome("-0.55") is RowOutcome.PASSED
    assert outcome("-0.550001") is RowOutcome.FAILED
    assert outcome("-0.45") is RowOutcome.PASSED


def test_a_zero_margin_passes_equal_values_only() -> None:
    champion = _metrics()
    assert {row.outcome for row in champion_vetoes(_metrics(), champion, D(0))} == {
        RowOutcome.PASSED
    }
    worse = champion_vetoes(_metrics(drawdown=D("0.10") + STEP), champion, D(0))
    assert [row.criterion for row in worse if row.outcome is RowOutcome.FAILED] == [
        Criterion.DRAWDOWN
    ]


def test_sharpe_and_return_are_carried_and_never_gated() -> None:
    plain = promotion_verdict(_policy(), _case())
    poor = _metrics(sharpe=D("-9"), net_return=D("-0.99"))
    absent = _metrics(sharpe=None, net_return=None)

    assert promotion_verdict(_policy(), _case(challenger=poor)) == plain
    assert promotion_verdict(_policy(), _case(challenger=absent)) == plain


@pytest.mark.parametrize("bad", [0.1, "0.1", None, D("NaN"), 1])
def test_metrics_refuse_a_value_that_is_not_a_finite_decimal(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        _metrics(drawdown=bad)
    assert error.value.code is GateRefusal.INPUT


# --- the sign convention of the lower-is-better vetoes -------------------------------------------

DRAWDOWN_REFUSAL: Final = (
    "        if self.drawdown < _ZERO:\n            _refuse(GateRefusal.INPUT)\n"
)
"""The exact refusal lines of ``NicheMetrics.__post_init__`` the mutant control removes."""


def _negative_drawdown_case(module: types.ModuleType) -> tuple[str, RowOutcome | None]:
    """The measured r1a case on a given build of the module: challenger drawdown -0.5 against a
    champion's -0.1 at margin 0.10. Returns the refusal code, or the drawdown row's outcome."""
    metrics = module.NicheMetrics
    base = {"cvar": D("1.0"), "cost_drag": D("0.20"), "stability": D("0.70")}
    base["regime_robustness"] = D("0.05")
    try:
        challenger = metrics(drawdown=D("-0.5"), **base)
        champion = metrics(drawdown=D("-0.1"), **base)
    except module.PromoGateError as error:
        return str(error.code.value), None
    rows = module.champion_vetoes(challenger, champion, D("0.10"))
    return "graded", rows[0].outcome


def _module_from(source: str, name: str, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = str(MODULE)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(source, str(MODULE), "exec"), module.__dict__)  # noqa: S102
    return module


def test_a_negative_drawdown_is_refused_not_compared() -> None:
    # r1a measured: bound = -0.1 + 0.10 * 0.1 = -0.09 and -0.5 <= -0.09 was PASSED
    assert _bound_oracle(D("-0.1"), D("0.10"), lower_is_better=True) == Fraction(-9, 100)
    assert _negative_drawdown_case(promo_gate) == (GateRefusal.INPUT.value, None)
    for challenger, champion in ((D("-0.5"), D("0.10")), (D("0.10"), D("-0.1"))):
        with pytest.raises(PromoGateError) as error:
            promotion_verdict(
                _policy(),
                _case(
                    challenger=_metrics(drawdown=challenger), champion=_metrics(drawdown=champion)
                ),
            )
        assert _refusal(error) == (GateRefusal.INPUT.value, None)
    with pytest.raises(PromoGateError) as smallest:
        _metrics(drawdown=D("-1E-40"))
    assert smallest.value.code is GateRefusal.INPUT
    # zero, the smallest valid magnitude, is graded
    rows = champion_vetoes(_metrics(drawdown=D(0)), _metrics(drawdown=D(0)), D("0.10"))
    assert (rows[0].criterion, rows[0].outcome) == (Criterion.DRAWDOWN, RowOutcome.PASSED)


@pytest.mark.parametrize("field", ["cvar", "cost_drag"])
def test_cvar_and_cost_drag_are_signed_and_graded_by_the_sign_safe_bound(field: str) -> None:
    # a tail of gains gives a negative cvar; a rebate or price improvement a negative cost drag
    champion = _metrics(**{field: D("-0.1")})
    criterion = Criterion.CVAR if field == "cvar" else Criterion.COST_DRAG
    for value, expected in ((D("-0.5"), RowOutcome.PASSED), (D("-0.08"), RowOutcome.FAILED)):
        rows = champion_vetoes(_metrics(**{field: value}), champion, D("0.10"))
        (row,) = (row for row in rows if row.criterion is criterion)
        assert row.bound is not None
        assert (Fraction(row.bound), row.outcome) == (Fraction(-9, 100), expected)


def test_mutant_without_the_negative_drawdown_refusal_grades_the_measured_case_passed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = MODULE.read_text(encoding="utf-8")
    assert source.count(DRAWDOWN_REFUSAL) == 1
    original = _module_from(source, "promo_gate_original_copy", monkeypatch)
    mutant = _module_from(
        source.replace(DRAWDOWN_REFUSAL, ""), "promo_gate_drawdown_mutant", monkeypatch
    )
    # the same build path refuses with the guard and grades the case PASSED without it, so
    # test_a_negative_drawdown_is_refused_not_compared turns RED when the refusal is removed
    assert _negative_drawdown_case(original) == (GateRefusal.INPUT.value, None)
    assert _negative_drawdown_case(mutant) == ("graded", RowOutcome.PASSED)


def test_vetoes_refuse_a_negative_margin() -> None:
    with pytest.raises(PromoGateError) as error:
        champion_vetoes(_metrics(), _metrics(), D("-0.01"))
    assert error.value.code is GateRefusal.INPUT


# --- no champion --------------------------------------------------------------------------------


def test_without_a_champion_the_vetoes_and_the_paired_primary_are_not_applied() -> None:
    terrible = _metrics(drawdown=D("0.90"), cvar=D(9), stability=D(0))
    verdict = promotion_verdict(
        _policy(), _case(challenger=terrible, champion=None, paired_lcb=None)
    )

    assert (verdict.verdict, verdict.failed) == (Verdict.PROMOTE, ())
    not_applied = [row.criterion for row in verdict.rows if row.outcome is RowOutcome.NOT_APPLIED]
    assert not_applied == [name for _, name, _ in VETO_FIELDS] + [Criterion.PAIRED_PRIMARY]
    # the absolute e-process still decides
    weak = _case(challenger=terrible, champion=None, paired_lcb=None, e_values={ME: D("19.99")})
    held = promotion_verdict(_policy(), weak)
    assert (held.verdict, held.failed) == (Verdict.HOLD, (Criterion.E_BH,))


# --- the paired primary -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lcb", "minimum", "expected"),
    [
        (D("0.000000000001"), D(0), RowOutcome.PASSED),
        (D(0), D(0), RowOutcome.FAILED),
        (D("-0.01"), D(0), RowOutcome.FAILED),
        (D("0.05"), D("0.05"), RowOutcome.FAILED),
        (D("0.050001"), D("0.05"), RowOutcome.PASSED),
        (None, D(0), RowOutcome.FAILED),
    ],
)
def test_the_paired_lower_bound_must_be_strictly_above_the_minimum_improvement(
    lcb: Decimal | None, minimum: Decimal, expected: RowOutcome
) -> None:
    row = paired_primary(lcb, minimum, has_champion=True)
    assert (row.criterion, row.outcome) == (Criterion.PAIRED_PRIMARY, expected)
    assert (row.observed, row.bound) == (lcb, minimum)

    verdict = promotion_verdict(_policy(**{KEY_MIN_IMPROVEMENT: minimum}), _case(paired_lcb=lcb))
    passed = expected is RowOutcome.PASSED
    assert verdict.verdict is (Verdict.PROMOTE if passed else Verdict.HOLD)
    assert verdict.failed == (() if passed else (Criterion.PAIRED_PRIMARY,))
    assert paired_primary(lcb, minimum, has_champion=False).outcome is RowOutcome.NOT_APPLIED


# --- e-BH ---------------------------------------------------------------------------------------


def _e_bh_oracle(e_values: Mapping[str, Decimal], alpha: Fraction) -> frozenset[str]:
    total = len(e_values)
    ranked = sorted(e_values, key=lambda name: (-Fraction(e_values[name]), name))
    thresholds = [Fraction(total) / (alpha * rank) for rank in range(1, total + 1)]
    passing = [
        rank
        for rank, name in enumerate(ranked, start=1)
        if Fraction(e_values[name]) >= thresholds[rank - 1]
    ]
    return frozenset(ranked[: max(passing, default=0)])


def test_the_e_bh_thresholds_for_three_e_values_at_level_005_are_60_30_20() -> None:
    alpha = Fraction(5, 100)
    assert [Fraction(3) / (alpha * rank) for rank in (1, 2, 3)] == [60, 30, 20]


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (("60", "1", "1"), {"a"}),
        (("59.99", "1", "1"), set()),
        (("59", "30", "1"), {"a", "b"}),
        (("59", "29.99", "1"), set()),
        (("20", "20", "20"), {"a", "b", "c"}),
        (("59", "29", "20"), {"a", "b", "c"}),
        (("59", "29", "19.99"), set()),
        (("1", "30", "100"), {"b", "c"}),
        (("0", "0", "0"), set()),
        (("60", "60", "0"), {"a", "b"}),
    ],
)
def test_e_bh_selects_exactly_what_the_fraction_oracle_selects(
    values: tuple[str, str, str], expected: set[str]
) -> None:
    e_values = dict(zip(("a", "b", "c"), map(D, values), strict=True))
    assert _e_bh_oracle(e_values, Fraction(5, 100)) == expected

    assert e_bh(e_values, D("0.05"), 3) == expected
    for order in itertools.permutations(e_values):
        assert e_bh({name: e_values[name] for name in order}, D("0.05"), 3) == expected


def test_e_bh_for_one_challenger_is_the_absolute_test_at_one_over_alpha() -> None:
    assert e_bh({ME: D(20)}, D("0.05"), 3) == {ME}
    assert e_bh({ME: D("19.999999")}, D("0.05"), 3) == frozenset()
    assert e_bh({}, D("0.05"), 3) == frozenset()


def test_e_bh_refuses_more_e_values_than_the_cap() -> None:
    four = {name: D(100) for name in ("a", "b", "c", "d")}
    assert e_bh(four, D("0.05"), 4) == set(four)

    with pytest.raises(PromoGateError) as error:
        e_bh(four, D("0.05"), 3)
    assert error.value.code is GateRefusal.CAP

    with pytest.raises(PromoGateError) as in_verdict:
        promotion_verdict(_policy(), _case(candidate="a", e_values=four))
    assert in_verdict.value.code is GateRefusal.CAP
    raised = _policy(**{KEY_MAX_CHALLENGERS: 4})
    assert promotion_verdict(raised, _case(candidate="a", e_values=four)).verdict is Verdict.PROMOTE


@pytest.mark.parametrize("cap", [0, -1, True, D(3)])
def test_e_bh_refuses_a_cap_that_is_not_a_positive_integer(cap: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        e_bh({ME: D(100)}, D("0.05"), cap)
    assert error.value.code is GateRefusal.CAP


def test_e_bh_refuses_a_negative_e_value() -> None:
    assert e_bh({"a": D(100), "b": D(0)}, D("0.05"), 3) == {"a"}
    with pytest.raises(PromoGateError) as error:
        e_bh({"a": D(100), "b": D("-0.000001")}, D("0.05"), 3)
    assert error.value.code is GateRefusal.NEGATIVE_E


@pytest.mark.parametrize("alpha", [D(0), D(1), D("-0.05"), D("1.5"), 0.05, D("NaN")])
def test_e_bh_refuses_a_level_outside_the_open_unit_interval(alpha: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        e_bh({ME: D(100)}, alpha, 3)
    assert error.value.code is GateRefusal.ALPHA


@pytest.mark.parametrize("bad", [{"": D(100)}, {ME: 100}, {ME: D("Infinity")}, {1: D(100)}])
def test_e_bh_refuses_a_malformed_e_value_or_id(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        e_bh(bad, D("0.05"), 3)
    assert error.value.code is GateRefusal.INPUT


def test_the_verdict_uses_e_bh_at_one_minus_the_interval_level_among_the_challengers() -> None:
    # 30 alone is below 60, but is selected by the step-up with a neighbour at 59
    crowd = {"other": D(59), ME: D(30), "third": D(1)}
    promoted = promotion_verdict(_policy(), _case(e_values=crowd))
    assert promoted.verdict is Verdict.PROMOTE
    assert _row(promoted, Criterion.E_BH).observed == D(30)

    short = promotion_verdict(_policy(), _case(e_values={**crowd, ME: D("29.99")}))
    assert (short.verdict, short.failed) == (Verdict.HOLD, (Criterion.E_BH,))

    # a stricter interval level is a smaller alpha: 3 / (0.01 * 2) = 150
    strict = _policy(**{KEY_CI_LEVEL: D("0.99")})
    assert promotion_verdict(strict, _case(e_values=crowd)).failed == (Criterion.E_BH,)
    high = {"other": D(300), ME: D(150), "third": D(1)}
    assert promotion_verdict(strict, _case(e_values=high)).verdict is Verdict.PROMOTE


def test_a_candidate_e_bh_does_not_select_is_held_while_a_neighbour_is_selected() -> None:
    # thresholds 60, 30, 20: only "other" is selected; the selection is not empty
    crowd = {"other": D(100), ME: D(1), "third": D(1)}
    assert _e_bh_oracle(crowd, Fraction(5, 100)) == {"other"}
    assert e_bh(crowd, D("0.05"), 3) == {"other"}

    mine = promotion_verdict(_policy(), _case(e_values=crowd))
    assert (mine.verdict, mine.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert mine.failed == (Criterion.E_BH,)
    assert _row(mine, Criterion.E_BH).observed == D(1)

    theirs = promotion_verdict(_policy(), _case(candidate="other", e_values=crowd))
    assert (theirs.verdict, theirs.failed) == (Verdict.PROMOTE, ())
    assert _row(theirs, Criterion.E_BH).observed == D(100)


# --- exact decisions: nothing is rounded into or out of a bound ---------------------------------

NINES_34: Final = D("59." + "9" * 32)
"""34 significant digits, below 60: times 0.05 it is 2.99...95 (35 digits), which a
34-digit context rounds half-even to 3."""


def test_a_34_digit_e_value_just_below_the_threshold_is_not_selected() -> None:
    assert len(NINES_34.as_tuple().digits) == 34
    assert Fraction(NINES_34) < 60
    below = {"a": NINES_34, "b": D(1), "c": D(1)}
    assert _e_bh_oracle(below, Fraction(5, 100)) == frozenset()

    assert e_bh(below, D("0.05"), 3) == frozenset()
    assert e_bh({**below, "a": D(60)}, D("0.05"), 3) == {"a"}
    above = D("60." + "0" * 31 + "1")
    assert e_bh({**below, "a": above}, D("0.05"), 3) == {"a"}

    held = promotion_verdict(_policy(), _case(candidate="a", e_values=below))
    assert (held.verdict, held.failed) == (Verdict.HOLD, (Criterion.E_BH,))
    # one challenger: 1 / alpha = 20
    alone = D("19." + "9" * 32)
    assert e_bh({ME: alone}, D("0.05"), 3) == frozenset()
    assert promotion_verdict(_policy(), _case(e_values={ME: alone})).failed == (Criterion.E_BH,)


@pytest.mark.parametrize(("field", "criterion", "lower_is_better"), VETO_FIELDS)
def test_a_veto_is_graded_by_the_exact_bound_beyond_34_digits(
    field: str, criterion: Criterion, lower_is_better: bool
) -> None:
    margin = D("0.1")
    reference = D("0.4" + "0" * 36 + "4")  # 0.4 + 4e-38
    bound = _bound_oracle(reference, margin, lower_is_better=lower_is_better)
    # lower is better: 0.44 + 4.4e-38; higher is better: 0.36 + 3.6e-38
    base, tail = ("0.44", 44) if lower_is_better else ("0.36", 36)
    assert bound == Fraction(base) + Fraction(tail, 10**39)
    champion = _metrics(**{field: reference})

    def outcome(tail_units: int) -> RowOutcome:
        value = D(base + "0" * 35 + str(tail_units))
        assert Fraction(value) == Fraction(base) + Fraction(tail_units, 10**39)
        rows = champion_vetoes(_metrics(**{field: value}), champion, margin)
        (row,) = (row for row in rows if row.criterion is criterion)
        assert row.bound is not None
        assert Fraction(row.bound) == bound
        verdict = promotion_verdict(
            _policy(), _case(challenger=_metrics(**{field: value}), champion=champion)
        )
        assert verdict.failed == (() if row.outcome is RowOutcome.PASSED else (criterion,))
        return row.outcome

    better, worse = (tail - 1, tail + 1) if lower_is_better else (tail + 1, tail - 1)
    assert outcome(better) is RowOutcome.PASSED
    assert outcome(tail) is RowOutcome.PASSED
    assert outcome(worse) is RowOutcome.FAILED


def test_the_e_bh_level_is_exactly_one_minus_the_interval_level() -> None:
    level = D("0." + "9" * 40 + "5")
    policy = _policy(**{KEY_CI_LEVEL: level})

    assert Fraction(policy.alpha) == 1 - Fraction(level) == Fraction(5, 10**41)
    # 1 / alpha = 2e40: selected at it, not one unit below it
    at, under = D("2" + "0" * 40), D("1" + "9" * 40)
    assert Fraction(at) == 2 * 10**40 == Fraction(under) + 1
    assert e_bh({ME: at}, policy.alpha, 3) == {ME}
    assert e_bh({ME: under}, policy.alpha, 3) == frozenset()

    # 1 - (0.5 + 1e-41) has 41 significant digits: a 34-digit context rounds it to 0.5
    long_level = D("0.5" + "0" * 39 + "1")
    long_policy = _policy(**{KEY_CI_LEVEL: long_level})
    assert (
        Fraction(long_policy.alpha)
        == 1 - Fraction(long_level)
        == Fraction(1, 2) - Fraction(1, 10**41)
    )
    # 1 / alpha is just above 2: e = 2 is not selected, e = 2.0000000001 is
    assert _e_bh_oracle({ME: D(2)}, Fraction(long_policy.alpha)) == frozenset()
    assert e_bh({ME: D(2)}, long_policy.alpha, 3) == frozenset()
    assert e_bh({ME: D("2.0000000001")}, long_policy.alpha, 3) == {ME}


def test_the_tail_count_is_the_exact_ceiling_of_q_times_n() -> None:
    q = D("0.05" + "0" * 40 + "1")
    outcomes = [D(index - 50) for index in range(100)]
    assert _cvar_oracle(outcomes, Fraction(q)) == Fraction(50 + 49 + 48 + 47 + 46 + 45, 6)

    assert Fraction(cvar_r(outcomes, q)) == _cvar_oracle(outcomes, Fraction(q))
    assert cvar_r(outcomes, D("0.05")) == D(48)


def test_a_result_that_cannot_be_exact_is_refused_not_rounded() -> None:
    wide = D("1" + "0" * 4999 + "1")
    assert len(wide.as_tuple().digits) == 5001
    fits = D("1" + "0" * 2000 + "1")
    rows = champion_vetoes(_metrics(drawdown=fits), _metrics(drawdown=fits), D("0.1"))
    assert rows[0].outcome is RowOutcome.PASSED
    assert rows[0].bound is not None
    assert Fraction(rows[0].bound) == Fraction(fits) * Fraction(11, 10)

    with pytest.raises(PromoGateError) as veto:
        champion_vetoes(_metrics(drawdown=wide), _metrics(drawdown=wide), D("0.1"))
    assert veto.value.code is GateRefusal.INEXACT
    with pytest.raises(PromoGateError) as in_verdict:
        promotion_verdict(_policy(), _case(champion=_metrics(drawdown=wide)))
    assert in_verdict.value.code is GateRefusal.INEXACT
    with pytest.raises(PromoGateError) as selection:
        e_bh({ME: wide}, D("0.05"), 3)
    assert selection.value.code is GateRefusal.INEXACT
    with pytest.raises(PromoGateError) as tail:
        cvar_r([D(-1), wide, D("0.5")], D("0.9"))
    assert tail.value.code is GateRefusal.INEXACT
    with pytest.raises(PromoGateError) as level:
        _policy(**{KEY_CI_LEVEL: D("0.5" + "0" * 5000 + "1")})
    assert _refusal(level) == ("SYS.POLICY_INCOMPLETE", KEY_CI_LEVEL)


def test_a_case_whose_candidate_has_no_e_value_is_refused() -> None:
    assert _case(e_values={ME: D(100), "other": D(100)}).candidate == ME
    with pytest.raises(PromoGateError) as error:
        _case(e_values={"other": D(100)})
    assert error.value.code is GateRefusal.INPUT


# --- evidence -----------------------------------------------------------------------------------


@pytest.mark.parametrize("flag", list(EvidenceFlag))
def test_a_flagged_evidence_row_rejects_the_promotion(flag: EvidenceFlag) -> None:
    rows = (EvidenceRow(1_000), EvidenceRow(2_000, frozenset({flag})))

    verdict = promotion_verdict(_policy(), _case(evidence=rows))

    assert (verdict.verdict, verdict.code) == (Verdict.REJECT, VerdictCode.EVIDENCE_INADMISSIBLE)
    assert verdict.failed == (Criterion.EVIDENCE_ADMISSIBLE,)
    assert len(verdict.rows) == 3
    clean = (EvidenceRow(1_000), EvidenceRow(2_000))
    assert promotion_verdict(_policy(), _case(evidence=clean)).verdict is Verdict.PROMOTE


def test_the_inadmissible_flags_are_the_three_of_lr_25() -> None:
    assert {flag.value for flag in EvidenceFlag} == {
        "HYPOTHETICAL",
        "LEAKY_REPLAY",
        "QUALITY_FLAGGED",
    }


@pytest.mark.parametrize(
    ("recorded", "expected"),
    [(4_999, Verdict.REJECT), (5_000, Verdict.REJECT), (5_001, Verdict.PROMOTE)],
)
def test_only_rows_recorded_after_the_last_demotion_count(recorded: int, expected: Verdict) -> None:
    rows = (EvidenceRow(6_000), EvidenceRow(recorded))

    verdict = promotion_verdict(_policy(), _case(evidence=rows, last_demotion_ms=5_000))

    assert verdict.verdict is expected
    if expected is Verdict.REJECT:
        assert verdict.code is VerdictCode.EVIDENCE_PRE_DEMOTION
        assert verdict.failed == (Criterion.EVIDENCE_AFTER_DEMOTION,)
    # without a demotion the same rows are admissible
    assert promotion_verdict(_policy(), _case(evidence=rows)).verdict is Verdict.PROMOTE


def test_an_empty_evidence_set_rejects_the_promotion() -> None:
    verdict = promotion_verdict(_policy(), _case(evidence=()))

    assert (verdict.verdict, verdict.code) == (Verdict.REJECT, VerdictCode.EVIDENCE_EMPTY)
    assert verdict.failed == (Criterion.EVIDENCE_PRESENT,)


def test_a_rejected_case_is_rejected_whatever_the_approval_switch_says() -> None:
    flagged = (EvidenceRow(1_000, frozenset({EvidenceFlag.HYPOTHETICAL})),)
    policy = _policy(**{KEY_REQUIRE_APPROVAL: True})
    assert promotion_verdict(policy, _case(evidence=flagged)).verdict is Verdict.REJECT


@pytest.mark.parametrize("bad", [-1, True, "1000", 1.0])
def test_an_evidence_row_refuses_a_time_that_is_not_a_non_negative_integer(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        EvidenceRow(bad)
    assert error.value.code is GateRefusal.INPUT


# --- the loss-event hold ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("active", "raises", "expected"),
    [
        (True, True, Verdict.HOLD),
        (True, False, Verdict.PROMOTE),
        (False, True, Verdict.PROMOTE),
        (False, False, Verdict.PROMOTE),
    ],
)
def test_a_move_that_raises_allocation_is_held_while_a_loss_event_is_active(
    active: bool, raises: bool, expected: Verdict
) -> None:
    case = _case(loss_event_active=active, raises_allocation=raises)

    verdict = promotion_verdict(_policy(), case)

    assert verdict.verdict is expected
    held = expected is Verdict.HOLD
    assert verdict.failed == ((Criterion.LOSS_EVENT_INACTIVE,) if held else ())
    assert verdict.code is (VerdictCode.LOSS_EVENT_ACTIVE if held else VerdictCode.CRITERIA_PASSED)
    approval = promotion_verdict(_policy(**{KEY_REQUIRE_APPROVAL: True}), case)
    assert approval.verdict is (Verdict.HOLD if held else Verdict.AWAIT_APPROVAL)


def test_a_loss_hold_beside_a_failed_criterion_names_both_rows() -> None:
    case = _case(challenger=_metrics(drawdown=D("0.35")), loss_event_active=True)

    verdict = promotion_verdict(_policy(), case)

    assert (verdict.verdict, verdict.code) == (Verdict.HOLD, VerdictCode.CRITERIA_FAILED)
    assert verdict.failed == (Criterion.DRAWDOWN, Criterion.LOSS_EVENT_INACTIVE)


@pytest.mark.parametrize("field", ["loss_event_active", "raises_allocation"])
@pytest.mark.parametrize("bad", [None, 0, 1, "false"])
def test_a_loss_flag_that_is_not_a_boolean_is_refused(field: str, bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        _case(**{field: bad})
    assert error.value.code is GateRefusal.INPUT


# --- CVaR ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "q", "worst"),
    [(100, "0.05", 5), (30, "0.05", 2), (19, "0.05", 1), (20, "0.05", 1), (21, "0.05", 2)],
)
def test_cvar_is_the_mean_of_the_worst_ceil_q_n_outcomes_as_a_loss(
    count: int, q: str, worst: int
) -> None:
    outcomes = [D(index * 11 % count) / D(4) - D(3) for index in range(count)]
    assert len(set(outcomes)) == count
    tail = sorted(Fraction(value) for value in outcomes)[:worst]

    result = cvar_r(outcomes, D(q))

    assert Fraction(result) == -sum(tail, Fraction(0)) / worst
    assert Fraction(result) == _cvar_oracle(outcomes, Fraction(q))
    assert cvar_r(list(reversed(outcomes)), D(q)) == result


def test_cvar_of_gains_only_is_a_negative_loss() -> None:
    assert cvar_r([D(2), D(1), D(3)], D("0.5")) == D("-1.5")


def test_cvar_refuses_an_empty_input() -> None:
    assert cvar_r([D(-1)], D("0.05")) == D(1)
    with pytest.raises(PromoGateError) as error:
        cvar_r([], D("0.05"))
    assert error.value.code is GateRefusal.EMPTY


@pytest.mark.parametrize("q", [D(0), D(1), D("-0.05"), D("1.01"), 0.05, D("NaN"), None])
def test_cvar_refuses_a_quantile_outside_the_open_unit_interval(q: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        cvar_r([D(-1), D(1)], q)
    assert error.value.code is GateRefusal.QUANTILE


@pytest.mark.parametrize("bad", [-1.0, "x", None, D("NaN"), 1])
def test_cvar_refuses_an_outcome_that_is_not_a_finite_decimal(bad: Any) -> None:
    with pytest.raises(PromoGateError) as error:
        cvar_r([D(1), bad], D("0.5"))
    assert error.value.code is GateRefusal.INPUT


# --- static: a pure standard-library L0 module --------------------------------------------------

MODULE: Final = Path(promo_gate.__file__)
ALLOWED_IMPORTS: Final = frozenset({"collections.abc", "dataclasses", "decimal", "enum", "typing"})
FORBIDDEN_NAMES: Final = frozenset({"float", "math", "random", "uuid", "time"})


def _static_findings(source: str) -> list[str]:
    findings: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            findings += [f"import {alias.name}" for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_IMPORTS:
                findings.append(f"from {'.' * node.level}{node.module or ''}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            findings.append(f"name {node.id}")
        elif isinstance(node, ast.Constant) and type(node.value) is float:
            findings.append("float literal")
        elif isinstance(node, ast.ClassDef) and node.name in LATER_PHASE_CLASSES:
            findings.append(f"class {node.name}")
    if "noqa" in source or "type: ignore" in source:
        findings.append("suppression")
    return sorted(findings)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import math\n", ["import math"]),
        ("import decimal\n", ["import decimal"]),
        ("from time import monotonic\n", ["from time"]),
        (
            "from trader_domain.canonical_json import canonical_bytes\n",
            ["from trader_domain.canonical_json"],
        ),
        ("from trader.config import keys\n", ["from trader.config"]),
        ("from . import clock\n", ["from ."]),
        ("x = float('1')\n", ["name float"]),
        ("x = 0.5\n", ["float literal"]),
        ("import uuid\nimport random\n", ["import random", "import uuid"]),
        ("class Promo:\n    pass\n", ["class Promo"]),
        ("x = 1  # noqa: E501\n", ["suppression"]),
        ("from decimal import Decimal\n\nclass PromoPolicy:\n    x = Decimal(1)\n", []),
    ],
)
def test_the_static_scan_finds_each_planted_breach(source: str, expected: list[str]) -> None:
    assert _static_findings(source) == expected


def test_the_module_is_pure_standard_library_decimal_code() -> None:
    assert MODULE.name == "promo_gate.py"
    assert MODULE.parent.name == "trader_domain"
    source = MODULE.read_text(encoding="utf-8")
    assert "def promotion_verdict(" in source

    assert _static_findings(source) == []
