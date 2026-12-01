"""Assess the Copilot 1.0.95 account home and automatic-update switches.

The lease owner supplies the trusted account home, the rendered child environment,
and settings parsed from that account's ``.copilot/settings.json``. The approved
install recipe in ``.cache/ai-tools/plan.txt`` sets ``autoUpdate`` before first use.
"""

from collections.abc import Mapping
from pathlib import PurePath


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
    if env.get("COPILOT_AUTO_UPDATE") != "false" or settings.get("autoUpdate") is not False:
        return "auto_update_not_disabled"
    return None
