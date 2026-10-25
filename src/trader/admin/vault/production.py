"""Linux CORE CLI composition; no persistence or cryptography implementation.

Owner: Linux plan L6 (302-356), Q-SI3-1/A3. Secret-capable roots call the
native process guard BEFORE importing this module. Public market/risk paths
never import it. The inherited descriptor contains the delivered tvk1 keys;
no environment, argv key text, user file or SAFE_BOX import supplies a key.
"""

import os
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Final, TextIO, cast

from trader.admin.vault.commands import CommandContext
from trader.admin.vault.console import Console
from trader.admin.vault.errors import VaultUnavailableError
from trader.admin.vault.fileformat import FileKeys, derive_intake
from trader.admin.vault.filevault import FileVault
from trader.admin.vault.scrub import Masker
from trader.admin.vault.vault import DEFAULT_NAMESPACE, Vault
from trader.admin.vault.vaultkey import IntakeProblem, KeyIntake, read_key_intake
from trader_domain.clock import Clock

VAULT_DIRECTORY: Final = "/data/vault"
KEY_FD_OPTION: Final = "--vault-key-fd"
_FD_MAX: Final = 2**31 - 1  # Native POSIX descriptor API uses a signed C int.
_FD_OPTION_WORDS: Final = 2
_FD_DIGITS: Final = len(str(_FD_MAX))


class KeyFdUsageError(ValueError):
    """A fixed, non-echoing failure of descriptor metadata, never a key parser."""

    def __init__(self) -> None:
        super().__init__("invalid vault descriptor arguments")


@dataclass(frozen=True, slots=True)
class VaultArguments:
    """Only descriptor metadata and command words; no secret payload."""

    words: tuple[str, ...]
    key_fd: int | None


def parse_key_fd(arguments: Sequence[str]) -> VaultArguments:
    """Accept one leading --vault-key-fd N; never read, close or echo its value."""
    words = tuple(arguments)
    descriptor = None
    if words[:1] == (KEY_FD_OPTION,):
        if len(words) < _FD_OPTION_WORDS:
            raise KeyFdUsageError
        number = words[1]
        if not number or not number.isascii() or not number.isdecimal() or len(number) > _FD_DIGITS:
            raise KeyFdUsageError
        descriptor = int(number)
        if descriptor > _FD_MAX:
            raise KeyFdUsageError
        words = words[2:]
    if any(word.startswith(KEY_FD_OPTION) for word in words):
        raise KeyFdUsageError
    return VaultArguments(words, descriptor)


@dataclass(frozen=True, slots=True, repr=False)
class ProductionVault:
    """Actual vault and derived-key/config ownership; never retains master keys."""

    vault: Vault
    masker: Masker
    file_keys: FileKeys
    directory: str
    expected_uid: int
    namespace: str
    clock: Clock

    def __repr__(self) -> str:
        return "<ProductionVault>"


@dataclass(frozen=True, repr=False)
class VaultCommandContext(CommandContext):
    """Original command ABI plus the explicit native lifecycle composition."""

    production: ProductionVault | None = field(default=None, repr=False)

    def __repr__(self) -> str:
        return "<VaultCommandContext>"


def production_vault(clock: Clock, *, key_fd: int | None = None) -> ProductionVault:
    """Capture actual FileVault configuration, deriving once and wiping masters.

    Construction does not initialize/open a primary. Missing keys remain the
    native KEY_MISSING state; they are not an empty or available fallback.
    Imports above are outside the sanitized operation boundary: a missing
    backend/import is never caught or disguised as a successful CLI run.
    """
    intake = None
    original_current = original_next = None
    result = None
    keys = None
    masker = Masker()
    try:
        intake = (
            KeyIntake(None, None, (IntakeProblem.KEY_MISSING,))
            if key_fd is None
            else read_key_intake(key_fd)
        )
        # KeyIntake is frozen but not authority against object.__setattr__ in a
        # derivation callback. Keep our original custody refs through cleanup.
        original_current, original_next = intake.current, intake.next
        if original_current is not None:
            original_current.register_with(masker)
        if original_next is not None:
            original_next.register_with(masker)
        keys = derive_intake(intake)
        uid = os.geteuid()
        vault = FileVault(
            VAULT_DIRECTORY, keys, expected_uid=uid, namespace=DEFAULT_NAMESPACE, clock=clock
        )
        result = ProductionVault(
            vault, masker, keys, VAULT_DIRECTORY, uid, DEFAULT_NAMESPACE, clock
        )
    except Exception:  # noqa: BLE001 -- Operation failures cannot retain foreign text/key frames.
        result = None
    finally:
        if original_current is not None:
            original_current.wipe()
        if original_next is not None:
            original_next.wipe()
        del intake, original_current, original_next, keys, key_fd
    if result is None:
        raise VaultUnavailableError("vault composition refused")
    return result


def create_context(
    production: ProductionVault, console: Console, stdout: TextIO, stderr: TextIO
) -> VaultCommandContext:
    """Retain the exact master masker in both emitters and KeyManager observer."""
    context = VaultCommandContext.create(
        production.vault,
        production.clock,
        console,
        stdout,
        stderr,
        masker=production.masker,
    )
    return replace(cast("VaultCommandContext", context), production=production)
