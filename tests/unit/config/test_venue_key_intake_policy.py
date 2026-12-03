"""MV22's four keys reuse the actual Registry and the original sec.* H/NEVER row."""

import json

import pytest

from trader.config import ConfigError
from trader.config.keys import MAX_SAFE_INT, MV_KEYS, default_registry
from trader.config.vocab import AiReach, KeyClass
from trader_safebox.consent.ceilings import KEY_INTAKE_MAX_INT, image_defaults

_EXPECTED = (
    ("sec.venue.key_intake_ttl_s", "ttl_s", 600),
    ("sec.venue.key_intake_max_per_10min", "max_per_10min", 5),
    ("sec.venue.key_intake_max_failures", "max_failures", 5),
    ("sec.venue.key_intake_lockout_s", "lockout_s", 900),
)


@pytest.mark.parametrize(("name", "field", "expected"), _EXPECTED)
def test_same_registry_declares_h_never_and_matches_original_image_policy(
    name: str, field: str, expected: int
) -> None:
    registry = default_registry()
    key = registry.resolve(name)
    assert key in MV_KEYS
    assert key.cls is KeyClass.H
    assert key.default.value == expected
    assert registry.parse_value(key, str(expected)) == expected
    rule = registry.rule_for(name)
    assert rule is not None
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError):
        registry.check_ai_read(name)
    with pytest.raises(ConfigError):
        registry.check_ai_write(name, tool="config", role="brain")
    numbers, _ = image_defaults()
    assert numbers.venue_key_intake is not None
    assert getattr(numbers.venue_key_intake, field) == expected
    assert KEY_INTAKE_MAX_INT == MAX_SAFE_INT


@pytest.mark.parametrize(("name", "_field", "_expected"), _EXPECTED)
@pytest.mark.parametrize("value", [True, False, None, 0, -1, 1.25, "5", MAX_SAFE_INT + 1])
def test_intake_keys_keep_original_strict_positive_ijson_integer_contract(
    name: str, _field: str, _expected: int, value: object
) -> None:
    registry = default_registry()
    with pytest.raises(ConfigError):
        registry.parse_value(registry.resolve(name), json.dumps(value))


@pytest.mark.parametrize(("name", "_field", "_expected"), _EXPECTED)
@pytest.mark.parametrize("value", [1, MAX_SAFE_INT])
def test_existing_registry_bounds_are_data_not_new_policy_maxima(
    name: str, _field: str, _expected: int, value: int
) -> None:
    registry = default_registry()
    assert registry.parse_value(registry.resolve(name), str(value)) == value
