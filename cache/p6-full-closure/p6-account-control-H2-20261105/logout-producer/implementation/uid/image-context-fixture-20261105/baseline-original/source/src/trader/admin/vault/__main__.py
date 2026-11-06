"""Local Linux key/secret/vault CLI with the same genuine factory as ctl.

Owner: SECURITY SC-D03, Linux plan L6, Q-SI3-1/A3. The guard precedes
actual key intake/generation and vault operations. Existing package definition
imports are not a pre-import hardening guarantee. No env/argv-key or Windows
fallback supplies custody. Exchange secrets still require a hidden terminal.
"""

import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from trader_domain.clock import Clock, SystemClock

if TYPE_CHECKING:
    from trader.admin.vault.console import Console
    from trader.admin.vault.production import ProductionVault


def guard_process() -> None:
    """The root-owned Linux protection, before secret-capable operations."""
    from trader.admin.vault.process_guard import guard_process as native_guard  # noqa: PLC0415

    native_guard()


def production_vault(clock: Clock, *, key_fd: int | None = None) -> "ProductionVault":
    """Delegate to the same FileVault/derived keys/masker composition as ctl."""
    from trader.admin.vault.production import production_vault as build  # noqa: PLC0415

    return build(clock, key_fd=key_fd)


def production_console() -> "Console":
    """Use the genuine no-echo terminal console."""
    from trader.admin.vault.console import StdConsole  # noqa: PLC0415

    return StdConsole()


def main(argv: Sequence[str] | None = None) -> int:
    """Preserve legacy0/1/2 and non-echoing command usage semantics."""
    from trader.admin.vault.process_guard import ProcessGuardError  # noqa: PLC0415

    try:
        guard_process()
    except ProcessGuardError:
        sys.stderr.write("error: process hardening refused\n")
        return 1

    from trader.admin.vault.commands import (  # noqa: PLC0415
        EXIT_FAILURE,
        EXIT_USAGE,
        run_command,
        usage_lines,
    )
    from trader.admin.vault.errors import VaultError  # noqa: PLC0415
    from trader.admin.vault.production import (  # noqa: PLC0415
        KeyFdUsageError,
        create_context,
        parse_key_fd,
    )

    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        parsed = parse_key_fd(arguments)
    except KeyFdUsageError:
        sys.stderr.write("\n".join(usage_lines()) + "\n")
        return EXIT_USAGE
    try:
        production = production_vault(SystemClock(), key_fd=parsed.key_fd)
    except VaultError:
        sys.stderr.write("error: vault composition refused\n")
        return EXIT_FAILURE
    context = create_context(production, production_console(), sys.stdout, sys.stderr)
    return run_command(context, parsed.words)


if __name__ == "__main__":
    raise SystemExit(main())
