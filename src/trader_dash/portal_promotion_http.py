"""Closed promotion GET selectors retaining the original V2 wire body exactly.

Success JSON is the SAME {v, request_id, verb, query, page_base64url} envelope;
refusal JSON retains its original V2 refusal fields. No outer projection or
second cursor is added. Decode page_base64url for the original native page;
only native has_more enables its cut/next_after continuation. Pairing, zero
request body, original Core deadline and response headers belong to the HTTP owner.
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import parse_qsl

from pydantic import ValidationError

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError
from trader_domain.portal_promotion_wire import (
    PROMOTION_PAGE_MAX,
    PromotionQueryV2,
    PromotionReadRefusedV2,
    PromotionReadRequestV2,
    PromotionReadResponseV2,
    encode_promotion_reply,
    validate_promotion_response,
)

PROMOTION_READ_PATH: Final = "/api/v2/promotion/catalogue"
# The same selector engineering bound as existing account/learning/recovery GETs.
MAX_PROMOTION_QUERY_BYTES: Final = 65_536
_INTEGER: Final = re.compile(r"(?:0|[1-9][0-9]{0,18})", re.ASCII)
_BAD_ESCAPE: Final = re.compile(rb"%(?![0-9a-fA-F]{2})")


def _query_require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("PORTAL_PROMOTION_QUERY_REFUSED")


def promotion_http_query(path: str, raw: bytes, *, request_id: str) -> PromotionReadRequestV2:
    """Only limit and the original canonical base64url cursor may be selected."""
    if (
        path != PROMOTION_READ_PATH
        or type(raw) is not bytes
        or len(raw) > MAX_PROMOTION_QUERY_BYTES
        or _BAD_ESCAPE.search(raw) is not None
    ):
        raise ValueError("PORTAL_PROMOTION_QUERY_REFUSED")
    try:
        pairs = parse_qsl(
            raw.decode("ascii"),
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=2,
        )
        limit, cursor = PROMOTION_PAGE_MAX, None
        seen: set[str] = set()
        for name, text in pairs:
            _query_require(condition=name in {"limit", "cursor"} and name not in seen)
            seen.add(name)
            if name == "limit":
                _query_require(condition=_INTEGER.fullmatch(text) is not None)
                limit = int(text)
            else:
                cursor = text
        return PromotionReadRequestV2(
            v=2,
            request_id=request_id,
            verb="promotion.catalogue",
            query=PromotionQueryV2(limit=limit, cursor=cursor),
        )
    except (UnicodeError, ValidationError, ValueError, WireError):
        raise ValueError("PORTAL_PROMOTION_QUERY_REFUSED") from None


def promotion_http_response(
    request: PromotionReadRequestV2, response: PromotionReadResponseV2
) -> tuple[int, bytes]:
    """Return the exact framed-wire JSON body, preserving its independent bound."""
    validate_promotion_response(request, response)
    status = 200
    if isinstance(response, PromotionReadRefusedV2):
        status = (
            409
            if response.detail == "CURSOR_CHANGED"
            else {
                PortalRefusalCode.PEER_REFUSED: 403,
                PortalRefusalCode.LIMIT: 413,
                PortalRefusalCode.BAD_REQUEST: 400,
            }.get(response.code, 503)
        )
    try:
        body = encode_promotion_reply(response)[FRAME_HEADER_BYTES:]
    except WireError:
        refusal = PromotionReadRefusedV2(
            v=2,
            request_id=request.request_id,
            verb="refused",
            request_verb="promotion.catalogue",
            code=PortalRefusalCode.LIMIT,
            detail="LIMIT",
        )
        return 413, encode_promotion_reply(refusal)[FRAME_HEADER_BYTES:]
    return status, body
