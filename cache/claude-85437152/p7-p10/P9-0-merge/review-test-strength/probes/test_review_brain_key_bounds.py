"""Reviewer probe (not committed): the PLAN5.4 range column of the brain keys, not only the defaults.

Each test is the concrete killer proposed for a surviving mutant of the P9-0-merge review.
"""

import json

import pytest

from tests.unit.brain.test_records import LINES
from trader.config import ConfigError, default_registry
from trader.config.brain_keys import (
    AI_EARLY_CADENCE_S,
    AI_EARLY_HORIZONS_S,
    AI_EARLY_SYMBOLS,
    AI_JOURNAL_PACK_RETENTION_DAYS,
    AI_MAX_CONCURRENT_CALLS,
    CALL_CAP_KEYS,
    MIN_GAP_KEYS,
    MODEL_KEYS,
    PARALLEL_KEYS,
)
from trader.config.registry import AnyKey
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import ChainError, ChainFault, verify_chain

_HIGH_WEEK = {ProviderId.CLAUDE_CLI, ProviderId.AGY_CLI, ProviderId.CODEX_CLI}
# PLAN5.4 rows (brain PLAN.md lines 466, 477, 478, 497-500): key, low, high.
RANGES: list[tuple[AnyKey, int, int]] = [
    (AI_EARLY_CADENCE_S, 300, 86400),
    (AI_MAX_CONCURRENT_CALLS, 1, 6),
    (AI_JOURNAL_PACK_RETENTION_DAYS, 30, 3650),
    *((key, 0, 3600) for key in MIN_GAP_KEYS.values()),
    *((key, 1, 1) for key in PARALLEL_KEYS.values()),
    *(
        (key, 0, 1050 if provider in _HIGH_WEEK and period == "max_calls_week" else 1000)
        for (provider, period), key in CALL_CAP_KEYS.items()
    ),
]


@pytest.mark.parametrize(("key", "low", "high"), RANGES, ids=[k.name for k, _, _ in RANGES])
def test_every_brain_integer_key_takes_exactly_its_plan_range(
    key: AnyKey, low: int, high: int
) -> None:
    registry = default_registry()
    assert registry.parse_value(key, str(low)) == low
    assert registry.parse_value(key, str(high)) == high
    for text in (str(low - 1), str(high + 1)):
        with pytest.raises(ConfigError):
            registry.parse_value(key, text)


@pytest.mark.parametrize("text", ['""', '"claude sonnet"', '"tab\\there"', '"caf\\u00e9"'])
def test_a_model_row_must_match_the_model_id_pattern(text: str) -> None:
    key = MODEL_KEYS[(ProviderId.CLAUDE_CLI, "forecaster")]
    with pytest.raises(ConfigError):
        default_registry().parse_value(key, text)


def test_early_symbols_take_one_to_eight_symbols_of_two_to_32_characters() -> None:
    registry = default_registry()
    eight = [f"S{i}USDT" for i in range(8)]
    assert registry.parse_value(AI_EARLY_SYMBOLS, json.dumps(eight)) == tuple(eight)
    assert registry.parse_value(AI_EARLY_SYMBOLS, '["AB"]') == ("AB",)
    for text in (json.dumps([*eight, "S8USDT"]), '["A"]', json.dumps(["B" * 33])):
        with pytest.raises(ConfigError):
            registry.parse_value(AI_EARLY_SYMBOLS, text)


def test_all_three_declared_horizons_are_accepted_together() -> None:
    registry = default_registry()
    assert registry.parse_value(AI_EARLY_HORIZONS_S, "[900,3600,14400]") == (900, 3600, 14400)


def test_a_replayed_line_breaks_the_chain_at_the_replay() -> None:
    with pytest.raises(ChainError) as replayed:
        verify_chain([LINES[0], LINES[0], *LINES[1:]])
    assert (replayed.value.position, replayed.value.fault) == (1, ChainFault.LINK_BROKEN)
