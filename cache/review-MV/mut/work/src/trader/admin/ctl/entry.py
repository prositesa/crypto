"""The composition root of the command line: Vault, clock, console, exchange and market data hub.

Owner document: ARCHITECTURE.md AR-R-01 (composition roots build the adapter and hand it in),
    SECURITY.md SC-D03, DEPLOYMENT_DESKTOP.md DP-W2; the Phase 3 design of 2026-10-10 (task T16).
Filled in: Phase 2 (AR-P-02). Phase 3 (AR-P-03) routes the ``market`` group.

``main`` is the console entry point (``python -m trader.admin.ctl``). The ``market`` group is routed
FIRST: it needs no key, so it builds no Vault, no key manager and no console guard (it reads no
environment either); it gets a clock, two masked output streams and the market data wiring
(``BinanceMarketWiring``). Every other group builds the Windows Vault (a Credential Manager
namespace; nothing is read until a command asks), the host clock, the process console and the
production wiring, then runs the command line. This is the one module that imports the Windows
implementation of the Vault and the production hosts, so the dispatcher and the commands stay
testable with fakes.
"""

import sys
from collections.abc import Sequence

from trader.admin.ctl import market
from trader.admin.ctl.app import run, run_market
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketContext, MarketWiring
from trader.admin.ctl.real_wiring import BinanceWiring, production_key_model, production_settings
from trader.admin.vault.commands import CommandContext
from trader.admin.vault.console import StdConsole
from trader.admin.vault.windows import WindowsVault
from trader_domain.clock import SystemClock


def production_market_wiring() -> MarketWiring:
    """The wiring of the real exchange for the ``market`` group (the numbers of the registry).

    Reads the registry defaults only; sends nothing and opens nothing.
    """
    return BinanceMarketWiring.production()


def _main_market(arguments: Sequence[str]) -> int:
    """Run a ``market`` command line. The Vault is not built, not even to be left unused."""
    context = MarketContext.create(SystemClock(), sys.stdout, sys.stderr)
    try:
        wiring = production_market_wiring()
    except Exception as error:  # noqa: BLE001
        # The registry values could not be turned into hub settings; only the type name is shown.
        context.err.line(f"error: bad configuration ({type(error).__name__}); nothing was sent")
        return EXIT_NOT_RUN
    return run_market(context, wiring, arguments)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command line against the real Credential Manager and the real exchange.

    Returns the exit code (see ``trader.admin.ctl.exit_codes``). ``argv`` are the words after the
    program name; None means ``sys.argv[1:]``.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == [market.GROUP]:
        return _main_market(arguments)
    vault = WindowsVault()
    clock = SystemClock()
    context = CommandContext.create(vault, clock, StdConsole(), sys.stdout, sys.stderr)
    wiring = BinanceWiring(
        keys=context.keys,
        vault=vault,
        clock=clock,
        masker=context.masker,
        settings=production_settings(),
        key_model=production_key_model(),
    )
    return run(context, wiring, arguments)
