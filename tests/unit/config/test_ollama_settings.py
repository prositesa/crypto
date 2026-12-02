"""Explicit rows compile to the original local limits; no default or runtime grant."""

from dataclasses import astuple

import pytest

from tests.unit.config.support import ANALYST, row, valid_bootstrap
from trader.config import ConfigError, build_settings, default_registry
from trader.config.errors import IssueKind
from trader.config.ollama_settings import OLLAMA_KEYS, SettingsLocalLimits
from trader.config.registry import DefaultKind
from trader.config.vocab import KeyClass


def test_local_values_are_human_configuration_and_all_five_stay_unset() -> None:
    settings = build_settings(valid_bootstrap())
    assert {key.name for key in OLLAMA_KEYS} == {
        "provider.ollama.num_thread",
        "provider.ollama.num_ctx",
        "provider.ollama.num_predict",
        "provider.ollama.timeout_s",
        "provider.ollama.max_response_bytes",
    }
    for key, value in zip(OLLAMA_KEYS, (2, 4096, 256, 60, 65536), strict=True):
        assert key.cls is KeyClass.H
        assert key.default.kind is DefaultKind.OPTIONAL_UNSET
        assert settings.get_optional(key) is None
        with pytest.raises(ConfigError) as refused_actor:
            build_settings(valid_bootstrap(), [row(key, str(value), actor=ANALYST)])
        assert {issue.kind for issue in refused_actor.value.issues} == {IssueKind.CLASS_VIOLATION}
    with pytest.raises(ConfigError):
        SettingsLocalLimits.from_settings(settings)


@pytest.mark.parametrize("missing", range(5))
def test_each_missing_setting_refuses_the_compiler_without_filling_it(missing: int) -> None:
    values = (2, 4096, 256, 60, 65536)
    settings = build_settings(
        valid_bootstrap(),
        [
            row(key, str(value))
            for index, (key, value) in enumerate(zip(OLLAMA_KEYS, values, strict=True))
            if index != missing
        ],
    )
    with pytest.raises(ConfigError):
        SettingsLocalLimits.from_settings(settings)


def test_validated_rows_compile_only_five_fixed_value_flags() -> None:
    settings = build_settings(
        valid_bootstrap(),
        [
            row(key, str(value))
            for key, value in zip(OLLAMA_KEYS, (2, 4096, 256, 60, 65536), strict=True)
        ],
    )
    limits = SettingsLocalLimits.from_settings(settings)
    assert astuple(limits) == (2, 4096, 256, 60, 65536)
    assert limits.runner_arguments() == (
        "--local-num-thread",
        "2",
        "--local-num-ctx",
        "4096",
        "--local-num-predict",
        "256",
        "--local-timeout-s",
        "60",
        "--local-max-response-bytes",
        "65536",
    )


def test_policy_fields_projects_exactly_five_values_without_other_settings() -> None:
    settings = build_settings(
        valid_bootstrap(),
        [
            row(key, str(value))
            for key, value in zip(OLLAMA_KEYS, (3, 8192, 512, 120, 131072), strict=True)
        ],
    )
    limits = SettingsLocalLimits.from_settings(settings)
    expected = {
        "num_thread": 3,
        "num_ctx": 8192,
        "num_predict": 512,
        "timeout_s": 120,
        "max_response_bytes": 131072,
    }
    projected = limits.policy_fields()
    assert projected == expected
    projected["extra"] = 1
    projected["num_thread"] = 16
    assert limits.policy_fields() == expected


@pytest.mark.parametrize(
    ("index", "low", "high"),
    [(0, 1, 16), (1, 1, 131_072), (2, 1, 32_768), (3, 60, 900), (4, 1, 4_194_304)],
)
def test_registry_and_compiler_keep_existing_strict_engineering_bounds(
    index: int, low: int, high: int
) -> None:
    registry = default_registry()
    key = OLLAMA_KEYS[index]
    for bound in (low, high):
        assert registry.parse_value(key, str(bound)) == bound
    for refused in (str(low - 1), str(high + 1), "true", '"1"', "1.0", "null"):
        with pytest.raises(ConfigError):
            registry.parse_value(key, refused)
    for refused_value in (low - 1, high + 1, True):
        values = [2, 4096, 256, 60, 65536]
        values[index] = refused_value
        with pytest.raises(ValueError, match=r"^LOCAL_LIMITS_SETTINGS$") as refused_settings:
            SettingsLocalLimits(*values)
        assert refused_settings.value.args == ("LOCAL_LIMITS_SETTINGS",)
