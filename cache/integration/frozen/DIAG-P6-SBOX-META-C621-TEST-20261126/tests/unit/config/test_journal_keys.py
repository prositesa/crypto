"""E5 existing defaults are single-source H controls, unreachable by AI."""

import pytest

from trader.config import ConfigError, default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.config.keys import PHASE_5_JOURNAL_KEYS
from trader.config.vocab import AiReach, KeyClass

EXPECTED = {
    "exec.journal.db_timeout_ms": 500,
    "exec.journal.db_retry_s": 30,
    "exec.ejournal.prealloc_mb": 16,
    "exec.ejournal.spare_files": 1,
    "exec.ejournal.retain_days": 90,
}


def test_promoted_defaults_are_exactly_the_five_old_literals_and_not_still_deferred() -> None:
    assert {key.name: key.default.value for key in PHASE_5_JOURNAL_KEYS} == EXPECTED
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
@pytest.mark.parametrize("wire", ["true", '"1"', "1.0", "-1", "null"])
def test_journal_limits_never_silently_normalize_wrong_json_kinds(name: str, wire: str) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), wire)


def test_zero_spares_is_explicitly_valid_but_zero_bytes_timeout_retry_and_retention_are_not() -> (
    None
):
    registry = default_registry()
    for name in EXPECTED:
        if name == "exec.ejournal.spare_files":
            assert registry.parse_value(registry.resolve(name), "0") == 0
        else:
            with pytest.raises(ConfigError):
                registry.parse_value(registry.resolve(name), "0")
