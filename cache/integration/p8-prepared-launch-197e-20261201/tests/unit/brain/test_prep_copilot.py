"""Check the leased home, update switches and required native hook-disable setting."""

from pathlib import PurePosixPath

import pytest

from trader_harness.providers.copilot.prep import REQUIRED_SETTINGS, call_refusal

_HOME = PurePosixPath("/accounts/primary/home")
_ENV = {
    "HOME": "/accounts/primary/home",
    "COPILOT_HOME": "/accounts/primary/home/.copilot",
    "COPILOT_AUTO_UPDATE": "false",
}

_SETTINGS: dict[str, object] = {"autoUpdate": False, "disableAllHooks": True}


def test_initializer_policy_contains_only_the_required_settings() -> None:
    assert dict(REQUIRED_SETTINGS) == {"autoUpdate": False, "disableAllHooks": True}


def test_accepts_leased_account_with_both_updates_off() -> None:
    settings = {**_SETTINGS, "theme": "dark"}
    assert call_refusal(_HOME, settings, env=_ENV) is None


def test_native_hook_setting_must_disable_all_hooks() -> None:
    # The pinned 1.0.95 native schema accepts this explicit boolean setting.
    settings = {"autoUpdate": False, "disableAllHooks": False}
    assert call_refusal(_HOME, settings, env=_ENV) == "hooks_not_disabled"


@pytest.mark.parametrize("name", ["HOME", "COPILOT_HOME"])
def test_each_rendered_home_is_required(name: str) -> None:
    env = _ENV.copy()
    del env[name]
    assert call_refusal(_HOME, _SETTINGS, env=env) == "environment_home"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("HOME", "/accounts/secondary/home"),
        ("COPILOT_HOME", "/accounts/secondary/home/.copilot"),
        ("COPILOT_HOME", "/accounts/primary/home"),
    ],
)
def test_cross_account_and_wrong_subdirectory_refuse(name: str, value: str) -> None:
    env = {**_ENV, name: value}
    assert call_refusal(_HOME, _SETTINGS, env=env) == "environment_home"


def test_consistent_environment_for_another_account_still_refuses() -> None:
    leased_home = PurePosixPath("/accounts/secondary/home")
    assert call_refusal(leased_home, _SETTINGS, env=_ENV) == "environment_home"


def test_relative_home_refuses_even_if_environment_matches() -> None:
    env = {
        **_ENV,
        "HOME": "accounts/primary/home",
        "COPILOT_HOME": "accounts/primary/home/.copilot",
    }
    assert call_refusal(PurePosixPath(env["HOME"]), _SETTINGS, env=env) == "environment_home"


@pytest.mark.parametrize(
    "settings",
    [{}, {"autoUpdate": None}, {"autoUpdate": True}, {"autoUpdate": 0}, {"autoUpdate": "false"}],
)
def test_persistent_auto_update_must_be_boolean_false(settings: dict[str, object]) -> None:
    healthy_hook_settings = {"disableAllHooks": True, **settings}
    assert call_refusal(_HOME, healthy_hook_settings, env=_ENV) == "auto_update_not_disabled"


@pytest.mark.parametrize("value", [None, "true", "0", "False"])
def test_env_auto_update_must_be_literal_false(value: str | None) -> None:
    env = _ENV.copy()
    if value is None:
        del env["COPILOT_AUTO_UPDATE"]
    else:
        env["COPILOT_AUTO_UPDATE"] = value
    assert call_refusal(_HOME, _SETTINGS, env=env) == "auto_update_not_disabled"


def test_missing_hook_setting_is_not_assumed_disabled() -> None:
    assert call_refusal(_HOME, {"autoUpdate": False}, env=_ENV) == "hooks_not_disabled"


@pytest.mark.parametrize("value", [None, 0, 1, "true", [], {}])
def test_hook_setting_requires_literal_true(value: object) -> None:
    # The original measured baseline separately covers the native boolean false.
    settings = {**_SETTINGS, "disableAllHooks": value}
    assert call_refusal(_HOME, settings, env=_ENV) == "hooks_not_disabled"


def test_home_refusal_precedes_update_and_hook_refusals() -> None:
    env = {**_ENV, "HOME": "/accounts/secondary/home", "COPILOT_AUTO_UPDATE": "true"}
    settings = {"autoUpdate": True, "disableAllHooks": False}
    assert call_refusal(_HOME, settings, env=env) == "environment_home"


def test_update_refusal_precedes_hook_refusal() -> None:
    settings = {"autoUpdate": True, "disableAllHooks": False}
    assert call_refusal(_HOME, settings, env=_ENV) == "auto_update_not_disabled"
