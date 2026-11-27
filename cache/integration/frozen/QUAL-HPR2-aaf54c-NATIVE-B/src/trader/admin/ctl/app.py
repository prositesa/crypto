"""The dispatcher of the command line: the ``key``, ``secret``, ``exchange``, ``market``, ``risk``.

Owner document: SECURITY.md SC-D03 (the verbs of ``ctl secret``), ARCHITECTURE.md AR-P-02 and
    AR-R-01, trader.admin.vault.commands (the ``key`` and ``secret`` handlers),
    trader.admin.ctl.exchange (the ``exchange`` handlers), trader.admin.ctl.market (the ``market``
    handlers, Phase 3), trader.admin.ctl.risk (the ``risk`` handlers; the Phase 4 plan of
    2026-10-15, task R12: "no vault, signed read or write verb anywhere").
Filled in: Phase 2 (AR-P-02). Phase 3 (AR-P-03) adds the ``market`` group. Phase 4 (AR-P-04), task
    R12, adds the ``risk`` group. Phase 5 (AR-P-05) puts AdminApi between the satellite ``ctl`` and
    these handlers.

``run`` is the whole Vault and exchange command line as a function: it takes the finished context
(Vault, clock, console, masked output streams), the ``ExchangeWiring`` and the words after the
program name, and returns the exit code. It builds nothing itself, so a test can hand it fakes. The
``market`` group has its own entry, ``run_market``, with a context that has NO Vault (a clock and
two output streams): public market data needs no key, so the Vault is never built for it,
and ``run`` does not run it. The ``risk`` group has its own entry too, ``run_risk``: its context is
two output streams (``risk.RiskConsole``; no Vault, no key, no console) and its wiring hands in the
limit set and his ceilings (``risk.LimitsWiring``); it signs nothing and sends nothing. The
composition root that builds the real Vault, transport and adapter and the one that builds the
market data hub is ``trader.admin.ctl.entry``; the production route of the ``risk`` group is
``risk.main``, which does not import this module (it imports the Vault's commands).
"""

from collections.abc import Sequence
from typing import Final

from trader.admin.ctl import exchange, market, risk
from trader.admin.ctl.exit_codes import EXIT_USAGE
from trader.admin.ctl.market_wiring import MarketContext, MarketWiring
from trader.admin.ctl.risk import LimitsWiring, RiskConsole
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
    lines.extend(market.usage_lines())
    lines.extend(risk.usage_lines())
    lines.extend((SECRETS_NOTE, EXIT_NOTE))
    return tuple(lines)


def run(ctx: CommandContext, wiring: ExchangeWiring, argv: Sequence[str]) -> int:
    """Run one Vault or exchange command line and return its exit code.

    ``argv`` are the words after the program name. Nothing typed is echoed back on a usage error.
    The ``market`` and ``risk`` groups are not run here (they have no Vault: see ``run_market``
    and ``run_risk``); asking for them gets the usage.
    """
    if argv and argv[0] == exchange.GROUP:
        return exchange.run_exchange(ctx, wiring, argv[1:])
    if len(argv) >= COMMAND_WORDS and (argv[0], argv[1]) in command_registry():
        return run_command(ctx, argv)
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE


def run_market(ctx: MarketContext, wiring: MarketWiring, argv: Sequence[str]) -> int:
    """Run one ``market`` command line and return its exit code.

    ``argv`` are the words after the program name and must start with ``market``; anything else
    gets the usage. The context holds no Vault and the wiring is the market data wiring, so nothing
    of the Vault, the key or the ``exchange`` commands is reachable from here.
    """
    if argv and argv[0] == market.GROUP:
        return market.run_market(ctx, wiring, argv[1:])
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE


def run_risk(ctx: RiskConsole, wiring: LimitsWiring, argv: Sequence[str]) -> int:
    """Run one ``risk`` command line and return its exit code.

    ``argv`` are the words after the program name and must start with ``risk``; anything else gets
    the usage. The context holds two output streams only and the wiring hands in the limit set
    and his ceilings, so nothing of the Vault, the key, the exchange or a signed request is
    reachable from here.
    """
    if argv and argv[0] == risk.GROUP:
        return risk.run_risk(ctx, wiring, argv[1:])
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE
