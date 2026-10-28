"""The scope table of the safe box (.cache/si-design/PLAN.md, task SI0).

The SAFE BOX plan creates the package ``trader_safebox`` (the signing layer and the ceiling guard,
readme-answers rows "What 'isolated' means for the bot's own code" and "SAFE BOX"). It uses the
mechanism of tests/architecture/rules/scope.py once more: ``SB_PACKAGES`` names the package that may
hold code from now on, and ``SB_GRANTS`` names, one by one, the scope findings that a task of the
plan owns. The table starts EMPTY: task SI0 delivers types and codecs only (no signing, vault,
guard or I/O), so no SCOPE-NET, URL, CRED, PROC, TRADE, LATER or STREAM finding is granted. Every
later row names an existing file, the rule and the exact finding text, and its ``document`` field
cites ".cache/si-design" (tests/architecture/test_tripwires.py).

``PINNED_SB_RESTRICTED`` is the exact list, as (path, rule, detail), of the rows of a restricted
rule (SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER, SCOPE-STREAM) that the plan grants, in the
order of ``SB_GRANTS``. It is empty after task SI0.
"""

from tests.architecture.rules.scope import Grant

SB_PLAN = ".cache/si-design/PLAN.md"
"""The owner document every grant of this table cites."""

SB_PACKAGES = frozenset({"trader_safebox"})
"""The package whose docstring names the SAFE BOX plan and that may therefore hold code."""

SB_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_safebox/attestd/server.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A",
        "Read AF_UNIX SO_PEERCRED from the kernel; never a caller-supplied peer identity.",
    ),
    Grant(
        "src/trader_safebox/attestd/server.py",
        "SCOPE-NET",
        "calls start_unix_server",
        SB_PLAN + " 4.7; SI6A",
        "Serve only the explicitly supplied bound AF_UNIX listener inside the safe box.",
    ),
    Grant(
        "src/trader_safebox/attestd/tool_watch.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; brain-design AMD6/B13 tool observation",
        "Check and close only the borrowed connected IMAGE AF_UNIX control on refusal.",
    ),
    Grant(
        "src/trader_safebox/attestd/call_fault_execution.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A; brain-design AMD6/B13 negative tool fault",
        "Validate only the transferred session's existing IMAGE AF_UNIX control socket.",
    ),
)
"""The scope findings the SAFE BOX tasks own, one exact row each. SI6A local transport."""

PINNED_SB_RESTRICTED: tuple[tuple[str, str, str], ...] = ()
"""The restricted-rule rows of ``SB_GRANTS``, as (path, rule, detail). Empty after task SI0."""
