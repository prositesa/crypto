"""Closed recovery GET selectors over the original PAPER publication cursor."""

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
from trader_domain.portal_recovery_wire import (
    RECOVERY_PAGE_MAX,
    RecoveryCursorV2,
    RecoveryQueryV2,
    RecoveryReadRefusedV2,
    RecoveryReadReplyV2,
    RecoveryReadRequestV2,
    RecoveryReadResponseV2,
    validate_recovery_response,
)

RECOVERY_READ_PATH: Final = "/api/v2/recovery/observations"
# Same engineering selector envelope as the existing account/learning reads.
MAX_RECOVERY_QUERY_BYTES: Final = 65_536
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)
_CURSOR: Final = re.compile(r"[A-Za-z0-9_-]+", re.ASCII)
_BAD_ESCAPE: Final = re.compile(rb"%(?![0-9a-fA-F]{2})")


def _query_require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("PORTAL_RECOVERY_QUERY_REFUSED")


def recovery_cursor_token(cursor: RecoveryCursorV2 | None) -> str | None:
    """Reversibly carry the original dual cut and outbox/audit continuation."""
    if cursor is None:
        return None
    return (
        base64.urlsafe_b64encode(canonical_bytes(cursor.model_dump(mode="python")))
        .rstrip(b"=")
        .decode("ascii")
    )


def _cursor(text: str) -> RecoveryCursorV2:
    if _CURSOR.fullmatch(text) is None:
        raise ValueError("PORTAL_RECOVERY_QUERY_REFUSED")
    try:
        raw = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
        value = RecoveryCursorV2.model_validate_json(raw, strict=True)
    except (binascii.Error, ValidationError, ValueError):
        raise ValueError("PORTAL_RECOVERY_QUERY_REFUSED") from None
    if recovery_cursor_token(value) != text:
        raise ValueError("PORTAL_RECOVERY_QUERY_REFUSED")
    return value


def recovery_http_query(raw: bytes, *, request_id: str) -> RecoveryReadRequestV2:
    if len(raw) > MAX_RECOVERY_QUERY_BYTES or _BAD_ESCAPE.search(raw) is not None:
        raise ValueError("PORTAL_RECOVERY_QUERY_REFUSED")
    try:
        pairs = parse_qsl(
            raw.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=2,
        )
        limit, cursor = RECOVERY_PAGE_MAX, None
        seen: set[str] = set()
        for name, text in pairs:
            _query_require(condition=name in {"limit", "cursor"} and name not in seen)
            seen.add(name)
            if name == "limit":
                _query_require(condition=_INTEGER.fullmatch(text) is not None)
                limit = int(text)
            else:
                cursor = _cursor(text)
        return RecoveryReadRequestV2(
            v=2,
            request_id=request_id,
            verb="recovery.observations",
            book="PAPER",
            query=RecoveryQueryV2(limit=limit, cursor=cursor),
        )
    except (UnicodeError, ValidationError, ValueError):
        raise ValueError("PORTAL_RECOVERY_QUERY_REFUSED") from None


def recovery_http_response(
    request: RecoveryReadRequestV2, response: RecoveryReadResponseV2
) -> tuple[int, bytes]:
    validate_recovery_response(request, response)
    status, cursor = 200, None
    if isinstance(response, RecoveryReadReplyV2):
        cursor = recovery_cursor_token(response.next_cursor)
    elif response.detail == "CURSOR_CHANGED":
        status = 409
    else:
        status = {
            PortalRefusalCode.PEER_REFUSED: 403,
            PortalRefusalCode.LIMIT: 413,
            PortalRefusalCode.BAD_REQUEST: 400,
        }.get(response.code, 503)
    # Python mode lets the original observation serializer retain native money
    # strings, arbitrary original integers and nullable facts exactly.
    body = canonical_bytes(
        {
            "projection": "private-recovery/v2",
            "data": response.model_dump(mode="python"),
            "next_cursor": cursor,
        }
    )
    if len(body) > MAX_FRAME_BYTES:
        return recovery_http_response(
            request,
            RecoveryReadRefusedV2(
                v=2,
                request_id=request.request_id,
                verb="refused",
                request_verb="recovery.observations",
                book="PAPER",
                code=PortalRefusalCode.LIMIT,
                detail="LIMIT",
            ),
        )
    return status, body
