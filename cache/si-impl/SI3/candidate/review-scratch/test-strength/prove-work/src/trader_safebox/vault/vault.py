# SI3 portable contract; inherited platform docstrings below are historical provenance.
# InMemoryVault is a test fake. No encrypted file backend or production wiring is added.
"""The ``Vault`` interface and the rules for entry names and namespaces.

Owner document: SECURITY.md section 4 and SC-D03 (secrets are stored by ``Vault`` only, entered at
    the hidden prompt of ``ctl secret set``, replaced by a second ``set``); GLOSSARY.md 2.2
    (``Vault``: reads exchange secrets from Credential Manager or the DPAPI file; used by ``core``
    only); CRED-01 (generic credentials, target names namespaced in ``sec.target.*``).
Filled in: Phase 2 (AR-P-02, Vault).

An entry NAME is the logical name that configuration holds in ``sec.target.<name>`` (target names
only, never values: SECURITY.md section 4). It must be storable there, so it follows the same
pattern as that key's value (``trader.config.keys``, engineering bound EB-08). The store maps a
name to a unique, namespaced target ``<namespace>/<name>``; the namespace separates this
installation from every other program that uses the Credential Manager and, in tests, a random
namespace separates a test from the user's real entries.
"""

import re
from typing import Final, Protocol

from trader_safebox.vault.errors import InvalidNameError
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.secret_scan import redact_name

# EB-08: the pattern of the value of a ``sec.target.<name>`` key (src/trader/config/keys.py).
ENTRY_NAME_PATTERN: Final = r"^[a-z][a-z0-9_]{1,40}$"

# A prefix for ``Vault.names``: any beginning of an entry name, so it is never a wildcard.
PREFIX_PATTERN: Final = r"^[a-z0-9_]{0,41}$"

# A namespace is the first path element of every target. Lower-case letters, digits, "_", "-" and
# "." only, so it is safe in a Credential Manager target, in a file name and in a wildcard filter.
NAMESPACE_PATTERN: Final = r"^[a-z][a-z0-9_.-]{2,63}$"

# The namespace of the real installation. Tests never use it (they use ``trader-test-<random>``).
DEFAULT_NAMESPACE: Final = "trader"
TARGET_SEPARATOR: Final = "/"


def fits_pattern(pattern: str, value: object) -> bool:
    """True when ``value`` is a string that ``pattern`` matches completely."""
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def validate_entry_name(name: str) -> str:
    """Return ``name`` when it is an acceptable entry name.

    Raises:
        InvalidNameError: the name does not match ``ENTRY_NAME_PATTERN``. The text is not echoed.
    """
    if not fits_pattern(ENTRY_NAME_PATTERN, name):
        raise InvalidNameError(
            "invalid entry name: use 2 to 41 characters, a-z 0-9 and underscore, "
            "starting with a letter"
        )
    return name


def validate_prefix(prefix: str) -> str:
    """Return ``prefix`` when it can begin an entry name (empty is allowed).

    Raises:
        InvalidNameError: the prefix has other characters. A wildcard is not accepted: the prefix
            becomes part of a Credential Manager filter.
    """
    if not fits_pattern(PREFIX_PATTERN, prefix):
        raise InvalidNameError("invalid prefix: use a-z 0-9 and underscore only")
    return prefix


def validate_namespace(namespace: str) -> str:
    """Return ``namespace`` when it is acceptable.

    Raises:
        InvalidNameError: the namespace does not match ``NAMESPACE_PATTERN``.
    """
    if not fits_pattern(NAMESPACE_PATTERN, namespace):
        raise InvalidNameError(
            "invalid namespace: use 3 to 64 characters, a-z 0-9 underscore hyphen and dot, "
            "starting with a letter"
        )
    return namespace


def target_name(namespace: str, name: str) -> str:
    """The unique, namespaced target ``<namespace>/<name>`` of an entry."""
    return f"{validate_namespace(namespace)}{TARGET_SEPARATOR}{validate_entry_name(name)}"


def printable_name(name: str) -> str:
    """``name`` as it may appear in a message: a secret-looking name is shown as ``***``."""
    return redact_name(name)


class Vault(Protocol):
    """Stores and returns named secrets. No method returns a secret in a printable form.

    Implementations: ``WindowsVault`` (Credential Manager, with a DPAPI file for a value that does
    not fit a credential blob) and ``InMemoryVault`` (tests). Every implementation applies the
    same name rules and raises the refusals of ``trader_safebox.vault.errors``.
    """

    @property
    def namespace(self) -> str:
        """The namespace that all targets of this vault live under."""

    def target_name(self, name: str) -> str:
        """The namespaced target of an entry, for example to record it under ``sec.target.*``."""

    def store(self, name: str, secret: Secret) -> None:
        """Store ``secret`` under ``name``, replacing an existing entry (SC-D03 (5)).

        The vault copies the value; the caller's ``Secret`` is not consumed and not wiped.
        """

    def fetch(self, name: str) -> Secret:
        """Return a new ``Secret`` holding the stored value. The caller wipes it.

        Raises:
            SecretNotFoundError: no entry of that name exists.
        """

    def exists(self, name: str) -> bool:
        """True when an entry of that name exists. The value is not read into a ``Secret``."""

    def delete(self, name: str) -> bool:
        """Remove the entry. Returns True if it existed."""

    def names(self, prefix: str = "") -> tuple[str, ...]:
        """The entry names of this namespace that start with ``prefix``, sorted."""
