"""PLAN5.4 weight controls use actual HUMAN settings, never financial limits."""

from decimal import Decimal

import pytest

from tests.unit.config.support import GOVERNOR, row, valid_bootstrap
from trader.config.errors import ConfigError
from trader.config.keys import default_registry
from trader.config.settings import build_settings
from trader.config.vocab import AiReach, KeyClass


@pytest.mark.parametrize(
    ("name", "default", "lower", "upper", "below", "above"),
    [
        ("ensemble.pool.w_clim_initial", Decimal("0.25"), '"0"', '"0.5"', '"-0.001"', '"0.501"'),
        ("ensemble.weights.min_n_eff", 150, "50", "2000", "49", "2001"),
        ("ensemble.weights.shrink_n0", 300, "50", "5000", "49", "5001"),
        ("ensemble.weights.half_life_days", 30, "7", "365", "6", "366"),
        ("ensemble.weights.step_cap", Decimal("0.10"), '"0.01"', '"0.5"', '"0.009"', '"0.501"'),
    ],
)
def test_declared_weight_settings_are_human_only_native_and_bounded(
    name: str, default: int | Decimal, lower: str, upper: str, below: str, above: str
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    rule = registry.rule_for(name)
    assert key.cls is KeyClass.H
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    settings = build_settings(valid_bootstrap())
    actual = settings.get(key)
    assert type(actual) is type(default)
    assert actual == default
    for accepted in (lower, upper):
        assert type(registry.parse_value(key, accepted)) is type(default)
    for refused in (below, above, "true", "false", "0.25", '"NaN"', '"Infinity"'):
        with pytest.raises(ConfigError):
            registry.parse_value(key, refused)
    with pytest.raises(ConfigError):
        build_settings(valid_bootstrap(), (row(key, lower, actor=GOVERNOR),))
