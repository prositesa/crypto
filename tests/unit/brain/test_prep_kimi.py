"""Exercise the Kimi B14 guard using the public tool policy in the install recipe."""

import tomllib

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
_ENV = {"KIMI_CODE_NO_AUTO_UPDATE": "1", "KIMI_DISABLE_TELEMETRY": "1"}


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
    assert call_refusal(tomllib.loads(policy), env=_ENV) is None


@pytest.mark.parametrize("missing", _TOOLS)
def test_every_individual_tool_must_be_denied(missing: str) -> None:
    # Keep the same rule count. A duplicate does not cover a missing tool.
    rules = [rule for rule in _deny_rules() if rule["pattern"] != missing]
    rules.append(rules[0])
    assert call_refusal(_settings(rules), env=_ENV) == "tool_permissions"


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
    assert call_refusal(_settings([*_deny_rules(), conflict]), env=_ENV) == "tool_permissions"


def test_additional_unconditional_denials_preserve_policy() -> None:
    rules = [{"decision": "deny", "pattern": "Extra"}, *reversed(_deny_rules())]
    assert call_refusal(_settings(rules), env=_ENV) is None


@pytest.mark.parametrize("table", [None, [], {}, {"rules": {}}, {"rules": [], "override": True}])
def test_invalid_permission_table_refuses(table: object) -> None:
    assert call_refusal({"telemetry": False, "permission": table}, env=_ENV) == "tool_permissions"


@pytest.mark.parametrize("value", [None, 0, True, "false"])
def test_config_must_explicitly_disable_telemetry(value: object) -> None:
    assert call_refusal({**_settings(_deny_rules()), "telemetry": value}, env=_ENV) == (
        "telemetry_not_disabled"
    )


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
    assert call_refusal(_settings(_deny_rules()), env=env) == reason


def test_configured_hook_refuses_despite_all_tool_denials() -> None:
    # Pinned Kimi2.1.1 HookDefSchema accepts this event/command pair
    # (sole member kimi, offset130679224; event list offset130678496).
    # ExternalHooksRunnerService runs hooks independently of the denied tools.
    settings = _settings(_deny_rules())
    settings["hooks"] = [{"event": "UserPromptSubmit", "command": "printf hook-output"}]
    assert call_refusal(settings, env=_ENV) == "hooks_not_disabled"
