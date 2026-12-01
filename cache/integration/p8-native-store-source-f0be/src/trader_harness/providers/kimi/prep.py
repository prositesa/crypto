"""Check the Kimi Code 2.1.1 permission table and environment before a call.

The account owner supplies the parsed settings from ``.kimi-code/config.toml``
and the rendered child environment. The approved installation recipe in
``.cache/ai-tools/plan.txt`` sets these fifteen built-in tools to deny because
headless Kimi makes its permission decisions automatically.
"""

from collections.abc import Mapping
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


def call_refusal(settings: Mapping[str, object], *, env: Mapping[str, str]) -> str | None:
    """Return a stable refusal code if the supplied pre-call policy is incomplete."""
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
    return None
