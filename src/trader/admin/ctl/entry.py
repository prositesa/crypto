"""The composition root of the command line: Vault, clock, console, exchange, market data hub, risk.

Owner document: ARCHITECTURE.md AR-R-01 (composition roots build the adapter and hand it in),
    SECURITY.md SC-D03, DEPLOYMENT_DESKTOP.md DP-W2; the Phase 3 design of 2026-10-10 (task T16);
    the Phase 4 plan of 2026-10-15, task R12 ("no vault, signed read or write verb anywhere").
Filled in: Phase 2 (AR-P-02). Phase 3 (AR-P-03) routes the ``market`` group. Phase 4 (AR-P-04),
    task R12, routes the ``risk`` group.

``main`` is the console entry point (``python -m trader.admin.ctl``). The ``market`` group is routed
FIRST: it needs no key, so it builds no Vault, no key manager and no console guard (it reads no
environment either); it gets a clock, two masked output streams and the market data wiring
(``BinanceMarketWiring``). The ``risk`` group is routed the same way, before the Vault: two masked
output streams and its own wiring (``OfflineLimitsWiring``: the registry's limit set and core's
offline copy of his ceilings; nothing is read from a key, an exchange or a file it was not given).
Every other group builds the Windows Vault (a Credential Manager namespace; nothing is read until a
command asks), the host clock, the process console and the production wiring, then runs the
command line. This is the one module that imports the Windows implementation of the Vault and the
production hosts, so the dispatcher and the commands stay testable with fakes. Until the Linux
port's lazy vault factory (task L6), importing this module needs the Windows vault; the ``risk``
modules themselves (``risk``, ``risk_render``, ``exit_codes``) import no vault, adapter or store.
"""

import sys
from collections.abc import Sequence

from trader.admin.ctl import market, risk
from trader.admin.ctl.app import run, run_market, run_risk
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketContext, MarketWiring
from trader.admin.ctl.real_wiring import BinanceWiring, production_key_model, production_settings
from trader.admin.ctl.risk import LimitsWiring, OfflineLimitsWiring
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


def production_risk_wiring() -> LimitsWiring:
    """The wiring of the ``risk`` group: the registry's limit set and core's offline ceiling copy.

    Builds nothing that reads a key, a network or a store (the safe-box mirror replaces the offline
    copy once SI9's client exists).
    """
    return OfflineLimitsWiring()


def _main_risk(arguments: Sequence[str]) -> int:
    """Run a ``risk`` command line. The Vault, the key manager and the console are not built."""
    context = MarketContext.create(SystemClock(), sys.stdout, sys.stderr)
    return run_risk(context, production_risk_wiring(), arguments)


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command line against the real Credential Manager and the real exchange.

    Returns the exit code (see ``trader.admin.ctl.exit_codes``). ``argv`` are the words after the
    program name; None means ``sys.argv[1:]``.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == [market.GROUP]:
        return _main_market(arguments)
    if arguments[:1] == [risk.GROUP]:
        return _main_risk(arguments)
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
