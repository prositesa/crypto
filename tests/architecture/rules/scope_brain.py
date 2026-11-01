"""The scope table of the early brain (.cache/brain-design/PLAN.md, tasks B6, B7 and B13).

The early brain connects the official AI provider CLIs under the user's amendment of M§4 and
M§80 (docs/spec/RULES-PRECEDENCE.md, 2026-10-15). It uses the mechanism of
tests/architecture/rules/scope.py once more: ``EARLY_BRAIN_PACKAGES`` names the packages whose
docstring names the brain plan and that may therefore hold code, and ``EARLY_BRAIN_GRANTS``
names, one by one, the scope findings that a brain task owns.

The plan fixes the table's contents (task B6, "Scope and contracts"): B6 adds
``trader_harness.supervisor`` and the Claude and Gemini provider packages, and tasks B13/B14 add
one row per provider. This module is created by task B13's Codex slice with the ChatGPT provider
package. The AMENDMENT 6/B6 attestd link owns two SCOPE-NET rows below; B6 brain.sock owns
two separate named rows:
each fixed AF_UNIX endpoint checks the kernel peer identity before sending text. The spawner
remains held; no SCOPE-PROC row or restricted grant is added. No task may add a row it does not
name. B7 opens only the Core brain subpackage for its journal; all socket ownership stays
in the service. Current STATUS adds only its exact named local socket operations below.
"""

from tests.architecture.rules.scope import Grant

BRAIN_PLAN = ".cache/brain-design/PLAN.md"
"""The owner document every grant of this table cites."""

EARLY_BRAIN_PACKAGES = frozenset(
    {
        "trader.agent.brain",
        "trader_harness.providers.chatgpt",
        "trader_harness.providers.claude",
        "trader_harness.providers.gemini",
        "trader_harness.providers.grok",
        "trader_harness.supervisor",
    }
)
"""The packages whose docstring names the brain plan and that may therefore hold code (the plan,
task B6 opens supervisor, B7 opens only trader.agent.brain; B13 owns the provider rows)."""

EARLY_BRAIN_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_harness/supervisor/attest_client.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6; SI6A 4.7",
        "Authenticate the fixed local attestd socket with actual kernel SO_PEERCRED.",
    ),
    Grant(
        "src/trader_harness/supervisor/attest_client.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        BRAIN_PLAN + " AMENDMENT 6; B6; SI6A 4.7",
        "Connect only to /run/brain/attestd.sock; verify uid1120 before request bytes.",
    ),
    Grant(
        "src/trader_harness/supervisor/link.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " 5.3; B6 startup",
        "Authenticate the fixed core socket with actual kernel SO_PEERCRED uid1001.",
    ),
    Grant(
        "src/trader_harness/supervisor/link.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        BRAIN_PLAN + " 5.3; B6 startup",
        "Connect only to /run/trader-brain/brain.sock; verify peer before HELLO bytes.",
    ),
    Grant(
        "src/trader_harness/supervisor/control_worker.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 sign-in relay",
        "R7 start/code/cancel to fixed attestd; actual uid1120 checked before bytes.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_rpc.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS",
        "Authenticate supplied local AF_UNIX listener as Core1001 and peer1120 before bytes.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_rpc.py",
        "SCOPE-NET",
        "calls sock_accept",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS",
        "Accept only the owned local STATUS listener; native peer is checked before any request.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_rpc.py",
        "SCOPE-NET",
        "calls sock_sendall",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS",
        "Return bounded STATUS facts after actual pending-owner and kernel-peer revalidation.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_framing.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS",
        "Read bounded native local frames with ancillary rejection and genuine EOF.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_listener.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 current STATUS",
        "Create only the fixed protected context STATUS socket as Core:brainrun mode0660.",
    ),
)
"""Exact local attestd/core-link/sign-in/current-STATUS rows; no process or restricted grants."""

PINNED_BRAIN_RESTRICTED: tuple[tuple[str, str, str], ...] = ()
"""The restricted-rule rows of ``EARLY_BRAIN_GRANTS``, as (path, rule, detail). Empty until B6."""
