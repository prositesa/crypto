"""P5 E14 execution tool keys (exec.twap.*, C-26): typed in from the plan, H, AI reach NEVER."""

import json
from decimal import Decimal
from typing import Final

import pytest

from trader.config import ConfigError, IssueKind, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import PHASE_5_TOOL_KEYS
from trader.config.vocab import AiReach, KeyClass
from trader_domain.risk_intent import RiskBook

DEFAULTS: Final[dict[str, object]] = {
    "exec.twap.books": (RiskBook.SIMULATION, RiskBook.PAPER),
    "exec.twap.depth_fraction_trigger": Decimal("0.10"),
    "exec.twap.max_slices": 10,
    "exec.twap.interval_s": 10,
}


@pytest.mark.parametrize("name", sorted(DEFAULTS))
def test_tool_keys_have_the_plan_defaults_once_and_no_ai_reach(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert [row.name for row in PHASE_5_TOOL_KEYS] == list(DEFAULTS)
    assert [row.name for row in registry.keys].count(name) == 1
    assert name not in {row.name for row in DEFERRED_KEYS}
    assert key.default.value == DEFAULTS[name]
    assert type(key.default.value) is type(DEFAULTS[name])
    assert key.cls is KeyClass.H
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError) as read:
        registry.check_ai_read(name)
    assert read.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("exec.twap.books", ["LIVE"]),
        ("exec.twap.books", ["PAPER", "LIVE"]),
        ("exec.twap.books", ["BACKTEST"]),
        ("exec.twap.books", ["PAPER", "PAPER"]),
        ("exec.twap.books", ["paper"]),
        ("exec.twap.books", "PAPER"),
        ("exec.twap.depth_fraction_trigger", "0"),
        ("exec.twap.depth_fraction_trigger", "1.01"),
        ("exec.twap.depth_fraction_trigger", 0.1),
        ("exec.twap.depth_fraction_trigger", "1e-1"),
        ("exec.twap.max_slices", 0),
        ("exec.twap.max_slices", 101),
        ("exec.twap.max_slices", True),
        ("exec.twap.interval_s", 0),
        ("exec.twap.interval_s", "10"),
    ],
)
def test_tool_keys_refuse_the_live_book_coercion_and_unsafe_bounds(
    name: str, value: object
) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), json.dumps(value))


@pytest.mark.parametrize(
    ("name", "value", "parsed"),
    [
        ("exec.twap.books", [], ()),
        ("exec.twap.books", ["PAPER"], (RiskBook.PAPER,)),
        ("exec.twap.depth_fraction_trigger", "1", Decimal(1)),
        ("exec.twap.max_slices", 1, 1),
        ("exec.twap.interval_s", 1, 1),
    ],
)
def test_tool_keys_accept_the_tighter_values(name: str, value: object, parsed: object) -> None:
    registry = default_registry()
    assert registry.parse_value(registry.resolve(name), json.dumps(value)) == parsed
