"""The seven local Linux vault verbs, delegating to the real CORE owner.

Owner: Linux plan L6, Q-SI3-1/A3. This module neither encrypts nor writes files.
Only new-key renders a newly generated tvk1 key. Backups contain ciphertext;
no verb exports the plaintext master or any exchange private key.
"""

from collections.abc import Sequence

from trader.admin.vault.commands import (
    EXIT_FAILURE,
    EXIT_OK,
    Command,
    CommandContext,
    UsageError,
)
from trader.admin.vault.errors import VaultUnavailableError
from trader.admin.vault.filevault import BackupSelector, FileVault
from trader.admin.vault.production import ProductionVault, VaultCommandContext
from trader.admin.vault.vaultkey import VaultKey

_EXPORT_WORDS = 2
_GENERATION_MAX = 2**64 - 1
_GENERATION_DIGITS = len(str(_GENERATION_MAX))


def _expect(arguments: Sequence[str], count: int) -> None:
    if len(arguments) != count:
        raise UsageError


def _production(context: CommandContext) -> ProductionVault:
    if type(context) is not VaultCommandContext or context.production is None:
        raise VaultUnavailableError("native Linux vault composition required")
    production = context.production
    if type(production.vault) is not FileVault or production.vault is not context.vault:
        raise VaultUnavailableError("native Linux vault composition required")
    return production


def _open_vault(context: CommandContext) -> FileVault:
    production = _production(context)
    vault = production.vault
    if type(vault) is not FileVault or not vault.status().allows_signing:
        raise VaultUnavailableError("vault is locked; run vault status")
    return vault


def _new_key(context: CommandContext, arguments: Sequence[str]) -> int:
    _expect(arguments, 0)
    context.console.require_interactive("a new vault key is shown once to the person saving it")
    key = VaultKey.generate()
    try:
        context.out.line(key.render_text())
    finally:
        key.wipe()
    return EXIT_OK


def _init(context: CommandContext, arguments: Sequence[str]) -> int:
    if arguments and (len(arguments) != 1 or arguments[0] != "--replace"):
        raise UsageError
    production = _production(context)
    if arguments:
        context.console.require_interactive(
            "reinitializing a vault archives its old encrypted data"
        )
        if (
            context.console.read_visible("Type REPLACE to archive and replace the vault: ")
            != "REPLACE"
        ):
            context.err.line("not confirmed; vault was not reinitialized")
            return EXIT_FAILURE
        initialize = FileVault.reinitialize
    else:
        initialize = FileVault.create
    initialize(
        production.directory,
        production.file_keys,
        expected_uid=production.expected_uid,
        namespace=production.namespace,
        clock=production.clock,
    )
    # No read after the committed create can turn its fact into a precommit failure.
    context.out.line(
        "vault initialized; previous encrypted data retained under lost/"
        if arguments
        else "vault initialized"
    )
    return EXIT_OK


def _status(context: CommandContext, arguments: Sequence[str]) -> int:
    _expect(arguments, 0)
    vault = _production(context).vault
    if type(vault) is not FileVault:
        raise VaultUnavailableError("native Linux vault composition required")
    health = vault.status()
    context.out.line(f"vault state: {health.state.value}")
    if health.generation is not None:
        context.out.line(f"generation: {health.generation}; entries: {health.entry_count}")
    return EXIT_OK if health.allows_signing else EXIT_FAILURE


def _check(context: CommandContext, arguments: Sequence[str]) -> int:
    _expect(arguments, 0)
    result = _open_vault(context).check()
    context.out.line(f"vault checked: {result.entry_count} entries")
    return EXIT_OK


def _rotate(context: CommandContext, arguments: Sequence[str]) -> int:
    _expect(arguments, 0)
    result = _open_vault(context).rotate()
    context.out.line(
        f"vault rotation complete: generation {result.generation}; committed={result.committed}"
    )
    return EXIT_OK


def _backup(context: CommandContext, arguments: Sequence[str]) -> int:
    if tuple(arguments) == ("--prepare-sbox-import",):
        prepared = _open_vault(context).prepare_sbox_source()
        context.out.line(
            f"vault source prepared: generation {prepared.generation}; changed={prepared.committed}"
        )
        return EXIT_OK
    if not arguments:
        result = _open_vault(context).backup()
    elif len(arguments) == _EXPORT_WORDS and arguments[0] == "--export":
        production = _production(context)
        result = _open_vault(context).export_backup(
            arguments[1], destination_uid=production.expected_uid
        )
    else:
        raise UsageError
    context.out.line(f"encrypted backup: {result.name}; generation {result.generation}")
    return EXIT_OK


def _restore(context: CommandContext, arguments: Sequence[str]) -> int:
    if len(arguments) > 1:
        raise UsageError
    generation = None
    if arguments and arguments[0] != "prev":
        value = arguments[0]
        if (
            not value
            or not value.isascii()
            or not value.isdecimal()
            or len(value) > _GENERATION_DIGITS
        ):
            raise UsageError
        generation = int(value)
        if generation > _GENERATION_MAX:
            raise UsageError
    production = _production(context)
    vault = production.vault
    if type(vault) is not FileVault:
        raise VaultUnavailableError("native Linux vault composition required")
    context.console.require_interactive("restoring a vault replaces its current encrypted data")
    if context.console.read_visible("Type RESTORE to restore the selected backup: ") != "RESTORE":
        context.err.line("not confirmed; vault was not restored")
        return EXIT_FAILURE
    result = vault.restore(BackupSelector(generation))
    context.out.line(
        f"vault restore complete: generation {result.generation}; committed={result.committed}"
    )
    return EXIT_OK


def vault_commands() -> tuple[Command, ...]:
    """Exactly the documented lifecycle, without private exports or arbitrary paths."""
    return (
        Command("vault", "new-key", "", "show a new vault key once; write nothing", _new_key),
        Command(
            "vault",
            "init",
            "[--replace]",
            "initialize with the delivered key; --replace archives the old encrypted vault",
            _init,
        ),
        Command("vault", "status", "", "report the actual closed vault state", _status),
        Command("vault", "check", "", "authenticate every entry without showing values", _check),
        Command("vault", "rotate", "", "rotate to the delivered next key", _rotate),
        Command(
            "vault",
            "backup",
            "[--export DIRECTORY|--prepare-sbox-import]",
            "copy encrypted vault data; explicit private SI9 source preparation",
            _backup,
        ),
        Command(
            "vault",
            "restore",
            "[prev|GENERATION]",
            "restore an authenticated managed backup",
            _restore,
        ),
    )
