"""Assess Copilot 1.0.95 account settings, including its required hook-disable flag.

The lease owner supplies the trusted account home, the rendered child environment,
and settings parsed from that account's ``.copilot/settings.json``. The approved
install recipe disables automatic updates before first use. The pinned native schema
defines ``disableAllHooks`` as a boolean; our policy requires literal true. This pure flag
validation does not prove effective native hooks, managed-policy or MCP enforcement.
"""

from collections.abc import Mapping
from pathlib import PurePath
from types import MappingProxyType
from typing import Final

REQUIRED_SETTINGS: Final[Mapping[str, bool]] = MappingProxyType(
    {"autoUpdate": False, "disableAllHooks": True}
)
"""Policy settings shared with account initialization; not native enforcement proof."""


def call_refusal(
    home: PurePath, settings: Mapping[str, object], *, env: Mapping[str, str]
) -> str | None:
    """Compare the rendered environment and persistent settings to the leased home policy."""
    if (
        not home.is_absolute()
        or env.get("HOME") != str(home)
        or env.get("COPILOT_HOME") != str(home / ".copilot")
    ):
        return "environment_home"
    if (
        env.get("COPILOT_AUTO_UPDATE") != "false"
        or settings.get("autoUpdate") is not REQUIRED_SETTINGS["autoUpdate"]
    ):
        return "auto_update_not_disabled"
    if settings.get("disableAllHooks") is not REQUIRED_SETTINGS["disableAllHooks"]:
        return "hooks_not_disabled"
    return None
