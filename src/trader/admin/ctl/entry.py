"""The composition root of the Phase 2 command line: the real Vault, clock, console and exchange.

Owner document: ARCHITECTURE.md AR-R-01 (composition roots build the adapter and hand it in),
    SECURITY.md SC-D03, DEPLOYMENT_DESKTOP.md DP-W2.
Filled in: Phase 2 (AR-P-02).

``main`` is the console entry point (``python -m trader.admin.ctl``). It builds the Windows Vault
(a Credential Manager namespace; nothing is read until a command asks), the host clock, the
process console and the production wiring, then runs the command line. This is the one module that
imports the Windows implementation of the Vault and the production hosts, so the dispatcher and
the commands stay testable with fakes.
"""

import sys
from collections.abc import Sequence

from trader.admin.ctl.app import run
from trader.admin.ctl.real_wiring import BinanceWiring, production_key_model, production_settings
from trader.admin.vault.commands import CommandContext
from trader.admin.vault.console import StdConsole
from trader.admin.vault.windows import WindowsVault
from trader_domain.clock import SystemClock


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command line against the real Credential Manager and the real exchange.

    Returns the exit code (see ``trader.admin.ctl.exit_codes``). ``argv`` are the words after the
    program name; None means ``sys.argv[1:]``.
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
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
