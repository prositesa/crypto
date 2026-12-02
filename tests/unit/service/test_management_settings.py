"""P11's six editable management settings must precede their native consumer.

The other seven numeric management policies remain L0 default-only. These checks
exercise the existing registry and Settings loader; they grant no phase result,
configuration-generation authority or permission to execute a management command.
"""

from decimal import Decimal
from typing import Final

import pytest

from tests.unit.config.support import valid_bootstrap
from trader.config import ConfigError, IssueKind, build_settings, default_registry
from trader.config.registry import DefaultKind
from trader.config.vocab import AiReach, KeyClass

EDITABLE_DEFAULTS: Final[tuple[tuple[str, object, str, tuple[str, ...]], ...]] = (
    ("manage.be_r", Decimal("1.0"), '"1.0"', ("1.0", "true", '"1e0"')),
    ("manage.funding.tau_s", 600, "600", ('"600"', "600.0", "true")),
    ("manage.trail.activate_r", Decimal("1.5"), '"1.5"', ("1.5", "true", '"1.5e0"')),
    ("manage.trail.m", Decimal(3), '"3"', ("3", "true", '"3e0"')),
    ("manage.tradfi.weekend_hold", False, "false", ("0", '"false"', "null")),
    ("manage.btc_shock_be", True, "true", ("1", '"true"', "null")),
)


@pytest.mark.parametrize(
    ("name", "expected", "wire", "invalid_wires"),
    EDITABLE_DEFAULTS,
    ids=("be_r", "funding_tau_s", "trail_activate_r", "trail_m", "weekend_hold", "btc_shock_be"),
)
def test_editable_management_keys_resolve_with_strict_defaults_and_no_ai_access(
    name: str,
    expected: object,
    wire: str,
    invalid_wires: tuple[str, ...],
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert sum(item.name == name for item in registry.keys) == 1
    assert key.cls is KeyClass.H
    assert key.default.kind is DefaultKind.VALUE
    assert key.default.value == expected
    assert type(key.default.value) is type(expected)
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER

    settings = build_settings(valid_bootstrap())
    actual = settings.get(key)
    assert actual == expected
    assert type(actual) is type(expected)
    assert settings.version_of(key) == 0
    parsed = registry.parse_value(key, wire)
    assert parsed == expected
    assert type(parsed) is type(expected)
    for invalid in invalid_wires:
        with pytest.raises(ConfigError):
            registry.parse_value(key, invalid)

    with pytest.raises(ConfigError) as read_error:
        registry.check_ai_read(name)
    assert read_error.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write_error:
        registry.check_ai_write(name, tool="config.set", role="RISK_GOVERNOR")
    assert write_error.value.kinds == {IssueKind.CLASS_VIOLATION}
