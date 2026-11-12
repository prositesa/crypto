"""LE10 admission of one candidate (learn_admission, PLAN 5.5 step caps, cooldowns and caps).

The golden is a LOOSEN that every rule admits; each case changes ONE input and asserts the
exact refusal tuple (canonical order) and the exact ``unknown`` subset. Boundary neighbours
(a value exactly at a cap or a cooldown end) are admitted, so a >= mutant of a > comparison is
RED too. Named mutants (lesson 81, PLAN LE10 Mutations) replace one rule of the module and
remove its refusal from a case that carries it: cooldown removed, rollback cooldown removed,
loss hold removed, step cap removed, per-symbol LOOSEN accepted, LOOSEN without E >= 1/alpha_j
accepted, the K-variant cap removed; LM07 (trades counted instead of episodes) refuses the
golden that the healthy code admits.

Every S1 verdict that carries an evidence rule comes from the real producer
``learn_gate.evaluate_study`` (test_learn_gate's study: 120 paired episodes, n_eff 120): the
ESTIMATE floor, the episode floor and the missing discovery are measured, never forged. Only a
window shift (the rollback cases) revalidates the healthy DATA through StudyVerdict; forged
inconsistent verdicts appear only in the tests that prove they are refused.
"""

from collections.abc import Callable
from decimal import Decimal
from functools import cache
from typing import Any, Final

import pytest
from pydantic import ValidationError

from tests.unit.learn.test_learn_gate import POLICY_VALUES, policy, study, verdict
from tests.unit.learn.test_learn_static import learn_modules
from trader_domain import learn_admission
from trader_domain.brain_pack import RegimeBucket
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import ParamChange, ParamSpec, SymbolChange
from trader_domain.learn_admission import (
    DAY_NS,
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
from trader_domain.learn_gate import GatePolicy, StudyVerdict
from trader_domain.learn_rollback import (
    QUARANTINE_WINDOW_NS,
    QuarantineVerdict,
    RollbackEvent,
    quarantine_after_rollbacks,
)
from trader_domain.learn_seq import ELondBudget
from trader_domain.learn_vocab import Direction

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
NEW_RULE: Final = "rv_" + "1" * 26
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
) -> ParamChange:
    return ParamChange(
        rule_version_id=RULE,
        new_rule_version_id=NEW_RULE,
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
    scope: AdmissionScope = SCOPE,
    ref: str = "cand-1",
) -> AdmissionCandidate:
    return AdmissionCandidate(
        candidate_ref=ref,
        scope=scope,
        changes=changes or (param(),),
        lab_pair_ref=pair,
        vector_hash=VECTOR,
    )


FACTS: Final[dict[str, Any]] = {
    "now_ns": NOW,
    "loosen_effects": (),
    "setbacks": (),
    "in_flight": (),
    "scope_trades_since_loosen": 0,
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


def scope(lineage: str = LINEAGE, family: Any = PERP, regime: Any = UP) -> AdmissionScope:
    return AdmissionScope(lineage_id=lineage, family=family, regime_bucket=regime)


def effect(ref: str, at_ns: int, where: AdmissionScope = SCOPE) -> LoosenEffect:
    return LoosenEffect(change_ref=ref, scope=where, effect_ns=at_ns)


def setback(kind: Any, ref: str, at_ns: int, where: AdmissionScope = SCOPE) -> Setback:
    return Setback(kind=kind, change_ref=ref, scope=where, at_ns=at_ns)


QUARANTINE_CLEAR: Final = quarantine_after_rollbacks((), VECTOR, NOW)
_ABSENT: Final = object()


def admit(
    cand: AdmissionCandidate | None = None,
    *,
    s1: Any = _ABSENT,
    quarantine: Any = _ABSENT,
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
            cand=candidate(
                param(), param(name="exit.z_max"), param(name="exit.z_max"), pair="lab-1"
            ),
        ),
        _case(
            "frequency_above_half",
            (R.FREQUENCY_INCREASE,),
            cand=candidate(param(after=D("15.01"))),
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
            "loosen_6_days_ago_wider_scope",
            (R.SCOPE_COOLDOWN, R.LINEAGE_CAP),
            loosen_effects=(effect("chg-l", NOW - 6 * DAY_NS, scope(family=None)),),
        ),
        _case(
            "loosen_8_days_ago_99_trades",
            (R.SCOPE_COOLDOWN,),
            loosen_effects=(effect("chg-l", NOW - 8 * DAY_NS),),
            scope_trades_since_loosen=99,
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
            loosen_effects=tuple(
                effect(f"chg-{i}", NOW - i, scope(f"lin-{i}")) for i in range(1, 4)
            ),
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
                "setbacks": (setback("ROLLBACK", "chg-r", NOW - 13 * DAY_NS, scope("lin-x")),),
            },
            id="rollback_in_other_lineage",
        ),
        pytest.param(
            {
                "loosen_effects": (effect("chg-l", NOW - 7 * DAY_NS),),
                "scope_trades_since_loosen": 100,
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
        pytest.param({"probation_trades_7d": 40}, id="probation_share_exactly_cap"),
        pytest.param(
            {"in_flight": (InFlightLoosen(candidate_ref="cand-0", scope=scope(regime=RANGE)),)},
            id="disjoint_scope_in_flight",
        ),
        pytest.param(
            {"in_flight": (InFlightLoosen(candidate_ref="cand-1", scope=SCOPE),)},
            id="itself_in_flight",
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


MUTANTS: Final = [
    pytest.param(
        "_scope_cooldown",
        lambda *_: False,
        {
            "loosen_effects": (effect("chg-l", NOW - 8 * DAY_NS),),
            "scope_trades_since_loosen": 99,
        },
        R.SCOPE_COOLDOWN,
        id="cooldown_removed",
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


def test_a_foreign_quarantine_or_study_is_refused() -> None:
    with pytest.raises(ValueError, match=r"another vector or time"):
        admit(quarantine=quarantine_after_rollbacks((), "aa" * 32, NOW))
    with pytest.raises(ValueError, match=r"another vector or time"):
        admit(quarantine=quarantine_after_rollbacks((), VECTOR, NOW - 1))
    with pytest.raises(ValueError, match=r"another gate policy"):
        admit(s1=study_with(policy_hash="aa" * 32))
    with pytest.raises(ValueError, match=r"after now"):
        admit(s1=study_with(window_end_ns=NOW + 1))


FORGED_STUDIES: Final = [
    pytest.param(
        {"estimate_share": D("0.6")},
        "_episode_floor",
        lambda study, _gate: study.min_obs,
        r"floor is inconsistent",
        id="estimate_carried_with_single_floor",
    ),
    pytest.param(
        {"n_eff": D(50)},
        "_below_floor",
        lambda *_: False,
        r"n_eff is inconsistent",
        id="passed_below_its_floor",
    ),
    pytest.param(
        {"n_eff": None},
        "_below_floor",
        lambda *_: False,
        r"n_eff is inconsistent",
        id="passed_with_unknown_n_eff",
    ),
    pytest.param(
        {"log_e": D("2.995732273553")},
        "_reached",
        lambda *_: True,
        r"discovery is inconsistent",
        id="discovered_below_one_over_alpha_j",
    ),
]


@pytest.mark.parametrize(("changes", "name", "replacement", "match"), FORGED_STUDIES)
def test_a_forged_study_verdict_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    changes: dict[str, Any],
    name: str,
    replacement: Callable[..., Any],
    match: str,
) -> None:
    """A verdict the producer cannot emit (passed with an evidence claim its own numbers deny)
    is refused; the mutant that drops that binding admits the forged verdict."""
    forged = study_with(**changes)
    with pytest.raises(ValueError, match=match):
        admit(s1=forged)
    monkeypatch.setattr(learn_admission, name, replacement)
    assert admit(s1=forged).admitted is True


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
