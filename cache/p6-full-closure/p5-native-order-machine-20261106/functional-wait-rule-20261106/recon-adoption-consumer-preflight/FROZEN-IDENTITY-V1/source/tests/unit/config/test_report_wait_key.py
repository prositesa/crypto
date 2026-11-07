"""The existing E11 report wait is a HUMAN setting, never a transaction deadline."""

import pytest

from trader.config import ConfigError, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.config.vocab import AiReach, KeyClass


def test_original_wait_is_registered_once_and_remains_human_only() -> None:
    registry = default_registry()
    key = registry.resolve("exec.report_wait_ms")
    assert key is EXEC_REPORT_WAIT_MS
    assert key.default.value == 8000
    assert key.cls is KeyClass.H
    assert "EX-03" in key.source
    assert "P5 E11" in key.source
    assert key.name not in {row.name for row in DEFERRED_KEYS}
    rule = registry.rule_for(key.name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError):
        registry.check_ai_read(key.name)
    with pytest.raises(ConfigError):
        registry.check_ai_write(key.name, tool="set_config", role="RISK_GOVERNOR")


@pytest.mark.parametrize("wire", ["true", "1.0", '"1"', "0", "-1", "null"])
def test_wait_refuses_wrong_kinds_and_nonpositive_values(wire: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(EXEC_REPORT_WAIT_MS, wire)


@pytest.mark.parametrize("value", [1, 8000, 40_000])
def test_positive_human_override_is_not_silently_replaced_by_default(value: int) -> None:
    assert default_registry().parse_value(EXEC_REPORT_WAIT_MS, str(value)) == value
