"""The scope table of the Kraken build (.cache/kr-design/PLAN.md, task KR0).

The Kraken plan adds Kraken Derivatives as the fourth venue beside Binance, Bybit and OKX (the
user's decision of 2026-10-16, docs/spec/readme-answers.md row "Kraken added as a fourth exchange,
the same as the others"). It uses the mechanism of tests/architecture/rules/scope.py once more:
``KR_PACKAGES`` names the package that may hold code from now on, and ``KR_GRANTS`` names, one by
one, the scope findings that a task of the plan owns. The table starts EMPTY: task KR0 creates the
package with its docstring only, and no task may add a row it does not name (plan section 5.1,
law 11). Every grant names an existing file, the rule and the exact finding text, and its
``document`` field cites ".cache/kr-design" (tests/architecture/test_tripwires.py).

``PINNED_KR_RESTRICTED`` is the exact list, as (path, rule, detail), of the rows of a restricted
rule (SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM) that the plan grants, in the
order of ``KR_GRANTS``. It is empty: the Kraken write paths, the private stream and the key reads
come with the tasks that own them (KR7, KR16, KR17 and KR19), each with its own exact rows. The
multi-venue table (scope_mv.py) is not touched by this plan.
"""

from tests.architecture.rules.scope import Grant

KR_PLAN = ".cache/kr-design/PLAN.md"
"""The owner document every grant of this table cites."""

KR_PACKAGES = frozenset({"trader.adapters.kraken"})
"""The package whose docstring names the Kraken plan and that may therefore hold code."""

KR_GRANTS: tuple[Grant, ...] = ()
"""The scope findings the Kraken tasks own, one exact row each. Empty after task KR0."""

PINNED_KR_RESTRICTED: tuple[tuple[str, str, str], ...] = ()
"""The restricted-rule rows of ``KR_GRANTS``, as (path, rule, detail). Empty after task KR0."""
