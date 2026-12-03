"""Closed metadata READ carrying the original promotion page's exact encoded DATA.

The native source owns its schema, cut and registration validation. This envelope
checks framing and pagination bindings without cloning native promotion models.
It supplies no timestamp, current stage, approval or financial authority.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Annotated, Final, Literal, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError, frame_length

PROMOTION_PAGE_MAX: Final = 64
PROMOTION_WIRE_VERSION: Final = 2
_RequestId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
]
_Encoded = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=MAX_FRAME_BYTES)]
_BASE64URL: Final = re.compile(r"[A-Za-z0-9_-]+")
_PAGE_KEYS: Final = frozenset({"cut", "items", "next_after", "has_more"})
_CURSOR_KEYS: Final = frozenset({"cut", "after"})


def _base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unbase64url(value: str) -> bytes:
    if type(value) is not str or not 0 < len(value) <= MAX_FRAME_BYTES:
        raise WireError("bounded native promotion bytes are required")
    if _BASE64URL.fullmatch(value) is None:
        raise WireError("canonical unpadded base64url is required")
    try:
        data = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        raise WireError("invalid promotion base64url") from None
    if _base64url(data) != value:
        raise WireError("noncanonical promotion base64url")
    return data


def _document(data: bytes, keys: frozenset[str]) -> dict[str, object]:
    if type(data) is not bytes or not 0 < len(data) <= MAX_FRAME_BYTES:
        raise WireError("bounded original promotion document is required")
    try:
        value = loads_strict(data)
        if not isinstance(value, dict) or frozenset(value) != keys:
            raise WireError("the original promotion document shape differs")
        if canonical_bytes(value) != data:
            raise WireError("noncanonical original promotion document")
    except CanonicalJsonError:
        raise WireError("invalid original promotion document") from None
    return cast("dict[str, object]", value)


def _cursor_document(data: bytes) -> dict[str, object]:
    cursor = _document(data, _CURSOR_KEYS)
    if not isinstance(cursor["cut"], dict) or (
        cursor["after"] is not None and not isinstance(cursor["after"], dict)
    ):
        raise WireError("the native continuation retains its original cut and after")
    return cursor


def _page_document(data: bytes) -> dict[str, object]:
    page = _document(data, _PAGE_KEYS)
    items = page["items"]
    if (
        not isinstance(page["cut"], dict)
        or not isinstance(items, list)
        or len(items) > PROMOTION_PAGE_MAX
        or any(not isinstance(item, dict) for item in items)
        or (page["next_after"] is not None and not isinstance(page["next_after"], dict))
        or type(page["has_more"]) is not bool
    ):
        raise WireError("the original promotion page envelope differs")
    if page["has_more"] and (not items or page["next_after"] is None):
        raise WireError("an original continuing page must make progress")
    return page


class _Closed(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid", allow_inf_nan=False)


class PromotionQueryV2(_Closed):
    limit: Annotated[int, Field(strict=True, ge=1, le=PROMOTION_PAGE_MAX)]
    cursor: _Encoded | None

    @field_validator("cursor")
    @classmethod
    def original_cursor(cls, value: str | None) -> str | None:
        if value is not None:
            _cursor_document(_unbase64url(value))
        return value


def promotion_cursor_bytes(query: PromotionQueryV2) -> bytes | None:
    return None if query.cursor is None else _unbase64url(query.cursor)


class _Wire(_Closed):
    v: Literal[2]

    @field_validator("v", mode="before")
    @classmethod
    def native_version(cls, value: object) -> object:
        if type(value) is not int or value != PROMOTION_WIRE_VERSION:
            raise ValueError("native promotion wire version two is required")
        return value


class PromotionReadRequestV2(_Wire):
    request_id: _RequestId
    verb: Literal["promotion.catalogue"]
    query: PromotionQueryV2


class PromotionReadReplyV2(_Wire):
    request_id: _RequestId
    verb: Literal["promotion.catalogue"]
    query: PromotionQueryV2
    page_base64url: _Encoded

    @model_validator(mode="after")
    def original_page_binding(self) -> Self:
        page = _page_document(_unbase64url(self.page_base64url))
        items = cast("list[object]", page["items"])
        if len(items) > self.query.limit:
            raise ValueError("the original page exceeds the requested item limit")
        cursor = promotion_cursor_bytes(self.query)
        if cursor is not None and _cursor_document(cursor)["cut"] != page["cut"]:
            raise ValueError("the original page changed the requested historical cut")
        return self


class PromotionReadRefusedV2(_Wire):
    request_id: _RequestId | None
    verb: Literal["refused"]
    request_verb: Literal["promotion.catalogue"]
    code: PortalRefusalCode
    detail: Literal["SOURCE_UNAVAILABLE", "CURSOR_CHANGED", "LIMIT", "PEER_REFUSED", "BAD_REQUEST"]

    @model_validator(mode="after")
    def original_refusal_code(self) -> Self:
        expected = {
            "SOURCE_UNAVAILABLE": PortalRefusalCode.UNAVAILABLE,
            "CURSOR_CHANGED": PortalRefusalCode.UNAVAILABLE,
            "LIMIT": PortalRefusalCode.LIMIT,
            "PEER_REFUSED": PortalRefusalCode.PEER_REFUSED,
            "BAD_REQUEST": PortalRefusalCode.BAD_REQUEST,
        }
        if self.code is not expected[self.detail]:
            raise ValueError("the promotion refusal differs from its original code")
        return self


PromotionReadResponseV2 = PromotionReadReplyV2 | PromotionReadRefusedV2
_REQUEST: Final = TypeAdapter(PromotionReadRequestV2)
_REPLY: Final[TypeAdapter[PromotionReadResponseV2]] = TypeAdapter(
    Annotated[PromotionReadResponseV2, Field(discriminator="verb")]
)


def _reply_payload(request: PromotionReadRequestV2, page_base64url: str) -> dict[str, object]:
    return {
        "v": 2,
        "request_id": request.request_id,
        "verb": request.verb,
        "query": request.query.model_dump(mode="python"),
        "page_base64url": page_base64url,
    }


def promotion_source_byte_budget(request: PromotionReadRequestV2) -> int:
    """Allocate before the source call, using the actual encoded empty-value overhead.

    Three native bytes need at most four base64url characters. The final whole
    frame is still checked independently; actual returned length grants nothing.
    """
    overhead = len(canonical_bytes(_reply_payload(request, "")))
    return 3 * max(0, (MAX_FRAME_BYTES - overhead) // 4)


def promotion_reply_from_bytes(
    request: PromotionReadRequestV2, native_page: bytes
) -> PromotionReadReplyV2:
    if type(native_page) is not bytes or len(native_page) > promotion_source_byte_budget(request):
        raise WireError("the native promotion page exceeds its independent source allocation")
    reply = PromotionReadReplyV2.model_validate(_reply_payload(request, _base64url(native_page)))
    encode_promotion_reply(reply)
    return reply


def promotion_page_bytes(reply: PromotionReadReplyV2) -> bytes:
    """Return the exact source bytes; nested original objects are never rebuilt."""
    return _unbase64url(reply.page_base64url)


def promotion_next_cursor(reply: PromotionReadReplyV2) -> str | None:
    """Only native has_more enables Next; a final next_after may remain nonnull."""
    page = _page_document(promotion_page_bytes(reply))
    if not page["has_more"]:
        return None
    return _base64url(canonical_bytes({"cut": page["cut"], "after": page["next_after"]}))


def _pack(value: _Wire) -> bytes:
    body = canonical_bytes(value.model_dump(mode="python"))
    if not 0 < len(body) <= MAX_FRAME_BYTES:
        raise WireError("promotion frame size refused")
    return len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body


def _decode[T: _Wire](frame: bytes, adapter: TypeAdapter[T]) -> T:
    if type(frame) is not bytes:
        raise WireError("promotion frame must be native bytes")
    size = frame_length(frame[:FRAME_HEADER_BYTES])
    body = frame[FRAME_HEADER_BYTES:]
    if len(body) != size:
        raise WireError("promotion frame length differs")
    try:
        if canonical_bytes(loads_strict(body)) != body:
            raise WireError("noncanonical promotion frame")
        result = adapter.validate_json(body, strict=True)
        if _pack(result) != frame:
            raise WireError("noncanonical promotion fields")
    except (CanonicalJsonError, ValidationError, ValueError, TypeError):
        raise WireError("invalid promotion read frame") from None
    return result


def encode_promotion_request(value: PromotionReadRequestV2) -> bytes:
    return _pack(value)


def decode_promotion_request(frame: bytes) -> PromotionReadRequestV2:
    return _decode(frame, _REQUEST)


def encode_promotion_reply(value: PromotionReadResponseV2) -> bytes:
    return _pack(value)


def decode_promotion_reply(frame: bytes) -> PromotionReadResponseV2:
    return _decode(frame, _REPLY)


def validate_promotion_response(
    request: PromotionReadRequestV2, reply: PromotionReadResponseV2
) -> None:
    if reply.request_id != request.request_id or (
        isinstance(reply, PromotionReadReplyV2) and reply.query != request.query
    ):
        raise WireError("the promotion response belongs to another request")
