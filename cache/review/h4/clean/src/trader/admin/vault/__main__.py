"""``python -m trader.admin.vault <group> <command> ...``: the key and secret commands, run locally.

Owner document: SECURITY.md SC-D03 (3), DEPLOYMENT_DESKTOP.md DP-03.
Filled in: Phase 2 (AR-P-02, Vault). Until ``AdminApi`` exists (Phase 5) this is the way to run the
commands of ``trader.admin.vault.commands``; the ``ctl`` entry point wires the same registry.

This module is the composition root of the commands: it is the one place that builds the Windows
vault, the host clock and the process console.
"""

import sys
from collections.abc import Sequence

from trader.admin.vault.commands import CommandContext, run_command
from trader.admin.vault.console import StdConsole
from trader.admin.vault.windows import WindowsVault
from trader_domain.clock import SystemClock


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command against the real Credential Manager and return its exit code."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    context = CommandContext.create(
        WindowsVault(), SystemClock(), StdConsole(), sys.stdout, sys.stderr
    )
    return run_command(context, arguments)


if __name__ == "__main__":
    raise SystemExit(main())
