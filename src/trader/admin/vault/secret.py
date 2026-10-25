"""``Secret``: a secret value that cannot be printed, logged, pickled or compared by timing.

Owner document: SECURITY.md section 12 ("secret objects render as ``***``"), section 4, SC-D03.
Filled in: Phase 2 (AR-P-02, Vault).

What this class does:
    * ``repr``, ``str``, ``format``, ``%`` formatting and f-strings all give ``***``;
    * pickling, ``copy`` and ``deepcopy`` are refused, so a secret cannot reach a cache, a queue or
      a snapshot by accident;
    * equality uses ``hmac.compare_digest`` (no early exit on the first differing byte);
    * the value lives in a ``bytearray`` that ``wipe`` overwrites with zeros in place, and that a
      ``with`` block, ``__del__`` and ``wipe`` all zeroise.

What Python does NOT allow, stated plainly (zeroisation is best effort, not a guarantee):
    * ``bytes`` and ``str`` are immutable. Every ``reveal()`` result, every ``str`` that ``getpass``
      returns, every ``bytes`` handed to ``Secret`` by its caller and every text that pywin32 needs
      for ``CredWrite`` is a copy that cannot be overwritten; it stays in the process heap until
      the allocator reuses the memory. Short lifetimes and ``del`` shrink the window; they do not
      close it.
    * ``cryptography`` keeps a loaded private key inside OpenSSL memory that this code cannot
      reach.
    * The interpreter or operating system may retain copies. Linux process hardening belongs to
      the composition root; this buffer class alone proves neither non-dumpability nor no swap.
      The retained Windows page-file limitation is historical (SECURITY.md SC-RV-12).
    * Code with sufficient rights, including the same Linux UID absent stronger isolation, can
      inspect this process's memory (SECURITY.md SC-T01). Nothing here is a defence against that;
      it only avoids making it easier. Windows is a development/test host, not runtime.
"""

import hmac
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final, NoReturn, Self

from trader.admin.vault.errors import EmptySecretError, SecretWipedError
from trader.config.secret_scan import REDACTED

TEXT_ENCODING: Final = "utf-8"
_NOT_COPYABLE: Final = "a Secret cannot be pickled or copied"


class Secret:
    """A secret value held in a zeroisable buffer. Its text form is always ``***``."""

    __slots__ = ("_buffer", "_wiped")

    def __init__(self, value: bytes | bytearray | memoryview) -> None:
        """Copy ``value`` into a private buffer.

        The caller keeps its own object; if that is a ``bytearray``, wiping it is the caller's job.

        Raises:
            TypeError: ``value`` is not bytes-like (text must go through ``from_text``, and an
                integer would silently allocate a zero-filled buffer).
            EmptySecretError: ``value`` is empty.
        """
        if not isinstance(value, bytes | bytearray | memoryview):
            raise TypeError("a Secret is built from bytes; use Secret.from_text for text")
        buffer = bytearray(value)
        if not buffer:
            raise EmptySecretError("an empty value is not a secret")
        self._buffer = buffer
        self._wiped = False

    @classmethod
    def from_text(cls, text: str) -> Self:
        """Build a secret from text, encoded as UTF-8."""
        return cls(text.encode(TEXT_ENCODING))

    @property
    def byte_length(self) -> int:
        """The length of the value in bytes. The length is not treated as secret."""
        self._require_value()
        return len(self._buffer)

    @property
    def is_wiped(self) -> bool:
        """True once ``wipe`` has run."""
        return self._wiped

    def reveal(self) -> bytes:
        """Return an immutable COPY of the value. The copy cannot be zeroised: keep it short-lived.

        Raises:
            SecretWipedError: the secret was wiped.
        """
        self._require_value()
        return bytes(self._buffer)

    @contextmanager
    def view(self) -> Iterator[memoryview]:
        """Yield a read-only ``memoryview`` of the buffer without copying it.

        The view is released when the block ends; do not keep it.

        Raises:
            SecretWipedError: the secret was wiped.
        """
        self._require_value()
        window = memoryview(self._buffer).toreadonly()
        try:
            yield window
        finally:
            window.release()

    def wipe(self) -> None:
        """Overwrite the buffer with zeros in place. Safe to call twice."""
        buffer = getattr(self, "_buffer", None)
        if buffer is not None:
            buffer[:] = bytes(len(buffer))
        self._wiped = True

    def _require_value(self) -> None:
        if self._wiped:
            raise SecretWipedError("the secret was wiped")

    def __enter__(self) -> Self:
        """Enter a block that wipes the secret on exit."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Wipe the secret."""
        self.wipe()

    def __del__(self) -> None:
        """Best-effort zeroisation when the object is collected."""
        self.wipe()

    def __eq__(self, other: object) -> bool:
        """Constant-time comparison; a wiped secret equals nothing."""
        if not isinstance(other, Secret):
            return NotImplemented
        if self._wiped or other.is_wiped:
            return False
        with self.view() as mine, other.view() as theirs:
            return hmac.compare_digest(mine, theirs)

    def __hash__(self) -> NoReturn:
        """A secret is not hashable (it must not become a dictionary key or a set member)."""
        raise TypeError("a Secret is not hashable")

    def __repr__(self) -> str:
        """Always ``***``."""
        return REDACTED

    def __str__(self) -> str:
        """Always ``***``."""
        return REDACTED

    def __format__(self, format_spec: str) -> str:
        """Always ``***``, whatever the format specification."""
        del format_spec
        return REDACTED

    def __reduce__(self) -> NoReturn:
        """Refuse pickling."""
        raise TypeError(_NOT_COPYABLE)

    def __copy__(self) -> NoReturn:
        """Refuse copying."""
        raise TypeError(_NOT_COPYABLE)

    def __deepcopy__(self, memo: dict[int, object]) -> NoReturn:
        """Refuse deep copying."""
        del memo
        raise TypeError(_NOT_COPYABLE)
