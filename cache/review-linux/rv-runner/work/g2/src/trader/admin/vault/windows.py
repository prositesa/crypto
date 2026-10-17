"""``WindowsVault``: the Vault on the Windows Credential Manager, with a DPAPI overflow file.

Owner document: SECURITY.md section 4 (secrets table: "Credential Manager generic credentials,
    ``CRED_PERSIST_LOCAL_MACHINE``, target names namespaced in ``sec.target.*``; a private key above
    the 2,560-byte blob limit goes to a DPAPI file with entropy; ``keyring`` unused"), SC-D03;
    research/runtime.md CRED-01 (blob limit, persistence), CRED-02 (any process of the same logon
    session reads by name), CRED-03 (DPAPI, entropy adds little), CRED-04 (``keyring`` unused:
    pywin32 is called directly).
Filled in: Phase 2 (AR-P-02, Vault).

This is the ONLY module of the project that imports ``win32cred`` and ``win32crypt`` (the
import-linter contract AR-B-01-VAULT allows them in ``trader.admin`` and nowhere else).

How a value is stored
    * A generic credential (``CRED_TYPE_GENERIC``) with ``CRED_PERSIST_LOCAL_MACHINE`` whose target
      is ``<namespace>/<name>`` and whose blob is the value in base64. pywin32's ``CredWrite``
      accepts the blob only as text, which Windows stores as UTF-16, so the stored blob is
      ``2 * len(base64)`` bytes and the limit of CRED-01 (2,560 bytes) allows a value of 960 bytes.
      An Ed25519 private key (PKCS#8 DER, 48 bytes) needs 128; an RSA-2048 key (about 1,220 bytes)
      does not fit and goes to the DPAPI overflow file when a directory for it is configured, and is
      refused (``SecretTooLargeError``) when none is.
    * The DPAPI overflow file holds ``CryptProtectData`` output with an entropy value that names the
      namespace and the entry. No plaintext is ever written to disk. Entropy adds little against
      code that runs as the same user (CRED-03); it keeps a file copied under another name from
      decrypting.

What reads a value into memory. Every call that touches a credential's blob puts a copy of it in
this process that cannot be wiped, and three of them do so although the caller wants no value:

    * ``fetch`` returns the value as a ``Secret`` (wipeable), but the base64 text that the backend
      returns (a ``str``) and the UTF-16 ``bytes`` it was decoded from are immutable copies;
    * ``exists`` calls ``CredRead``, which has no existence-only form: it returns the whole blob,
      so asking whether a private key exists puts its base64 text in the heap exactly as ``fetch``
      does, only without a ``Secret`` around it;
    * ``names`` calls ``CredEnumerate``, which returns the blob of every credential that matches the
      prefix together with its name. ``targets`` drops the blobs without decoding them, but the
      operating system call has already copied them into this process.

A caller that promises "this command does not load the private key" must therefore not call
``exists`` or ``names`` on the private entry; ``KeyManager`` is written that way (see its module
docstring) and ``tests/unit/vault/test_private_half.py`` fails when a path claimed to leave the
private entry alone reads it through the backend.

What this does not protect against (SECURITY.md SC-T01, CRED-02, CRED-06): code running as the same
Windows user reads these entries by name and may read this process's memory. The USER DEPARTURE of
2026-10-09 (GO LIVE at L1) accepts that.
"""

import base64
import binascii
from pathlib import Path
from typing import Final, Protocol

import pywintypes  # type: ignore[import-untyped]
import win32cred  # type: ignore[import-untyped]
import win32crypt  # type: ignore[import-untyped]

from trader.admin.vault.errors import (
    SecretNotFoundError,
    SecretTooLargeError,
    VaultUnavailableError,
)
from trader.admin.vault.secret import Secret
from trader.admin.vault.vault import (
    DEFAULT_NAMESPACE,
    TARGET_SEPARATOR,
    printable_name,
    target_name,
    validate_entry_name,
    validate_namespace,
    validate_prefix,
)

# CRED-01: CredentialBlob is at most 5 * 512 = 2560 bytes.
CRED_BLOB_LIMIT_BYTES: Final = 5 * 512
BYTES_PER_UTF16_CHAR: Final = 2
BLOB_TEXT_ENCODING: Final = "utf-16-le"
CREDENTIAL_USER_NAME: Final = "trader-desktop"
CREDENTIAL_COMMENT: Final = "trader-desktop vault entry (SECURITY.md section 4)"
# wincrypt.h CRYPTPROTECT_UI_FORBIDDEN. The prompt-struct flow is deprecated (CRED-03): never used.
CRYPTPROTECT_UI_FORBIDDEN: Final = 0x1
# winerror.h ERROR_NOT_FOUND ("Element not found"): what CredRead, CredDelete and CredEnumerate
# answer when there is nothing to return. A constant here, not "import winerror": that module is
# not provided by a distribution the process-boundary scan can map.
ERROR_NOT_FOUND: Final = 1168
DPAPI_ENTROPY_PREFIX: Final = b"trader-desktop/vault/v1/"
OVERFLOW_FILE_PREFIX: Final = "vault~"
OVERFLOW_FILE_SUFFIX: Final = ".dpapi"
OVERFLOW_PART_SEPARATOR: Final = "~"


def _failure(operation: str, error: object) -> VaultUnavailableError:
    """A refusal that names the Windows call and error number, and nothing else."""
    code = getattr(error, "winerror", None)
    shown = code if isinstance(code, int) else "unknown"
    return VaultUnavailableError(f"{operation} failed with Windows error {shown}")


def _is_not_found(error: object) -> bool:
    return getattr(error, "winerror", None) == ERROR_NOT_FOUND


class CredentialBackend(Protocol):
    """What ``WindowsVault`` needs from the Credential Manager. One real and one fake exist."""

    def write(self, target: str, text: str) -> None:
        """Create or replace the generic credential ``target`` with ``text`` as its blob."""

    def read(self, target: str) -> str | None:
        """The blob of ``target`` as text, or None when there is no such credential."""

    def delete(self, target: str) -> bool:
        """Delete ``target``; True if it existed."""

    def targets(self, prefix: str) -> tuple[str, ...]:
        """The targets that start with ``prefix``."""


class Win32CredentialBackend:
    """The real Credential Manager, through ``win32cred``."""

    def write(self, target: str, text: str) -> None:
        """``CredWrite`` a generic, machine-persistent credential."""
        credential = {
            "Type": win32cred.CRED_TYPE_GENERIC,
            "TargetName": target,
            "UserName": CREDENTIAL_USER_NAME,
            "Comment": CREDENTIAL_COMMENT,
            "CredentialBlob": text,
            "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        }
        try:
            win32cred.CredWrite(credential, 0)
        except pywintypes.error as error:
            raise _failure("CredWrite", error) from None

    def read(self, target: str) -> str | None:
        """``CredRead``; None when Windows reports ERROR_NOT_FOUND."""
        try:
            credential = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC, 0)
        except pywintypes.error as error:
            if _is_not_found(error):
                return None
            raise _failure("CredRead", error) from None
        try:
            return bytes(credential["CredentialBlob"]).decode(BLOB_TEXT_ENCODING)
        except UnicodeDecodeError:
            raise VaultUnavailableError("a stored credential is not valid text") from None

    def delete(self, target: str) -> bool:
        """``CredDelete``; False when Windows reports ERROR_NOT_FOUND."""
        try:
            win32cred.CredDelete(target, win32cred.CRED_TYPE_GENERIC, 0)
        except pywintypes.error as error:
            if _is_not_found(error):
                return False
            raise _failure("CredDelete", error) from None
        return True

    def targets(self, prefix: str) -> tuple[str, ...]:
        """``CredEnumerate`` with a prefix filter.

        Windows returns the blobs together with the names. They are dropped here without being
        decoded, but they have already been copied into this process by the call (module docstring).
        """
        try:
            credentials = win32cred.CredEnumerate(f"{prefix}*", 0)
        except pywintypes.error as error:
            if _is_not_found(error):
                return ()
            raise _failure("CredEnumerate", error) from None
        found = [
            str(credential["TargetName"])
            for credential in credentials
            if credential["Type"] == win32cred.CRED_TYPE_GENERIC
        ]
        return tuple(found)


class DpapiFileStore:
    """Files that hold ``CryptProtectData`` output: the overflow for values above the blob limit."""

    def __init__(self, directory: Path, namespace: str) -> None:
        """Use ``directory`` (created on first write) for the entries of ``namespace``."""
        self._directory = directory
        self._namespace = validate_namespace(namespace)

    def _path(self, name: str) -> Path:
        stem = f"{OVERFLOW_FILE_PREFIX}{self._namespace}{OVERFLOW_PART_SEPARATOR}{name}"
        return self._directory / f"{stem}{OVERFLOW_FILE_SUFFIX}"

    def _entropy(self, name: str) -> bytes:
        return DPAPI_ENTROPY_PREFIX + target_name(self._namespace, name).encode("utf-8")

    def write(self, name: str, value: bytes) -> None:
        """Encrypt ``value`` for the current Windows user and write it atomically."""
        validate_entry_name(name)
        description = target_name(self._namespace, name)
        try:
            blob = win32crypt.CryptProtectData(
                value, description, self._entropy(name), None, None, CRYPTPROTECT_UI_FORBIDDEN
            )
        except pywintypes.error as error:
            raise _failure("CryptProtectData", error) from None
        path = self._path(name)
        temporary = path.with_name(path.name + ".tmp")
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            temporary.write_bytes(bytes(blob))
            temporary.replace(path)
        except OSError:
            raise VaultUnavailableError("the DPAPI overflow file could not be written") from None

    def read(self, name: str) -> bytes | None:
        """Decrypt and return the value, or None when there is no file for ``name``."""
        validate_entry_name(name)
        path = self._path(name)
        try:
            blob = path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            raise VaultUnavailableError("the DPAPI overflow file could not be read") from None
        try:
            _description, value = win32crypt.CryptUnprotectData(
                blob, self._entropy(name), None, None, CRYPTPROTECT_UI_FORBIDDEN
            )
        except pywintypes.error as error:
            raise _failure("CryptUnprotectData", error) from None
        return bytes(value)

    def delete(self, name: str) -> bool:
        """Remove the file; True if it existed."""
        validate_entry_name(name)
        try:
            self._path(name).unlink()
        except FileNotFoundError:
            return False
        except OSError:
            raise VaultUnavailableError("the DPAPI overflow file could not be removed") from None
        return True

    def names(self) -> tuple[str, ...]:
        """The entry names that have a file in the directory, for this namespace."""
        stem = f"{OVERFLOW_FILE_PREFIX}{self._namespace}{OVERFLOW_PART_SEPARATOR}"
        try:
            files = sorted(self._directory.glob(f"{stem}*{OVERFLOW_FILE_SUFFIX}"))
        except OSError:
            raise VaultUnavailableError(
                "the DPAPI overflow directory could not be listed"
            ) from None
        found: list[str] = []
        for file in files:
            name = file.name.removeprefix(stem).removesuffix(OVERFLOW_FILE_SUFFIX)
            try:
                found.append(validate_entry_name(name))
            except ValueError:
                continue
        return tuple(found)


class WindowsVault:
    """A ``Vault`` on the Credential Manager of the current Windows user."""

    def __init__(
        self,
        namespace: str = DEFAULT_NAMESPACE,
        *,
        overflow_dir: Path | None = None,
        backend: CredentialBackend | None = None,
    ) -> None:
        """Create a vault under ``namespace``.

        Args:
            namespace: first element of every target; tests pass a random one.
            overflow_dir: directory for DPAPI files that hold values above the blob limit; None
                means such a value is refused.
            backend: the Credential Manager access; None selects the real one.
        """
        self._namespace = validate_namespace(namespace)
        self._backend: CredentialBackend = (
            backend if backend is not None else Win32CredentialBackend()
        )
        self._overflow = (
            DpapiFileStore(overflow_dir, self._namespace) if overflow_dir is not None else None
        )

    @property
    def namespace(self) -> str:
        """The namespace of this vault."""
        return self._namespace

    def target_name(self, name: str) -> str:
        """The unique, namespaced Credential Manager target of an entry."""
        return target_name(self._namespace, name)

    def store(self, name: str, secret: Secret) -> None:
        """Store ``secret`` under ``name`` (a credential, or a DPAPI file when it is too large)."""
        target = self.target_name(name)
        with secret.view() as window:
            text = base64.b64encode(window).decode("ascii")
            if len(text) * BYTES_PER_UTF16_CHAR <= CRED_BLOB_LIMIT_BYTES:
                self._backend.write(target, text)
                if self._overflow is not None:
                    self._overflow.delete(name)
                return
            if self._overflow is None:
                raise SecretTooLargeError(
                    "the value does not fit a Credential Manager blob and no DPAPI overflow "
                    "directory is configured"
                )
            self._overflow.write(name, bytes(window))
        self._backend.delete(target)

    def fetch(self, name: str) -> Secret:
        """Return the stored value as a new ``Secret``."""
        target = self.target_name(name)
        text = self._backend.read(target)
        if text is not None:
            try:
                return Secret(base64.b64decode(text, validate=True))
            except binascii.Error:
                raise VaultUnavailableError("a stored entry is not in the vault format") from None
        if self._overflow is not None:
            value = self._overflow.read(name)
            if value is not None:
                return Secret(value)
        raise SecretNotFoundError(f"no entry named {printable_name(name)}")

    def exists(self, name: str) -> bool:
        """True when a credential or an overflow file exists for ``name``.

        This READS the credential: ``CredRead`` has no existence-only form, so the blob (for a
        private key, its base64 text) is loaded into an ordinary ``str`` that cannot be wiped and
        stays in the heap until the allocator reuses it. Do not call it for an entry whose value a
        command promises not to load; ask for a public record instead (``KeyManager`` does).
        """
        target = self.target_name(name)
        if self._backend.read(target) is not None:
            return True
        return self._overflow is not None and name in self._overflow.names()

    def delete(self, name: str) -> bool:
        """Remove the credential and any overflow file of ``name``; True if either existed."""
        target = self.target_name(name)
        removed = self._backend.delete(target)
        if self._overflow is not None:
            removed = self._overflow.delete(name) or removed
        return removed

    def names(self, prefix: str = "") -> tuple[str, ...]:
        """The entry names of this namespace that start with ``prefix``, sorted.

        Entries of the namespace whose name is outside ``ENTRY_NAME_PATTERN`` are not listed.
        """
        head = f"{self._namespace}{TARGET_SEPARATOR}"
        found: set[str] = set()
        for target in self._backend.targets(f"{head}{validate_prefix(prefix)}"):
            if not target.startswith(head):
                continue
            try:
                found.add(validate_entry_name(target.removeprefix(head)))
            except ValueError:
                continue
        if self._overflow is not None:
            found.update(self._overflow.names())
        return tuple(sorted(name for name in found if name.startswith(prefix)))

    def __repr__(self) -> str:
        """The namespace and whether the overflow is configured; never a value."""
        return (
            f"WindowsVault(namespace={self._namespace!r}, "
            f"overflow={'on' if self._overflow is not None else 'off'})"
        )
