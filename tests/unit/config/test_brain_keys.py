"""Literal B7 count-cap/model defaults from PLAN5.4/C8; no provider is enabled."""

import pytest

from tests.unit.config.support import HUMAN, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.brain_keys import (
    AI_EARLY_ENABLED,
    BRAIN_KEYS,
    CALL_CAP_KEYS,
    MODEL_KEYS,
    PACK_BAR_KEYS,
)
from trader.config.vocab import AiReach, KeyClass
from trader_domain.brain_catalog import ProviderId
from trader_domain.candles import Timeframe

CAPS = {
    ProviderId.CLAUDE_CLI: (12, 45, 150, 1050),
    ProviderId.AGY_CLI: (12, 45, 150, 1050),
    ProviderId.CODEX_CLI: (12, 45, 150, 1050),
    ProviderId.GROK_CLI: (6, 20, 60, 300),
    ProviderId.KIMI_CLI: (6, 20, 60, 300),
    ProviderId.COPILOT_CLI: (2, 6, 12, 80),
    ProviderId.OLLAMA: (2, 10, 24, None),
}
PERIODS = ("max_calls_hour", "max_calls_5h", "max_calls_day", "max_calls_week")


def test_published_call_count_defaults_and_no_early_activation() -> None:
    settings = build_settings(valid_bootstrap(), ())
    assert settings.get(AI_EARLY_ENABLED) is False
    for provider, values in CAPS.items():
        for period, expected in zip(PERIODS, values, strict=True):
            assert settings.get_optional(CALL_CAP_KEYS[(provider, period)]) == expected
    assert all(settings.get_optional(key) is None for key in MODEL_KEYS.values())


def test_every_new_key_is_class_h_and_ai_never_without_new_namespace() -> None:
    registry = default_registry()
    for key in BRAIN_KEYS:
        assert key.cls is KeyClass.H
        rule = registry.rule_for(key.name)
        assert rule is not None
        assert rule.ai_reach is AiReach.NEVER


@pytest.mark.parametrize(
    "provider", [ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI, ProviderId.CODEX_CLI]
)
def test_only_published_high_week_accepts_1050(provider: ProviderId) -> None:
    registry = default_registry()
    week = CALL_CAP_KEYS[(provider, "max_calls_week")]
    assert registry.parse_value(week, "1050") == 1050
    with pytest.raises(ConfigError):
        registry.parse_value(week, "1051")
    with pytest.raises(ConfigError):
        registry.parse_value(CALL_CAP_KEYS[(provider, "max_calls_day")], "1001")


@pytest.mark.parametrize(
    "provider",
    [ProviderId.GROK_CLI, ProviderId.KIMI_CLI, ProviderId.COPILOT_CLI, ProviderId.OLLAMA],
)
def test_other_week_bound_stays_1000(provider: ProviderId) -> None:
    registry = default_registry()
    key = CALL_CAP_KEYS[(provider, "max_calls_week")]
    assert registry.parse_value(key, "1000") == 1000
    with pytest.raises(ConfigError):
        registry.parse_value(key, "1001")


@pytest.mark.parametrize("text", ["true", '"12"', "12.0", "-1", "null"])
def test_call_count_cannot_be_bool_float_string_negative_or_null(text: str) -> None:
    with pytest.raises(ConfigError):
        default_registry().parse_value(
            CALL_CAP_KEYS[(ProviderId.CLAUDE_CLI, "max_calls_hour")], text
        )


def test_model_is_explicit_human_row_not_an_automatic_slug() -> None:
    key = MODEL_KEYS[(ProviderId.CLAUDE_CLI, "forecaster")]
    settings = build_settings(valid_bootstrap(), [row(key, '"claude-sonnet-4-5"', actor=HUMAN)])
    assert settings.get(key) == "claude-sonnet-4-5"


@pytest.mark.parametrize(
    ("timeframe", "expected"),
    [
        (Timeframe.M5, 24),
        (Timeframe.M15, 32),
        (Timeframe.H1, 48),
        (Timeframe.H4, 30),
        (Timeframe.D1, 30),
    ],
)
def test_pack_bar_counts_are_the_published_bounded_human_defaults(
    timeframe: Timeframe, expected: int
) -> None:
    key = PACK_BAR_KEYS[timeframe]
    registry = default_registry()
    assert build_settings(valid_bootstrap(), ()).get(key) == expected
    assert registry.parse_value(key, "0") == 0
    assert registry.parse_value(key, "200") == 200
    with pytest.raises(ConfigError):
        registry.parse_value(key, "201")
    with pytest.raises(ConfigError):
        registry.parse_value(key, "true")
