"""Neutral read port for the original catalogue's complete encoded DATA.

The optional cursor is bounded JSON containing the original page's ``cut`` and
``next_after`` as ``{"cut": ..., "after": ...}``. It is historical pagination
DATA, never a fresh approval, current restriction or permission. The Core owner
validates it against the original audit and immutable registration records.
"""

from typing import Protocol


class PromotionCatalogueReadPort(Protocol):
    async def read_catalogue(
        self,
        *,
        cursor: bytes | None,
        limit: int,
        max_bytes: int,
        deadline_ns: int,
    ) -> bytes:
        """Return the SAME native page.canonical_bytes(), within caller bounds."""
        ...
