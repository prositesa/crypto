"""Original global registry/loader integration; controlled actors confer no native authority.

Expected defaults are literal approved PLAN5.7/section7 values. These cases neither
publish a policy nor authenticate HUMAN or activate a learning/trading component.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.config.support import GOVERNOR, HUMAN, SYSTEM, row, valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config.keys import LEARN_ROLLBACK_POLICY_KEYS
from trader.config.registry import Registry
from trader.config.vocab import AiReach, KeyClass

if TYPE_CHECKING:
    from collections.abc import Mapping

    from trader.config.rows import ActorRef


LEARN_ROLLBACK_DEFAULTS: Mapping[str, object] = {
    "learn.rb.cost_ratio": Decimal("1.5"),
    "learn.rb.cost_min_fills": 30,
    "learn.rb.slip_cap_share_max": Decimal("0.20"),
    "learn.rb.brier_min_n_eff": Decimal(50),
    "learn.rb.ece_max": Decimal("0.10"),
    "learn.rb.freq_throttle": Decimal(2),
    "learn.rb.freq_rollback": Decimal(3),
    "learn.rb.flagged_share_max": Decimal("0.30"),
}
VALID_HUMAN_ROWS = (
    ("learn.rb.cost_ratio", '"1.75"', Decimal("1.75")),
    ("learn.rb.cost_min_fills", "31", 31),
    ("learn.rb.slip_cap_share_max", '"0.15"', Decimal("0.15")),
    ("learn.rb.brier_min_n_eff", '"75"', Decimal(75)),
    ("learn.rb.ece_max", '"0.05"', Decimal("0.05")),
    ("learn.rb.freq_throttle", '"1.5"', Decimal("1.5")),
    ("learn.rb.freq_rollback", '"3.5"', Decimal("3.5")),
    ("learn.rb.flagged_share_max", '"0.40"', Decimal("0.40")),
)


def test_all_eight_approved_defaults_reach_the_original_global_settings() -> None:
    registry = default_registry()
    settings = build_settings(valid_bootstrap())
    assert tuple(key.name for key in LEARN_ROLLBACK_POLICY_KEYS.all) == tuple(
        LEARN_ROLLBACK_DEFAULTS
    )
    for name, expected in LEARN_ROLLBACK_DEFAULTS.items():
        key = registry.resolve(name)
        assert key.cls is KeyClass.H
        assert settings.values[name] == expected
        assert type(settings.values[name]) is type(expected)
        assert settings.version_of(key) == 0


@pytest.mark.parametrize("name", tuple(LEARN_ROLLBACK_DEFAULTS))
def test_original_learn_namespace_keeps_ai_never_and_human_rows_only(name: str) -> None:
    registry = default_registry()
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.prefix == "learn."
    assert rule.cls is KeyClass.H
    assert rule.ai_reach is AiReach.NEVER
    assert rule.human_rows_only
    with pytest.raises(ConfigError) as read:
        registry.check_ai_read(name)
    assert read.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write:
        registry.check_ai_write(name, tool="learn-policy-write", role="RISK_GOVERNOR")
    assert write.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(("name", "raw", "expected"), VALID_HUMAN_ROWS)
def test_original_loader_accepts_actual_human_row_data_for_each_key(
    name: str, raw: str, expected: object
) -> None:
    key = default_registry().resolve(name)
    settings = build_settings(valid_bootstrap(), (row(key, raw, actor=HUMAN),))
    assert settings.values[name] == expected
    assert type(settings.values[name]) is type(expected)
    assert settings.version_of(key) == 1


@pytest.mark.parametrize("actor", [SYSTEM, GOVERNOR])
@pytest.mark.parametrize(("name", "raw", "_expected"), VALID_HUMAN_ROWS)
def test_original_loader_refuses_system_and_ai_rows_before_loading_policy_values(
    actor: ActorRef, name: str, raw: str, _expected: object
) -> None:
    key = default_registry().resolve(name)
    with pytest.raises(ConfigError) as refused:
        build_settings(valid_bootstrap(), (row(key, raw, actor=actor),))
    assert any(
        issue.kind is IssueKind.CLASS_VIOLATION and issue.key == name
        for issue in refused.value.issues
    )


@pytest.mark.parametrize(("throttle", "rollback"), [("2", "2"), ("3", "2"), ("10", "3")])
def test_original_global_loader_refuses_cross_frequency_contradictions(
    throttle: str, rollback: str
) -> None:
    with pytest.raises(ConfigError) as refused:
        build_settings(
            valid_bootstrap(),
            (
                row(LEARN_ROLLBACK_POLICY_KEYS.freq_throttle, f'"{throttle}"'),
                row(LEARN_ROLLBACK_POLICY_KEYS.freq_rollback, f'"{rollback}"'),
            ),
        )
    assert [(issue.kind, issue.key) for issue in refused.value.issues] == [
        (IssueKind.CONTRADICTION, "learn.rb.freq_rollback")
    ]


@pytest.mark.parametrize(("throttle", "rollback"), [("1", "1.5"), ("2", "3"), ("2.5", "3.5")])
def test_original_global_loader_preserves_valid_frequency_values(
    throttle: str, rollback: str
) -> None:
    settings = build_settings(
        valid_bootstrap(),
        (
            row(LEARN_ROLLBACK_POLICY_KEYS.freq_throttle, f'"{throttle}"'),
            row(LEARN_ROLLBACK_POLICY_KEYS.freq_rollback, f'"{rollback}"'),
        ),
    )
    assert settings.get(LEARN_ROLLBACK_POLICY_KEYS.freq_throttle) == Decimal(throttle)
    assert settings.get(LEARN_ROLLBACK_POLICY_KEYS.freq_rollback) == Decimal(rollback)


def test_partial_original_registry_does_not_manufacture_the_missing_frequency() -> None:
    partial = Registry((LEARN_ROLLBACK_POLICY_KEYS.freq_throttle,))
    settings = build_settings(valid_bootstrap(), registry=partial)
    assert settings.get(LEARN_ROLLBACK_POLICY_KEYS.freq_throttle) == Decimal(2)
    assert "learn.rb.freq_rollback" not in settings.values
