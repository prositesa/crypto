# SI3 portable contract; inherited platform docstrings below are historical provenance.
# InMemoryVault is a test fake. No encrypted file backend or production wiring is added.
"""``InMemoryVault``: the fake Vault for tests. It stores nothing outside the process.

Owner document: SECURITY.md section 4 (the Vault interface), GLOSSARY.md 2.2.
Filled in: Phase 2 (AR-P-02, Vault).

It applies the same name and namespace rules and raises the same refusals as ``WindowsVault``, so a
test that passes against this fake exercises the same contract. It is for tests and for dry runs;
it loses everything when the process ends, so no production composition may select it (the
Windows vault is chosen by the composition root of ``core``).
"""

from threading import Lock

from trader_safebox.vault.errors import SecretNotFoundError
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.vault import (
    DEFAULT_NAMESPACE,
    printable_name,
    target_name,
    validate_entry_name,
    validate_namespace,
    validate_prefix,
)


class InMemoryVault:
    """A ``Vault`` that keeps its entries in a dictionary of bytes."""

    def __init__(self, namespace: str = DEFAULT_NAMESPACE) -> None:
        """Create an empty vault under ``namespace``."""
        self._namespace = validate_namespace(namespace)
        self._entries: dict[str, bytes] = {}
        self._lock = Lock()

    @property
    def namespace(self) -> str:
        """The namespace of this vault."""
        return self._namespace

    def target_name(self, name: str) -> str:
        """The namespaced target of an entry."""
        return target_name(self._namespace, name)

    def store(self, name: str, secret: Secret) -> None:
        """Store a copy of ``secret`` under ``name``, replacing an existing entry."""
        validate_entry_name(name)
        value = secret.reveal()
        with self._lock:
            self._entries[name] = value

    def fetch(self, name: str) -> Secret:
        """Return a new ``Secret`` with the stored value."""
        validate_entry_name(name)
        with self._lock:
            value = self._entries.get(name)
        if value is None:
            raise SecretNotFoundError(f"no entry named {printable_name(name)}")
        return Secret(value)

    def exists(self, name: str) -> bool:
        """True when ``name`` is stored."""
        validate_entry_name(name)
        with self._lock:
            return name in self._entries

    def delete(self, name: str) -> bool:
        """Remove ``name``; True if it was stored."""
        validate_entry_name(name)
        with self._lock:
            return self._entries.pop(name, None) is not None

    def names(self, prefix: str = "") -> tuple[str, ...]:
        """The stored names that start with ``prefix``, sorted."""
        validate_prefix(prefix)
        with self._lock:
            return tuple(sorted(name for name in self._entries if name.startswith(prefix)))

    def __repr__(self) -> str:
        """The namespace and the number of entries; never a value."""
        with self._lock:
            count = len(self._entries)
        return f"InMemoryVault(namespace={self._namespace!r}, entries={count})"
