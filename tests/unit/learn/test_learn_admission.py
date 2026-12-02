"""LE10 admission of one candidate (learn_admission, PLAN 5.5 step caps, cooldowns and caps).

The golden is a LOOSEN that every rule admits; each case changes ONE input and asserts the
exact refusal tuple (canonical order) and the exact ``unknown`` subset. Boundary neighbours
(a value exactly at a cap or a cooldown end) are admitted, so a >= mutant of a > comparison is
RED too. Named mutants (lesson 81, PLAN LE10 Mutations) replace one rule of the module and
remove exactly its refusal from a case that carries it: cooldown removed, rollback cooldown
removed, loss hold removed, step cap removed, per-symbol LOOSEN accepted, LOOSEN without
E >= 1/alpha_j accepted, every remaining cap, share, retirement, evidence and frequency rule
removed, and the K-variant cap removed; LM07 (trades counted instead of episodes) refuses the
golden that the healthy code admits. LM08 (alpha not split): a verdict whose alpha_j, j,
threshold or log threshold is not the lineage e-LOND budget's next one is refused, and the
mutant without that binding admits it. A budget mutated past its own invariant (more
discoveries than tests, so a level of 0.30 at j = 1) is refused by the constructor rebuild;
the mutant without the rebuild admits a verdict bound to it. A verdict exactly at its log
threshold (ln 20 at j = 1) is a discovery; the '>' mutant reads it as inconsistent DATA.

Round 6: the log threshold is learn_gate.elond_log_threshold of the budget,
quantize(ln(next_threshold)), the test ELondBudget.advance applies. At j = 2 it is ln 60 =
4.094344562222 while ln(1/alpha_2) of the floored level is 4.094344562262; a verdict whose
log E lies between the two is a discovery and is admitted, and the mutant restoring
ln(1/alpha_j) refuses it as DATA. A study whose variant is not the new rule version of every
parameter member is a DATA error; the mutant without that binding evaluates it.

The frequency cap is 1 + min(1/2, policy): a tighter policy (+20%) refuses +30%, a looser one
(+100%) still meets the 1/2 ceiling, and the mutants that drop the policy term, read max for
min or drop the ceiling each turn a row RED. 1 + FREQUENCY_INCREASE_CAP is tied to
learn_adapt.apply_change's apply-time refusal: exactly 3/2 is admitted and applied, one
LearningRawDecimal quantum above it is refused by both.

A pair's frequency is always judged by the product of its member ratios, and by its explicit
typed joint prediction as well when it carries one (fail closed until Core binds the joint
prediction to the Lab record): equal member predictions (10 -> 15 twice, 10 -> 13 twice) are
two independent predictions and compose above the cap, and a joint prediction at or within the
cap never admits members that compose above it. The mutant in which the joint prediction
replaces the composition admits those; the r4a mutant that infers a joint prediction from equal
members needs that mutant too (lesson 46). Members of one base rule version predicting from two
base frequencies, or a joint prediction from another base, half a joint or a joint outside a
Lab-validated pair, are DATA errors, each with the mutant that lets it through.

Every S1 verdict that carries an evidence rule comes from the real producer
``learn_gate.evaluate_study`` (test_learn_gate's study: 120 paired episodes, n_eff 120, tested
at the first level of the policy budget ELondBudget(0.10): alpha_j 0.05, j 1, threshold 20):
the ESTIMATE floor, the episode floor and the missing discovery are measured, never forged.
Only a window shift (the rollback cases) and log E moved exactly onto its own log threshold
(the equality boundary) revalidate the healthy DATA through StudyVerdict; forged inconsistent
verdicts appear only in the tests that prove they are refused.

These tests are UNRUN-PENDING-LINUX: they run only in the Linux legs (lesson 82).
"""

from collections.abc import Callable, Sequence
from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
from functools import cache
from types import SimpleNamespace
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.learn import test_adapt as adapt_fixtures
from tests.unit.learn.test_learn_gate import (
    LN_60,
    LN_INVERSE_FLOORED_LEVEL_2,
    OTHER_VARIANT,
    POLICY_VALUES,
    VARIANT,
    policy,
    study,
    verdict,
)
from tests.unit.learn.test_learn_static import learn_modules
from trader_domain import learn_adapt, learn_admission
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.learn_adapt import (
    ParamChange,
    ParamSpec,
    ParamValue,
    SymbolChange,
    apply_change,
)
from trader_domain.learn_admission import (
    REFUSAL_ORDER,
    AdmissionCandidate,
    AdmissionFacts,
    AdmissionPolicy,
    AdmissionRefusal,
    AdmissionScope,
    AdmissionVerdict,
    InFlightLoosen,
    LoosenEffect,
    Setback,
    StudyVariant,
    evaluate_admission,
    number_variants,
)
from trader_domain.learn_gate import DAY_NS, GatePolicy, GateRefusal, StudyVerdict
from trader_domain.learn_rollback import (
    QUARANTINE_WINDOW_NS,
    QuarantineVerdict,
    RollbackEvent,
    quarantine_after_rollbacks,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_stats import LEARN_CTX, quantize
from trader_domain.learn_vocab import Direction, LearnLayer

D = Decimal
R = AdmissionRefusal
NOW: Final = 200 * DAY_NS + DAY_NS // 2
VECTOR: Final = "ef" * 32
LINEAGE: Final = "lin-a"
UP: Final = RegimeBucket.UP_NORMAL
RANGE: Final = RegimeBucket.RANGE_NORMAL
PERP: Final = ContractFamily.CRYPTO_PERPETUAL
SCOPE: Final = AdmissionScope(lineage_id=LINEAGE, family=PERP, regime_bucket=UP)
RULE: Final = "rv_" + "0" * 26
NEW_RULE: Final = VARIANT
"""The new rule version every parameter member creates: the variant test_learn_gate's studies
measured (``verdict`` names it by default)."""
GATE: Final = GatePolicy(**POLICY_VALUES)
POLICY: Final = AdmissionPolicy(
    policy_hash="cd" * 32,
    scope_cooldown_days=7,
    scope_cooldown_trades=100,
    after_rollback_days=14,
    retire_setbacks=3,
    retire_window_days=90,
    max_loosen_per_day=3,
    lineage_cooldown_days=7,
    max_lineage_share=D("0.20"),
    max_probation_share=D("0.30"),
    freq_increase_max=D("0.5"),
    loss_hold_drawdown=D("0.03"),
    max_variants=4,
)


def admission_policy(**changes: Any) -> AdmissionPolicy:
    return AdmissionPolicy.model_validate(POLICY.model_dump() | changes)


FREQ_20: Final = admission_policy(freq_increase_max=D("0.2"))
"""A caller policy tighter than the 1/2 ceiling: the frequency cap is 1 + 1/5 = 6/5."""
FREQ_100: Final = admission_policy(freq_increase_max=D(1))
"""A caller policy looser than the 1/2 ceiling: the ceiling still caps it at 3/2."""
BUDGET: Final = ELondBudget(alpha=D("0.10"))
"""The lineage budget the producer's studies were tested against (test_learn_gate.verdict)."""
SPENT: Final = ELondBudget(alpha=D("0.10"), tests=1_000_000)
"""alpha x 1/(j(j+1)) with j = 1000001 floors to 0 at 1e-12: no testable level is left."""
SECOND_BUDGET: Final = ELondBudget(alpha=D("0.10"), tests=1)
"""The lineage budget at j = 2: alpha_2 floors 0.10/6 to 0.016666666666 while next_threshold is
exactly 60, so ln(next_threshold) and ln(1/alpha_2) quantize 40 quanta apart (LN_60 and
LN_INVERSE_FLOORED_LEVEL_2, derived from LEARN_CTX and OUTPUT_QUANTUM)."""
BETWEEN_THRESHOLDS: Final = D("4.094344562242")
"""A log E between LN_60 and LN_INVERSE_FLOORED_LEVEL_2."""


def _overspent_budget() -> ELondBudget:
    """BUDGET's state mutated after construction to 0 tests and 5 discoveries, a state its own
    __post_init__ refuses (discoveries > tests): next_level 0.10 x 6/(1 x 2) = 0.30 at j = 1."""
    budget = ELondBudget(alpha=D("0.10"))
    object.__setattr__(budget, "discoveries", 5)
    return budget


FORGED_BUDGET: Final = _overspent_budget()


def spec(name: str = "entry.z_min") -> ParamSpec:
    """Raising the threshold TIGHTENs; lowering it LOOSENs (fewer filters, more trades)."""
    return ParamSpec(
        name=name,
        lo=D(0),
        hi=D(2),
        grid_step=D("0.1"),
        default=D(1),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=True,
    )


SPECS: Final = (spec(), spec("exit.z_max"))
FREQ_BEFORE: Final = D(10)
FREQ_AFTER: Final = D(12)


def param(
    old: str = "1.0",
    new: str = "0.9",
    *,
    name: str = "entry.z_min",
    before: Decimal | None = FREQ_BEFORE,
    after: Decimal | None = FREQ_AFTER,
    new_rule: str = NEW_RULE,
) -> ParamChange:
    return ParamChange(
        rule_version_id=RULE,
        new_rule_version_id=new_rule,
        new_version_label="v1.1",
        name=name,
        old=D(old),
        new=D(new),
        predicted_frequency_before=before,
        predicted_frequency_after=after,
    )


def candidate(
    *changes: ParamChange | SymbolChange,
    pair: str | None = None,
    joint: tuple[Decimal | None, Decimal | None] = (None, None),
    scope: AdmissionScope = SCOPE,
    ref: str = "cand-1",
) -> AdmissionCandidate:
    return AdmissionCandidate(
        candidate_ref=ref,
        scope=scope,
        changes=changes or (param(),),
        lab_pair_ref=pair,
        pair_frequency_before=joint[0],
        pair_frequency_after=joint[1],
        vector_hash=VECTOR,
    )


FACTS: Final[dict[str, Any]] = {
    "now_ns": NOW,
    "loosen_effects": (),
    "setbacks": (),
    "in_flight": (),
    "scope_trades_since_loosen": 0,
    "scope_trades_since_ns": None,
    "active_lineages": 10,
    "probation_trades_7d": 0,
    "scope_trades_7d": 20,
    "total_trades_7d": 200,
    "daily_latch": False,
    "p4_trip": False,
    "book_drawdown": D("0.01"),
}


@cache
def healthy_study() -> StudyVerdict:
    return verdict(study())


def study_with(**changes: Any) -> StudyVerdict:
    return StudyVerdict.model_validate(healthy_study().model_dump() | changes)


@cache
def estimate_study(s1_min_obs: int = POLICY_VALUES["s1_min_obs"]) -> StudyVerdict:
    """The real producer's verdict of an ESTIMATE-carried LOOSEN (share 0.6: doubled floor)."""
    return verdict(study(), estimate_share=D("0.6"), gate=policy(s1_min_obs=s1_min_obs))


@cache
def undiscovered_study() -> StudyVerdict:
    """The real producer's verdict of a small edge: log E 0.75 < ln(1/alpha_j), NO_DISCOVERY."""
    return verdict(study(d=lambda _: D("0.05")))


@cache
def study_at_threshold() -> StudyVerdict:
    """The healthy verdict with log E exactly its own log threshold ln(next_threshold) = ln 20
    (= ln(1/alpha_1) at j = 1): still a discovery under the budget's advance rule
    (quantize(log E) >= quantize(ln next_threshold)), which the producer shares."""
    return study_with(log_e=healthy_study().log_threshold)


@cache
def study_between_thresholds() -> StudyVerdict:
    """The producer's healthy verdict at j = 2 (SECOND_BUDGET) with log E moved between
    ln(next_threshold) and ln(1/alpha_2): a discovery by the budget's own advance test, not by
    the floored level's."""
    produced = verdict(study(), budget=SECOND_BUDGET)
    return StudyVerdict.model_validate(produced.model_dump() | {"log_e": BETWEEN_THRESHOLDS})


def scope(lineage: str = LINEAGE, family: Any = PERP, regime: Any = UP) -> AdmissionScope:
    return AdmissionScope(lineage_id=lineage, family=family, regime_bucket=regime)


def effect(ref: str, at_ns: int, where: AdmissionScope = SCOPE) -> LoosenEffect:
    return LoosenEffect(change_ref=ref, scope=where, effect_ns=at_ns)


def setback(kind: Any, ref: str, at_ns: int, where: AdmissionScope = SCOPE) -> Setback:
    return Setback(kind=kind, change_ref=ref, scope=where, at_ns=at_ns)


def log_threshold(threshold: Decimal | None) -> Decimal:
    """ln(next_threshold) as learn_gate.evaluate_study and ELondBudget.advance read it (LEARN_CTX,
    then quantize)."""
    assert threshold is not None
    with localcontext(LEARN_CTX):
        return quantize(threshold.ln())


QUARANTINE_CLEAR: Final = quarantine_after_rollbacks((), VECTOR, NOW)
_ABSENT: Final = object()
ROLLBACK_AT: Final = NOW - 14 * DAY_NS
"""A rollback whose 14-day cooldown has just ended: only the evidence window can refuse."""
TODAY_EFFECTS: Final = tuple(effect(f"chg-{i}", NOW - i, scope(f"lin-{i}")) for i in range(1, 4))
EARLIER_UTC_DAY: Final = tuple(
    effect(f"chg-{i}", NOW - 6 * DAY_NS // 10 - i, scope(f"lin-{i}")) for i in range(1, 4)
)
"""Three LOOSENs 0.6 days before NOW (200.5 d): inside the trailing 24 h, on UTC day 199."""
PAIR_125: Final = candidate(param(after=D(15)), param(name="exit.z_max", after=D(15)), pair="lab-1")
"""Two independent member predictions, each exactly +50% from the one base frequency 10 of
their shared base rule version, and no joint prediction: 1.5 x 1.5 = 2.25, together +125%."""
PAIR_69: Final = candidate(param(after=D(13)), param(name="exit.z_max", after=D(13)), pair="lab-1")
"""Two independent +30% member predictions and no joint prediction: 1.3 x 1.3 = 1.69."""
JOINT_ABOVE_HALF: Final = candidate(
    param(), param(name="exit.z_max"), pair="lab-1", joint=(FREQ_BEFORE, D("15.01"))
)
"""A pair whose members compose to 1.2 x 1.2 = 1.44 but whose explicit joint prediction is
10 -> 15.01 (+50.1%): the joint prediction refuses it."""
JOINT_AT_CAP_MEMBERS_ABOVE: Final = candidate(
    param(after=D(13)),
    param(name="exit.z_max", after=D(13)),
    pair="lab-1",
    joint=(FREQ_BEFORE, D(15)),
)
"""Members composing to 1.3 x 1.3 = 1.69 with a joint prediction exactly at the cap (10 -> 15).
The r4a rule let the joint prediction govern and admitted it; fail closed, the members refuse."""
JOINT_WITHIN_CAP_MEMBERS_ABOVE: Final = candidate(
    param(after=D(13)),
    param(name="exit.z_max", after=D(13)),
    pair="lab-1",
    joint=(FREQ_BEFORE, D(12)),
)
"""A joint prediction well within the cap (10 -> 12, +20%) whose members compose above it
(1.3 x 1.3 = 1.69): refused; the mutant in which the joint replaces the composition admits it."""
UNSPLIT: Final[dict[str, Any]] = {
    "alpha_j": D("0.10"),
    "threshold": D(10),
    "log_threshold": log_threshold(D(10)),
}
"""A verdict claiming the whole FDR alpha as its level, consistently with itself (LM08)."""


def admit(
    cand: AdmissionCandidate | None = None,
    *,
    s1: Any = _ABSENT,
    quarantine: Any = _ABSENT,
    budget: Any = BUDGET,
    policy: AdmissionPolicy = POLICY,
    gate: GatePolicy = GATE,
    **facts: Any,
) -> AdmissionVerdict:
    return evaluate_admission(
        cand or candidate(),
        AdmissionFacts(**(FACTS | facts)),
        policy=policy,
        gate=gate,
        specs=SPECS,
        study=healthy_study() if s1 is _ABSENT else s1,
        budget=budget,
        quarantine=QUARANTINE_CLEAR if quarantine is _ABSENT else quarantine,
    )


def test_the_golden_loosen_is_admitted() -> None:
    result = admit()
    assert result.direction is Direction.LOOSEN
    assert (result.admitted, result.refusals, result.unknown) == (True, (), ())
    assert healthy_study().n_eff == D("120.000000000000")
    assert (result.episodes, result.episode_floor) == (healthy_study().n_eff, 100)
    assert (result.retire_lineage, result.setbacks_in_window) == (False, 0)
    assert result.policy_hash == POLICY.policy_hash
    assert tuple(AdmissionRefusal) == REFUSAL_ORDER


# --- one input changed, exact refusals ------------------------------------------------------

NO_STUDY: Final = (
    R.EVIDENCE_BEFORE_ROLLBACK,
    R.STUDY_NOT_PASSED,
    R.NO_DISCOVERY,
    R.EPISODES_BELOW_FLOOR,
)
LATER_STUDY: Final = {"window_start_ns": NOW - 10 * DAY_NS, "window_end_ns": NOW - DAY_NS}


def _case(
    name: str,
    expected: tuple[AdmissionRefusal, ...],
    unknown: tuple[AdmissionRefusal, ...] = (),
    **kwargs: Any,
) -> Any:
    return pytest.param(kwargs, expected, unknown, id=name)


def _cases() -> list[Any]:
    other = scope("lin-x")
    return [
        _case("two_grid_steps", (R.STEP_CAP,), cand=candidate(param(new="0.8"))),
        _case("relative_cap", (R.STEP_CAP,), cand=candidate(param(old="0.2", new="0.1"))),
        _case("off_grid", (R.STEP_CAP,), cand=candidate(param(new="0.95"))),
        _case("outside_bounds", (R.STEP_CAP,), cand=candidate(param(old="2.0", new="2.1"))),
        _case(
            "no_spec",
            (R.STEP_CAP,),
            (R.STEP_CAP,),
            cand=candidate(param(name="other.knob")),
        ),
        _case(
            "unchanged",
            (R.STEP_NOT_ONE_PARAMETER, R.STEP_CAP),
            cand=candidate(param(new="1.0")),
        ),
        _case(
            "pair_without_lab",
            (R.STEP_NOT_ONE_PARAMETER,),
            cand=candidate(param(), param(name="exit.z_max")),
        ),
        _case(
            "same_name_pair",
            (R.STEP_NOT_ONE_PARAMETER,),
            cand=candidate(param(), param(old="0.9", new="0.8"), pair="lab-1"),
        ),
        _case(
            "three_changes",
            (R.STEP_NOT_ONE_PARAMETER,),
            # +10% each composes to 1.1 ** 3 = 1.331, inside the cap: only the step rule refuses.
            cand=candidate(
                param(after=D(11)),
                param(name="exit.z_max", after=D(11)),
                param(name="exit.z_max", after=D(11)),
                pair="lab-1",
            ),
        ),
        _case(
            "frequency_above_half",
            (R.FREQUENCY_INCREASE,),
            cand=candidate(param(after=D("15.01"))),
        ),
        _case("pair_member_predictions_at_half_compose", (R.FREQUENCY_INCREASE,), cand=PAIR_125),
        _case("pair_member_predictions_at_30_percent", (R.FREQUENCY_INCREASE,), cand=PAIR_69),
        _case(
            "pair_member_predictions_30_and_20_percent",
            (R.FREQUENCY_INCREASE,),
            cand=candidate(param(after=D(13)), param(name="exit.z_max"), pair="lab-1"),
        ),
        _case("pair_joint_prediction_above_half", (R.FREQUENCY_INCREASE,), cand=JOINT_ABOVE_HALF),
        # Re-pinned from the r4a boundary row pair_joint_prediction_governs_its_composed_members
        # (admitted then): fail closed, the composed members refuse despite the joint prediction.
        _case(
            "pair_joint_prediction_at_cap_members_compose_above",
            (R.FREQUENCY_INCREASE,),
            cand=JOINT_AT_CAP_MEMBERS_ABOVE,
        ),
        _case(
            "pair_joint_prediction_within_cap_members_compose_above",
            (R.FREQUENCY_INCREASE,),
            cand=JOINT_WITHIN_CAP_MEMBERS_ABOVE,
        ),
        _case(
            "frequency_above_a_tighter_policy",
            (R.FREQUENCY_INCREASE,),
            cand=candidate(param(after=D(13))),
            policy=FREQ_20,
        ),
        _case(
            "frequency_above_half_under_a_looser_policy",
            (R.FREQUENCY_INCREASE,),
            cand=candidate(param(after=D(16))),
            policy=FREQ_100,
        ),
        _case(
            "loosen_without_prediction",
            (R.FREQUENCY_INCREASE,),
            (R.FREQUENCY_INCREASE,),
            cand=candidate(param(before=None, after=None)),
        ),
        _case(
            "per_symbol_loosen",
            (R.PER_SYMBOL_LOOSEN,),
            cand=candidate(SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D(1), until_ns=NOW)),
        ),
        _case("daily_latch", (R.LOSS_HOLD,), daily_latch=True),
        _case("p4_trip", (R.LOSS_HOLD,), p4_trip=True),
        _case("drawdown_at_hold", (R.LOSS_HOLD,), book_drawdown=D("0.03")),
        _case("latch_unknown", (R.LOSS_HOLD,), (R.LOSS_HOLD,), daily_latch=None),
        _case("drawdown_unknown", (R.LOSS_HOLD,), (R.LOSS_HOLD,), book_drawdown=None),
        _case(
            "quarantined_vector",
            (R.VECTOR_QUARANTINED,),
            quarantine=quarantine_after_rollbacks(
                (RollbackEvent(VECTOR, NOW - 20 * DAY_NS), RollbackEvent(VECTOR, NOW - DAY_NS)),
                VECTOR,
                NOW,
            ),
        ),
        _case(
            "quarantine_unknown",
            (R.VECTOR_QUARANTINED,),
            (R.VECTOR_QUARANTINED,),
            quarantine=None,
        ),
        _case(
            "three_setbacks_in_90_days",
            (R.LINEAGE_RETIRED,),
            setbacks=tuple(
                setback("DEMOTE", f"chg-{i}", NOW - 90 * DAY_NS + i * DAY_NS) for i in range(3)
            ),
        ),
        _case(
            "rollback_13_days_ago",
            (R.ROLLBACK_COOLDOWN,),
            setbacks=(setback("ROLLBACK", "chg-r", NOW - 13 * DAY_NS),),
            s1=study_with(**LATER_STUDY),
        ),
        _case(
            "rows_before_rollback",
            (R.EVIDENCE_BEFORE_ROLLBACK,),
            setbacks=(setback("ROLLBACK", "chg-r", NOW - 20 * DAY_NS),),
        ),
        _case(
            "rows_from_the_rollback_instant",
            (R.EVIDENCE_BEFORE_ROLLBACK,),
            setbacks=(setback("ROLLBACK", "chg-r", ROLLBACK_AT),),
            s1=study_with(window_start_ns=ROLLBACK_AT, window_end_ns=NOW - DAY_NS),
        ),
        _case(
            "loosen_6_days_ago_wider_scope",
            (R.SCOPE_COOLDOWN, R.LINEAGE_CAP),
            loosen_effects=(effect("chg-l", NOW - 6 * DAY_NS, scope(family=None)),),
            scope_trades_since_ns=NOW - 6 * DAY_NS,
        ),
        _case(
            "loosen_8_days_ago_99_trades",
            (R.SCOPE_COOLDOWN,),
            loosen_effects=(effect("chg-l", NOW - 8 * DAY_NS),),
            scope_trades_since_loosen=99,
            scope_trades_since_ns=NOW - 8 * DAY_NS,
        ),
        _case(
            "loosen_8_days_ago_trades_unknown",
            (R.SCOPE_COOLDOWN,),
            (R.SCOPE_COOLDOWN,),
            loosen_effects=(effect("chg-l", NOW - 8 * DAY_NS),),
            scope_trades_since_loosen=None,
        ),
        _case(
            "three_loosens_today",
            (R.DAILY_CAP,),
            active_lineages=100,
            loosen_effects=TODAY_EFFECTS,
        ),
        _case(
            "lineage_loosen_elsewhere_6_days_ago",
            (R.LINEAGE_CAP,),
            loosen_effects=(effect("chg-l", NOW - 6 * DAY_NS, scope(family=None, regime=RANGE)),),
        ),
        _case(
            "lineage_share_above_cap",
            (R.ACTIVE_LINEAGE_SHARE,),
            loosen_effects=(
                effect("chg-x", NOW - 2 * DAY_NS, other),
                effect("chg-y", NOW - 3 * DAY_NS, scope("lin-y")),
            ),
        ),
        _case("four_active_lineages", (R.ACTIVE_LINEAGE_SHARE,), active_lineages=4),
        _case(
            "active_lineages_unknown",
            (R.ACTIVE_LINEAGE_SHARE,),
            (R.ACTIVE_LINEAGE_SHARE,),
            active_lineages=None,
        ),
        _case(
            "no_active_lineage",
            (R.ACTIVE_LINEAGE_SHARE,),
            (R.ACTIVE_LINEAGE_SHARE,),
            active_lineages=0,
        ),
        _case("probation_share_above_cap", (R.PROBATION_SHARE,), probation_trades_7d=41),
        _case(
            "probation_unknown",
            (R.PROBATION_SHARE,),
            (R.PROBATION_SHARE,),
            probation_trades_7d=None,
        ),
        _case(
            "no_trades_in_7_days",
            (R.PROBATION_SHARE,),
            (R.PROBATION_SHARE,),
            total_trades_7d=0,
            scope_trades_7d=0,
        ),
        _case(
            "overlapping_loosen_in_flight",
            (R.IN_FLIGHT,),
            in_flight=(InFlightLoosen(candidate_ref="cand-0", scope=scope(regime=None)),),
        ),
        _case(
            "study_not_passed",
            (R.STUDY_NOT_PASSED,),
            s1=verdict(study(days=2)),
        ),
        _case(
            "e_below_threshold",
            (R.STUDY_NOT_PASSED, R.NO_DISCOVERY),
            s1=undiscovered_study(),
        ),
        _case(
            "estimate_carried_needs_twice",
            (R.STUDY_NOT_PASSED, R.EPISODES_BELOW_FLOOR),
            s1=estimate_study(),
            scope_trades_since_loosen=500,
        ),
        _case(
            "estimate_carried_one_above_floor",
            (R.STUDY_NOT_PASSED, R.EPISODES_BELOW_FLOOR),
            s1=estimate_study(61),
            gate=policy(s1_min_obs=61),
        ),
        _case(
            "estimate_share_unknown",
            (R.STUDY_NOT_PASSED, R.EPISODES_BELOW_FLOOR),
            s1=verdict(study(), estimate_share=None),
        ),
        _case(
            "no_study",
            NO_STUDY,
            NO_STUDY,
            s1=None,
        ),
    ]


@pytest.mark.parametrize(("kwargs", "expected", "unknown"), _cases())
def test_one_changed_input_refuses_exactly_its_rule(
    kwargs: dict[str, Any],
    expected: tuple[AdmissionRefusal, ...],
    unknown: tuple[AdmissionRefusal, ...],
) -> None:
    arguments = dict(kwargs)
    result = admit(arguments.pop("cand", None), **arguments)
    assert result.refusals == expected
    assert result.unknown == unknown
    assert result.admitted is False


def _boundaries() -> list[Any]:
    return [
        pytest.param({"cand": candidate(param(after=D(15)))}, id="frequency_exactly_half"),
        pytest.param(
            {"cand": candidate(param(), param(name="exit.z_max"), pair="lab-1")},
            id="lab_validated_pair",
        ),
        pytest.param(
            {
                "cand": candidate(
                    param(), param(name="exit.z_max"), pair="lab-1", joint=(FREQ_BEFORE, D(15))
                )
            },
            id="pair_joint_prediction_exactly_half",
        ),
        pytest.param(
            {"cand": candidate(param(after=D(12))), "policy": FREQ_20},
            id="frequency_exactly_a_tighter_policy_cap",
        ),
        pytest.param(
            {
                "cand": candidate(
                    param(after=D(12)), param(name="exit.z_max", after=D("12.5")), pair="lab-1"
                )
            },
            id="pair_product_exactly_the_cap",
        ),
        pytest.param({"cand": candidate(param(new="0.9", old="1.0"))}, id="one_step_down"),
        pytest.param({"book_drawdown": D("0.0299")}, id="drawdown_below_hold"),
        pytest.param(
            {
                "setbacks": tuple(
                    setback("DEMOTE", f"chg-{i}", NOW - 91 * DAY_NS + i * DAY_NS) for i in range(3)
                )
            },
            id="third_setback_ages_out",
        ),
        pytest.param(
            {
                "setbacks": (setback("ROLLBACK", "chg-r", NOW - 14 * DAY_NS),),
                "s1": study_with(**LATER_STUDY),
            },
            id="rollback_cooldown_over_fresh_rows",
        ),
        pytest.param(
            {
                "setbacks": (setback("ROLLBACK", "chg-r", ROLLBACK_AT),),
                "s1": study_with(window_start_ns=ROLLBACK_AT + 1, window_end_ns=NOW - DAY_NS),
            },
            id="rows_one_ns_after_the_rollback",
        ),
        pytest.param(
            {
                "setbacks": (setback("ROLLBACK", "chg-r", NOW - 13 * DAY_NS, scope("lin-x")),),
            },
            id="rollback_in_other_lineage",
        ),
        pytest.param(
            {
                "loosen_effects": (effect("chg-l", NOW - 7 * DAY_NS),),
                "scope_trades_since_loosen": 100,
                "scope_trades_since_ns": NOW - 7 * DAY_NS,
            },
            id="scope_cooldown_both_met",
        ),
        pytest.param(
            {
                "active_lineages": 100,
                "loosen_effects": tuple(
                    effect(f"chg-{i}", NOW - i, scope(f"lin-{i}")) for i in range(1, 3)
                ),
            },
            id="two_loosens_today",
        ),
        pytest.param(
            {
                "loosen_effects": tuple(
                    effect(f"chg-{i}", NOW - DAY_NS - i, scope(f"lin-{i}")) for i in range(1, 4)
                ),
                "active_lineages": 100,
            },
            id="three_loosens_yesterday",
        ),
        pytest.param(
            {
                "active_lineages": 15,
                "loosen_effects": (
                    effect("chg-x", NOW - 2 * DAY_NS, scope("lin-x")),
                    effect("chg-y", NOW - 3 * DAY_NS, scope("lin-y")),
                ),
            },
            id="lineage_share_exactly_cap",
        ),
        pytest.param({"active_lineages": 5}, id="five_active_lineages"),
        pytest.param({"probation_trades_7d": 40}, id="probation_share_exactly_cap"),
        pytest.param(
            {"in_flight": (InFlightLoosen(candidate_ref="cand-0", scope=scope(regime=RANGE)),)},
            id="disjoint_scope_in_flight",
        ),
        pytest.param(
            {"in_flight": (InFlightLoosen(candidate_ref="cand-1", scope=SCOPE),)},
            id="itself_in_flight",
        ),
        pytest.param({"s1": study_at_threshold()}, id="log_e_exactly_at_log_threshold"),
        pytest.param(
            {"s1": study_between_thresholds(), "budget": SECOND_BUDGET},
            id="log_e_between_the_advance_threshold_and_the_floored_level",
        ),
        pytest.param({"s1": verdict(study(), estimate_share=D("0.5"))}, id="estimate_exactly_half"),
        pytest.param(
            {"s1": estimate_study(60), "gate": policy(s1_min_obs=60)},
            id="estimate_carried_at_twice_the_floor",
        ),
    ]


@pytest.mark.parametrize("kwargs", _boundaries())
def test_a_boundary_neighbour_is_admitted(kwargs: dict[str, Any]) -> None:
    arguments = dict(kwargs)
    result = admit(arguments.pop("cand", None), **arguments)
    assert (result.admitted, result.refusals, result.unknown) == (True, (), ())


def test_retirement_is_reported_and_counts_both_setback_kinds() -> None:
    history = (
        setback("DEMOTE", "chg-1", NOW - 90 * DAY_NS),
        setback("ROLLBACK", "chg-2", NOW - 60 * DAY_NS, scope(regime=RANGE)),
        setback("DEMOTE", "chg-3", NOW - 30 * DAY_NS, scope(family=None, regime=RANGE)),
        setback("ROLLBACK", "chg-4", NOW - DAY_NS, scope("lin-x")),
    )
    result = admit(setbacks=history)
    assert (result.retire_lineage, result.setbacks_in_window) == (True, 3)
    assert result.refusals == (R.LINEAGE_RETIRED,)


def test_the_scope_trade_count_is_anchored_at_the_latest_overlapping_loosen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Own-scope LOOSEN 30 days ago, a wider overlapping LOOSEN 8 days ago: the day check and
    the trade count both start at the wider one. A count anchored at the own LOOSEN, at no
    effect, or at an effect that is not in the overlapping history is refused; the mutant
    without that binding admits the own-scope count of 500 trades."""
    wide = NOW - 8 * DAY_NS
    history = (effect("chg-own", NOW - 30 * DAY_NS), effect("chg-wide", wide, scope(family=None)))
    counted = admit(
        loosen_effects=history, scope_trades_since_loosen=10, scope_trades_since_ns=wide
    )
    assert (counted.refusals, counted.unknown) == ((R.SCOPE_COOLDOWN,), ())
    met = admit(loosen_effects=history, scope_trades_since_loosen=100, scope_trades_since_ns=wide)
    assert (met.admitted, met.refusals) == (True, ())
    own_count: dict[str, Any] = {
        "loosen_effects": history,
        "scope_trades_since_loosen": 500,
        "scope_trades_since_ns": NOW - 30 * DAY_NS,
    }
    unbound = (
        own_count,
        own_count | {"scope_trades_since_ns": None},
        {"scope_trades_since_ns": NOW - DAY_NS},
    )
    for facts in unbound:
        with pytest.raises(ValueError, match=r"not anchored at the latest overlapping LOOSEN"):
            admit(**facts)
    monkeypatch.setattr(learn_admission, "_unbound_trade_count", lambda *_: False)
    assert admit(**own_count).admitted is True


def test_the_daily_cap_counts_the_utc_day_not_the_trailing_24_hours(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Three LOOSENs inside the trailing 24 hours but on the previous UTC day are admitted;
    the mutant that counts the trailing 24 hours refuses them."""
    assert {x.effect_ns // DAY_NS for x in EARLIER_UTC_DAY} == {NOW // DAY_NS - 1}
    assert all(NOW - x.effect_ns < DAY_NS for x in EARLIER_UTC_DAY)
    healthy = admit(active_lineages=100, loosen_effects=EARLIER_UTC_DAY)
    assert (healthy.admitted, healthy.refusals, healthy.unknown) == (True, (), ())
    monkeypatch.setattr(learn_admission, "_daily_cap", _trailing_day_cap)
    mutated = admit(active_lineages=100, loosen_effects=EARLIER_UTC_DAY)
    assert (mutated.refusals, mutated.unknown) == ((R.DAILY_CAP,), ())


# --- TIGHTEN ------------------------------------------------------------------------------


def test_tighten_has_no_cooldown_hold_cap_or_evidence_rule() -> None:
    raise_threshold = candidate(param(old="0.9", new="1.0", after=D(8)))
    result = admit(
        raise_threshold,
        s1=None,
        quarantine=None,
        daily_latch=True,
        p4_trip=None,
        book_drawdown=None,
        active_lineages=None,
        probation_trades_7d=None,
        loosen_effects=(effect("chg-l", NOW - DAY_NS),),
        setbacks=(setback("ROLLBACK", "chg-r", NOW - DAY_NS),),
        in_flight=(InFlightLoosen(candidate_ref="cand-0", scope=SCOPE),),
    )
    assert result.direction is Direction.TIGHTEN
    assert (result.admitted, result.refusals, result.unknown) == (True, (), ())
    assert (result.episodes, result.episode_floor) == (None, None)


def test_tighten_still_meets_the_step_cap() -> None:
    result = admit(candidate(param(old="0.9", new="1.1", after=D(8))))
    assert (result.direction, result.refusals) == (Direction.TIGHTEN, (R.STEP_CAP,))


def test_tighten_still_meets_the_frequency_rule() -> None:
    """A TIGHTEN predicted to raise the trade frequency above +50% is refused like a LOOSEN."""
    result = admit(candidate(param(old="0.9", new="1.0", after=D(16))), s1=None, quarantine=None)
    assert (result.direction, result.refusals, result.unknown) == (
        Direction.TIGHTEN,
        (R.FREQUENCY_INCREASE,),
        (),
    )


def test_a_mixed_pair_is_a_loosen() -> None:
    mixed = candidate(param(), param(name="exit.z_max", new="1.1", after=D(9)), pair="lab-1")
    result = admit(mixed, daily_latch=True)
    assert (result.direction, result.refusals) == (Direction.LOOSEN, (R.LOSS_HOLD,))


def test_a_per_symbol_tighten_is_not_refused_as_per_symbol() -> None:
    throttle = SymbolChange(symbol="BTCUSDT", old=D(1), new=D("0.5"), until_ns=NOW + DAY_NS)
    result = admit(candidate(throttle))
    assert (result.direction, result.admitted) == (Direction.TIGHTEN, True)


# --- named mutants (PLAN LE10 Mutations) ----------------------------------------------------


def _mutant_admits(
    monkeypatch: pytest.MonkeyPatch, name: str, replacement: Callable[..., Any], **case: Any
) -> tuple[AdmissionVerdict, AdmissionVerdict]:
    arguments = dict(case)
    cand = arguments.pop("cand", None)
    healthy = admit(cand, **arguments)
    monkeypatch.setattr(learn_admission, name, replacement)
    return healthy, admit(cand, **arguments)


def _strictly_before(evidence: StudyVerdict | None, rollback: int | None) -> bool | None:
    """Mutant: rows recorded AT the rollback instant are read as after it (< for <=)."""
    if evidence is None:
        return None
    return rollback is not None and evidence.window_start_ns < rollback


def _lineage_share_at_least_one(
    facts: AdmissionFacts, where: AdmissionScope, rules: AdmissionPolicy
) -> bool:
    """Mutant: the share read as at most max(1, floor(share x active)) lineages per week."""
    assert facts.active_lineages is not None
    week = {
        x.scope.lineage_id for x in facts.loosen_effects if facts.now_ns < x.effect_ns + 7 * DAY_NS
    } | {where.lineage_id}
    allowed = max(1, int(Fraction(rules.max_lineage_share) * facts.active_lineages))
    return len(week) > allowed


def _trailing_day_cap(facts: AdmissionFacts, rules: AdmissionPolicy) -> bool:
    """Mutant: the daily cap counted over the trailing 24 hours instead of the UTC day."""
    count = sum(1 for x in facts.loosen_effects if facts.now_ns - x.effect_ns < DAY_NS)
    return count >= rules.max_loosen_per_day


_JOINT_PREDICTION: Final = learn_admission._joint_prediction


def _equal_members_read_as_joint(cand: AdmissionCandidate) -> tuple[Fraction, Fraction] | None:
    """Mutant (the r4a shortcut): equal member predictions inferred to be one joint one."""
    members = {
        (x.predicted_frequency_before, x.predicted_frequency_after)
        for x in cand.changes
        if isinstance(x, ParamChange)
    }
    if len(cand.changes) > 1 and len(members) == 1:
        before, after = next(iter(members))
        if before is not None and after is not None:
            return Fraction(before), Fraction(after)
    return _JOINT_PREDICTION(cand)


def _joint_replaces_composition(
    cand: AdmissionCandidate, predictions: Sequence[tuple[Fraction, Fraction]], cap: Fraction
) -> bool:
    """Mutant (the r4a rule): an explicit joint prediction replaces the composed member bound."""
    joint = learn_admission._joint_prediction(cand)
    if joint is not None:
        return joint[1] > joint[0] * cap
    product = Fraction(1)
    for before, after in predictions:
        product *= after / before
    return product > cap


def _cap_without_policy(_rules: AdmissionPolicy) -> Fraction:
    """Mutant: the caller policy term dropped; only the 1/2 ceiling caps the increase."""
    return 1 + learn_admission.FREQUENCY_INCREASE_CAP


def _cap_with_max(rules: AdmissionPolicy) -> Fraction:
    """Mutant: max read for min, so a looser policy lifts the 1/2 ceiling."""
    return 1 + max(learn_admission.FREQUENCY_INCREASE_CAP, Fraction(rules.freq_increase_max))


def _cap_without_ceiling(rules: AdmissionPolicy) -> Fraction:
    """Mutant: the 1/2 ceiling dropped; the caller policy alone caps the increase."""
    return 1 + Fraction(rules.freq_increase_max)


MUTANTS: Final = [
    pytest.param(
        "_scope_cooldown",
        lambda *_: False,
        {
            "loosen_effects": (effect("chg-l", NOW - 8 * DAY_NS),),
            "scope_trades_since_loosen": 99,
            "scope_trades_since_ns": NOW - 8 * DAY_NS,
        },
        R.SCOPE_COOLDOWN,
        id="cooldown_removed",
    ),
    pytest.param(
        "_daily_cap",
        lambda *_: False,
        {"active_lineages": 100, "loosen_effects": TODAY_EFFECTS},
        R.DAILY_CAP,
        id="daily_cap_removed",
    ),
    pytest.param(
        "_lineage_cap",
        lambda *_: False,
        {"loosen_effects": (effect("chg-l", NOW - 6 * DAY_NS, scope(family=None, regime=RANGE)),)},
        R.LINEAGE_CAP,
        id="lineage_cap_removed",
    ),
    pytest.param(
        "_lineage_share",
        lambda *_: False,
        {
            "loosen_effects": (
                effect("chg-x", NOW - 2 * DAY_NS, scope("lin-x")),
                effect("chg-y", NOW - 3 * DAY_NS, scope("lin-y")),
            )
        },
        R.ACTIVE_LINEAGE_SHARE,
        id="lineage_share_removed",
    ),
    pytest.param(
        "_lineage_share",
        _lineage_share_at_least_one,
        {"active_lineages": 4},
        R.ACTIVE_LINEAGE_SHARE,
        id="lineage_share_read_as_at_least_one_lineage",
    ),
    pytest.param(
        "_probation_share",
        lambda *_: False,
        {"probation_trades_7d": 41},
        R.PROBATION_SHARE,
        id="probation_share_removed",
    ),
    pytest.param(
        "_retired",
        lambda *_: False,
        {
            "setbacks": tuple(
                setback("DEMOTE", f"chg-{i}", NOW - 90 * DAY_NS + i * DAY_NS) for i in range(3)
            )
        },
        R.LINEAGE_RETIRED,
        id="retirement_removed",
    ),
    pytest.param(
        "_evidence_before_rollback",
        lambda *_: False,
        {"setbacks": (setback("ROLLBACK", "chg-r", NOW - 20 * DAY_NS),)},
        R.EVIDENCE_BEFORE_ROLLBACK,
        id="evidence_before_rollback_removed",
    ),
    pytest.param(
        "_evidence_before_rollback",
        _strictly_before,
        {
            "setbacks": (setback("ROLLBACK", "chg-r", ROLLBACK_AT),),
            "s1": study_with(window_start_ns=ROLLBACK_AT, window_end_ns=NOW - DAY_NS),
        },
        R.EVIDENCE_BEFORE_ROLLBACK,
        id="rows_at_the_rollback_instant_counted",
    ),
    pytest.param(
        "_frequency",
        lambda *_: False,
        {"cand": candidate(param(after=D("15.01")))},
        R.FREQUENCY_INCREASE,
        id="frequency_rule_removed",
    ),
    pytest.param(
        "_pair_frequency",
        lambda *_: False,
        {"cand": PAIR_125},
        R.FREQUENCY_INCREASE,
        id="pair_frequency_composition_ignored",
    ),
    pytest.param(
        "_joint_prediction",
        lambda _: None,
        {"cand": JOINT_ABOVE_HALF},
        R.FREQUENCY_INCREASE,
        id="joint_prediction_ignored",
    ),
    pytest.param(
        "_pair_frequency",
        _joint_replaces_composition,
        {"cand": JOINT_WITHIN_CAP_MEMBERS_ABOVE},
        R.FREQUENCY_INCREASE,
        id="joint_prediction_replaces_the_composition",
    ),
    pytest.param(
        "_pair_frequency",
        _joint_replaces_composition,
        {"cand": JOINT_AT_CAP_MEMBERS_ABOVE},
        R.FREQUENCY_INCREASE,
        id="joint_prediction_at_cap_replaces_the_composition",
    ),
    pytest.param(
        "_frequency_cap",
        _cap_without_policy,
        {"cand": candidate(param(after=D(13))), "policy": FREQ_20},
        R.FREQUENCY_INCREASE,
        id="frequency_policy_term_dropped",
    ),
    pytest.param(
        "_frequency_cap",
        _cap_with_max,
        {"cand": candidate(param(after=D(13))), "policy": FREQ_20},
        R.FREQUENCY_INCREASE,
        id="frequency_policy_read_with_max",
    ),
    pytest.param(
        "_frequency_cap",
        _cap_without_ceiling,
        {"cand": candidate(param(after=D(16))), "policy": FREQ_100},
        R.FREQUENCY_INCREASE,
        id="frequency_ceiling_dropped",
    ),
    pytest.param(
        "_not_one_parameter",
        lambda *_: False,
        {"cand": candidate(param(), param(name="exit.z_max"))},
        R.STEP_NOT_ONE_PARAMETER,
        id="one_parameter_rule_removed",
    ),
    pytest.param(
        "_rollback_cooldown",
        lambda *_: False,
        {
            "setbacks": (setback("ROLLBACK", "chg-r", NOW - 13 * DAY_NS),),
            "s1": study_with(**LATER_STUDY),
        },
        R.ROLLBACK_COOLDOWN,
        id="rollback_cooldown_removed",
    ),
    pytest.param(
        "_loss_hold", lambda *_: False, {"daily_latch": True}, R.LOSS_HOLD, id="loss_hold_removed"
    ),
    pytest.param(
        "_step_cap",
        lambda *_: False,
        {"cand": candidate(param(new="0.8"))},
        R.STEP_CAP,
        id="step_cap_removed",
    ),
    pytest.param(
        "_per_symbol",
        lambda *_: False,
        {"cand": candidate(SymbolChange(symbol="BTCUSDT", old=D("0.5"), new=D(1), until_ns=NOW))},
        R.PER_SYMBOL_LOOSEN,
        id="per_symbol_loosen_accepted",
    ),
    pytest.param(
        "_discovered",
        lambda *_: True,
        {"s1": undiscovered_study()},
        R.NO_DISCOVERY,
        id="loosen_without_e_at_one_over_alpha_j",
    ),
    pytest.param(
        "_in_flight",
        lambda *_: False,
        {"in_flight": (InFlightLoosen(candidate_ref="cand-0", scope=SCOPE),)},
        R.IN_FLIGHT,
        id="in_flight_serialisation_removed",
    ),
    pytest.param(
        "_quarantined",
        lambda *_: False,
        {"quarantine": None},
        R.VECTOR_QUARANTINED,
        id="quarantine_unknown_read_as_clear",
    ),
]


@pytest.mark.parametrize(("name", "replacement", "case", "rule"), MUTANTS)
def test_named_mutant_turns_its_golden_red(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    replacement: Callable[..., Any],
    case: dict[str, Any],
    rule: AdmissionRefusal,
) -> None:
    """The healthy code refuses the case for ``rule``; the mutant drops exactly that refusal.
    On consistent producer DATA a missing discovery also fails the study, so that mutant is RED
    on its refusal, not on the admission flag."""
    healthy, mutated = _mutant_admits(monkeypatch, name, replacement, **case)
    assert healthy.admitted is False
    assert rule in healthy.refusals
    assert mutated.refusals == tuple(x for x in healthy.refusals if x is not rule)


@pytest.mark.parametrize(
    "cand",
    [
        pytest.param(PAIR_125, id="equal_member_predictions_at_half"),
        pytest.param(PAIR_69, id="equal_member_predictions_at_30_percent"),
    ],
)
def test_equal_member_predictions_read_as_joint_need_the_joint_to_replace_the_composition(
    monkeypatch: pytest.MonkeyPatch, cand: AdmissionCandidate
) -> None:
    """Lesson 46: the fail-closed composition overlaps the r4a shortcut mutant (equal member
    predictions inferred to be one joint prediction). That mutant alone still refuses, because
    the composed members refuse whatever the joint says. Combined with the mutant in which the
    joint prediction replaces the composition, it admits the pair, so the refusal still bites."""
    assert admit(cand).refusals == (R.FREQUENCY_INCREASE,)
    monkeypatch.setattr(learn_admission, "_joint_prediction", _equal_members_read_as_joint)
    assert admit(cand).refusals == (R.FREQUENCY_INCREASE,)
    monkeypatch.setattr(learn_admission, "_pair_frequency", _joint_replaces_composition)
    combined = admit(cand)
    assert (combined.admitted, combined.refusals, combined.unknown) == (True, (), ())


def _strictly_above(evidence: StudyVerdict) -> bool:
    """Mutant: E > 1/alpha_j read for E >= 1/alpha_j."""
    return quantize(evidence.log_e) > quantize(evidence.log_threshold)


def test_e_exactly_at_one_over_alpha_j_is_a_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """A verdict at log E = its log threshold (ln 20 = ln(1/alpha_1) at j = 1) is a discovery
    (PLAN 'E_t >= 1/alpha_j', the ELondBudget.advance rule the producer shares) and is
    admitted; the '>' mutant of _reached reads that genuine producer verdict as inconsistent
    DATA."""
    at = study_at_threshold()
    assert (at.log_e, at.discovered, at.passed, at.refusals) == (
        healthy_study().log_threshold,
        True,
        True,
        (),
    )
    assert quantize(at.log_e) == quantize(at.log_threshold)
    result = admit(s1=at)
    assert (result.admitted, result.refusals, result.unknown) == (True, (), ())
    monkeypatch.setattr(learn_admission, "_reached", _strictly_above)
    with pytest.raises(ValueError, match=r"discovery is inconsistent"):
        admit(s1=at)


def _floored_level_log_threshold(budget: ELondBudget) -> Decimal:
    """Mutant (the round-5 binding): ln(1/alpha_j) of the floored level, not ln(next_threshold)."""
    with localcontext(LEARN_CTX):
        return quantize((1 / budget.next_level).ln())


def test_admission_reads_the_threshold_the_e_lond_advance_reads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review r2c [3]: one threshold source. A verdict at j = 2 whose log E lies between
    ln(next_threshold) and ln(1/alpha_2) passes the budget's own advance test and is admitted;
    the mutant restoring ln(1/alpha_j) refuses that genuine producer verdict as DATA."""
    between = study_between_thresholds()
    assert (between.j, between.alpha_j, between.threshold) == (2, D("0.016666666666"), D(60))
    assert (SECOND_BUDGET.next_level, SECOND_BUDGET.next_threshold) == (
        between.alpha_j,
        between.threshold,
    )
    assert between.log_threshold == LN_60 == log_threshold(SECOND_BUDGET.next_threshold)
    assert _floored_level_log_threshold(SECOND_BUDGET) == LN_INVERSE_FLOORED_LEVEL_2
    assert LN_60 < between.log_e < LN_INVERSE_FLOORED_LEVEL_2
    assert (between.discovered, between.passed) == (True, True)
    assert SECOND_BUDGET.advance(log_e_value=between.log_e)[1] is True
    result = admit(s1=between, budget=SECOND_BUDGET)
    assert (result.admitted, result.refusals, result.unknown) == (True, (), ())
    monkeypatch.setattr(learn_admission, "_log_threshold", _floored_level_log_threshold)
    with pytest.raises(ValueError, match=r"log threshold is not ln\(next_threshold\)"):
        admit(s1=between, budget=SECOND_BUDGET)


VARIANT_ROWS: Final = [
    pytest.param(
        candidate,
        verdict(study(), variant_ref=OTHER_VARIANT),
        (),
        id="study_of_another_variant",
    ),
    pytest.param(
        lambda: candidate(param(), param(name="exit.z_max", new_rule=OTHER_VARIANT), pair="lab-1"),
        healthy_study(),
        (R.STEP_NOT_ONE_PARAMETER,),
        id="pair_member_of_another_version",
    ),
]


@pytest.mark.parametrize(("build", "s1", "mutated"), VARIANT_ROWS)
def test_a_study_of_another_variant_is_a_data_error(
    monkeypatch: pytest.MonkeyPatch,
    build: Callable[[], AdmissionCandidate],
    s1: StudyVerdict,
    mutated: tuple[AdmissionRefusal, ...],
) -> None:
    """Review r3b [4]: a passed study admits only the candidate whose every parameter member
    creates the variant it measured. The mutant without that binding evaluates the candidate
    (the lone member admitted; the mixed pair refused only by the one-parameter rule)."""
    assert s1.passed is True
    with pytest.raises(ValueError, match=r"measured another variant than the candidate's version"):
        admit(build(), s1=s1)
    monkeypatch.setattr(learn_admission, "_study_of_another_variant", lambda *_: False)
    assert admit(build(), s1=s1).refusals == mutated


# --- the frequency cap is learn_adapt's apply-time cap ----------------------------------------

ADAPT_FREQUENCY_REFUSAL: Final = "predicted frequency increase exceeds 50 percent or is incomplete"
"""learn_adapt._param_version's refusal of a prediction above Fraction(3, 2) of its base."""


def _step_up(value: Decimal, digits: int) -> Decimal:
    """``value`` plus one unit in its ``digits``-th significant digit, computed exactly."""
    with localcontext() as context:
        context.prec = digits
        context.traps[Inexact] = True
        return value + D(1).scaleb(value.adjusted() - digits + 1)


def _frequency_at_cap(before: Decimal) -> Decimal:
    """before x (1 + FREQUENCY_INCREASE_CAP), read from the module at call time, as a Decimal."""
    exact = Fraction(before) * (1 + learn_admission.FREQUENCY_INCREASE_CAP)
    with localcontext(LEARN_CTX):
        value = D(exact.numerator) / D(exact.denominator)
    assert Fraction(value) == exact
    return value


def test_frequency_cap_fixture_has_an_independent_contract() -> None:
    assert learn_admission.FREQUENCY_INCREASE_CAP == Fraction(1, 2)


def _apply_outcome(after: Decimal) -> str:
    """learn_adapt.apply_change of test_adapt's exact +20% TIGHTEN step (5 -> 6) predicting a
    frequency 10 -> ``after``: the applied new value, or the refusal message."""
    step = adapt_fixtures.changed(
        adapt_fixtures.param_change(), old=D(5), new=D(6), predicted_frequency_after=after
    )
    supplied = adapt_fixtures.changed(
        adapt_fixtures.version(), params=(ParamValue(name="threshold", value=D(5)),)
    )
    proposed = adapt_fixtures.proposal(step, LearnLayer.RULE_PARAM, Direction.TIGHTEN)
    try:
        result = apply_change(
            adapt_fixtures.manifest(),
            proposed,
            specs=(adapt_fixtures.spec(),),
            versions=(supplied,),
        )
    except ValueError as error:
        return str(error)
    assert result.new_rule_version is not None
    return str(result.new_rule_version.params[0].value)


def _cap_outcomes() -> tuple[object, ...]:
    """Both modules at the admission cap and one LearningRawDecimal quantum above it: the
    admission refusals of the golden LOOSEN, then the learn_adapt.apply_change outcomes."""
    assert adapt_fixtures.param_change().predicted_frequency_before == FREQ_BEFORE
    at = _frequency_at_cap(FREQ_BEFORE)
    above = _step_up(at, DECIMAL_MAX_DIGITS)
    return (
        admit(candidate(param(after=at))).refusals,
        admit(candidate(param(after=above))).refusals,
        _apply_outcome(at),
        _apply_outcome(above),
    )


def _adapt_cap_read_as_8_5(*args: Any) -> Fraction:
    """Mutant of the learn_adapt.py literal Fraction(3, 2) (its apply-time cap read as 8/5);
    every other Fraction learn_adapt builds is unchanged."""
    if args == (3, 2):
        return Fraction(8, 5)
    return Fraction(*args)


def test_the_frequency_cap_is_learn_adapts_apply_time_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    """1 + FREQUENCY_INCREASE_CAP is the boundary learn_adapt.apply_change enforces at apply
    time (its literal Fraction(3, 2)): a member exactly at the cap is admitted and applied, and
    one LearningRawDecimal quantum above it (15 + 1e-38, the last of its 40 digits) is refused
    by both. Mutants: the admission cap moved to 2/5, or learn_adapt's literal read as 8/5;
    either one lets learn_adapt apply what admission refuses."""
    at = _frequency_at_cap(FREQ_BEFORE)
    above = _step_up(at, DECIMAL_MAX_DIGITS)
    assert above > at
    with pytest.raises(ValidationError, match=r"number out of range"):
        param(after=_step_up(at, DECIMAL_MAX_DIGITS + 1))
    healthy = ((), (R.FREQUENCY_INCREASE,), "6", ADAPT_FREQUENCY_REFUSAL)
    assert _cap_outcomes() == healthy
    drifted = ((), (R.FREQUENCY_INCREASE,), "6", "6")
    with monkeypatch.context() as patch:
        patch.setattr(learn_admission, "FREQUENCY_INCREASE_CAP", Fraction(2, 5))
        assert _cap_outcomes() == drifted
    with monkeypatch.context() as patch:
        patch.setattr(learn_adapt, "Fraction", _adapt_cap_read_as_8_5)
        assert _cap_outcomes() == drifted
    assert _cap_outcomes() == healthy


def test_lm07_trades_counted_instead_of_episodes_refuses_the_golden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The golden's scope has 0 trades since its last LOOSEN but its study 120 paired episodes
    (n_eff): the healthy code admits on episodes, the LM07 mutant refuses on trades."""
    healthy, mutated = _mutant_admits(
        monkeypatch,
        "_episodes",
        lambda _study, facts: D(facts.scope_trades_since_loosen),
        scope_trades_since_loosen=0,
    )
    assert (healthy.admitted, healthy.episodes) == (True, D("120.000000000000"))
    assert (mutated.admitted, mutated.refusals) == (False, (R.EPISODES_BELOW_FLOOR,))
    assert mutated.episodes == D(0)


# --- validation -----------------------------------------------------------------------------


def test_a_verdict_admitted_with_a_refusal_is_refused() -> None:
    good = admit().model_dump()
    with pytest.raises(ValidationError, match=r"admitted exactly"):
        AdmissionVerdict.model_validate(good | {"refusals": (R.DAILY_CAP,)})
    with pytest.raises(ValidationError, match=r"catalogue order"):
        AdmissionVerdict.model_validate(
            good | {"admitted": False, "refusals": (R.DAILY_CAP, R.LOSS_HOLD)}
        )
    with pytest.raises(ValidationError, match=r"among the refusals"):
        AdmissionVerdict.model_validate(
            good | {"admitted": False, "refusals": (R.LOSS_HOLD,), "unknown": (R.DAILY_CAP,)}
        )


def test_history_after_now_or_replayed_is_refused() -> None:
    with pytest.raises(ValidationError, match=r"after now"):
        AdmissionFacts(**(FACTS | {"loosen_effects": (effect("chg-l", NOW + 1),)}))
    with pytest.raises(ValidationError, match=r"replayed"):
        AdmissionFacts(
            **(FACTS | {"setbacks": (setback("DEMOTE", "c", 5), setback("DEMOTE", "c", 5))})
        )
    with pytest.raises(ValidationError, match=r"exceeds the total"):
        AdmissionFacts(**(FACTS | {"scope_trades_7d": 201}))


def _pair(*, before: Decimal = FREQ_BEFORE, **changes: Any) -> AdmissionCandidate:
    """A Lab-validated pair whose second member predicts from ``before``."""
    second = param(name="exit.z_max", before=before, after=before * D("1.2"))
    return candidate(param(), second, pair="lab-1", **changes)


BASE_ERRORS: Final = [
    pytest.param(
        lambda: _pair(before=D(20)),
        "_split_base",
        r"one base rule version predict one base frequency",
        (),
        id="members_predict_from_two_base_frequencies",
    ),
    pytest.param(
        lambda: _pair(joint=(D(20), D(29))),
        "_joint_off_base",
        r"starts from the members' base",
        (),
        id="joint_prediction_from_another_base",
    ),
    pytest.param(
        lambda: _pair(joint=(FREQ_BEFORE, None)),
        "_half_joint",
        r"carries both its before and after",
        (),
        id="half_a_joint_prediction",
    ),
    pytest.param(
        lambda: candidate(param(), joint=(FREQ_BEFORE, D(15))),
        "_joint_outside_pair",
        r"only a Lab-validated pair",
        (),
        id="joint_prediction_on_one_parameter",
    ),
    pytest.param(
        lambda: candidate(param(), param(name="exit.z_max"), joint=(FREQ_BEFORE, D(15))),
        "_joint_outside_pair",
        r"only a Lab-validated pair",
        (R.STEP_NOT_ONE_PARAMETER,),
        id="joint_prediction_on_a_pair_without_the_lab",
    ),
]


@pytest.mark.parametrize(("build", "name", "match", "mutated"), BASE_ERRORS)
def test_a_candidate_that_disagrees_with_its_own_base_is_a_data_error(
    monkeypatch: pytest.MonkeyPatch,
    build: Callable[[], AdmissionCandidate],
    name: str,
    match: str,
    mutated: tuple[AdmissionRefusal, ...],
) -> None:
    """Members of one base rule version predict from one base frequency, and a joint prediction
    is a complete prediction of a Lab-validated pair from that base. Each check refuses its own
    row as a DATA error; the mutant without it builds the candidate and evaluates it."""
    with pytest.raises(ValidationError, match=match):
        build()
    monkeypatch.setattr(learn_admission, name, lambda _: False)
    assert admit(build()).refusals == mutated


def test_a_foreign_quarantine_study_or_budget_is_refused() -> None:
    with pytest.raises(ValueError, match=r"another vector or time"):
        admit(quarantine=quarantine_after_rollbacks((), "aa" * 32, NOW))
    with pytest.raises(ValueError, match=r"another vector or time"):
        admit(quarantine=quarantine_after_rollbacks((), VECTOR, NOW - 1))
    with pytest.raises(ValueError, match=r"another gate policy"):
        admit(s1=study_with(policy_hash="aa" * 32))
    with pytest.raises(ValueError, match=r"after now"):
        admit(s1=study_with(window_end_ns=NOW + 1))
    lookalike = SimpleNamespace(
        alpha=D("0.10"), tests=0, discoveries=0, next_level=D("0.05"), next_threshold=D(20)
    )
    with pytest.raises(TypeError, match=r"native learn_seq\.ELondBudget"):
        admit(budget=lookalike)


def test_the_forged_study_fixtures_start_from_measured_verdicts() -> None:
    """Preconditions of the LM08 rows: the producer's small-edge verdict fails discovery alone
    at the first level of the policy budget, with log E between the forged 0.5 and ln 20; the
    unsplit forgery's log E 2.4 lies between ln 10 (alpha 0.10) and ln 20 (alpha_j 0.05)."""
    small = undiscovered_study()
    assert small.refusals == (GateRefusal.NO_DISCOVERY,)
    assert (small.alpha_j, small.j, small.threshold) == (D("0.05"), 1, D(20))
    assert (BUDGET.next_level, BUDGET.next_threshold) == (D("0.05"), D(20))
    assert small.log_threshold == log_threshold(D(20))
    assert D("0.5") < small.log_e < small.log_threshold
    assert UNSPLIT["log_threshold"] < D("2.4") < healthy_study().log_threshold
    assert SPENT.next_level == 0
    assert SPENT.next_threshold is None
    # The over-spent budget: a state no constructor admits, whose level breaks the LM08 split
    # alpha_j <= alpha/(j + 1) at j = 1, read by the healthy verdict's log E above ln(1/0.30).
    with pytest.raises(ValueError, match=r"invalid e-LOND budget state"):
        ELondBudget(alpha=D("0.10"), discoveries=5)
    assert (FORGED_BUDGET.alpha, FORGED_BUDGET.tests, FORGED_BUDGET.discoveries) == (
        GATE.fdr_alpha,
        0,
        5,
    )
    assert FORGED_BUDGET.next_level == D("0.3")
    assert FORGED_BUDGET.next_level > GATE.fdr_alpha / 2
    assert FORGED_BUDGET.next_threshold == D("3.333333333334")  # 2/0.6, rounded up
    assert healthy_study().log_e > log_threshold(FORGED_BUDGET.next_threshold)


def _forged(
    name: str,
    changes: dict[str, Any],
    helper: str,
    replacement: Callable[..., Any],
    match: str,
    *,
    base: Callable[[], StudyVerdict] = healthy_study,
    budget: ELondBudget = BUDGET,
) -> Any:
    return pytest.param(base, changes, budget, helper, replacement, match, id=name)


FORGED_STUDIES: Final = [
    _forged(
        "estimate_carried_with_single_floor",
        {"estimate_share": D("0.6")},
        "_episode_floor",
        lambda study, _gate: study.min_obs,
        r"floor is inconsistent",
    ),
    _forged(
        "passed_below_its_floor",
        {"n_eff": D(50)},
        "_below_floor",
        lambda *_: False,
        r"n_eff is inconsistent",
    ),
    _forged(
        "passed_with_unknown_n_eff",
        {"n_eff": None},
        "_below_floor",
        lambda *_: False,
        r"n_eff is inconsistent",
    ),
    _forged(
        "discovered_below_one_over_alpha_j",
        {"log_e": D("2.995732273553")},
        "_reached",
        lambda *_: True,
        r"discovery is inconsistent",
    ),
    _forged(
        "n_eff_above_its_own_count",
        {"n": 50},
        "_n_eff_above_n",
        lambda *_: False,
        r"n_eff exceeds its own paired count n",
    ),
    # LM08 / "a LOOSEN without E >= 1/alpha_j": each row is refused by its own e-LOND binding
    # and admitted by the mutant without that binding.
    _forged(
        "lowered_log_threshold",
        {"log_threshold": D("0.5"), "discovered": True, "passed": True, "refusals": ()},
        "_tested_at_next_level",
        lambda *_: None,
        r"log threshold is not ln\(next_threshold\) of the budget",
        base=undiscovered_study,
    ),
    _forged(
        "unsplit_alpha_j",
        UNSPLIT | {"log_e": D("2.4")},
        "_tested_at_next_level",
        lambda *_: None,
        r"alpha_j is not the lineage's next e-LOND level",
    ),
    _forged(
        "unsplit_by_a_foreign_budget",
        UNSPLIT,
        "_own_budget",
        lambda *_: True,
        r"the gate policy's own FDR budget",
        budget=ELondBudget(alpha=D("0.20")),
    ),
    _forged(
        "budget_mutated_past_its_invariant",
        {
            "alpha_j": FORGED_BUDGET.next_level,
            "threshold": FORGED_BUDGET.next_threshold,
            "log_threshold": log_threshold(FORGED_BUDGET.next_threshold),
        },
        "_rebuilt_budget",
        lambda budget: budget,
        r"invalid e-LOND budget state",
        budget=FORGED_BUDGET,
    ),
    _forged(
        "j_not_the_next_test_number",
        {"j": 2},
        "_tested_at_next_level",
        lambda *_: None,
        r"j is not the lineage's next e-LOND test number",
    ),
    _forged(
        "threshold_not_the_next_threshold",
        {"threshold": D(19)},
        "_tested_at_next_level",
        lambda *_: None,
        r"threshold is not the lineage's next e-LOND threshold",
    ),
    _forged(
        "no_testable_level_left",
        {"alpha_j": D(0), "j": SPENT.tests + 1, "threshold": None},
        "_tested_at_next_level",
        lambda *_: None,
        r"no testable level left",
        budget=SPENT,
    ),
]


@pytest.mark.parametrize(
    ("base", "changes", "budget", "name", "replacement", "match"), FORGED_STUDIES
)
def test_a_forged_study_verdict_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    base: Callable[[], StudyVerdict],
    changes: dict[str, Any],
    budget: ELondBudget,
    name: str,
    replacement: Callable[..., Any],
    match: str,
) -> None:
    """A verdict the producer cannot emit (passed with an evidence claim its own numbers or
    the lineage e-LOND budget deny, or bound to a budget mutated past its own invariant) is
    refused by its own binding; the mutant that drops that binding admits the forged verdict."""
    forged = StudyVerdict.model_validate(base().model_dump() | changes)
    with pytest.raises(ValueError, match=match):
        admit(s1=forged, budget=budget)
    monkeypatch.setattr(learn_admission, name, replacement)
    assert admit(s1=forged, budget=budget).admitted is True


def test_a_study_from_another_floor_is_refused() -> None:
    """The healthy verdict (min_obs 100) is not the verdict of a gate whose floor is 110."""
    with pytest.raises(ValueError, match=r"floor is inconsistent"):
        admit(gate=policy(s1_min_obs=110))


FORGED_QUARANTINES: Final = [
    pytest.param(5, False, id="five_rollbacks_flagged_clear"),
    pytest.param(1, True, id="one_rollback_flagged_quarantined"),
]


@pytest.mark.parametrize(("rollbacks", "flag"), FORGED_QUARANTINES)
def test_a_forged_quarantine_verdict_is_refused(
    monkeypatch: pytest.MonkeyPatch, rollbacks: int, flag: bool
) -> None:
    """The outcome is re-derived from the measured count; a mutant reading the flag alone
    admits the forged clear verdict (or refuses the forged quarantined one)."""
    forged = QuarantineVerdict(VECTOR, NOW - QUARANTINE_WINDOW_NS, rollbacks, flag)
    with pytest.raises(ValueError, match=r"inconsistent with its rollback count"):
        admit(quarantine=forged)
    monkeypatch.setattr(learn_admission, "_quarantined", lambda verdict, *_: verdict.quarantined)
    assert admit(quarantine=forged).admitted is not flag


def test_a_quarantine_verdict_with_a_foreign_count_type_is_refused() -> None:
    """A bool count is not a native int count, even though bool subclasses int."""
    forged = QuarantineVerdict(
        vector_hash=VECTOR,
        window_start_ns=NOW - QUARANTINE_WINDOW_NS,
        rollbacks_in_window=True,
        quarantined=True,
    )
    with pytest.raises(TypeError, match=r"native count and flag"):
        admit(quarantine=forged)


def test_the_scope_overlap_is_symmetric_with_wildcards() -> None:
    whole = scope(family=None, regime=None)
    assert whole.overlaps(SCOPE)
    assert SCOPE.overlaps(whole)
    assert not scope(regime=RANGE).overlaps(SCOPE)
    assert not scope("lin-x", None, None).overlaps(SCOPE)


# --- e-LOND numbering (at most K variants) --------------------------------------------------


def test_variants_are_numbered_by_plateau_score_then_id() -> None:
    variants = (
        StudyVariant(variant_ref="v-b", plateau_score=D("0.4")),
        StudyVariant(variant_ref="v-a", plateau_score=D("0.4")),
        StudyVariant(variant_ref="v-c", plateau_score=D("0.9")),
        StudyVariant(variant_ref="v-d", plateau_score=D("-0.1")),
    )
    numbered = number_variants(
        variants, policy=POLICY, budget=ELondBudget(alpha=D("0.10"), tests=2)
    )
    assert [(x.j, x.variant_ref) for x in numbered] == [
        (3, "v-c"),
        (4, "v-a"),
        (5, "v-b"),
        (6, "v-d"),
    ]


def test_more_than_k_or_unmeasured_variants_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    five = tuple(StudyVariant(variant_ref=f"v-{i}", plateau_score=D(i)) for i in range(5))
    budget = ELondBudget(alpha=D("0.10"))
    with pytest.raises(ValueError, match=r"at most K"):
        number_variants(five, policy=POLICY, budget=budget)
    with pytest.raises(ValueError, match=r"unmeasured plateau"):
        number_variants(
            (StudyVariant(variant_ref="v", plateau_score=None),), policy=POLICY, budget=budget
        )
    with pytest.raises(ValueError, match=r"distinct"):
        number_variants(five[:1] * 2, policy=POLICY, budget=budget)
    # Mutant: the K cap removed registers the fifth variant.
    monkeypatch.setattr(learn_admission, "_too_many", lambda *_: False)
    assert len(number_variants(five, policy=POLICY, budget=budget)) == 5


def test_the_admission_module_is_scanned_by_the_static_kernel_check() -> None:
    assert "learn_admission.py" in {path.name for path in learn_modules()}
