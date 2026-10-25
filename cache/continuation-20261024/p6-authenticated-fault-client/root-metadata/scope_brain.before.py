"""The scope table of the early brain (.cache/brain-design/PLAN.md, tasks B6 and B13).

The early brain connects the official AI provider CLIs under the user's amendment of M§4 and
M§80 (docs/spec/RULES-PRECEDENCE.md, 2026-10-15). It uses the mechanism of
tests/architecture/rules/scope.py once more: ``EARLY_BRAIN_PACKAGES`` names the packages whose
docstring names the brain plan and that may therefore hold code, and ``EARLY_BRAIN_GRANTS``
names, one by one, the scope findings that a brain task owns.

The plan fixes the table's contents (task B6, "Scope and contracts"): B6 adds
``trader_harness.supervisor`` and the Claude and Gemini provider packages, and tasks B13/B14 add
one row per provider. This module is created by task B13's Codex slice with the ChatGPT provider
package, so the packages B6 owns are added when B6 lands. ``EARLY_BRAIN_GRANTS`` starts EMPTY:
the plan's three grant rows (the two SCOPE-NET rows of the link and the SCOPE-PROC row of the
spawner) arrive with task B6 itself, and ``PINNED_BRAIN_RESTRICTED`` then pins the SCOPE-PROC
row. No task may add a row it does not name.
"""

from tests.architecture.rules.scope import Grant

BRAIN_PLAN = ".cache/brain-design/PLAN.md"
"""The owner document every grant of this table cites."""

EARLY_BRAIN_PACKAGES = frozenset(
    {
        "trader_harness.providers.chatgpt",
        "trader_harness.providers.grok",
        "trader_harness.supervisor",
    }
)
"""The packages whose docstring names the brain plan and that may therefore hold code (the plan,
task B6: its typed core opens supervisor only; B13 owns the ChatGPT and Grok rows)."""

EARLY_BRAIN_GRANTS: tuple[Grant, ...] = ()
"""The scope findings the brain tasks own, one exact row each. Empty until task B6 lands."""

PINNED_BRAIN_RESTRICTED: tuple[tuple[str, str, str], ...] = ()
"""The restricted-rule rows of ``EARLY_BRAIN_GRANTS``, as (path, rule, detail). Empty until B6."""
