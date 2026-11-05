"""KR4's class C ping key agrees with the transport's strict interval and margin."""

import pytest

from trader.adapters.base.transport.stream_model import (
    DEFAULT_PROTOCOL_PING_S,
    MAX_PROTOCOL_PING_S,
    MIN_PROTOCOL_PING_S,
    StreamSettings,
)
from trader.config.errors import ConfigError
from trader.config.keys import VENUE_KRAKEN_WS_PING_S, default_registry
from trader.config.vocab import AiReach, KeyClass


def test_the_kraken_ping_key_is_a_registered_class_c_constant_with_no_ai_access() -> None:
    registry = default_registry()
    key = VENUE_KRAKEN_WS_PING_S
    assert registry.resolve("venue.kraken.ws_ping_s") is key
    assert key.cls is KeyClass.C
    assert key.default.value == DEFAULT_PROTOCOL_PING_S == 30
    rule = registry.rule_for(key.name)
    assert rule is not None
    assert rule.prefix == key.name
    assert (rule.cls, rule.ai_reach) == (KeyClass.C, AiReach.NEVER)
    with pytest.raises(ConfigError):
        registry.check_ai_read(key.name)
    with pytest.raises(ConfigError):
        registry.check_ai_write(key.name, tool="set_config", role="SYSTEM")


@pytest.mark.parametrize("seconds", [1, 30, 50])
def test_the_key_and_stream_setting_accept_the_same_interval_edges(seconds: int) -> None:
    assert (MIN_PROTOCOL_PING_S, MAX_PROTOCOL_PING_S) == (1, 50)
    registry = default_registry()
    value = registry.parse_value(VENUE_KRAKEN_WS_PING_S, str(seconds))
    assert value == StreamSettings(protocol_ping_s=seconds).protocol_ping_s == seconds


@pytest.mark.parametrize("value", ["0", "51", "60", "600", "true", '"30"', "30.0", "null"])
def test_the_key_refuses_out_of_bounds_or_non_integer_intervals(value: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(VENUE_KRAKEN_WS_PING_S, value)
