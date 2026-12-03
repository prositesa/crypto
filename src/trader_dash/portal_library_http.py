"""Closed paired metadata GET selectors over the installed private library."""

from __future__ import annotations

import base64
import binascii
import re
from typing import TYPE_CHECKING, Final
from urllib.parse import parse_qsl

from pydantic import ValidationError

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.portal_library import (
    LibraryCursor,
    LibraryFilters,
    LibraryQuery,
    LibraryQueryError,
    LibraryRefusalCode,
    encode_library_page,
)

if TYPE_CHECKING:
    from trader_dash.portal_library import PortalLibrary

LIBRARY_READ_ROUTES: Final = frozenset({"/api/v2/library/cards", "/api/v2/library/methods"})
# A cursor is contained in a complete bounded page. Its unpadded base64url
# continuation must fit with the optional original version and maximum limit.
MAX_LIBRARY_QUERY_BYTES: Final = (
    4 * ((MAX_FRAME_BYTES + 2) // 3) + len("cursor=&limit=128&version=") + 64
)
_FILTERS: Final = frozenset(LibraryFilters.model_fields)
_SELECTORS: Final = _FILTERS | {"cursor", "version", "limit"}
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)
_TOKEN: Final = re.compile(r"[A-Za-z0-9_-]+", re.ASCII)
_BAD_ESCAPE: Final = re.compile(rb"%(?![0-9a-fA-F]{2})")


def _require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("PORTAL_LIBRARY_QUERY_REFUSED")


def library_cursor_token(cursor: LibraryCursor | None) -> str | None:
    if cursor is None:
        return None
    return (
        base64.urlsafe_b64encode(canonical_bytes(cursor.model_dump(mode="json")))
        .rstrip(b"=")
        .decode("ascii")
    )


def _cursor(text: str) -> LibraryCursor:
    _require(condition=_TOKEN.fullmatch(text) is not None)
    try:
        raw = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
        loads_strict(raw)
        cursor = LibraryCursor.model_validate_json(raw, strict=True)
    except (binascii.Error, ValidationError, ValueError):
        raise ValueError("PORTAL_LIBRARY_QUERY_REFUSED") from None
    _require(condition=library_cursor_token(cursor) == text)
    return cursor


def library_http_query(path: str, raw: bytes) -> LibraryQuery:
    """The route fixes resource; opaque cursors retain their original scope."""
    _require(
        condition=path in LIBRARY_READ_ROUTES
        and len(raw) <= MAX_LIBRARY_QUERY_BYTES
        and _BAD_ESCAPE.search(raw) is None
    )
    try:
        pairs = parse_qsl(
            raw.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=len(_SELECTORS),
        )
        fields: dict[str, object] = {
            "resource": "cards" if path.endswith("/cards") else "methods",
        }
        filters: dict[str, object] = {}
        cursor = None
        seen: set[str] = set()
        for name, text in pairs:
            _require(condition=name in _SELECTORS and name not in seen)
            seen.add(name)
            if name == "cursor":
                cursor = _cursor(text)
            elif name in {"limit", "batch"}:
                _require(condition=_INTEGER.fullmatch(text) is not None)
                if name == "batch":
                    filters[name] = int(text)
                else:
                    fields[name] = int(text)
            elif name in _FILTERS:
                filters[name] = text
            else:
                fields[name] = text
        fields["cursor"] = cursor
        # Omission carries the exact filters in the cursor. Any explicit filter
        # instead creates the complete requested scope, checked by the original catalogue.
        fields["filters"] = (
            cursor.filters
            if cursor is not None and not filters
            else LibraryFilters.model_validate(filters, strict=True)
        )
        return LibraryQuery.model_validate(fields, strict=True)
    except (UnicodeError, ValidationError, ValueError):
        raise ValueError("PORTAL_LIBRARY_QUERY_REFUSED") from None


def library_http_response(
    catalogue: PortalLibrary | None, query: LibraryQuery
) -> tuple[int, bytes]:
    if catalogue is None:
        return 503, canonical_bytes({"projection": "private-library/v1", "code": "UNAVAILABLE"})
    try:
        # This is already the entire original wrapper. Its full encoded size is
        # checked by L0; do not return a partial row or add an unchecked wrapper.
        return 200, encode_library_page(catalogue.query(query))
    except LibraryQueryError as error:
        status = {
            LibraryRefusalCode.BAD_REQUEST: 400,
            LibraryRefusalCode.CURSOR_CHANGED: 409,
            LibraryRefusalCode.LIMIT: 413,
        }[error.code]
        return status, canonical_bytes(
            {"projection": "private-library/v1", "code": error.code.value}
        )
