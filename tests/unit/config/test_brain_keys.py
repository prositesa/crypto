"""Literal B7 count-cap/model defaults from PLAN5.4/C8; no provider is enabled."""

import json
import tomllib
from decimal import Decimal

import pytest

from tests.conftest import PROJECT_ROOT
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.brain_keys import (
    AI_EARLY_CYCLE_OFFSET_S,
    AI_EARLY_ENABLED,
    AI_EARLY_FORECAST_DEADLINE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    BRAIN_KEYS,
    CALL_CAP_KEYS,
    ENSEMBLE_POOL_MIN_OK,
    EPISODE_MAX_REPAIR,
    MODEL_KEYS,
    PACK_BAR_KEYS,
    EnsembleMode,
    RoutingMode,
)
from trader.config.registry import DefaultKind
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
# PLAN5.4 row budget.<id>.min_gap_s: 20 (Copilot 300; local 0).
MIN_GAPS = {
    ProviderId.CLAUDE_CLI: 20,
    ProviderId.AGY_CLI: 20,
    ProviderId.CODEX_CLI: 20,
    ProviderId.GROK_CLI: 20,
    ProviderId.KIMI_CLI: 20,
    ProviderId.COPILOT_CLI: 300,
    ProviderId.OLLAMA: 0,
}
EXPORT = PROJECT_ROOT / "config" / "settings" / "defaults.export.toml"

# Brain PLAN5.4 B4/B6/B7/B8 rows typed in from the plan (not read back from brain_keys.py);
# test_defaults.py counts these as the reviewed decision rows of the brain keys.
BRAIN_DEFAULTS: dict[str, object] = {
    **{
        f"budget.{provider.value}.{period}": cap
        for provider, caps in CAPS.items()
        for period, cap in zip(PERIODS, caps, strict=True)
        if cap is not None
    },
    **{f"budget.{provider.value}.min_gap_s": gap for provider, gap in MIN_GAPS.items()},
    **{f"budget.{provider.value}.ramp": True for provider in CAPS},
    **{f"budget.{provider.value}.max_parallel": 1 for provider in CAPS},
    "ai.early.enabled": False,
    "ai.early.cadence_s": 900,
    "ai.early.symbols": ("BTCUSDT", "ETHUSDT", "XAUUSDT"),
    "ai.early.cycle_offset_s": 20,
    "ai.early.forecast_deadline_s": 300,
    "ai.early.horizons_s": (3600, 14400),
    "ai.pack.bars.5m": 24,
    "ai.pack.bars.15m": 32,
    "ai.pack.bars.1h": 48,
    "ai.pack.bars.4h": 30,
    "ai.pack.bars.1d": 30,
    "ai.max_concurrent_calls": 3,
    "ai.journal.pack_retention_days": 365,
    "episode.max_repair": 1,
    "ensemble.pool.min_ok": 1,
    "ensemble.mode": EnsembleMode.DISCUSSION,
    "ensemble.local.weight_cap": Decimal("0.15"),
    "ensemble.candidate.min_edge": Decimal("0.15"),
    "debate.rounds": 2,
    "debate.max_per_day": 12,
    "debate.dedupe_s": 3600,
    "debate.drift_sigma": Decimal("0.25"),
    "episode.timeout_s.advisor": 150,
    "episode.timeout_s.final": 210,
    "routing.mode": RoutingMode.CONFIG,
    "ensemble.pool.w_clim_initial": Decimal("0.25"),
    "ensemble.weights.min_n_eff": 150,
    "ensemble.weights.shrink_n0": 300,
    "ensemble.weights.half_life_days": 30,
    "ensemble.weights.step_cap": Decimal("0.10"),
}
# PLAN5.4: models have no default and the local weekly cap is "none". P8's five
# local-call values likewise stay unset until explicitly configured after measurement.
BRAIN_UNSET: frozenset[str] = frozenset(
    {
        "budget.ollama.max_calls_week",
        "provider.ollama.num_thread",
        "provider.ollama.num_ctx",
        "provider.ollama.num_predict",
        "provider.ollama.timeout_s",
        "provider.ollama.max_response_bytes",
        *(
            f"provider.{provider.value}.models.{role}"
            for provider in CAPS
            for role in ("forecaster", "advisor", "final")
        ),
    }
)
# The PLAN5.4 integer ranges (brain PLAN.md lines 466-500), together with P8's
# explicit local-call engineering bounds, typed independently of the key modules.
HIGH_WEEK = (ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI, ProviderId.CODEX_CLI)
PLAN_RANGES: dict[str, tuple[int, int]] = {
    # Existing P8 LocalLimits engineering ceilings, not selected runtime settings.
    "provider.ollama.num_thread": (1, 16),
    "provider.ollama.num_ctx": (1, 131_072),
    "provider.ollama.num_predict": (1, 32_768),
    "provider.ollama.timeout_s": (60, 900),
    "provider.ollama.max_response_bytes": (1, 4_194_304),
    "ai.early.cadence_s": (300, 86400),
    "ai.early.cycle_offset_s": (5, 120),
    "ai.early.forecast_deadline_s": (120, 600),
    **{f"ai.pack.bars.{name}": (0, 200) for name in ("5m", "15m", "1h", "4h", "1d")},
    "ai.max_concurrent_calls": (1, 6),
    "ai.journal.pack_retention_days": (30, 3650),
    "episode.max_repair": (0, 1),
    "ensemble.pool.min_ok": (1, 9),
    "debate.rounds": (1, 2),
    "debate.max_per_day": (0, 48),
    "debate.dedupe_s": (0, 86400),
    "episode.timeout_s.advisor": (30, 300),
    "episode.timeout_s.final": (30, 300),
    "ensemble.weights.min_n_eff": (50, 2000),
    "ensemble.weights.shrink_n0": (50, 5000),
    "ensemble.weights.half_life_days": (7, 365),
    **{
        f"budget.{provider.value}.{period}": (
            0,
            1050 if period == "max_calls_week" and provider in HIGH_WEEK else 1000,
        )
        for provider in CAPS
        for period in PERIODS
    },
    **{f"budget.{provider.value}.min_gap_s": (0, 3600) for provider in CAPS},
    **{f"budget.{provider.value}.max_parallel": (1, 1) for provider in CAPS},
}
# PLAN5.4 row provider.<id>.models.*: a string matching the spec's model regex (printable ASCII
# without white space, 1..128 characters; brain_ids.MODEL_ID_PATTERN).
LONGEST_MODEL = "m-" * 64
REFUSED_MODELS = ['""', '"claude sonnet"', '"tab\\there"', '"caf\\u00e9"', f'"{LONGEST_MODEL}m"']


def test_brain_defaults_are_plan_literals_and_explicit_local_inputs_are_unset() -> None:
    registry = default_registry()
    settings = build_settings(valid_bootstrap(), ())
    exported = tomllib.loads(EXPORT.read_text(encoding="utf-8"))["config"]
    valued = {key.name for key in BRAIN_KEYS if key.default.kind is DefaultKind.VALUE}
    assert valued == set(BRAIN_DEFAULTS)
    assert {key.name for key in BRAIN_KEYS} - valued == BRAIN_UNSET
    for name, expected in BRAIN_DEFAULTS.items():
        assert settings.values[name] == expected, name
        assert type(settings.values[name]) is type(expected), name
        exported_value = (
            list(expected)
            if type(expected) is tuple
            else str(expected)
            if isinstance(expected, Decimal)
            else expected
        )
        assert exported[name] == exported_value, name
    for name in BRAIN_UNSET:
        assert registry.resolve(name).default.kind is DefaultKind.OPTIONAL_UNSET, name
        assert name not in settings.values
        assert name not in exported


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


@pytest.mark.parametrize("text", REFUSED_MODELS)
def test_every_model_row_must_match_the_model_id_pattern(text: str) -> None:
    registry = default_registry()
    assert len(MODEL_KEYS) == 21
    for key in MODEL_KEYS.values():
        assert registry.parse_value(key, f'"{LONGEST_MODEL}"') == LONGEST_MODEL
        assert registry.parse_value(key, '"qwen3.5:2b-q4_K_M"') == "qwen3.5:2b-q4_K_M"
        with pytest.raises(ConfigError):
            registry.parse_value(key, text)


def test_every_integer_brain_key_has_a_plan_range_row() -> None:
    assert {key.name for key in BRAIN_KEYS if key.type_name == "int"} == set(PLAN_RANGES)


@pytest.mark.parametrize(
    ("name", "low", "high"),
    [(name, low, high) for name, (low, high) in PLAN_RANGES.items()],
    ids=list(PLAN_RANGES),
)
def test_every_integer_brain_key_takes_exactly_its_plan_range(
    name: str, low: int, high: int
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert registry.parse_value(key, str(low)) == low
    assert registry.parse_value(key, str(high)) == high
    for text in (str(low - 1), str(high + 1)):
        with pytest.raises(ConfigError):
            registry.parse_value(key, text)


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


def test_published_forecast_cycle_defaults_and_literal_bounds() -> None:

    settings = build_settings(valid_bootstrap(), ())
    assert settings.get(AI_EARLY_SYMBOLS) == ("BTCUSDT", "ETHUSDT", "XAUUSDT")
    assert settings.get(AI_EARLY_HORIZONS_S) == (3600, 14400)
    assert settings.get(AI_EARLY_CYCLE_OFFSET_S) == 20
    assert settings.get(AI_EARLY_FORECAST_DEADLINE_S) == 300
    registry = default_registry()
    for key, low, high in (
        (AI_EARLY_CYCLE_OFFSET_S, 5, 120),
        (AI_EARLY_FORECAST_DEADLINE_S, 120, 600),
    ):
        assert registry.parse_value(key, str(low)) == low
        assert registry.parse_value(key, str(high)) == high
        for text in (str(low - 1), str(high + 1), "true", "null"):
            with pytest.raises(ConfigError):
                registry.parse_value(key, text)
    for list_key, text in (
        (AI_EARLY_SYMBOLS, '["BTCUSDT","BTCUSDT"]'),
        (AI_EARLY_SYMBOLS, '["btcusdt"]'),
        (AI_EARLY_SYMBOLS, "[]"),
        (AI_EARLY_HORIZONS_S, "[true]"),
        (AI_EARLY_HORIZONS_S, "[3600,900]"),
        (AI_EARLY_HORIZONS_S, "[1800]"),
    ):
        with pytest.raises(ConfigError):
            registry.parse_value(list_key, text)
    assert registry.parse_value(AI_EARLY_HORIZONS_S, "[900,3600]") == (900, 3600)


def test_early_symbols_take_one_to_eight_symbols_of_two_to_32_characters() -> None:
    # PLAN5.4 row ai.early.symbols: at most 8, each ^[A-Z0-9]{2,32}$.
    registry = default_registry()
    eight = [f"S{index}USDT" for index in range(8)]
    for accepted in (eight, ["AB"], ["B" * 32]):
        assert registry.parse_value(AI_EARLY_SYMBOLS, json.dumps(accepted)) == tuple(accepted)
    for refused in ([*eight, "S8USDT"], ["A"], ["B" * 33]):
        with pytest.raises(ConfigError):
            registry.parse_value(AI_EARLY_SYMBOLS, json.dumps(refused))


def test_the_whole_declared_horizon_set_is_accepted_and_nothing_beyond_it() -> None:
    # PLAN5.4 row ai.early.horizons_s: a subset of {900, 3600, 14400}, so all three together.
    registry = default_registry()
    assert registry.parse_value(AI_EARLY_HORIZONS_S, "[900,3600,14400]") == (900, 3600, 14400)
    for text in ("[900,3600,14400,14400]", "[900,3600,14400,86400]"):
        with pytest.raises(ConfigError):
            registry.parse_value(AI_EARLY_HORIZONS_S, text)


def test_published_repair_setting_is_human_only_and_native_zero_or_one() -> None:
    registry = default_registry()
    key = EPISODE_MAX_REPAIR
    assert key.name == "episode.max_repair"
    assert key.cls is KeyClass.H
    rule = registry.rule_for(key.name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert build_settings(valid_bootstrap(), ()).get(key) == 1
    assert registry.parse_value(key, "0") == 0
    assert registry.parse_value(key, "1") == 1
    for text in ("true", "false", "null", "-1", "2", '"1"', "1.0"):
        with pytest.raises(ConfigError):
            registry.parse_value(key, text)


def test_published_pool_minimum_is_human_never_default_one_and_exact_range() -> None:
    key = ENSEMBLE_POOL_MIN_OK
    registry = default_registry()
    settings = build_settings(valid_bootstrap(), ())
    assert key.name == "ensemble.pool.min_ok"
    assert key.cls is KeyClass.H
    rule = registry.rule_for(key.name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    assert settings.get(key) == 1
    assert registry.parse_value(key, "1") == 1
    assert registry.parse_value(key, "9") == 9
    for text in ("0", "10", "true", "1.0"):
        with pytest.raises(ConfigError):
            registry.parse_value(key, text)
