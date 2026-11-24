"""Phase 5 E2 entry settings: native boundaries, RD-Q-33 and AI reach remain enforced."""

import json
from typing import Final

import pytest

from trader.config import ConfigError, IssueKind, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import PHASE_5_ENTRY_KEYS
from trader.config.vocab import AiReach, KeyClass

DEFAULTS: Final = {
    "exec.entry.resting_allowed": True,
    "exec.entry.gtd_s": 900,
    "exec.entry.gtx_ttl_s": 900,
    "exec.entry.remainder_policy": "CANCEL_AFTER_FIRST_FILL",
}


@pytest.mark.parametrize("name", sorted(DEFAULTS))
def test_execution_entry_keys_move_once_with_answer_defaults_and_no_ai_reach(name: str) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert [row.name for row in registry.keys].count(name) == 1
    assert {row.name for row in PHASE_5_ENTRY_KEYS} == set(DEFAULTS)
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
    with pytest.raises(ConfigError) as write:
        registry.check_ai_write(name, tool="config.set", role="CONFIG")
    assert write.value.kinds == {IssueKind.CLASS_VIOLATION}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("exec.entry.gtd_s", 600),
        ("exec.entry.gtd_s", 0),
        ("exec.entry.gtd_s", -1),
        ("exec.entry.gtd_s", True),
        ("exec.entry.gtd_s", "900"),
        ("exec.entry.gtd_s", 900.0),
        ("exec.entry.gtx_ttl_s", 0),
        ("exec.entry.gtx_ttl_s", -1),
        ("exec.entry.gtx_ttl_s", True),
        ("exec.entry.gtx_ttl_s", "900"),
        ("exec.entry.gtx_ttl_s", 900.0),
        ("exec.entry.resting_allowed", 1),
        ("exec.entry.resting_allowed", "true"),
        ("exec.entry.resting_allowed", None),
        ("exec.entry.remainder_policy", "KEEP"),
        ("exec.entry.remainder_policy", "cancel_after_first_fill"),
        ("exec.entry.remainder_policy", 1),
        ("exec.entry.remainder_policy", None),
    ],
)
def test_execution_entry_policy_refuses_coercion_and_unsafe_bounds(
    name: str, value: object
) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), json.dumps(value))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("exec.entry.gtd_s", 601),
        ("exec.entry.gtd_s", 900),
        ("exec.entry.gtx_ttl_s", 1),
        ("exec.entry.gtx_ttl_s", 900),
        ("exec.entry.resting_allowed", False),
        ("exec.entry.resting_allowed", True),
        ("exec.entry.remainder_policy", "CANCEL_AFTER_FIRST_FILL"),
        ("exec.entry.remainder_policy", "KEEP_UNTIL_EXPIRY"),
    ],
)
def test_execution_entry_policy_accepts_exact_native_boundaries(name: str, value: object) -> None:
    registry = default_registry()
    actual = registry.parse_value(registry.resolve(name), json.dumps(value))
    assert actual == value
    assert type(actual) is type(value)


def test_market_entry_capping_cannot_be_disabled_through_configuration() -> None:
    registry = default_registry()
    with pytest.raises(ConfigError) as caught:
        registry.resolve("exec.entry.market_as_capped_ioc")
    assert caught.value.kinds == {IssueKind.UNKNOWN_KEY}
