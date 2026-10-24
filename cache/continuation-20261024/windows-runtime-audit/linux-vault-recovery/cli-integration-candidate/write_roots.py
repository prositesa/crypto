"""Write the two cache-only composition roots, without touching tracked files."""
from pathlib import Path

BASE = Path(__file__).resolve().parent / "source"
ENTRY = '''"""Public-first CLI and lazily guarded Linux CORE composition.

Owner: ARCHITECTURE AR-R-01, Linux plan L6, Phase4 R12, Q-SI3-1/A3.
Public market/risk paths import no Vault or credentialed dispatcher.
The protected branch guards actual key intake/generation and native vault
operations. Existing package definition imports are not a hardening claim.
There is no Windows or missing-backend success fallback.
"""

import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from trader.admin.ctl import market, risk
from trader.admin.ctl.exit_codes import EXIT_NOT_RUN, EXIT_USAGE
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring
from trader.admin.ctl.market_wiring import MarketContext, MarketWiring
from trader_domain.clock import Clock, SystemClock

if TYPE_CHECKING:
    from trader.admin.ctl.wiring import ExchangeWiring
    from trader.admin.vault.commands import CommandContext
    from trader.admin.vault.console import Console
    from trader.admin.vault.production import ProductionVault


def production_market_wiring() -> MarketWiring:
    """Read registry defaults only; open/send nothing during composition."""
    return BinanceMarketWiring.production()


def _main_market(arguments: Sequence[str]) -> int:
    """Use the existing neutral market dispatcher, without importing app's Vault."""
    context = MarketContext.create(SystemClock(), sys.stdout, sys.stderr)
    try:
        wiring = production_market_wiring()
    except Exception as error:  # noqa: BLE001 -- Existing public configuration boundary.
        context.err.line(f"error: bad configuration ({type(error).__name__}); nothing was sent")
        return EXIT_NOT_RUN
    return market.run_market(context, wiring, arguments[1:])


def guard_process() -> None:
    """Invoke the native hardening owner only on the secret-capable branch."""
    from trader.admin.vault.process_guard import guard_process as native_guard  # noqa: PLC0415

    native_guard()


def production_vault(clock: Clock, *, key_fd: int | None = None) -> "ProductionVault":
    """One lazy native factory seam; never substitute an unavailable backend."""
    from trader.admin.vault.production import production_vault as build  # noqa: PLC0415

    return build(clock, key_fd=key_fd)


def production_console() -> "Console":
    """The genuine hidden-prompt console."""
    from trader.admin.vault.console import StdConsole  # noqa: PLC0415

    return StdConsole()


def production_exchange_wiring(context: "CommandContext") -> "ExchangeWiring":
    """Preserve the real settings, configured model and KeyManager ownership."""
    from trader.admin.ctl.real_wiring import (  # noqa: PLC0415
        BinanceWiring,
        production_key_model,
        production_settings,
    )

    return BinanceWiring(
        keys=context.keys, vault=context.vault, clock=context.clock, masker=context.masker,
        settings=production_settings(), key_model=production_key_model(),
    )


def run(context: "CommandContext", wiring: "ExchangeWiring", arguments: Sequence[str]) -> int:
    """The original credentialed dispatcher behind a lazy import seam."""
    from trader.admin.ctl.app import run as run_commands  # noqa: PLC0415

    return run_commands(context, wiring, arguments)


def _main_private(arguments: Sequence[str]) -> int:
    """Guard before every key intake/derivation/generation and vault operation."""
    from trader.admin.vault.process_guard import ProcessGuardError  # noqa: PLC0415

    try:
        guard_process()
    except ProcessGuardError:
        sys.stderr.write("error: process hardening refused; nothing was sent\\n")
        return EXIT_NOT_RUN

    from trader.admin.ctl.app import usage_lines  # noqa: PLC0415
    from trader.admin.vault.errors import VaultError  # noqa: PLC0415
    from trader.admin.vault.production import (  # noqa: PLC0415
        KeyFdUsageError, create_context, parse_key_fd,
    )

    try:
        parsed = parse_key_fd(arguments)
    except KeyFdUsageError:
        sys.stderr.write("\\n".join(usage_lines()) + "\\n")
        return EXIT_USAGE
    clock = SystemClock()
    try:
        production = production_vault(clock, key_fd=parsed.key_fd)
    except VaultError:
        sys.stderr.write("error: vault composition refused; nothing was sent\\n")
        return EXIT_NOT_RUN
    context = create_context(production, production_console(), sys.stdout, sys.stderr)
    return run(context, production_exchange_wiring(context), parsed.words)


def main(argv: Sequence[str] | None = None) -> int:
    """Return the existing CLI exit code, never echoing an unvalidated word."""
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments[:1] == [market.GROUP]:
        return _main_market(arguments)
    if arguments[:1] == [risk.GROUP]:
        return risk.main(arguments)
    if arguments[:1] == ["--vault-key-fd"] and arguments[2:3] in (
        [market.GROUP], [risk.GROUP]
    ):
        # Public routes never consume even a supplied key descriptor.
        sys.stderr.write("error: vault key descriptors apply only to local vault commands\\n")
        return EXIT_USAGE
    return _main_private(arguments)
'''

VAULT_MAIN = '''"""Local Linux key/secret/vault CLI with the same genuine factory as ctl.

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
        sys.stderr.write("error: process hardening refused\\n")
        return 1

    from trader.admin.vault.commands import (  # noqa: PLC0415
        EXIT_FAILURE, EXIT_USAGE, run_command, usage_lines,
    )
    from trader.admin.vault.errors import VaultError  # noqa: PLC0415
    from trader.admin.vault.production import (  # noqa: PLC0415
        KeyFdUsageError, create_context, parse_key_fd,
    )

    arguments = list(sys.argv[1:] if argv is None else argv)
    try:
        parsed = parse_key_fd(arguments)
    except KeyFdUsageError:
        sys.stderr.write("\\n".join(usage_lines()) + "\\n")
        return EXIT_USAGE
    try:
        production = production_vault(SystemClock(), key_fd=parsed.key_fd)
    except VaultError:
        sys.stderr.write("error: vault composition refused\\n")
        return EXIT_FAILURE
    context = create_context(production, production_console(), sys.stdout, sys.stderr)
    return run_command(context, parsed.words)


if __name__ == "__main__":
    raise SystemExit(main())
'''

for name, text in [("src/trader/admin/ctl/entry.py", ENTRY), ("src/trader/admin/vault/__main__.py", VAULT_MAIN)]:
    (BASE / name).write_bytes(text.encode())
print("two cache-only roots written")
