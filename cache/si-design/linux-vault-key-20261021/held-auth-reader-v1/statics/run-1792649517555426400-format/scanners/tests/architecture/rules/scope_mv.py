"""The scope table of the multi-venue build (.cache/mv-design/PLAN.md, task MV0).

The multi-venue plan builds the Bybit and OKX adapters beside the Binance one (the user's decision
of 2026-10-16, docs/spec/readme-answers.md row "All three exchanges built now"). It uses the
mechanism of tests/architecture/rules/scope.py once more: ``MV_PACKAGES`` names the two packages
that may hold code from now on, and ``MV_GRANTS`` names, one by one, the scope findings that a task
of the plan owns. The table starts EMPTY: task MV0 creates both packages with their docstring only,
and no task may add a row it does not name (plan section 5.1, law 9). Every grant names an existing
file, the rule and the exact finding text, and its ``document`` field cites ".cache/mv-design"
(tests/architecture/test_tripwires.py).

``PINNED_MV_RESTRICTED`` is the exact list, as (path, rule, detail), of the rows of a restricted
rule (SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM) that the plan grants, in the
order of ``MV_GRANTS``. It is empty: the venue write paths, the private streams and the sealed
intake come with the tasks that own them (MV17 to MV23), each with its own exact rows.
"""

from tests.architecture.rules.scope import Grant

MV_PLAN = ".cache/mv-design/PLAN.md"
"""The owner document every grant of this table cites."""

MV_PACKAGES = frozenset({"trader.adapters.bybit", "trader.adapters.okx"})
"""The packages whose docstring names the multi-venue plan and that may therefore hold code."""

MV_GRANTS: tuple[Grant, ...] = ()
"""The scope findings the multi-venue tasks own, one exact row each. Empty after task MV0."""

PINNED_MV_RESTRICTED: tuple[tuple[str, str, str], ...] = ()
"""The restricted-rule rows of ``MV_GRANTS``, as (path, rule, detail). Empty after task MV0."""
