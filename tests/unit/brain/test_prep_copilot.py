"""Check the leased home and both Copilot update switches from the B13 install recipe."""

from pathlib import PurePosixPath

import pytest

from trader_harness.providers.copilot.prep import call_refusal

_HOME = PurePosixPath("/accounts/primary/home")
_ENV = {
    "HOME": "/accounts/primary/home",
    "COPILOT_HOME": "/accounts/primary/home/.copilot",
    "COPILOT_AUTO_UPDATE": "false",
}


def test_accepts_leased_account_with_both_updates_off() -> None:
    settings = {"autoUpdate": False, "theme": "dark"}
    assert call_refusal(_HOME, settings, env=_ENV) is None


def test_native_hook_setting_must_disable_all_hooks() -> None:
    # The pinned 1.0.95 native schema accepts this explicit boolean setting.
    settings = {"autoUpdate": False, "disableAllHooks": False}
    assert call_refusal(_HOME, settings, env=_ENV) == "hooks_not_disabled"


@pytest.mark.parametrize("name", ["HOME", "COPILOT_HOME"])
def test_each_rendered_home_is_required(name: str) -> None:
    env = _ENV.copy()
    del env[name]
    assert call_refusal(_HOME, {"autoUpdate": False}, env=env) == "environment_home"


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
    assert call_refusal(_HOME, {"autoUpdate": False}, env=env) == "environment_home"


def test_consistent_environment_for_another_account_still_refuses() -> None:
    leased_home = PurePosixPath("/accounts/secondary/home")
    assert call_refusal(leased_home, {"autoUpdate": False}, env=_ENV) == "environment_home"


def test_relative_home_refuses_even_if_environment_matches() -> None:
    env = {
        **_ENV,
        "HOME": "accounts/primary/home",
        "COPILOT_HOME": "accounts/primary/home/.copilot",
    }
    assert call_refusal(PurePosixPath(env["HOME"]), {"autoUpdate": False}, env=env) == (
        "environment_home"
    )


@pytest.mark.parametrize(
    "settings",
    [{}, {"autoUpdate": None}, {"autoUpdate": True}, {"autoUpdate": 0}, {"autoUpdate": "false"}],
)
def test_persistent_auto_update_must_be_boolean_false(settings: dict[str, object]) -> None:
    assert call_refusal(_HOME, settings, env=_ENV) == "auto_update_not_disabled"


@pytest.mark.parametrize("value", [None, "true", "0", "False"])
def test_env_auto_update_must_be_literal_false(value: str | None) -> None:
    env = _ENV.copy()
    if value is None:
        del env["COPILOT_AUTO_UPDATE"]
    else:
        env["COPILOT_AUTO_UPDATE"] = value
    assert call_refusal(_HOME, {"autoUpdate": False}, env=env) == "auto_update_not_disabled"
