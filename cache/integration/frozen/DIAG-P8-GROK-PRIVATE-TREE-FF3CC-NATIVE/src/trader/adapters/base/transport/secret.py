"""A secret value that renders as three asterisks everywhere.

Owner document: SECURITY.md section 12, rule 1 ("secret objects render as ``***``").

``Secret`` is what the transport accepts wherever a value must reach the wire but must never reach
a log, an exception, a repr or a dump: the API key header and the signature of a signed query.
The value is read in exactly one way, ``reveal()``, and only at the last step before the bytes are
written (``wire.py``). It cannot be pickled, copied into a different type by accident, or
formatted.
"""

import hmac
from typing import NoReturn, Self

from trader.config.secret_scan import REDACTED


class Secret:
    """An immutable string whose text is hidden from ``repr``, ``str`` and ``format``."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        """Wrap ``value``.

        Raises:
            ValueError: ``value`` is empty (an empty credential is a configuration mistake).
        """
        if not value:
            raise ValueError("a secret must not be empty")
        object.__setattr__(self, "_value", value)

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        """Wrap UTF-8 bytes, such as the value a Vault secret reveals.

        Raises:
            ValueError: ``raw`` is empty or not valid UTF-8.
        """
        return cls(raw.decode("utf-8"))

    def reveal(self) -> str:
        """The wrapped text. Call it only where the value is written to the wire."""
        value: str = object.__getattribute__(self, "_value")
        return value

    def __setattr__(self, name: str, value: object) -> NoReturn:
        """A secret never changes."""
        raise AttributeError("Secret is immutable")

    def __delattr__(self, name: str) -> NoReturn:
        """A secret never changes."""
        raise AttributeError("Secret is immutable")

    def __repr__(self) -> str:
        """``Secret(***)``."""
        return f"Secret({REDACTED})"

    def __str__(self) -> str:
        """``***``."""
        return REDACTED

    def __format__(self, format_spec: str) -> str:
        """``***`` whatever the format specification."""
        return REDACTED

    def __eq__(self, other: object) -> bool:
        """Equal when both wrap the same text; compared in constant time."""
        if not isinstance(other, Secret):
            return NotImplemented
        return hmac.compare_digest(self.reveal().encode("utf-8"), other.reveal().encode("utf-8"))

    def __hash__(self) -> int:
        """Hash of the wrapped text (str hashes are salted per process)."""
        return hash(self.reveal())

    def __reduce__(self) -> NoReturn:
        """Refuse pickling: a secret must not be written anywhere by a serializer."""
        raise TypeError("Secret cannot be pickled")

    def __copy__(self) -> "Secret":
        """A secret is immutable, so a copy is the same object."""
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> "Secret":
        """A secret is immutable, so a deep copy is the same object."""
        return self
