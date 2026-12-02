"""Decision-seeded policy DATA and the original config protections; no producer PASS fixtures."""

from decimal import Decimal

import pytest

from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.promotion_keys import (
    ACTIVE_GATES,
    CATALOG_NAMES,
    LEGACY_NAMES,
    MIN_N_FLOOR,
    POLICY_DIRECTIONS,
    PROBATION_DAYS,
    RELATIVE_LIVE_CAP,
    PromotionPolicyIncompleteError,
    project_promotion_policy,
)
from trader.config.registry import DefaultKind
from trader.config.vocab import AiReach, KeyClass
from trader_domain.promo_alloc import alloc_policy_from_values
from trader_domain.promo_criteria import required_keys
from trader_domain.promo_gate import policy_from_values


def test_catalog_uses_documented_seeds_and_leaves_unsettled_relative_cap_unset() -> None:
    registry = default_registry()
    settings = build_settings(valid_bootstrap(), ())
    assert settings.values["promo.max_concurrent_challengers"] == 3
    assert settings.values["promo.probation.min_trades"] == 100
    assert settings.values[PROBATION_DAYS] == 14
    assert settings.values[MIN_N_FLOOR] == 30
    assert settings.values["promo.gate.paper_to_shadow.min_trades"] == Decimal(100)
    assert settings.values["promo.gate.paper_to_shadow.min_days"] == Decimal(14)
    assert settings.values["promo.paper.min_n_eff"] == Decimal(80)
    assert settings.values["promo.paper.backtest_consistency_z"] == Decimal("-2.33")
    assert settings.values["promo.paper.elond"] is True
    assert registry.resolve(RELATIVE_LIVE_CAP).default.kind is DefaultKind.OPTIONAL_UNSET
    assert RELATIVE_LIVE_CAP not in settings.values
    projection = project_promotion_policy(settings.values)
    assert projection.missing_keys == (RELATIVE_LIVE_CAP,)
    assert projection.relative_live_cap is None
    with pytest.raises(PromotionPolicyIncompleteError, match=r"SYS\.POLICY_INCOMPLETE"):
        projection.legacy_values(actual_live_cap=Decimal("0.1"))


def test_explicit_lowercase_projection_covers_original_gates_and_one_actual_cap_binding() -> None:
    registry = default_registry()
    settings = build_settings(
        valid_bootstrap(), (row(registry.resolve(RELATIVE_LIVE_CAP), '"0.5"'),)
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
    assert not any(
        name.startswith(("promo.retire.", "promo.demote.", "promo.live.ladder"))
        for name in CATALOG_NAMES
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
        if name == MIN_N_FLOOR:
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
                valid_bootstrap(), (row(registry.resolve(MIN_N_FLOOR), "30", actor=actor),)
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
        (RELATIVE_LIVE_CAP, '"0"'),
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
