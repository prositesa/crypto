"""Neutral read port for the original catalogue's complete encoded DATA.

The optional cursor is bounded JSON containing the original page's ``cut`` and
``next_after`` as ``{"cut": ..., "after": ...}``. It is historical pagination
DATA, never a fresh approval, current restriction or permission. The Core owner
validates it against the original audit and immutable registration records.
"""

from typing import Protocol


class CatalogueCursorError(ValueError):
    """The caller's pagination cut, cursor or read bound is invalid."""

    def __init__(self, message: str = "PROMOTION_CATALOGUE_CURSOR_DOCUMENT_REQUIRED") -> None:
        super().__init__(message)


class CatalogueBudgetError(ValueError):
    """A complete next item or its original source proof exceeds the read budget."""


class CatalogueUnavailableError(RuntimeError):
    """The native catalogue's required original owner is unavailable."""


class PromotionCatalogueReadPort(Protocol):
    async def read_catalogue(
        self,
        *,
        cursor: bytes | None,
        limit: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> bytes:
        """Return the SAME native page.canonical_bytes(), within caller bounds.

        Cursor, budget and unavailable failures use the canonical types above.
        Original audit-integrity and deadline errors propagate unchanged.
        """
        ...
