"""One installed private publication, read by the original anchored asset owner.

The HTTP lifetime retains immutable metadata after all loader descriptors close.
This internal asset is never a static route, public bundle or runtime cache.
"""

from __future__ import annotations

from typing import Final

from trader_dash.assets import PortalAssetsHeldError, _load, _Spec
from trader_domain.portal_library import (
    LibraryPage,
    LibraryPublicationError,
    LibraryQuery,
    decode_library,
)
from trader_domain.portal_security import ResponseKind

LIBRARY_SHA256: Final = "23f95d4a744fa8839a221fd29596273d1b7efdb6828008f60a23d01f13036c3f"
LIBRARY_BYTES: Final = 2_874_503
_SPECS: Final = (
    _Spec(
        ("library.json",),
        "private-library",
        LIBRARY_SHA256,
        LIBRARY_BYTES,
        "application/json",
        ResponseKind.API,
    ),
)


class PortalLibrary:
    """Load once inside the owned runtime; query the original immutable catalogue."""

    __slots__ = ("_catalogue",)

    def __init__(self) -> None:
        try:
            entries = _load(_SPECS, packaged_parts=("private",))
            self._catalogue = decode_library(entries[0].body)
        except (OSError, LibraryPublicationError) as primary:
            raise PortalAssetsHeldError from primary

    @property
    def version(self) -> str:
        return self._catalogue.version

    def query(self, query: LibraryQuery) -> LibraryPage:
        return self._catalogue.page(query)
