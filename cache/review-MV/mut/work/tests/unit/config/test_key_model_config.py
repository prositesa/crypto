"""The key ``sec.exchange_key.model``: default, valid values, refusals, class and reach.

Owner: SECURITY SC-D03 and the answer "Key model 2026-10-10". The default is the user's decision
(one key with all its trading permissions). An unknown value refuses to load (fail closed), and
nothing falls back to the default when a row exists.
"""

from collections.abc import Sequence

import pytest

from tests.unit.config.support import ANALYST, row, valid_bootstrap
from trader.config import ConfigError, ConfigRow, IssueKind, build_settings, default_registry
from trader.config import keys as k
from trader.config.registry import DefaultKind, Registry
from trader.config.vocab import AiReach, KeyClass
from trader_domain.key_model import ExchangeKeyModel

NAME = "sec.exchange_key.model"
KEY = k.SEC_EXCHANGE_KEY_MODEL


def _refused(rows: Sequence[ConfigRow], registry: Registry | None = None) -> ConfigError:
    with pytest.raises(ConfigError) as caught:
        build_settings(valid_bootstrap(), rows, registry=registry)
    return caught.value


# --- the default ---------------------------------------------------------------------------------


def test_with_no_row_the_model_is_one_key_with_all_its_trading_permissions() -> None:
    settings = build_settings(valid_bootstrap())
    assert settings.get(KEY) is ExchangeKeyModel.SINGLE_KEY_FULL_TRADING
    assert settings.values[NAME] == "SINGLE_KEY_FULL_TRADING"
    assert type(settings.values[NAME]) is ExchangeKeyModel
    assert settings.version_of(KEY) == 0


def test_the_default_is_typed_in_here_from_the_decision_not_read_back_from_the_key() -> None:
    assert KEY.default.kind is DefaultKind.VALUE
    assert KEY.default.value == "SINGLE_KEY_FULL_TRADING"


# --- the allowed values --------------------------------------------------------------------------


def test_the_allowed_values_are_exactly_these_three() -> None:
    assert {model.value for model in ExchangeKeyModel} == {
        "SEPARATE_READ_TRADE",
        "SINGLE_KEY_FUTURES",
        "SINGLE_KEY_FULL_TRADING",
    }


@pytest.mark.parametrize("model", ExchangeKeyModel, ids=lambda model: model.value)
def test_each_valid_value_loads_and_is_in_force(model: ExchangeKeyModel) -> None:
    settings = build_settings(valid_bootstrap(), [row(KEY, f'"{model.value}"')])
    assert settings.get(KEY) is model
    assert settings.version_of(KEY) == 1


def test_the_highest_version_of_the_row_is_in_force() -> None:
    rows = [
        row(KEY, '"SEPARATE_READ_TRADE"', version=1),
        row(KEY, '"SINGLE_KEY_FUTURES"', version=2),
    ]
    assert build_settings(valid_bootstrap(), rows).get(KEY) is ExchangeKeyModel.SINGLE_KEY_FUTURES


# --- an unknown value refuses to load ------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        '"BOTH_KEYS"',
        '"SINGLE_KEY"',
        '"SINGLE_KEY_FULL"',
        '"separate_read_trade"',  # case matters
        '"Single_Key_Futures"',
        '" SINGLE_KEY_FUTURES"',
        '"SINGLE_KEY_FUTURES "',
        '"L1"',  # another key's enumeration
        '""',
        "1",
        "true",
        "null",
        '["SINGLE_KEY_FUTURES"]',
        '{"model":"SINGLE_KEY_FUTURES"}',
    ],
)
def test_an_unknown_value_refuses_the_start_and_does_not_fall_back_to_the_default(
    text: str,
) -> None:
    error = _refused([row(KEY, text)])
    assert error.kinds
    assert error.kinds <= {IssueKind.INVALID_VALUE, IssueKind.WRONG_TYPE}


@pytest.mark.parametrize("text", ["", "{", "nope", "NaN", '{"a":1,"a":2}'])
def test_a_malformed_row_refuses_the_start(text: str) -> None:
    assert _refused([row(KEY, text)]).kinds == {IssueKind.MALFORMED_ROW}


def test_the_message_never_repeats_the_offending_value() -> None:
    sentinel = "SENTINEL-MODEL-42"
    error = _refused([row(KEY, f'"{sentinel}"')])
    assert sentinel not in str(error)
    assert sentinel not in repr(error.issues)


def test_a_bad_row_for_this_key_stops_the_start_even_next_to_good_rows() -> None:
    rows = [row(k.SEC_KEYCHECK_INTERVAL_MIN, "15"), row(KEY, '"NEITHER"')]
    assert IssueKind.INVALID_VALUE in _refused(rows).kinds


# --- class, reach, owner -------------------------------------------------------------------------


def test_the_key_is_registered_once_in_the_phase_2_keys_as_a_class_h_enum() -> None:
    names = [key.name for key in k.REGISTERED_KEYS]
    assert names.count(NAME) == 1
    assert NAME in {key.name for key in k.PHASE_2_KEYS}
    assert NAME not in {key.name for key in k.STEP_1B_KEYS}
    key = default_registry().resolve(NAME)
    assert key.cls is KeyClass.H
    assert key.type_name == "enum:ExchangeKeyModel"
    assert not key.restrictable
    assert not key.secret_reference
    assert "SC-D03" in key.source
    assert "Key model 2026-10-10" in key.source


def test_the_key_is_in_the_security_namespace_which_no_ai_path_reaches() -> None:
    registry = default_registry()
    rule = registry.rule_for(NAME)
    assert rule is not None
    assert rule.prefix == "sec."
    assert rule.owner == "SECURITY"
    assert rule.cls is KeyClass.H
    assert rule.ai_reach is AiReach.NEVER
    with pytest.raises(ConfigError) as read:
        registry.check_ai_read(NAME)
    assert read.value.kinds == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError) as write:
        registry.check_ai_write(NAME, tool="set_promotion_policy", role="RISK_GOVERNOR")
    assert write.value.kinds == {IssueKind.CLASS_VIOLATION}


def test_an_ai_actor_cannot_write_the_row() -> None:
    error = _refused([row(KEY, '"SINGLE_KEY_FULL_TRADING"', actor=ANALYST)])
    assert error.kinds == {IssueKind.CLASS_VIOLATION}


def test_the_name_is_not_one_of_the_names_the_registry_forbids() -> None:
    """No ``withdraw`` or ``transfer`` in a configuration name (INV-15, M§56)."""
    assert "withdraw" not in NAME
    assert "transfer" not in NAME
    default_registry().resolve(NAME)  # resolves: not forbidden, not reserved
