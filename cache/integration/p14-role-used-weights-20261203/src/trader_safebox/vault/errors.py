"""Refusals of the Vault and of the key-pair store. Every refusal is fail-closed.

Rule for every message in this module and for every exception raised by the Vault package: the
text names the operation and, at most, a validated entry name or key label (and then only after
``redact_name``). It NEVER carries a secret value, a blob, a base64 or hex rendering of one, or the
text of an exception raised by a library underneath (SECURITY.md section 12: exception text is an
outbound string that the scrubber has to treat as hostile). The tests under ``tests/unit/vault``
plant a canary in every path and fail when it shows up in an exception.

Owner document: SECURITY.md section 4 (secrets table), SC-D03, section 12 (redaction).
Filled in: Phase 2 (AR-P-02, Vault).
"""


class VaultError(Exception):
    """Base class of every refusal of the Vault package. The message is safe to print."""


class InvalidNameError(VaultError, ValueError):
    """An entry name, key label or namespace is outside the accepted pattern.

    The offending text is not echoed: a secret typed into the wrong place would otherwise be
    printed back.
    """


class EmptySecretError(VaultError, ValueError):
    """A secret of zero length was offered. An empty value is never a valid secret (fail closed)."""


class SecretTooLargeError(VaultError):
    """The secret value exceeds the configured store limit."""


class SecretNotFoundError(VaultError):
    """No entry of that name exists in the Vault."""


class SecretWipedError(VaultError):
    """The ``Secret`` was zeroised and holds nothing any more."""


class VaultUnavailableError(VaultError):
    """The underlying vault store refused.

    Its safe message identifies the operation, never a value or foreign exception text.
    """


class KeyStoreError(VaultError):
    """Base class of the refusals of the key-pair store (``KeyManager``)."""


class KeyExistsError(KeyStoreError):
    """A key pair of that label already exists. Generation never overwrites a private key."""


class KeyNotFoundError(KeyStoreError):
    """No key pair of that label exists."""


class KeyRecordCorruptError(KeyStoreError):
    """The stored public record of a key pair is unreadable or does not match its fingerprint."""


class KeyMismatchError(KeyStoreError):
    """The stored private key does not belong to the stored public key."""


class InvalidApiKeyIdError(KeyStoreError, ValueError):
    """The API key id is not in the accepted shape. The text is not echoed."""


class ConsoleUnavailableError(VaultError):
    """A hidden prompt was needed and no interactive console is available.

    Secrets are read only from a hidden prompt at an interactive console, never from a pipe, an
    argument or the environment (SC-D03 (3)).
    """


class VaultFileCorruptError(VaultUnavailableError):
    """The file shape is corrupt; no untrusted bytes or foreign text are retained."""

    def __init__(self) -> None:
        super().__init__("FILE_CORRUPT")


class VaultFormatError(VaultUnavailableError):
    """The fixed header identifiers are unsupported, without echoing their bytes."""

    def __init__(self) -> None:
        super().__init__("FORMAT_UNSUPPORTED")


class VaultKeyMissingError(VaultUnavailableError):
    """No supplied subkeys; no key input or foreign exception text is retained."""

    def __init__(self) -> None:
        super().__init__("KEY_MISSING")


class VaultKeyWrongError(VaultUnavailableError):
    """No supplied identifier matched untrusted metadata; this proves no cause."""

    def __init__(self) -> None:
        super().__init__("KEY_WRONG")


class VaultFileAbsentError(VaultUnavailableError):
    """No primary in the validated vault directory; never an ancestor fallback."""

    def __init__(self) -> None:
        super().__init__("ABSENT")


class VaultPermissionError(VaultUnavailableError):
    """A path, descriptor or explicit ownership/mode boundary was refused."""

    def __init__(self) -> None:
        super().__init__("PERMISSIONS")


class VaultStorageError(VaultUnavailableError):
    """The storage operation could not complete; no foreign text is retained."""

    def __init__(self) -> None:
        super().__init__("STORAGE_UNAVAILABLE")


class VaultExistsError(VaultUnavailableError):
    """Explicit initialization refused existing vault state."""

    def __init__(self) -> None:
        super().__init__("EXISTS")


class VaultBusyError(VaultUnavailableError):
    """The one original five-second lock acquisition budget expired."""

    def __init__(self) -> None:
        super().__init__("BUSY")


class VaultCommitUncertainError(VaultUnavailableError):
    """Publication may have happened; do not automatically retry the mutation."""

    def __init__(self) -> None:
        super().__init__("COMMIT_UNCERTAIN")


class VaultCommittedCleanupError(VaultUnavailableError):
    """Publication barriers returned, but later backup/cleanup failed."""

    committed = True

    def __init__(self) -> None:
        super().__init__("COMMITTED_CLEANUP_FAILED")


class VaultGenerationChangedError(VaultUnavailableError):
    """The authenticated generation changed before the requested atomic batch."""

    def __init__(self) -> None:
        super().__init__("GENERATION_CHANGED")
