"""Closed account GET selectors and their private JSON envelope.

The cursor token is only a reversible encoding of the original native cursor;
it creates no cursor, financial total, device grant, clock or authority. The
HTTP owner supplies current paired admission and its own request identifier.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Final
from urllib.parse import parse_qsl

from pydantic import ValidationError

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import MAX_FRAME_BYTES
from trader_domain.portal_account_wire import (
    ACCOUNT_PAGE_MAX,
    AccountReadCursor,
    AccountReadRefusedV2,
    AccountReadReplyV2,
    AccountReadRequestV2,
    AccountReadResponseV2,
    AccountReadVerb,
    validate_account_response,
)
from trader_domain.venues import VenueId

_ROUTES: Final[dict[str, AccountReadVerb]] = {
    "/api/v2/account/balances": "account.balances",
    "/api/v2/account/income": "account.income",
    "/api/v2/account/fills": "account.fills",
    "/api/v2/account/orders": "account.orders",
}
ACCOUNT_READ_ROUTES: Final = frozenset(_ROUTES)
# Engineering envelope for encoded selectors, independent of account row count.
MAX_ACCOUNT_QUERY_BYTES: Final = 65_536
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)
_CURSOR: Final = re.compile(r"[A-Za-z0-9_-]+", re.ASCII)
_BAD_ESCAPE: Final = re.compile(rb"%(?![0-9a-fA-F]{2})")


def _query_require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED")


def account_cursor_token(cursor: AccountReadCursor | None) -> str | None:
    if cursor is None:
        return None
    body = canonical_bytes(cursor.model_dump(mode="json"))
    return base64.urlsafe_b64encode(body).rstrip(b"=").decode("ascii")


def _cursor(text: str) -> AccountReadCursor:
    if not _CURSOR.fullmatch(text):
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED")
    try:
        body = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
        parsed = AccountReadCursor.model_validate_json(body, strict=True)
    except (binascii.Error, ValidationError, ValueError):
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED") from None
    if account_cursor_token(parsed) != text:
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED")
    return parsed


def account_http_query(path: str, raw: bytes, *, request_id: str) -> AccountReadRequestV2:
    """Decode only the four native LIVE reads; unknown/duplicate fields refuse."""
    if path not in ACCOUNT_READ_ROUTES or len(raw) > MAX_ACCOUNT_QUERY_BYTES:
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED")
    if _BAD_ESCAPE.search(raw) is not None:
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED")
    try:
        pairs = parse_qsl(
            raw.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=5,
        )
        fields: dict[str, object] = {
            "v": 2,
            "request_id": request_id,
            "verb": _ROUTES[path],
            "book": "LIVE",
            "venue_id": None,
            "from_ms": None,
            "to_ms": None,
            "limit": ACCOUNT_PAGE_MAX,
            "cursor": None,
        }
        seen: set[str] = set()
        for name, text in pairs:
            _query_require(
                condition=name not in seen
                and name in {"venue_id", "from_ms", "to_ms", "limit", "cursor"}
            )
            seen.add(name)
            if name in {"from_ms", "to_ms", "limit"}:
                _query_require(condition=_INTEGER.fullmatch(text) is not None)
                fields[name] = int(text)
            elif name == "venue_id":
                fields[name] = VenueId(text)
            else:
                fields[name] = _cursor(text)
        return AccountReadRequestV2.model_validate(fields, strict=True)
    except (UnicodeError, ValidationError, ValueError):
        raise ValueError("PORTAL_ACCOUNT_QUERY_REFUSED") from None


def account_http_response(
    request: AccountReadRequestV2, response: AccountReadResponseV2
) -> tuple[int, bytes]:
    """Retain the native query/cut/refusal and encode its one original cursor."""
    validate_account_response(request, response)
    status = 200
    cursor = None
    if isinstance(response, AccountReadReplyV2):
        cursor = account_cursor_token(response.next_cursor)
    elif response.detail == "CURSOR_CHANGED":
        status = 409
    elif response.code is PortalRefusalCode.PEER_REFUSED:
        status = 403
    elif response.code is PortalRefusalCode.LIMIT:
        status = 413
    elif response.code is PortalRefusalCode.BAD_REQUEST:
        status = 400
    else:
        status = 503
    body = canonical_bytes(
        {
            "projection": "private-account/v2",
            "data": response.model_dump(mode="json"),
            "next_cursor": cursor,
        }
    )
    if len(body) > MAX_FRAME_BYTES:
        # Never truncate a financial page or silently omit its continuation.
        refusal = AccountReadRefusedV2(
            v=2,
            request_id=request.request_id,
            verb="refused",
            code=PortalRefusalCode.LIMIT,
            detail="LIMIT",
        )
        return account_http_response(request, refusal)
    return status, body
