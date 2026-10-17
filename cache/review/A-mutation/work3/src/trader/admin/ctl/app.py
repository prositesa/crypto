"""The dispatcher of the Phase 2 command line: the ``key``, ``secret`` and ``exchange`` groups.

Owner document: SECURITY.md SC-D03 (the verbs of ``ctl secret``), ARCHITECTURE.md AR-P-02 and
    AR-R-01, trader.admin.vault.commands (the ``key`` and ``secret`` handlers),
    trader.admin.ctl.exchange (the ``exchange`` handlers).
Filled in: Phase 2 (AR-P-02). Phase 5 (AR-P-05) puts AdminApi between the satellite ``ctl`` and
    these handlers.

``run`` is the whole command line as a function: it takes the finished context (Vault, clock,
console, masked output streams), the ``ExchangeWiring`` and the words after the program name, and
returns the exit code. It builds nothing itself, so a test can hand it fakes. The composition root
that builds the real Vault, transport and adapter is ``trader.admin.ctl.entry``.
"""

from collections.abc import Sequence
from typing import Final

from trader.admin.ctl import exchange
from trader.admin.ctl.exit_codes import EXIT_USAGE
from trader.admin.ctl.wiring import ExchangeWiring
from trader.admin.vault.commands import (
    COMMAND_WORDS,
    CommandContext,
    command_registry,
    run_command,
)

PROGRAM: Final = "python -m trader.admin.ctl"
COMMAND_COLUMN: Final = 28
SECRETS_NOTE: Final = "Secrets are typed at a hidden prompt; they are never accepted as arguments."
EXIT_NOTE: Final = (
    "exit codes: 0 all checks passed, 1 a check failed, 2 usage, 3 not verified (UNKNOWN), "
    "4 could not run"
)


def usage_lines() -> tuple[str, ...]:
    """All commands, one line each, then the notes that apply to every command."""
    lines = [f"usage: {PROGRAM} <group> <command> [arguments]", "commands:"]
    lines.extend(
        f"  {command.group} {command.name} {command.arguments}".rstrip().ljust(COMMAND_COLUMN)
        + command.summary
        for command in command_registry().values()
    )
    lines.extend(exchange.usage_lines())
    lines.extend((SECRETS_NOTE, EXIT_NOTE))
    return tuple(lines)


def run(ctx: CommandContext, wiring: ExchangeWiring, argv: Sequence[str]) -> int:
    """Run one command line and return its exit code.

    ``argv`` are the words after the program name. Nothing typed is echoed back on a usage error.
    """
    if argv and argv[0] == exchange.GROUP:
        return exchange.run_exchange(ctx, wiring, argv[1:])
    if len(argv) >= COMMAND_WORDS and (argv[0], argv[1]) in command_registry():
        return run_command(ctx, argv)
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE
