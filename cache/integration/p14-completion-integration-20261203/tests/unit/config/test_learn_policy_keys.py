"""Approved rollback definitions through the original Registry and Settings loader.

Actors, rows and policy content here are controlled DATA. They provide no native
HUMAN authentication, policy publication or production-readiness evidence.
"""

from dataclasses import asdict
from decimal import Decimal
from hashlib import sha256

import pytest

from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from trader.config.errors import ConfigError, IssueKind
from trader.config.keys import decimal_key, int_key
from trader.config.learn_policy_keys import (
    RollbackPolicyKeys,
    build_rollback_policy_keys,
    rollback_frequency_issues,
)
from trader.config.registry import DefaultKind, Registry
from trader.config.rows import ActorRef
from trader.config.settings import build_settings
from trader.config.vocab import AiReach, KeyClass

POLICY_BYTES = b'{"fixture":"independent external policy content, not native publication"}'
POLICY_HASH = sha256(POLICY_BYTES).hexdigest()


def definitions() -> tuple[RollbackPolicyKeys, Registry]:
    keys = build_rollback_policy_keys(decimal_key=decimal_key, int_key=int_key)
    return keys, Registry(keys.all)


def test_approved_eight_defaults_have_independent_literal_names_types_and_values() -> None:
    keys, registry = definitions()
    settings = build_settings(valid_bootstrap(), registry=registry)
    assert tuple(key.name for key in keys.all) == (
        "learn.rb.cost_ratio",
        "learn.rb.cost_min_fills",
        "learn.rb.slip_cap_share_max",
        "learn.rb.brier_min_n_eff",
        "learn.rb.ece_max",
        "learn.rb.freq_throttle",
        "learn.rb.freq_rollback",
        "learn.rb.flagged_share_max",
    )
    assert dict(settings.values) == {
        "learn.rb.cost_ratio": Decimal("1.5"),
        "learn.rb.cost_min_fills": 30,
        "learn.rb.slip_cap_share_max": Decimal("0.20"),
        "learn.rb.brier_min_n_eff": Decimal(50),
        "learn.rb.ece_max": Decimal("0.10"),
        "learn.rb.freq_throttle": Decimal(2),
        "learn.rb.freq_rollback": Decimal(3),
        "learn.rb.flagged_share_max": Decimal("0.30"),
    }
    for key in keys.all:
        assert key.cls is KeyClass.H
        assert key.default.kind is DefaultKind.VALUE
        assert key.source == (
            "Learning PLAN 5.7 / section 7 learn.rb.*; approved HUMAN-owned defaults"
        )
        assert key.type_name == ("int" if key.name == "learn.rb.cost_min_fills" else "decimal")
    assert type(settings.get(keys.cost_min_fills)) is int
    assert type(settings.get(keys.cost_ratio)) is Decimal


def test_original_learn_namespace_denies_ai_read_and_write() -> None:
    keys, registry = definitions()
    for key in keys.all:
        rule = registry.rule_for(key.name)
        assert rule is not None
        assert rule.prefix == "learn."
        assert rule.cls is KeyClass.H
        assert rule.ai_reach is AiReach.NEVER
        assert rule.human_rows_only
        with pytest.raises(ConfigError) as read:
            registry.check_ai_read(key.name)
        assert read.value.issues[0].kind is IssueKind.CLASS_VIOLATION
        with pytest.raises(ConfigError) as write:
            registry.check_ai_write(key.name, tool="learn-policy-write", role="RISK_GOVERNOR")
        assert write.value.issues[0].kind is IssueKind.CLASS_VIOLATION


@pytest.mark.parametrize("actor", [SYSTEM, GOVERNOR])
def test_original_loader_refuses_nonhuman_rows_for_every_declared_key(actor: ActorRef) -> None:
    keys, registry = definitions()
    for key in keys.all:
        raw = "31" if key.name == "learn.rb.cost_min_fills" else '"1.5"'
        with pytest.raises(ConfigError) as error:
            build_settings(valid_bootstrap(), (row(key, raw, actor=actor),), registry=registry)
        assert any(issue.kind is IssueKind.CLASS_VIOLATION for issue in error.value.issues)


def test_human_row_data_is_loaded_by_the_original_loader() -> None:
    keys, registry = definitions()
    settings = build_settings(
        valid_bootstrap(),
        (row(keys.cost_ratio, '"1.75"', actor=HUMAN),),
        registry=registry,
    )
    assert settings.get(keys.cost_ratio) == Decimal("1.75")
    assert settings.version_of(keys.cost_ratio) == 1


@pytest.mark.parametrize(
    "name", ["learn.rb.slip_cap_share_max", "learn.rb.ece_max", "learn.rb.flagged_share_max"]
)
@pytest.mark.parametrize("raw", ['"0"', '"1"', '"1.01"', '"-0.01"'])
def test_all_shares_have_original_open_unit_bounds(name: str, raw: str) -> None:
    _keys, registry = definitions()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), raw)


@pytest.mark.parametrize(
    "name", ["learn.rb.slip_cap_share_max", "learn.rb.ece_max", "learn.rb.flagged_share_max"]
)
def test_original_parser_keeps_exact_small_and_near_one_shares(name: str) -> None:
    _keys, registry = definitions()
    key = registry.resolve(name)
    assert registry.parse_value(key, '"0.0000000000000000000000000001"') == Decimal(
        "0.0000000000000000000000000001"
    )
    assert registry.parse_value(key, '"0.9999999999999999999999999999"') == Decimal(
        "0.9999999999999999999999999999"
    )


@pytest.mark.parametrize("name", ["learn.rb.cost_ratio", "learn.rb.brier_min_n_eff"])
@pytest.mark.parametrize("raw", ['"0"', '"-1"'])
def test_original_positive_decimal_floors(name: str, raw: str) -> None:
    _keys, registry = definitions()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), raw)


def test_positive_decimals_have_no_added_magnitude_cap() -> None:
    keys, registry = definitions()
    for key in (keys.cost_ratio, keys.brier_min_n_eff):
        assert registry.parse_value(key, '"1000000000000000000000000000000"') == Decimal(
            1000000000000000000000000000000
        )


@pytest.mark.parametrize("raw", ["0", "-1", "true", "30.0", '"30"', "9223372036854775808"])
def test_cost_fill_floor_is_a_positive_original_int64_not_a_coerced_number(raw: str) -> None:
    keys, registry = definitions()
    with pytest.raises(ConfigError):
        registry.parse_value(keys.cost_min_fills, raw)


def test_cost_fill_bound_matches_original_policy_instead_of_factory_default_cap() -> None:
    keys, registry = definitions()
    settings = build_settings(
        valid_bootstrap(),
        (row(keys.cost_min_fills, "9223372036854775807"),),
        registry=registry,
    )
    assert settings.get(keys.cost_min_fills) == 9_223_372_036_854_775_807
    assert (
        keys.project(settings, policy_hash=POLICY_HASH).cost_min_fills == 9_223_372_036_854_775_807
    )


@pytest.mark.parametrize("raw", ["1.5", '"1e0"', '"NaN"', '"Infinity"', "true"])
def test_decimal_keys_use_the_original_plain_string_parser(raw: str) -> None:
    keys, registry = definitions()
    with pytest.raises(ConfigError):
        registry.parse_value(keys.cost_ratio, raw)


@pytest.mark.parametrize(("throttle", "rollback"), [("2", "2"), ("3", "2"), ("10", "3")])
def test_frequency_relation_is_reported_and_the_original_policy_refuses_it(
    throttle: str, rollback: str
) -> None:
    keys, registry = definitions()
    settings = build_settings(
        valid_bootstrap(),
        (row(keys.freq_throttle, f'"{throttle}"'), row(keys.freq_rollback, f'"{rollback}"')),
        registry=registry,
    )
    issues = rollback_frequency_issues(settings.values)
    assert [(issue.kind, issue.key) for issue in issues] == [
        (IssueKind.CONTRADICTION, "learn.rb.freq_rollback")
    ]
    with pytest.raises(ValueError, match="1 <= throttle < rollback"):
        keys.project(settings, policy_hash=POLICY_HASH)


@pytest.mark.parametrize(("name", "raw"), [("freq_throttle", '"0.99"'), ("freq_rollback", '"1"')])
def test_frequency_individual_bounds_are_the_original_policy_bounds(name: str, raw: str) -> None:
    _keys, registry = definitions()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(f"learn.rb.{name}"), raw)


def test_projection_preserves_all_loaded_values_and_the_explicit_content_hash() -> None:
    keys, registry = definitions()
    settings = build_settings(
        valid_bootstrap(),
        (
            row(keys.cost_ratio, '"1.75"'),
            row(keys.cost_min_fills, "31"),
            row(keys.slip_cap_share_max, '"0.15"'),
            row(keys.brier_min_n_eff, '"75"'),
            row(keys.ece_max, '"0.05"'),
            row(keys.freq_throttle, '"1.5"'),
            row(keys.freq_rollback, '"2.5"'),
            row(keys.flagged_share_max, '"0.40"'),
        ),
        registry=registry,
    )
    assert rollback_frequency_issues(settings.values) == []
    assert asdict(keys.project(settings, policy_hash=POLICY_HASH)) == {
        "policy_hash": POLICY_HASH,
        "cost_ratio_max": Decimal("1.75"),
        "cost_min_fills": 31,
        "slip_cap_share_max": Decimal("0.15"),
        "brier_min_n_eff": Decimal(75),
        "ece_max": Decimal("0.05"),
        "freq_throttle": Decimal("1.5"),
        "freq_rollback": Decimal("2.5"),
        "flagged_share_max": Decimal("0.40"),
    }


def test_projection_refuses_a_missing_setting_or_invalid_explicit_hash() -> None:
    keys, registry = definitions()
    partial = build_settings(valid_bootstrap(), registry=Registry(keys.all[:-1]))
    with pytest.raises(ConfigError) as missing:
        keys.project(partial, policy_hash=POLICY_HASH)
    assert missing.value.issues[0].kind is IssueKind.MISSING_REQUIRED
    assert missing.value.issues[0].key == "learn.rb.flagged_share_max"
    settings = build_settings(valid_bootstrap(), registry=registry)
    with pytest.raises(ValueError, match="policy hash"):
        keys.project(settings, policy_hash="not-a-content-hash")


def test_partial_consistency_input_never_supplies_missing_policy_values() -> None:
    assert rollback_frequency_issues({}) == []
    assert rollback_frequency_issues({"learn.rb.freq_throttle": Decimal(2)}) == []
