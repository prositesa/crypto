"""Vault: named secrets, local key generation and the key and secret commands.

Owner document: SECURITY.md section 4 (secrets and exchange keys), SC-D03, section 12 (redaction);
    GLOSSARY.md 2.2 (``Vault``); DEPLOYMENT_DESKTOP.md DP-03 and DP-W2.
Filled in: Phase 2 (AR-P-02, Vault).

Platform-neutral API; Linux ``FileVault`` is selected by the production composition until SI9
(Q-SI3-1/A3). The concrete backend is imported there, not from this interface package.

    ``Secret``              a value that renders as ``***`` and can be wiped
    ``Vault``               the interface; ``InMemoryVault`` (tests) and Linux ``FileVault``
    ``KeyManager``          Ed25519 key pairs: private half in the Vault, public half exported
    ``run_command``         the ``key`` and ``secret`` commands, with ``command_registry``
"""

from trader.admin.vault.commands import (
    Command,
    CommandContext,
    command_registry,
    run_command,
)
from trader.admin.vault.console import Console, StdConsole
from trader.admin.vault.errors import (
    ConsoleUnavailableError,
    EmptySecretError,
    InvalidApiKeyIdError,
    InvalidNameError,
    KeyExistsError,
    KeyMismatchError,
    KeyNotFoundError,
    KeyRecordCorruptError,
    KeyStoreError,
    SecretNotFoundError,
    SecretTooLargeError,
    SecretWipedError,
    VaultError,
    VaultUnavailableError,
)
from trader.admin.vault.keypairs import (
    Ed25519Signer,
    GeneratedKey,
    KeyAlgorithm,
    KeyManager,
    KeyRecord,
    KeyStatus,
    KeySummary,
)
from trader.admin.vault.memory import InMemoryVault
from trader.admin.vault.scrub import Emitter, Masker
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import DEFAULT_NAMESPACE, Vault

__all__ = [
    "DEFAULT_NAMESPACE",
    "Command",
    "CommandContext",
    "Console",
    "ConsoleUnavailableError",
    "Ed25519Signer",
    "Emitter",
    "EmptySecretError",
    "GeneratedKey",
    "InMemoryVault",
    "InvalidApiKeyIdError",
    "InvalidNameError",
    "KeyAlgorithm",
    "KeyExistsError",
    "KeyManager",
    "KeyMismatchError",
    "KeyNotFoundError",
    "KeyRecord",
    "KeyRecordCorruptError",
    "KeyStatus",
    "KeyStoreError",
    "KeySummary",
    "Masker",
    "Secret",
    "SecretNotFoundError",
    "SecretTooLargeError",
    "SecretWipedError",
    "StdConsole",
    "Vault",
    "VaultError",
    "VaultUnavailableError",
    "command_registry",
    "run_command",
]
