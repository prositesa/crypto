"""The dispatcher of the command line: the ``exchange``, ``market`` and ``risk`` groups.

Owner document: ARCHITECTURE.md AR-P-02 and AR-R-01, trader.admin.ctl.exchange (the ``exchange``
    handlers), trader.admin.ctl.market (the ``market`` handlers, Phase 3), trader.admin.ctl.risk
    (the ``risk`` handlers; the Phase 4 plan of 2026-10-15, task R12: "no vault, signed read or
    write verb anywhere").
Filled in: Phase 2 (AR-P-02). Phase 3 (AR-P-03) adds the ``market`` group. Phase 4 (AR-P-04), task
    R12, adds the ``risk`` group. Phase 5 (AR-P-05) puts AdminApi between the satellite ``ctl`` and
    these handlers. Phase 6 (P6R-08, SI9 single key custody) retires the ``key`` and ``secret``
    groups and the signed ``exchange status``: Core holds no key, vault or signing path, so every
    command here is keyless.

``run`` is the ``exchange`` command line as a function: it takes the finished keyless context (a
clock and two masked output streams, ``exchange.ExchangeContext``), the ``ExchangeWiring`` and the
words after the program name, and returns the exit code. It builds nothing itself, so a test can
hand it fakes. The ``market`` group has its own entry, ``run_market``, with its own context (a
clock and two output streams, ``MarketContext``) and the market data wiring. The ``risk`` group
has its own entry too, ``run_risk``: its context is two output streams (``risk.RiskConsole``) and
its wiring hands in the limit set and his ceilings (``risk.LimitsWiring``); it signs nothing and
sends nothing. The composition root of the
``exchange`` and ``market`` groups is ``trader.admin.ctl.entry``; the production route of the
``risk`` group is ``risk.main``, which does not import this module.
"""

from collections.abc import Sequence
from typing import Final

from trader.admin.ctl import exchange, market, risk
from trader.admin.ctl.exit_codes import EXIT_USAGE
from trader.admin.ctl.market_wiring import MarketContext, MarketWiring
from trader.admin.ctl.risk import LimitsWiring, RiskConsole
from trader.admin.ctl.wiring import ExchangeWiring

PROGRAM: Final = "python -m trader.admin.ctl"
EXIT_NOTE: Final = (
    "exit codes: 0 all checks passed, 1 a check failed, 2 usage, 3 not verified (UNKNOWN), "
    "4 could not run"
)


def usage_lines() -> tuple[str, ...]:
    """All commands, one line each, then the note that applies to every command."""
    lines = [f"usage: {PROGRAM} <group> <command> [arguments]", "commands:"]
    lines.extend(exchange.usage_lines())
    lines.extend(market.usage_lines())
    lines.extend(risk.usage_lines())
    lines.append(EXIT_NOTE)
    return tuple(lines)


def run(ctx: exchange.ExchangeContext, wiring: ExchangeWiring, argv: Sequence[str]) -> int:
    """Run one ``exchange`` command line and return its exit code.

    ``argv`` are the words after the program name. Nothing typed is echoed back on a usage error.
    The ``market`` and ``risk`` groups are not run here (see ``run_market`` and ``run_risk``), and
    the retired ``key`` and ``secret`` groups do not exist: asking for any of them gets the usage.
    """
    if argv and argv[0] == exchange.GROUP:
        return exchange.run_exchange(ctx, wiring, argv[1:])
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE


def run_market(ctx: MarketContext, wiring: MarketWiring, argv: Sequence[str]) -> int:
    """Run one ``market`` command line and return its exit code.

    ``argv`` are the words after the program name and must start with ``market``; anything else
    gets the usage. The wiring is the market data wiring, so nothing of the ``exchange`` commands
    is reachable from here.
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
    and his ceilings, so nothing of a key, the exchange or a signed request is reachable from here.
    """
    if argv and argv[0] == risk.GROUP:
        return risk.run_risk(ctx, wiring, argv[1:])
    for line in usage_lines():
        ctx.err.line(line)
    return EXIT_USAGE
