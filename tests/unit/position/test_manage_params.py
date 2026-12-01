"""The LE2 ParamSpecs of the ``manage.*`` tunables (Phase 10-11 plan OP15 "Parameters are
ParamSpecs" and the OP16 "Keys" table; C-1 "every tunable value has one; the default lies in
[lo, hi]; (hi - lo)/step is an integer"; C-2 "an out-of-spec value is refused").

Each control below is a function that runs its subject on a concrete table and returns the
problems it finds; the test asserts none on the real table and at least one on a mutant of it.

* the thirteen retained keys are pinned and split into ParamSpecs, fixed numbers and flags;
* every default is the plan table's and builds the policy objects the position tests use;
* ``lo`` and ``hi`` are exactly the bounds the real ``manage_vocab`` validators accept;
* the direction of every spec is what the real evaluator formulas do between ``lo`` and ``hi``;
* the real LE2 change path (``learn_adapt.apply_change``) moves between every pair of
  neighbouring grid points of every spec, so no declared bound is unreachable or a dead end;
* a value off its grid, out of range, missing, extra or misordered is refused.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise

import pytest
from pydantic import ValidationError

from tests.unit.position.support import (
    FILL_NS,
    HOLD_NS,
    funding,
    make_facts,
    make_filters,
    make_profile,
    make_state,
)
from trader_domain.brain_pack import RegimeBucket
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.learn_adapt import (
    AdaptationSet,
    CellBinding,
    CellKey,
    ChampionBinding,
    EvidenceSnapshot,
    ParamChange,
    ParamSpec,
    ParamValue,
    Proposal,
    Proposer,
    RuleState,
    RuleVersion,
    VersionResults,
    apply_change,
    classify_change,
)
from trader_domain.learn_vocab import ChangeKind, Direction, FreezeMode, LearnLayer, ReasonCode
from trader_domain.manage_eval import (
    TRAIL_STEP_ATR_SHARE,
    decide_manage,
    funding_close_due,
    trail_activation_level,
    trail_level,
)
from trader_domain.manage_params import (
    MANAGE_FIXED_FLAGS,
    MANAGE_FIXED_NUMBERS,
    MANAGE_KEYS,
    MANAGE_PARAM_SPECS,
    MANAGE_SPEC_NAMES,
    MANAGE_SPEC_SOURCES,
    MAX_STEP_SHARE_OF_LO,
    SpecSource,
    break_even_spec,
    checked_values,
    default_values,
    funding_policy,
    session_policy,
    time_stop_spec,
    trail_spec,
)
from trader_domain.manage_vocab import (
    BreakEvenSpec,
    ClusterPolicy,
    FundingPolicy,
    ManageReason,
    SessionPolicy,
    TimeStopSpec,
    TrailSpec,
)

D = Decimal
EPS = D("0.000001")

PLAN_KEYS = (
    "manage.be_r",
    "manage.trail.activate_r",
    "manage.trail.m",
    "manage.trail.min_step_atr",
    "manage.trail.min_interval_s",
    "manage.time.soft_rho",
    "manage.time.soft_mu",
    "manage.funding.tau_s",
    "manage.funding.phi_hard",
    "manage.funding.phi",
    "manage.tradfi.pre_close_s",
    "manage.tradfi.weekend_hold",
    "manage.btc_shock_be",
)
"""The OP16 rows retained after the closing K19 amendment."""

PLAN_DEFAULTS: Mapping[str, Decimal | bool] = {
    "manage.be_r": D("1.0"),
    "manage.trail.activate_r": D("1.5"),
    "manage.trail.m": D(3),
    "manage.trail.min_step_atr": D("0.25"),
    "manage.trail.min_interval_s": D(60),
    "manage.time.soft_rho": D("0.5"),
    "manage.time.soft_mu": D("0.5"),
    "manage.funding.tau_s": D(600),
    "manage.funding.phi_hard": D("0.25"),
    "manage.funding.phi": D("0.10"),
    "manage.tradfi.pre_close_s": D(900),
    "manage.tradfi.weekend_hold": False,
    "manage.btc_shock_be": True,
}
"""The approved defaults of the retained OP16 rows."""

SPEC_NAMES = (
    "manage.be_r",
    "manage.funding.tau_s",
    "manage.trail.activate_r",
    "manage.trail.m",
)


def _changed(spec: ParamSpec, **changes: object) -> ParamSpec:
    """A new validated spec with some fields replaced (the mutants are real ParamSpecs)."""
    return ParamSpec(**{**spec.model_dump(), **changes})


def _mutated(name: str, **changes: object) -> tuple[ParamSpec, ...]:
    return tuple(_changed(x, **changes) if x.name == name else x for x in MANAGE_PARAM_SPECS)


def _values(**changes: Decimal) -> tuple[ParamValue, ...]:
    """The defaults with some values replaced, by the last segment(s) of the key."""
    by_key = {"manage." + key.replace("__", "."): value for key, value in changes.items()}
    assert set(by_key) <= set(SPEC_NAMES)
    return tuple(
        ParamValue(name=x.name, value=by_key.get(x.name, x.value)) for x in default_values()
    )


# --- the key list ---------------------------------------------------------------------------------


def _partition_problems(
    keys: Sequence[str], specs: Sequence[str], numbers: Sequence[str], flags: Sequence[str]
) -> list[str]:
    problems = []
    parts = [*specs, *numbers, *flags]
    if tuple(keys) != PLAN_KEYS:
        problems.append("the key list is not the OP16 table")
    if len(parts) != len(set(parts)):
        problems.append("a key is in two tables")
    if set(parts) != set(keys):
        problems.append("the three tables do not cover the key list exactly")
    return problems


def test_the_key_list_is_pinned_and_split_exactly_once() -> None:
    real = (MANAGE_KEYS, MANAGE_SPEC_NAMES, tuple(MANAGE_FIXED_NUMBERS), tuple(MANAGE_FIXED_FLAGS))
    assert _partition_problems(*real) == []
    assert MANAGE_SPEC_NAMES == SPEC_NAMES
    assert tuple(MANAGE_FIXED_NUMBERS) == (
        "manage.trail.min_step_atr",
        "manage.trail.min_interval_s",
        "manage.time.soft_rho",
        "manage.time.soft_mu",
        "manage.funding.phi_hard",
        "manage.funding.phi",
        "manage.tradfi.pre_close_s",
    )
    assert tuple(MANAGE_FIXED_FLAGS) == (
        "manage.tradfi.weekend_hold",
        "manage.btc_shock_be",
    )
    # mutants: a dropped key, a reordered list, a key in two tables
    assert _partition_problems(MANAGE_KEYS[:-1], *real[1:]) != []
    assert _partition_problems((MANAGE_KEYS[1], MANAGE_KEYS[0], *MANAGE_KEYS[2:]), *real[1:]) != []
    assert _partition_problems(real[0], real[1], (*real[2], "manage.be_r"), real[3]) == [
        "a key is in two tables"
    ]
    assert _partition_problems(real[0], real[1][1:], real[2], real[3]) == [
        "the three tables do not cover the key list exactly"
    ]


def test_the_fixed_tables_cannot_be_written() -> None:
    with pytest.raises(TypeError):
        MANAGE_FIXED_FLAGS["manage.tradfi.weekend_hold"] = True  # type: ignore[index]
    with pytest.raises(TypeError):
        MANAGE_FIXED_NUMBERS["manage.funding.phi"] = D(1)  # type: ignore[index]
    assert MANAGE_FIXED_FLAGS["manage.tradfi.weekend_hold"] is False
    assert all(type(flag) is bool for flag in MANAGE_FIXED_FLAGS.values())


# --- defaults -------------------------------------------------------------------------------------


def _default_problems(
    specs: Sequence[ParamSpec], numbers: Mapping[str, Decimal], flags: Mapping[str, bool]
) -> list[str]:
    found: dict[str, Decimal | bool] = {x.name: x.default for x in specs}
    found.update(numbers)
    found.update(flags)
    return sorted(
        key
        for key in PLAN_DEFAULTS.keys() | found.keys()
        if key not in found
        or key not in PLAN_DEFAULTS
        or type(found[key]) is not type(PLAN_DEFAULTS[key])
        or found[key] != PLAN_DEFAULTS[key]
    )


def test_every_default_is_the_plan_table() -> None:
    assert _default_problems(MANAGE_PARAM_SPECS, MANAGE_FIXED_NUMBERS, MANAGE_FIXED_FLAGS) == []
    # mutants: one spec default, one fixed number, one flag
    assert _default_problems(
        _mutated("manage.trail.m", default=D("3.5")), MANAGE_FIXED_NUMBERS, MANAGE_FIXED_FLAGS
    ) == ["manage.trail.m"]
    assert _default_problems(
        MANAGE_PARAM_SPECS,
        {**MANAGE_FIXED_NUMBERS, "manage.funding.phi": D("0.11")},
        MANAGE_FIXED_FLAGS,
    ) == ["manage.funding.phi"]
    assert _default_problems(
        MANAGE_PARAM_SPECS,
        MANAGE_FIXED_NUMBERS,
        {**MANAGE_FIXED_FLAGS, "manage.tradfi.weekend_hold": True},
    ) == ["manage.tradfi.weekend_hold"]


def test_the_fixed_trail_step_is_the_evaluators_constant() -> None:
    """``manage.trail.min_step_atr`` has no policy field: the evaluator holds it as a constant."""
    assert Fraction(MANAGE_FIXED_NUMBERS["manage.trail.min_step_atr"]) == TRAIL_STEP_ATR_SHARE
    assert Fraction(D("0.26")) != TRAIL_STEP_ATR_SHARE


def test_the_defaults_build_the_policies_the_position_tests_use() -> None:
    profile = make_profile()
    values = default_values()
    assert break_even_spec(values) == profile.break_even == BreakEvenSpec()
    assert trail_spec(values) == profile.trail == TrailSpec()
    assert funding_policy(values) == profile.funding == FundingPolicy()
    assert time_stop_spec(hard_hold_ns=HOLD_NS, expiry_close_ns=None) == profile.time_stop
    assert session_policy() == SessionPolicy(pre_close_s=900, weekend_hold=False)
    assert ClusterPolicy().auto_reduce is False
    built = replace(
        profile,
        break_even=break_even_spec(values),
        trail=trail_spec(values),
        funding=funding_policy(values),
        time_stop=time_stop_spec(hard_hold_ns=HOLD_NS, expiry_close_ns=None),
    )
    assert built == profile
    # the comparisons bite: one grid step away is a different policy
    assert break_even_spec(_values(be_r=D("1.1"))) != profile.break_even
    assert trail_spec(_values(trail__m=D("3.25"))) != profile.trail
    assert trail_spec(_values(trail__activate_r=D("1.6"))) != profile.trail
    assert trail_spec(values, exchange_trail=False) != profile.trail
    assert funding_policy(_values(funding__tau_s=D(660))) != profile.funding
    assert time_stop_spec(hard_hold_ns=HOLD_NS + 1, expiry_close_ns=None) != profile.time_stop
    assert time_stop_spec(hard_hold_ns=HOLD_NS, expiry_close_ns=FILL_NS).expiry_close_ns


def test_the_builders_pass_each_value_to_its_own_field() -> None:
    values = _values(
        be_r=D("1.3"),
        trail__activate_r=D("2.2"),
        trail__m=D("2.75"),
        funding__tau_s=D(1200),
    )
    assert break_even_spec(values).trigger_r == D("1.3")
    trail = trail_spec(values)
    assert (trail.start_r, trail.atr_multiple, trail.exchange_trail) == (D("2.2"), D("2.75"), True)
    stop = time_stop_spec(hard_hold_ns=7, expiry_close_ns=9)
    assert (stop.hard_hold_ns, stop.soft_fraction, stop.soft_mfe_r, stop.expiry_close_ns) == (
        7,
        MANAGE_FIXED_NUMBERS["manage.time.soft_rho"],
        MANAGE_FIXED_NUMBERS["manage.time.soft_mu"],
        9,
    )
    policy = funding_policy(values)
    assert type(policy.lead_s) is int
    assert (policy.lead_s, policy.close_fraction, policy.hard_fraction) == (
        1200,
        D("0.10"),
        D("0.25"),
    )


# --- C-1: the grid ------------------------------------------------------------------------------


def _grid_problems(specs: Sequence[ParamSpec]) -> list[str]:
    problems = []
    if tuple(x.name for x in specs) != tuple(sorted({x.name for x in specs})):
        problems.append("names are not distinct and sorted")
    for spec in specs:
        steps = (Fraction(spec.hi) - Fraction(spec.lo)) / Fraction(spec.grid_step)
        if steps.denominator != 1 or steps < 1:
            problems.append(f"{spec.name}: (hi - lo)/step is not a positive integer")
        if not (spec.contains(spec.lo) and spec.contains(spec.hi) and spec.contains(spec.default)):
            problems.append(f"{spec.name}: a bound or the default is off the grid")
        if spec.frequency_proxy:
            problems.append(f"{spec.name}: management is not an entry-frequency proxy")
        if spec.direction_when_raised not in {Direction.TIGHTEN, Direction.LOOSEN}:
            problems.append(f"{spec.name}: no single direction")
    return problems


def test_every_spec_is_on_its_grid_sorted_and_not_a_frequency_proxy() -> None:
    assert _grid_problems(MANAGE_PARAM_SPECS) == []
    # ParamSpec itself checks only the default against the grid: hi off the grid is this control's
    assert _grid_problems(_mutated("manage.be_r", grid_step=D("0.3"))) == [
        "manage.be_r: (hi - lo)/step is not a positive integer",
        "manage.be_r: a bound or the default is off the grid",
    ]
    assert _grid_problems(_mutated("manage.be_r", frequency_proxy=True)) == [
        "manage.be_r: management is not an entry-frequency proxy"
    ]
    assert _grid_problems(_mutated("manage.be_r", direction_when_raised=Direction.NEUTRAL)) == [
        "manage.be_r: no single direction"
    ]
    assert _grid_problems(MANAGE_PARAM_SPECS[::-1]) == ["names are not distinct and sorted"]
    with pytest.raises(ValidationError, match="single registered direction"):
        _changed(MANAGE_PARAM_SPECS[0], direction_when_raised=Direction.MIXED)
    with pytest.raises(ValidationError, match="bounds/default"):
        _changed(MANAGE_PARAM_SPECS[0], default=D("1.05"))
    with pytest.raises(ValidationError, match="bounds/default"):
        _mutated("manage.trail.m", grid_step=D("1.5"))


def test_the_sources_name_every_spec_and_only_be_r_has_a_plan_direction() -> None:
    assert tuple(MANAGE_SPEC_SOURCES) == SPEC_NAMES
    assert {key: source[1] for key, source in MANAGE_SPEC_SOURCES.items()} == {
        "manage.be_r": SpecSource.PLAN,
        "manage.funding.tau_s": SpecSource.EVALUATOR,
        "manage.trail.activate_r": SpecSource.EVALUATOR,
        "manage.trail.m": SpecSource.EVALUATOR,
    }
    assert {key: source[0] for key, source in MANAGE_SPEC_SOURCES.items()} == {
        "manage.be_r": SpecSource.AMENDED,
        "manage.funding.tau_s": SpecSource.PLAN,
        "manage.trail.activate_r": SpecSource.AMENDED,
        "manage.trail.m": SpecSource.PLAN,
    }


# --- lo and hi are the validators' bounds ---------------------------------------------------------


def _time_stop(value: Decimal) -> TimeStopSpec:
    return TimeStopSpec(
        hard_hold_ns=HOLD_NS, soft_fraction=value, soft_mfe_r=D("0.5"), expiry_close_ns=None
    )


def _lead(value: Decimal) -> FundingPolicy:
    assert value == value.to_integral_value()
    return FundingPolicy(lead_s=int(value))


VALIDATORS: Mapping[str, tuple[Callable[[Decimal], object], Decimal]] = {
    "manage.be_r": (lambda v: BreakEvenSpec(trigger_r=v), EPS),
    "manage.funding.tau_s": (_lead, D(1)),
    "manage.trail.activate_r": (lambda v: TrailSpec(start_r=v), EPS),
    "manage.trail.m": (lambda v: TrailSpec(atr_multiple=v), EPS),
}
"""Per spec with a CLOSED validator range: the real constructor and the smallest step outside."""


def _accepted(build: Callable[[Decimal], object], value: Decimal) -> bool:
    try:
        build(value)
    except ValueError:
        return False
    return True


def _bound_problems(specs: Sequence[ParamSpec]) -> list[str]:
    problems = []
    for spec in specs:
        build, outside = VALIDATORS[spec.name]
        below, above = spec.lo - outside, spec.hi + outside
        if not (_accepted(build, spec.lo) and _accepted(build, spec.hi)):
            problems.append(f"{spec.name}: the validator refuses a bound")
        if _accepted(build, below):
            problems.append(f"{spec.name}: the validator accepts below lo")
        if _accepted(build, above):
            problems.append(f"{spec.name}: the validator accepts above hi")
    return problems


def test_lo_and_hi_are_exactly_what_the_real_validators_accept() -> None:
    assert _bound_problems(MANAGE_PARAM_SPECS) == []
    assert [(x.lo, x.hi) for x in MANAGE_PARAM_SPECS] == [
        (D(1), D(2)),
        (D(300), D(1800)),
        (D("1.5"), D(3)),
        (D(2), D(4)),
    ]
    # mutants: the plan's ranges before AMENDMENT 6, and bounds narrower or wider than the vocab
    assert _bound_problems(_mutated("manage.be_r", lo=D("0.5"))) == [
        "manage.be_r: the validator refuses a bound"
    ]
    assert _bound_problems(_mutated("manage.trail.activate_r", lo=D("1.0"))) == [
        "manage.trail.activate_r: the validator refuses a bound"
    ]
    assert _bound_problems(_mutated("manage.be_r", hi=D("1.9"))) == [
        "manage.be_r: the validator accepts above hi"
    ]
    assert _bound_problems(_mutated("manage.trail.m", lo=D("2.5"))) == [
        "manage.trail.m: the validator accepts below lo"
    ]
    assert _bound_problems(_mutated("manage.funding.tau_s", hi=D(1860))) == [
        "manage.funding.tau_s: the validator refuses a bound"
    ]
    assert _bound_problems(_mutated("manage.funding.tau_s", lo=D(360))) == [
        "manage.funding.tau_s: the validator accepts below lo"
    ]


def test_soft_rho_is_fixed_because_its_validator_domain_is_open_at_zero() -> None:
    """``(0, 1]`` has no lowest accepted value, so there is no ``lo`` to read from the validator."""
    assert "manage.time.soft_rho" not in MANAGE_SPEC_NAMES
    fixed = MANAGE_FIXED_NUMBERS["manage.time.soft_rho"]
    assert _time_stop(fixed).soft_fraction == fixed == D("0.5")
    assert _accepted(_time_stop, D(1))
    assert _accepted(_time_stop, EPS)
    assert not _accepted(_time_stop, D(0))
    assert not _accepted(_time_stop, D(1) + EPS)


# --- the directions, measured on the real evaluator -----------------------------------------------


def _break_even_acts(value: Decimal) -> int:
    """1 when the stop moves to break-even at MFE 1.25R (trailing kept out of reach)."""
    profile = make_profile(break_even=BreakEvenSpec(trigger_r=value), trail=TrailSpec(start_r=D(3)))
    decision = decide_manage(
        profile, make_state(profile), make_facts(mark=D("102.50")), make_filters()
    )
    return int(any(step.reason is ManageReason.BREAK_EVEN for step in decision.steps))


def _trail_starts_near(value: Decimal) -> Fraction:
    """Minus the distance from the entry to the exchange trail's activation price."""
    profile = make_profile(trail=TrailSpec(start_r=value))
    return Fraction(profile.entry_price) - trail_activation_level(profile, tick=D("0.01"))


def _trail_stop_near(value: Decimal) -> Fraction:
    """The chandelier stop of a long with the best mark at 106 and ATR 1.5 (higher is tighter)."""
    profile = make_profile(trail=TrailSpec(atr_multiple=value))
    return trail_level(profile, best=D(106), atr=D("1.5"), tick=D("0.01"))


def _funding_closes(value: Decimal) -> int:
    """1 when a payment of half an R closes 1000 s before the funding time."""
    profile = make_profile(funding=_lead(value))
    at_ns = FILL_NS + 2000 * NS_PER_S
    facts = make_facts(
        now_ns=at_ns - 1000 * NS_PER_S,
        funding=funding("0.01", at_ns=at_ns, following_ns=at_ns + 8 * 3600 * NS_PER_S),
    )
    return int(funding_close_due(profile, make_state(profile), facts, make_filters()))


PROTECTION: Mapping[str, Callable[[Decimal], Fraction | int]] = {
    "manage.be_r": _break_even_acts,
    "manage.funding.tau_s": _funding_closes,
    "manage.trail.activate_r": _trail_starts_near,
    "manage.trail.m": _trail_stop_near,
}
"""Per spec: how protective the real evaluator is at one value (higher: acts sooner or closer)."""


def _measured(spec: ParamSpec) -> Direction:
    low, high = PROTECTION[spec.name](spec.lo), PROTECTION[spec.name](spec.hi)
    if high > low:
        return Direction.TIGHTEN
    return Direction.LOOSEN if high < low else Direction.NEUTRAL


def _direction_problems(specs: Sequence[ParamSpec]) -> list[str]:
    return [x.name for x in specs if x.direction_when_raised is not _measured(x)]


def test_every_direction_is_what_the_evaluator_does_between_lo_and_hi() -> None:
    assert set(PROTECTION) == set(SPEC_NAMES)
    assert [_measured(x) for x in MANAGE_PARAM_SPECS] == [
        Direction.LOOSEN,
        Direction.TIGHTEN,
        Direction.LOOSEN,
        Direction.LOOSEN,
    ]
    assert _direction_problems(MANAGE_PARAM_SPECS) == []
    # the measurements are not constants: each one differs between lo and hi
    assert (_break_even_acts(D(1)), _break_even_acts(D(2))) == (1, 0)
    assert (_funding_closes(D(300)), _funding_closes(D(1800))) == (0, 1)
    assert (_trail_starts_near(D("1.5")), _trail_starts_near(D(3))) == (Fraction(-3), Fraction(-6))
    assert (_trail_stop_near(D(2)), _trail_stop_near(D(4))) == (Fraction(103), Fraction(100))
    # mutants: each direction flipped is caught
    for spec in MANAGE_PARAM_SPECS:
        flipped = (
            Direction.TIGHTEN
            if spec.direction_when_raised is Direction.LOOSEN
            else Direction.LOOSEN
        )
        assert _direction_problems(_mutated(spec.name, direction_when_raised=flipped)) == [
            spec.name
        ]


# --- the real LE2 change path reaches and leaves every grid point -------------------------------

_BODY = "0" * 26
_OTHER = "1" * 26
_HASH = "a" * 64
_FAMILY = ContractFamily.CRYPTO_PERPETUAL
_REGIME = RegimeBucket.RANGE_NORMAL


def _le2_manifest() -> AdaptationSet:
    """One champion lineage whose rule version carries the management values."""
    return AdaptationSet(
        adapt_set_id="ads_" + _BODY,
        release_id="release-observed",
        parent_ads_id=None,
        champions=(ChampionBinding(lineage_id="lineage", rule_version_id="rv_" + _BODY),),
        challengers=(),
        cells=(
            CellBinding(
                cell=CellKey(lineage_id="lineage", family=_FAMILY, regime_bucket=_REGIME),
                state=RuleState.ACTIVE,
                m_state=D(1),
                m_regime=D(1),
            ),
        ),
        m_exec=(),
        symbol_throttles=(),
        brain_weights_ref="ws_" + _BODY,
        brain_calibration_ref="cs_" + _BODY,
        routing_ref="routing-1",
        cost_model_version="cost-1",
        created_utc_ns=0,
        change_ids=(),
    )


def _le2_version(params: tuple[ParamValue, ...]) -> RuleVersion:
    return RuleVersion(
        rule_version_id="rv_" + _BODY,
        version_label="v1.0",
        release_id="release-observed",
        lineage_id="lineage",
        parent_rule_version_id=None,
        change_class="MAJOR",
        params=params,
        spec_hash=_HASH,
        objective_ref="objective",
        setup_ref="setup",
        universe_ref="universe",
        hypothesis_ref="hypothesis",
        risk_plan_ref="risk",
        invalidation_ref="invalidation",
        created_utc_ns=0,
        evidence_refs=(),
        change_reason=ReasonCode.STRATEGY_PROMOTED,
        change_refs=(),
        created_by_ref="creator",
        results=VersionResults(
            backtest_result_ref=None,
            out_of_sample_result_ref=None,
            paper_result_ref=None,
            shadow_result_ref=None,
            live_result_ref=None,
        ),
        risk_characteristics_ref=None,
        supported_regimes=(_REGIME,),
        known_weakness_refs=(),
        stage_record_refs=(),
    )


def _le2_proposal(payload: ParamChange, specs: tuple[ParamSpec, ...]) -> Proposal:
    return Proposal(
        proposal_id="prp_" + _BODY,
        release_id="release-observed",
        before_hash=_le2_manifest().digest(),
        layer=LearnLayer.RULE_PARAM,
        payload=payload,
        declared_direction=classify_change(payload, specs),
        kind=ChangeKind.EFFECT,
        reason_code=ReasonCode.DECAY_THROTTLE,
        evidence=EvidenceSnapshot(
            snapshot_id="evs_" + _BODY,
            release_id="release-observed",
            n=30,
            n_eff=D(30),
            statistic=None,
            threshold=None,
            e_value=None,
            alpha_j=None,
            j=None,
            cs_lower=None,
            cs_upper=None,
            concentration_report_ref=None,
            excluded_counts=(),
            window_start_ns=0,
            window_end_ns=1,
        ),
        proposer=Proposer(
            kind="CODE",
            provider=None,
            model=None,
            cli_version=None,
            episode_ref=None,
            actor_ref="learner",
        ),
        gate_verdict_ref="gate",
        human_confirmation_ref=None,
        approver_ref="core-must-admit",
        effect_ns=10,
        cooldown_until_ns=11,
        probation_until_ns=11,
        armed_trigger_refs=(),
        freeze=FreezeMode.OFF,
        policy_hash=_HASH,
    )


def _le2_move(specs: tuple[ParamSpec, ...], name: str, old: Decimal, new: Decimal) -> Decimal:
    """Run the real LE2 parameter change ``old -> new`` on a rule version that carries every
    spec's default (and ``old`` for ``name``); return the value the new rule version holds."""
    params = tuple(
        ParamValue(name=x.name, value=old if x.name == name else x.default) for x in specs
    )
    payload = ParamChange(
        rule_version_id="rv_" + _BODY,
        new_rule_version_id="rv_" + _OTHER,
        new_version_label="v1.1",
        name=name,
        old=old,
        new=new,
        predicted_frequency_before=None,
        predicted_frequency_after=None,
    )
    result = apply_change(
        _le2_manifest(),
        _le2_proposal(payload, specs),
        specs=specs,
        versions=(_le2_version(params),),
    )
    assert result.new_rule_version is not None
    after = {x.name: x.value for x in result.new_rule_version.params}
    assert {key: value for key, value in after.items() if key != name} == {
        x.name: x.default for x in specs if x.name != name
    }
    return after[name]


def _grid_points(spec: ParamSpec) -> tuple[Decimal, ...]:
    count = (Fraction(spec.hi) - Fraction(spec.lo)) / Fraction(spec.grid_step)
    assert count.denominator == 1
    return tuple(spec.lo + spec.grid_step * index for index in range(int(count) + 1))


def _plain(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _le2_problems(specs: Sequence[ParamSpec]) -> list[str]:
    """Every neighbouring pair of grid points the real LE2 path refuses to move between, plus
    every spec whose step is more than a fifth of its ``lo``."""
    problems = []
    table = tuple(specs)
    for spec in table:
        if Fraction(spec.grid_step) * MAX_STEP_SHARE_OF_LO > Fraction(spec.lo):
            problems.append(f"{spec.name}: grid_step is more than lo/5")
        points = _grid_points(spec)
        for low, high in pairwise(points):
            for old, new in ((low, high), (high, low)):
                try:
                    moved = _le2_move(table, spec.name, old, new)
                except ValueError:
                    problems.append(f"{spec.name}: LE2 refuses {_plain(old)} -> {_plain(new)}")
                    continue
                if moved != new:
                    problems.append(f"{spec.name}: LE2 moved {_plain(old)} to {_plain(moved)}")
    return problems


def test_the_real_le2_change_path_reaches_and_leaves_every_grid_point() -> None:
    assert MAX_STEP_SHARE_OF_LO == 5
    assert [len(_grid_points(x)) for x in MANAGE_PARAM_SPECS] == [11, 26, 16, 9]
    assert _le2_problems(MANAGE_PARAM_SPECS) == []
    # the path is real: a move lands in the new rule version, a two-step move is refused
    assert _le2_move(MANAGE_PARAM_SPECS, "manage.trail.m", D(2), D("2.25")) == D("2.25")
    assert _le2_move(MANAGE_PARAM_SPECS, "manage.funding.tau_s", D(300), D(360)) == D(360)
    with pytest.raises(ValueError, match=r"exceeds one grid step or 20 percent relative"):
        _le2_move(MANAGE_PARAM_SPECS, "manage.trail.m", D(2), D("2.5"))
    # mutant: the first round's step for manage.trail.m (0.5 > 2/5): 2.0 was a dead end
    assert _le2_problems(_mutated("manage.trail.m", grid_step=D("0.5"))) == [
        "manage.trail.m: grid_step is more than lo/5",
        "manage.trail.m: LE2 refuses 2 -> 2.5",
    ]
    # mutant: the first round's manage.time.soft_rho spec (0.05..1 by 0.05): its declared lo
    # could never be reached and 0.20 could never be left
    rho = ParamSpec(
        name="manage.time.soft_rho",
        lo=D("0.05"),
        hi=D(1),
        grid_step=D("0.05"),
        default=D("0.5"),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=False,
    )
    with_rho = (*MANAGE_PARAM_SPECS[:2], rho, *MANAGE_PARAM_SPECS[2:])
    assert _le2_problems(with_rho) == [
        "manage.time.soft_rho: grid_step is more than lo/5",
        "manage.time.soft_rho: LE2 refuses 0.05 -> 0.1",
        "manage.time.soft_rho: LE2 refuses 0.1 -> 0.05",
        "manage.time.soft_rho: LE2 refuses 0.1 -> 0.15",
        "manage.time.soft_rho: LE2 refuses 0.15 -> 0.1",
        "manage.time.soft_rho: LE2 refuses 0.15 -> 0.2",
        "manage.time.soft_rho: LE2 refuses 0.2 -> 0.15",
        "manage.time.soft_rho: LE2 refuses 0.2 -> 0.25",
    ]
    # mutants: a step just over a fifth of lo on each remaining spec
    assert _le2_problems(_mutated("manage.be_r", grid_step=D("0.25"))) == [
        "manage.be_r: grid_step is more than lo/5",
        "manage.be_r: LE2 refuses 1 -> 1.25",
    ]
    assert _le2_problems(_mutated("manage.funding.tau_s", grid_step=D(100)))[:2] == [
        "manage.funding.tau_s: grid_step is more than lo/5",
        "manage.funding.tau_s: LE2 refuses 300 -> 400",
    ]
    assert _le2_problems(_mutated("manage.trail.activate_r", grid_step=D("0.5"))) == [
        "manage.trail.activate_r: grid_step is more than lo/5",
        "manage.trail.activate_r: LE2 refuses 1.5 -> 2",
        "manage.trail.activate_r: LE2 refuses 2 -> 1.5",
        "manage.trail.activate_r: LE2 refuses 2 -> 2.5",
    ]


# --- C-2: an out-of-spec value is refused ---------------------------------------------------------

BUILDERS: tuple[Callable[[Sequence[ParamValue]], object], ...] = (
    checked_values,
    break_even_spec,
    trail_spec,
    funding_policy,
)


@pytest.mark.parametrize(
    "changes",
    [
        {"be_r": D("1.05")},
        {"be_r": D("0.9")},
        {"be_r": D("2.1")},
        {"trail__activate_r": D("1.4")},
        {"trail__activate_r": D("1.55")},
        {"trail__activate_r": D("3.1")},
        {"trail__m": D("1.5")},
        {"trail__m": D("1.75")},
        {"trail__m": D("3.1")},
        {"trail__m": D("4.25")},
        {"trail__m": D("4.5")},
        {"funding__tau_s": D(240)},
        {"funding__tau_s": D(630)},
        {"funding__tau_s": D("600.5")},
        {"funding__tau_s": D(1860)},
    ],
)
def test_a_value_off_its_grid_or_out_of_range_is_refused_by_every_builder(
    changes: dict[str, Decimal],
) -> None:
    values = _values(**changes)
    for build in BUILDERS:
        with pytest.raises(ValueError, match=r"outside its ParamSpec grid or bounds"):
            build(values)


@pytest.mark.parametrize(
    "changes",
    [
        {"be_r": D("1.1")},
        {"be_r": D(2)},
        {"trail__activate_r": D(3)},
        {"trail__m": D(2)},
        {"trail__m": D("2.25")},
        {"trail__m": D("3.5")},
        {"trail__m": D(4)},
        {"funding__tau_s": D(300)},
        {"funding__tau_s": D(1800)},
    ],
)
def test_a_value_on_its_grid_reaches_the_policy(changes: dict[str, Decimal]) -> None:
    """The refusals above are not a builder that refuses everything."""
    values = _values(**changes)
    by_key = checked_values(values)
    assert dict(by_key) == {x.name: x.value for x in values}
    assert break_even_spec(values).trigger_r == by_key["manage.be_r"]
    assert trail_spec(values).start_r == by_key["manage.trail.activate_r"]
    assert trail_spec(values).atr_multiple == by_key["manage.trail.m"]
    assert funding_policy(values).lead_s == by_key["manage.funding.tau_s"]


def test_the_value_set_is_exactly_the_declared_keys_in_sorted_order() -> None:
    values = default_values()
    assert tuple(x.name for x in values) == SPEC_NAMES
    extra = ParamValue(name="manage.trail.min_step_atr", value=D("0.25"))
    refused: tuple[Sequence[ParamValue], ...] = (
        (),
        values[1:],
        values[:-1],
        (*values, extra),
        (*values, values[-1]),
        values[::-1],
        (values[1], values[0], *values[2:]),
        (ParamValue(name="manage.be_R", value=D(1)), *values[1:]),
    )
    for candidate in refused:
        for build in BUILDERS:
            with pytest.raises(ValueError, match=r"exactly the declared keys in sorted order"):
                build(candidate)
    assert dict(checked_values(values)) == {x.name: x.value for x in values}
    assert dict(checked_values(list(values))) == dict(checked_values(values))


def test_removed_cluster_auto_reduce_is_not_registered_or_admitted() -> None:
    """K19 removes the switch; an old setting never becomes an admitted parameter."""
    retired = "manage.cluster.auto_reduce"
    assert retired not in MANAGE_KEYS
    assert retired not in MANAGE_FIXED_FLAGS
    assert retired not in MANAGE_FIXED_NUMBERS
    assert retired not in MANAGE_SPEC_NAMES
    values = (*default_values(), ParamValue(name=retired, value=D(1)))
    for build in BUILDERS:
        with pytest.raises(ValueError, match="exactly the declared keys in sorted order"):
            build(values)


def test_a_value_that_is_not_a_param_value_is_refused() -> None:
    values = default_values()
    for wrong in (("manage.be_r", D(1)), {"name": "manage.be_r", "value": "1.0"}, D(1)):
        with pytest.raises(ValidationError):
            checked_values((wrong, *values[1:]))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        checked_values(values)["manage.be_r"] = D(2)  # type: ignore[index]
