"""Check the Kimi Code 2.1.1 permission table and environment before a call.

The account owner supplies the leased HOME, its parsed ``.kimi-code/config.toml``
and ``.kimi-code/plugins/installed.json``, and the rendered child environment.
Only an observed ENOENT may supply the vendor empty store; failed or unknown
reads stay unavailable. This pure check reads no account file and grants no
execution admission. The approved ``.cache/ai-tools/plan.txt`` recipe denies
fifteen built-in tools; configured and enabled-plugin hooks run independently.
"""

from collections.abc import Mapping
from pathlib import PurePath
from typing import Final

_REQUIRED_DENIALS: Final = frozenset(
    {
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
    }
)


def _denied_tool(rule: object) -> str | None:
    # An extra condition on a deny rule can narrow the operations it covers.
    if not isinstance(rule, dict) or rule.keys() - {"decision", "pattern", "reason"}:
        return None
    pattern = rule.get("pattern")
    if rule.get("decision") != "deny" or not isinstance(pattern, str) or not pattern:
        return None
    if "reason" in rule and not isinstance(rule["reason"], str):
        return None
    return pattern


def _account_refusal(
    home: PurePath,
    settings: Mapping[str, object],
    plugin_store: Mapping[str, object] | None,
    env: Mapping[str, str],
) -> str | None:
    provider_home = str(home / ".kimi-code")
    if (
        not home.is_absolute()
        or env.get("HOME") != str(home)
        or env.get("KIMI_CODE_HOME", provider_home) != provider_home
    ):
        return "environment_home"
    hooks = settings.get("hooks", [])
    if not isinstance(hooks, list) or hooks:
        return "hooks_not_disabled"
    if not isinstance(plugin_store, Mapping):
        return "plugins_not_disabled"
    plugins = plugin_store.get("plugins")
    if not isinstance(plugins, list) or any(
        not isinstance(plugin, Mapping) or plugin.get("enabled") is not False for plugin in plugins
    ):
        return "plugins_not_disabled"
    return None


def call_refusal(
    settings: Mapping[str, object],
    *,
    home: PurePath,
    plugin_store: Mapping[str, object] | None,
    env: Mapping[str, str],
) -> str | None:
    """Assess trusted parsed facts; disabled plugins are sufficient closed evidence.

    Store version and unused metadata do not affect the pinned loader. No supplied
    mapping proves that the future launch owner actually measured these facts.
    """
    if env.get("KIMI_CODE_NO_AUTO_UPDATE") != "1":
        return "auto_update_not_disabled"
    if env.get("KIMI_DISABLE_TELEMETRY") != "1" or settings.get("telemetry") is not False:
        return "telemetry_not_disabled"

    permissions = settings.get("permission")
    if (
        not isinstance(permissions, dict)
        or permissions.keys() != {"rules"}
        or not isinstance(permissions["rules"], list)
    ):
        return "tool_permissions"

    denied: set[str] = set()
    for rule in permissions["rules"]:
        pattern = _denied_tool(rule)
        if pattern is None:
            return "tool_permissions"
        denied.add(pattern)
    if not _REQUIRED_DENIALS.issubset(denied):
        return "tool_permissions"
    return _account_refusal(home, settings, plugin_store, env)
