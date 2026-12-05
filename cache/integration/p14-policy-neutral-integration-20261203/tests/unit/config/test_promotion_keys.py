"""Decision-seeded policy DATA and the original config protections; no producer PASS fixtures."""

from decimal import Decimal

import pytest

from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.promotion_keys import (
    ACTIVE_GATES,
    CATALOG_NAMES,
    LEGACY_NAMES,
    POLICY_DIRECTIONS,
    PROBATION_DAYS,
    PromotionPolicyIncompleteError,
    project_promotion_policy,
)
from trader.config.registry import DefaultKind
from trader.config.vocab import AiReach, KeyClass
from trader.learn.gate.major import major_policy_from_values
from trader_domain.lab_vocab import INT64_MAX
from trader_domain.learn_rollback import DAY_NS, HOUR_NS
from trader_domain.promo_alloc import alloc_policy_from_values
from trader_domain.promo_criteria import required_keys
from trader_domain.promo_gate import policy_from_values
from trader_domain.promo_pin import Direction, demotion_pin, direction, effective_values

# Independent literal rows: LR8.3 with PLAN5.9's PAPER100/14 amendment,
# LR16/25/32/44, LE13/Q5, and BT21. Never read from the implementation template.
_ITEMS = (
    "min_trades",
    "min_days",
    "min_distinct_regimes",
    "min_expectancy_lcb_r",
    "max_drawdown_fraction",
    "max_slippage_model_error",
    "max_unresolved_incidents",
)
_GATE_ROWS = {
    "lab_to_paper": ("200", "365", "3", "0.0", "0.20", "NOT_REQUIRED", "0"),
    "observe_to_paper": ("30", "7", "1", "NOT_REQUIRED", "NOT_REQUIRED", "NOT_REQUIRED", "0"),
    "paper_to_shadow": ("100", "14", "2", "-0.10", "0.15", "0.50", "0"),
    "shadow_to_controlled_live": ("100", "30", "2", "0.0", "0.12", "0.35", "0"),
}
_LAB_ROWS = {
    "oos_expectancy_lcb_r": "0.0",
    "wf_positive_window_fraction": "0.6",
    "wf_degradation_ratio": "0.5",
    "param_stability_ratio": "0.6",
    "stress_expectancy_lcb_r": "0.0",
    "mc_drawdown_pctl_fraction": "0.30",
    "baseline_p": "0.05",
    "dsr_min": "0.95",
    "pbo_max": "0.20",
    "leakage_flags": "0",
}
PROMOTION_UNSET = {"promo.alloc.live.cap_fraction"}
MAJOR_DURATION_DEFAULTS = {
    "promo.demote.exec_incidents.window_days": Decimal(30),
    "promo.demote.aal.max_hours": Decimal(72),
    "promo.demote.dq.max_hours": Decimal(12),
}
PROMOTION_DEFAULTS: dict[str, object] = {
    **MAJOR_DURATION_DEFAULTS,
    "inv.evidence.min_n_floor": 30,
    "promo.ci_level": Decimal("0.95"),
    "promo.persistence_windows": Decimal(3),
    "promo.eval_interval_s": Decimal(86400),
    "promo.min_dwell_s.paper": Decimal(604800),
    "promo.min_dwell_s.shadow": Decimal(1209600),
    "promo.cooldown_s.after_demotion": Decimal(1209600),
    "promo.max_concurrent_challengers": 3,
    "promo.handover.champion_share": Decimal("0.5"),
    "promo.require_user_approval": False,
    "promo.probation.min_trades": 100,
    "promo.probation.min_days": 14,
    "promo.gate.vs_champion.noworse_metrics": Decimal("0.10"),
    "promo.gate.vs_champion.min_improvement": Decimal(0),
    "promo.tail_q": Decimal("0.05"),
    "promo.paper.min_trades": 100,
    "promo.paper.min_n_eff": Decimal(80),
    "promo.paper.min_days": 14,
    "promo.paper.min_regimes": 2,
    "promo.paper.eprocess_alpha": Decimal("0.05"),
    "promo.paper.elond": True,
    "promo.paper.slip_ratio_max": Decimal("1.5"),
    "promo.paper.backtest_consistency_z": Decimal("-2.33"),
}
for _gate, _values in _GATE_ROWS.items():
    for _item, _value in zip(_ITEMS, _values, strict=True):
        PROMOTION_DEFAULTS[f"promo.gate.{_gate}.{_item}"] = (
            _value if _value == "NOT_REQUIRED" else Decimal(_value)
        )
for _item, _value in _LAB_ROWS.items():
    PROMOTION_DEFAULTS[f"promo.gate.lab_to_paper.require.{_item}"] = Decimal(_value)
for _metric in ("drawdown", "tail_cvar", "fee_slippage_drag", "stability", "regime_robustness"):
    PROMOTION_DEFAULTS[f"promo.gate.vs_champion.noworse_metrics.{_metric}"] = "REQUIRED"


@pytest.mark.parametrize("name", sorted(PROMOTION_DEFAULTS))
def test_every_promotion_default_matches_its_independent_document_row(name: str) -> None:
    settings = build_settings(valid_bootstrap(), ())
    expected = PROMOTION_DEFAULTS[name]
    assert settings.values[name] == expected
    assert type(settings.values[name]) is type(expected)
    assert settings.versions[name] == 0


def test_default_rows_cover_exactly_the_catalog_without_minting_a_cap() -> None:
    assert set(PROMOTION_DEFAULTS) | PROMOTION_UNSET == set(CATALOG_NAMES)
    assert not set(PROMOTION_DEFAULTS) & PROMOTION_UNSET


def test_catalog_uses_documented_seeds_and_leaves_unsettled_relative_cap_unset() -> None:
    registry = default_registry()
    settings = build_settings(valid_bootstrap(), ())
    assert settings.values["promo.max_concurrent_challengers"] == 3
    assert settings.values["promo.probation.min_trades"] == 100
    assert settings.values[PROBATION_DAYS] == 14
    assert settings.values["inv.evidence.min_n_floor"] == 30
    assert settings.values["promo.gate.paper_to_shadow.min_trades"] == Decimal(100)
    assert settings.values["promo.gate.paper_to_shadow.min_days"] == Decimal(14)
    assert settings.values["promo.paper.min_n_eff"] == Decimal(80)
    assert settings.values["promo.paper.backtest_consistency_z"] == Decimal("-2.33")
    assert settings.values["promo.paper.elond"] is True
    assert (
        registry.resolve("promo.alloc.live.cap_fraction").default.kind is DefaultKind.OPTIONAL_UNSET
    )
    assert "promo.alloc.live.cap_fraction" not in settings.values
    projection = project_promotion_policy(settings.values)
    assert projection.missing_keys == ("promo.alloc.live.cap_fraction",)
    assert projection.relative_live_cap is None
    with pytest.raises(PromotionPolicyIncompleteError, match=r"SYS\.POLICY_INCOMPLETE"):
        projection.legacy_values(actual_live_cap=Decimal("0.1"))


def test_explicit_lowercase_projection_covers_original_gates_and_one_actual_cap_binding() -> None:
    registry = default_registry()
    settings = build_settings(
        valid_bootstrap(), (row(registry.resolve("promo.alloc.live.cap_fraction"), '"0.5"'),)
    )
    before = dict(settings.values)
    projection = project_promotion_policy(settings.values)
    assert projection.missing_keys == ()
    assert projection.relative_live_cap == Decimal("0.5")
    assert projection.probation is not None
    assert projection.probation.min_days == 14
    # Actual P4 owner supplies this bound. The catalog never multiplies/guesses an account rung.
    native = projection.legacy_values(actual_live_cap=Decimal("0.05"))
    assert all(set(required_keys(gate)) <= native.keys() for gate in ACTIVE_GATES)
    assert native["promo.gate.shadow_to_controlled_live.min_expectancy_lcb_R"] == Decimal(0)
    assert native["promo.min_dwell_s.CONTROLLED_LIVE"] == Decimal(14 * 86400)
    assert native["promo.alloc.CONTROLLED_LIVE.cap_fraction"] == Decimal("0.05")
    assert native["promo.alloc.FULL_LIVE.cap_fraction"] == Decimal("0.05")
    assert policy_from_values(native).max_concurrent_challengers == 3
    assert alloc_policy_from_values(native).controlled_live_cap == Decimal("0.05")
    assert dict(settings.values) == before
    assert "promo.min_dwell_s.controlled_live" not in CATALOG_NAMES
    assert not any("controlled_live_to_full_live" in name for name in CATALOG_NAMES)
    assert {name for name in CATALOG_NAMES if name.startswith("promo.demote.")} == set(
        MAJOR_DURATION_DEFAULTS
    )
    assert not any(
        name.startswith(("promo.retire.", "promo.live.ladder")) for name in CATALOG_NAMES
    )


def test_no_case_normalization_or_missing_policy_default_is_inferred() -> None:
    settings = build_settings(valid_bootstrap(), ())
    values = dict(settings.values)
    canonical = "promo.gate.shadow_to_controlled_live.min_expectancy_lcb_r"
    del values[canonical]
    values[LEGACY_NAMES[canonical]] = Decimal(0)
    assert canonical in project_promotion_policy(values).missing_keys


def test_all_policy_keys_keep_original_human_and_ai_fences_and_floor_rejects_rows() -> None:
    registry = default_registry()
    for name in CATALOG_NAMES:
        key, rule = registry.resolve(name), registry.rule_for(name)
        assert name == name.lower()
        assert rule is not None
        assert rule.ai_reach is AiReach.NEVER
        if name == "inv.evidence.min_n_floor":
            assert key.cls is KeyClass.C
            assert key.restrictable is False
        else:
            assert key.cls is KeyClass.H
            assert rule.human_rows_only
            assert name in POLICY_DIRECTIONS
    approval = registry.resolve("promo.require_user_approval")
    for actor in (SYSTEM, GOVERNOR):
        with pytest.raises(ConfigError):
            build_settings(valid_bootstrap(), (row(approval, "true", actor=actor),))
    assert (
        build_settings(valid_bootstrap(), (row(approval, "true", actor=HUMAN),)).values[
            approval.name
        ]
        is True
    )
    for actor in (HUMAN, SYSTEM, GOVERNOR):
        with pytest.raises(ConfigError):
            build_settings(
                valid_bootstrap(),
                (row(registry.resolve("inv.evidence.min_n_floor"), "30", actor=actor),),
            )


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("promo.persistence_windows", '"1.5"'),
        ("promo.eval_interval_s", '"-1"'),
        ("promo.ci_level", '"1"'),
        ("promo.gate.observe_to_paper.min_days", '"NOT_REQUIRED"'),
        ("promo.gate.vs_champion.min_improvement", '"NOT_REQUIRED"'),
        ("promo.gate.vs_champion.noworse_metrics.drawdown", '"NOT_REQUIRED"'),
        ("promo.max_concurrent_challengers", "true"),
        ("promo.paper.min_trades", "1.0"),
        ("promo.paper.eprocess_alpha", '"1"'),
        ("promo.alloc.live.cap_fraction", '"0"'),
    ],
)
def test_actual_consumer_domains_reject_wrong_types_units_and_forbidden_waivers(
    name: str, bad: str
) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), bad)


def test_persistence_minimum_matches_original_consumer_without_banning_zero_durations() -> None:
    registry = default_registry()
    persistence = registry.resolve("promo.persistence_windows")
    for invalid in ('"0"', '"0.5"'):
        with pytest.raises(ConfigError):
            registry.parse_value(persistence, invalid)
        with pytest.raises(ConfigError):
            build_settings(valid_bootstrap(), (row(persistence, invalid),))
    settings = build_settings(
        valid_bootstrap(),
        (
            row(persistence, '"1"'),
            row(registry.resolve("promo.eval_interval_s"), '"0"'),
            row(registry.resolve("promo.min_dwell_s.paper"), '"0"'),
            row(registry.resolve("promo.cooldown_s.after_demotion"), '"0"'),
        ),
    )
    assert settings.values[persistence.name] == Decimal(1)
    assert settings.values["promo.eval_interval_s"] == Decimal(0)
    assert settings.values["promo.min_dwell_s.paper"] == Decimal(0)
    assert settings.values["promo.cooldown_s.after_demotion"] == Decimal(0)


def test_major_duration_defaults_reach_the_original_native_policy_without_a_cap() -> None:
    settings = build_settings(valid_bootstrap(), ())
    projection = project_promotion_policy(settings.values)
    native = major_policy_from_values(projection.values, policy_hash="a" * 64)
    assert native.execution_window_days == Decimal(30)
    assert native.quorum_max_hours == Decimal(72)
    assert native.dq_max_hours == Decimal(12)
    assert projection.relative_live_cap is None
    assert projection.missing_keys == ("promo.alloc.live.cap_fraction",)
    for name in MAJOR_DURATION_DEFAULTS:
        assert "LE13-DEMOTE" in default_registry().resolve(name).source


@pytest.mark.parametrize(
    ("name", "looser", "tighter"),
    [
        ("promo.demote.exec_incidents.window_days", Decimal(15), Decimal(60)),
        ("promo.demote.aal.max_hours", Decimal(96), Decimal(48)),
        ("promo.demote.dq.max_hours", Decimal(24), Decimal(6)),
    ],
)
def test_major_durations_use_original_lr44_direction_and_pin_horizon(
    name: str, looser: Decimal, tighter: Decimal
) -> None:
    settings = build_settings(valid_bootstrap(), ())
    original = project_promotion_policy(settings.values).values
    seed = MAJOR_DURATION_DEFAULTS[name]
    pin = demotion_pin("original-duration-policy", original, 0, "PAPER")
    assert direction(name, seed, looser) is Direction.LOOSEN
    assert direction(name, seed, tighter) is Direction.TIGHTEN
    current = {**original, name: looser}
    held = effective_values(current, pin, 1)
    assert held.values[name] == seed
    assert name in held.overridden_keys
    tightened = effective_values({**original, name: tighter}, pin, 1)
    assert tightened.values[name] == tighter
    assert name not in tightened.overridden_keys
    expired = effective_values(current, pin, pin.horizon_ns + 1)
    assert expired.values[name] == looser
    assert original[name] == seed


@pytest.mark.parametrize("name", sorted(MAJOR_DURATION_DEFAULTS))
@pytest.mark.parametrize("bad", ['"1.5"', '"-1"', '"NaN"', '"Infinity"', '"NOT_REQUIRED"'])
def test_major_duration_settings_refuse_nonwhole_nonfinite_or_waived_units(
    name: str, bad: str
) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), bad)


def test_major_duration_zero_and_upper_bounds_match_the_original_native_constructor() -> None:
    registry = default_registry()
    execution = registry.resolve("promo.demote.exec_incidents.window_days")
    with pytest.raises(ConfigError):
        registry.parse_value(execution, '"0"')
    zero_hours = build_settings(
        valid_bootstrap(),
        (
            row(registry.resolve("promo.demote.aal.max_hours"), '"0"'),
            row(registry.resolve("promo.demote.dq.max_hours"), '"0"'),
        ),
    )
    native = major_policy_from_values(
        project_promotion_policy(zero_hours.values).values, policy_hash="b" * 64
    )
    assert native.quorum_max_hours == Decimal(0)
    assert native.dq_max_hours == Decimal(0)
    for name, scale in (
        ("promo.demote.exec_incidents.window_days", DAY_NS),
        ("promo.demote.aal.max_hours", HOUR_NS),
        ("promo.demote.dq.max_hours", HOUR_NS),
    ):
        limit = INT64_MAX // scale
        assert registry.parse_value(registry.resolve(name), f'"{limit}"') == Decimal(limit)
        with pytest.raises(ConfigError):
            registry.parse_value(registry.resolve(name), f'"{limit + 1}"')


@pytest.mark.parametrize("name", sorted(MAJOR_DURATION_DEFAULTS))
def test_missing_major_duration_is_not_replaced_by_the_registered_seed(name: str) -> None:
    values = dict(build_settings(valid_bootstrap(), ()).values)
    del values[name]
    projected = project_promotion_policy(values)
    assert name in projected.missing_keys
    assert name not in projected.values
