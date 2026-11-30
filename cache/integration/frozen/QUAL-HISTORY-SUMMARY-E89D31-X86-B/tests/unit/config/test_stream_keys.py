"""P5 E9 stream keys: single-source class H controls, unreachable by AI (PLAN E9)."""

import pytest

from trader.config import ConfigError, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import PHASE_5_STREAM_KEYS
from trader.config.vocab import AiReach, KeyClass

EXPECTED = {
    "stream.user.keepalive_s": 1500,
    "stream.user.silence_s": 200,
}


def test_the_stream_keys_are_exactly_the_plan_defaults_class_h_and_never_ai() -> None:
    assert {key.name: key.default.value for key in PHASE_5_STREAM_KEYS} == EXPECTED
    assert not set(EXPECTED) & {key.name for key in DEFERRED_KEYS}
    registry = default_registry()
    for name, value in EXPECTED.items():
        key = registry.resolve(name)
        assert key.cls is KeyClass.H
        rule = registry.rule_for(name)
        assert rule is not None
        assert rule.ai_reach is AiReach.NEVER
        assert registry.parse_value(key, str(value)) == value
        with pytest.raises(ConfigError):
            registry.check_ai_read(name)
        with pytest.raises(ConfigError):
            registry.check_ai_write(name, tool="set_config", role="RISK_GOVERNOR")


@pytest.mark.parametrize("name", tuple(EXPECTED))
@pytest.mark.parametrize("wire", ["true", '"1"', "1.0", "0", "-1", "3600", "null"])
def test_stream_keys_refuse_wrong_kinds_zero_and_the_hour(name: str, wire: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), wire)


def test_the_keepalive_bound_is_le_3599() -> None:
    registry = default_registry()
    key = registry.resolve("stream.user.keepalive_s")
    assert registry.parse_value(key, "3599") == 3599
