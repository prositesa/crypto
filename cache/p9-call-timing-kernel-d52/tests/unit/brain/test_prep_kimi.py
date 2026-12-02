"""Exercise the Kimi B14 guard using the public tool policy in the install recipe."""

import tomllib
from collections.abc import Mapping
from pathlib import PurePosixPath

import pytest

from trader_harness.providers.kimi.prep import call_refusal

_TOOLS = (
    "Bash",
    "Write",
    "Edit",
    "Read",
    "Grep",
    "Glob",
    "ReadMediaFile",
    "WebSearch",
    "FetchURL",
    "Agent",
    "AgentSwarm",
    "Skill",
    "CronCreate",
    "CronDelete",
    "TaskStop",
)
_HOME = PurePosixPath("/accounts/primary/home")
_EMPTY_PLUGINS: dict[str, object] = {"version": 1, "plugins": []}
_ENV = {
    "HOME": str(_HOME),
    "KIMI_CODE_NO_AUTO_UPDATE": "1",
    "KIMI_DISABLE_TELEMETRY": "1",
}


def _deny_rules() -> list[dict[str, str]]:
    return [{"decision": "deny", "pattern": name} for name in _TOOLS]


def _settings(rules: object) -> dict[str, object]:
    return {"telemetry": False, "permission": {"rules": rules}}


def test_installer_policy_is_accepted() -> None:
    policy = "telemetry = false\n" + "".join(
        f'[[permission.rules]]\ndecision = "deny"\npattern = "{name}"\n'
        'reason = "trader: no tools"\n'
        for name in _TOOLS
    )
    assert (
        call_refusal(tomllib.loads(policy), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV)
        is None
    )


@pytest.mark.parametrize("missing", _TOOLS)
def test_every_individual_tool_must_be_denied(missing: str) -> None:
    # Keep the same rule count. A duplicate does not cover a missing tool.
    rules = [rule for rule in _deny_rules() if rule["pattern"] != missing]
    rules.append(rules[0])
    assert (
        call_refusal(_settings(rules), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV)
        == "tool_permissions"
    )


@pytest.mark.parametrize(
    "conflict",
    [
        {"decision": "allow", "pattern": "Bash"},
        {"decision": "ask", "pattern": "*"},
        {"decision": "deny", "pattern": "Read", "condition": "partial"},
        {"decision": "deny", "pattern": []},
        {"decision": "deny", "pattern": "Read", "reason": 0},
        "unrecognized",
    ],
)
def test_conflicting_or_unrecognized_rules_refuse(conflict: object) -> None:
    assert (
        call_refusal(
            _settings([*_deny_rules(), conflict]), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV
        )
        == "tool_permissions"
    )


def test_additional_unconditional_denials_preserve_policy() -> None:
    rules = [{"decision": "deny", "pattern": "Extra"}, *reversed(_deny_rules())]
    assert call_refusal(_settings(rules), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV) is None


@pytest.mark.parametrize("table", [None, [], {}, {"rules": {}}, {"rules": [], "override": True}])
def test_invalid_permission_table_refuses(table: object) -> None:
    assert (
        call_refusal(
            {"telemetry": False, "permission": table},
            home=_HOME,
            plugin_store=_EMPTY_PLUGINS,
            env=_ENV,
        )
        == "tool_permissions"
    )


@pytest.mark.parametrize("value", [None, 0, True, "false"])
def test_config_must_explicitly_disable_telemetry(value: object) -> None:
    assert call_refusal(
        {**_settings(_deny_rules()), "telemetry": value},
        home=_HOME,
        plugin_store=_EMPTY_PLUGINS,
        env=_ENV,
    ) == ("telemetry_not_disabled")


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("KIMI_CODE_NO_AUTO_UPDATE", "auto_update_not_disabled"),
        ("KIMI_DISABLE_TELEMETRY", "telemetry_not_disabled"),
    ],
)
@pytest.mark.parametrize("value", [None, "0"])
def test_required_child_env(name: str, reason: str, value: str | None) -> None:
    env = _ENV.copy()
    if value is None:
        del env[name]
    else:
        env[name] = value
    assert (
        call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=env)
        == reason
    )


def test_configured_hook_refuses_despite_all_tool_denials() -> None:
    # Pinned Kimi2.1.1 HookDefSchema accepts this event/command pair
    # (sole member kimi, offset130679224; event list offset130678496).
    # ExternalHooksRunnerService runs hooks independently of the denied tools.
    settings = _settings(_deny_rules())
    settings["hooks"] = [{"event": "UserPromptSubmit", "command": "printf hook-output"}]
    assert (
        call_refusal(settings, home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV)
        == "hooks_not_disabled"
    )


def _disabled_plugin() -> dict[str, object]:
    # Pinned PluginManager.persist fields, sole member offset130725291.
    return {
        "id": "fixture",
        "root": "/owned/plugin",
        "source": "local-path",
        "enabled": False,
        "installedAt": "2026-12-01T00:00:00.000Z",
        "updatedAt": "2026-12-01T00:00:00.000Z",
        "originalSource": "/owned/plugin",
    }


@pytest.mark.parametrize("override", [None, "/accounts/primary/home/.kimi-code"])
def test_default_provider_home_is_bound_to_leased_home(override: str | None) -> None:
    env = _ENV.copy()
    if override is not None:
        env["KIMI_CODE_HOME"] = override
    assert (
        call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=env)
        is None
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("HOME", None),
        ("HOME", "/accounts/other/home"),
        ("KIMI_CODE_HOME", ""),
        ("KIMI_CODE_HOME", "/accounts/other/home/.kimi-code"),
        ("KIMI_CODE_HOME", "/accounts/primary/home"),
        ("KIMI_CODE_HOME", "/accounts/primary/home/.kimi-code/nested"),
    ],
)
def test_home_override_cannot_redirect_policy_sources(name: str, value: str | None) -> None:
    env = _ENV.copy()
    if value is None:
        del env[name]
    else:
        env[name] = value
    assert (
        call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=env)
        == "environment_home"
    )


def test_consistent_foreign_environment_does_not_change_the_leased_home() -> None:
    env = {
        **_ENV,
        "HOME": "/accounts/other/home",
        "KIMI_CODE_HOME": "/accounts/other/home/.kimi-code",
    }
    assert (
        call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=_EMPTY_PLUGINS, env=env)
        == "environment_home"
    )


def test_relative_home_refuses_even_when_environment_matches() -> None:
    home = PurePosixPath("relative/home")
    assert (
        call_refusal(
            _settings(_deny_rules()),
            home=home,
            plugin_store=_EMPTY_PLUGINS,
            env={**_ENV, "HOME": str(home)},
        )
        == "environment_home"
    )


def test_explicit_empty_hook_array_is_accepted() -> None:
    settings = {**_settings(_deny_rules()), "hooks": []}
    assert call_refusal(settings, home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV) is None


@pytest.mark.parametrize("hooks", [None, {}, False, 0, "", (), ["unknown-hook"]])
def test_unknown_hook_settings_never_prove_no_hooks(hooks: object) -> None:
    settings = {**_settings(_deny_rules()), "hooks": hooks}
    assert (
        call_refusal(settings, home=_HOME, plugin_store=_EMPTY_PLUGINS, env=_ENV)
        == "hooks_not_disabled"
    )


@pytest.mark.parametrize("store", [None, {}, {"plugins": None}, {"plugins": {}}, {"plugins": ""}])
def test_unknown_store_never_becomes_the_vendor_empty_store(
    store: Mapping[str, object] | None,
) -> None:
    assert (
        call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=store, env=_ENV)
        == "plugins_not_disabled"
    )


@pytest.mark.parametrize(
    "entry",
    [
        None,
        [],
        False,
        {},
        {"enabled": True},
        {"enabled": None},
        {"enabled": 0},
        {"enabled": "false"},
    ],
)
def test_each_plugin_requires_literal_disabled_evidence(entry: object) -> None:
    store = {"version": 1, "plugins": [_disabled_plugin(), entry]}
    assert (
        call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=store, env=_ENV)
        == "plugins_not_disabled"
    )


def test_disabled_plugin_store_preserves_unused_metadata() -> None:
    # An enabled plugin may add hooks independently of config.hooks. Literal false
    # is sufficient here; plugin paths/manifests are never read by this pure check.
    store = {
        "version": 1,
        "plugins": [_disabled_plugin()],
        "user_metadata": {"preserved": True},
    }
    assert call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=store, env=_ENV) is None


@pytest.mark.parametrize("version", [None, 0, 2, "future", {}])
def test_unused_store_version_is_not_an_admission_gate(version: object) -> None:
    store = {"version": version, "plugins": [_disabled_plugin()]}
    assert call_refusal(_settings(_deny_rules()), home=_HOME, plugin_store=store, env=_ENV) is None
