"""The scope table of the early brain (.cache/brain-design/PLAN.md, tasks B6, B7, B13 and B14).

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
remains held. B14 admits the loopback Ollama transport and its fixed generate method. Each task
adds only its named rows. B7 opens the Core brain subpackage for its journal; socket ownership stays
in the service. STATUS and distinct closed ACCOUNTOP messages use only the exact named
local native endpoints below; neither purpose supplies authority for the other.
"""

from tests.architecture.rules.scope import Grant

BRAIN_PLAN = ".cache/brain-design/PLAN.md"
"""The owner document every grant of this table cites."""

EARLY_BRAIN_PACKAGES = frozenset(
    {
        "trader.agent.brain",
        "trader_harness.providers.chatgpt",
        "trader_harness.providers.claude",
        "trader_harness.providers.copilot",
        "trader_harness.providers.gemini",
        "trader_harness.providers.grok",
        "trader_harness.providers.kimi",
        "trader_harness.providers.local",
        "trader_harness.supervisor",
    }
)
"""The packages whose docstring names the brain plan and that may therefore hold code (the plan,
task B6 opens supervisor, B7 opens trader.agent.brain, and B13/B14 add provider rows)."""

EARLY_BRAIN_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_harness/providers/local/ollama.py",
        "SCOPE-NET",
        "imports httpx2",
        BRAIN_PLAN + " B14; HTTP row 423",
        "Only fixed-loopback Ollama generate and tags requests, with redirects and proxies off.",
    ),
    Grant(
        "src/trader_harness/providers/local/ollama.py",
        "SCOPE-STREAM",
        "literal 'POST'",
        BRAIN_PLAN + " B14; HTTP row 423",
        "Only POST to the fixed 127.0.0.1:11434/api/generate endpoint.",
    ),
    Grant(
        "src/trader/sys/service/brain_account_operation.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6 B6/B7 native ACCOUNTOP caller custody",
        (
            "Read only kernel SO_PEERCRED on the supplied owned local AF_UNIX socket as "
            "native uid1120 before current/claim/cancel/complete or read-only metadata "
            "handling; no connection, destination, sender or effect permission."
        ),
    ),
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
        "src/trader_harness/supervisor/account_control.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        BRAIN_PLAN + " B6 official logout/REMOVE; AMENDMENT 6 B6/B7 attestd",
        (
            "Connect only to fixed attestd endpoint; verify native UID1120 before STATUS or "
            "distinct HUMAN ACCOUNTOP or read-only ACCOUNTOP_METADATA_LOOKUP bytes; "
            "metadata reports never grant effects or cleanup."
        ),
    ),
    Grant(
        "src/trader/sys/service/brain_status_rpc.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP",
        "Authenticate supplied local AF_UNIX listener as Core1001 and peer1120 before bytes.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_rpc.py",
        "SCOPE-NET",
        "calls sock_accept",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP",
        (
            "Accept only the owned Core context listener; peer1120 precedes closed STATUS or "
            "distinct ACCOUNTOP dispatch."
        ),
    ),
    Grant(
        "src/trader/sys/service/brain_status_rpc.py",
        "SCOPE-NET",
        "calls sock_sendall",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP",
        (
            "Return bounded STATUS facts, exact ACCOUNTOP ACK or separate "
            "ACCOUNTOP_METADATA_LOOKUP UNKNOWN-history ACK"
            "after native peer and purpose-owner checks; metadata COMMITTED is persistence "
            "only, never cleanup authority."
        ),
    ),
    Grant(
        "src/trader/sys/service/brain_status_framing.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP",
        "Read bounded native local frames with ancillary rejection and genuine EOF.",
    ),
    Grant(
        "src/trader/sys/service/brain_status_listener.py",
        "SCOPE-NET",
        "imports socket",
        BRAIN_PLAN + " AMENDMENT 6; B6/B7 STATUS and distinct HUMAN ACCOUNTOP",
        (
            "Create only the fixed protected context socket as Core:brainrun mode0660; STATUS "
            "and ACCOUNTOP retain separate authority checks."
        ),
    ),
)
"""Local attestd, core link, account, status and fixed-loopback Ollama scope rows."""

PINNED_BRAIN_RESTRICTED: tuple[tuple[str, str, str], ...] = (
    ("src/trader_harness/providers/local/ollama.py", "SCOPE-STREAM", "literal 'POST'"),
)
"""The restricted-rule rows of ``EARLY_BRAIN_GRANTS``, as (path, rule, detail)."""
