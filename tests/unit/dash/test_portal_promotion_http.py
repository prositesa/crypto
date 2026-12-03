"""Pure HTTP selector/body controls; no paired app, Core factory or runtime credit."""

from __future__ import annotations

import base64

import pytest

from tests.unit.domain.test_portal_promotion_wire import AFTER, CUT, _page, _request
from trader_dash.portal_promotion_http import (
    MAX_PROMOTION_QUERY_BYTES,
    PROMOTION_READ_PATH,
    promotion_http_query,
    promotion_http_response,
)
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError
from trader_domain.portal_promotion_wire import (
    PromotionReadRefusedV2,
    PromotionReadReplyV2,
    decode_promotion_reply,
    encode_promotion_reply,
    promotion_cursor_bytes,
    promotion_next_cursor,
    promotion_page_bytes,
    promotion_reply_from_bytes,
    promotion_source_byte_budget,
)


def _cursor(after: object = AFTER) -> str:
    raw = canonical_bytes({"cut": CUT, "after": after})
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def test_default_and_explicit_selectors_build_only_original_typed_request() -> None:
    default = promotion_http_query(PROMOTION_READ_PATH, b"", request_id="http-1")
    assert default.query.limit == 64
    assert default.query.cursor is None
    assert default.verb == "promotion.catalogue"
    for after in (AFTER, None):
        cursor = _cursor(after)
        request = promotion_http_query(
            PROMOTION_READ_PATH,
            f"limit=1&cursor={cursor}".encode("ascii"),
            request_id="http-2",
        )
        assert request.query.limit == 1
        assert request.query.cursor == cursor
        assert promotion_cursor_bytes(request.query) == canonical_bytes(
            {"cut": CUT, "after": after}
        )


@pytest.mark.parametrize(
    "path",
    ["/api/v2/promotion", "/api/v2/promotion/catalogue/", "/api/v2/promotion/approve", "/"],
)
def test_only_exact_catalogue_read_path_is_parsed(path: str) -> None:
    with pytest.raises(ValueError, match=r"^PORTAL_PROMOTION_QUERY_REFUSED$"):
        promotion_http_query(path, b"", request_id="http-1")


@pytest.mark.parametrize(
    "raw",
    [
        b"limit=0",
        b"limit=65",
        b"limit=-1",
        b"limit=01",
        b"limit=+1",
        b"limit=1.0",
        b"limit=true",
        b"limit=",
        b"limit=99999999999999999999",
        b"limit=1&limit=2",
        b"limit=1&%6cimit=2",
        b"cursor=x&cursor=y",
        b"limit=1&cursor=x&extra=y",
        b"actor=HUMAN",
        b"book=LIVE",
        b"approved=true",
        b"cursor=",
        b"cursor=null",
        b"cursor=e30=",
        b"cursor=e30%3D",
        b"cursor=Zh",
        b"cursor=+w",
        b"cursor=/w",
        b"cursor=%",
        b"limit=%G0",
        b"limit=%FF",
        b"limit=1&",
        b"cursor",
        b"=1",
        b"\xff",
    ],
)
def test_unknown_duplicate_malformed_or_noncanonical_selectors_refuse(raw: bytes) -> None:
    with pytest.raises(ValueError, match=r"^PORTAL_PROMOTION_QUERY_REFUSED$"):
        promotion_http_query(PROMOTION_READ_PATH, raw, request_id="http-1")


def test_query_size_and_supplied_request_identifier_use_original_bounds() -> None:
    with pytest.raises(ValueError, match=r"^PORTAL_PROMOTION_QUERY_REFUSED$"):
        promotion_http_query(
            PROMOTION_READ_PATH, b"x" * (MAX_PROMOTION_QUERY_BYTES + 1), request_id="http-1"
        )
    for request_id in ("", "x" * 65, "line\nbreak"):
        with pytest.raises(ValueError, match=r"^PORTAL_PROMOTION_QUERY_REFUSED$"):
            promotion_http_query(PROMOTION_READ_PATH, b"", request_id=request_id)


def test_http_body_is_identical_closed_wire_json_without_added_timestamp_or_cursor() -> None:
    request = _request()
    native = _page()
    reply = promotion_reply_from_bytes(request, native)
    status, body = promotion_http_response(request, reply)
    assert status == 200
    assert body == encode_promotion_reply(reply)[FRAME_HEADER_BYTES:]
    document = loads_strict(body)
    assert isinstance(document, dict)
    assert set(document) == {"v", "request_id", "verb", "query", "page_base64url"}
    decoded = decode_promotion_reply(len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body)
    assert isinstance(decoded, PromotionReadReplyV2)
    assert promotion_page_bytes(decoded) == native
    assert promotion_next_cursor(decoded) is None


def test_original_native_continuation_roundtrips_through_next_http_request() -> None:
    request = _request(limit=1)
    reply = promotion_reply_from_bytes(request, _page(has_more=True))
    status, body = promotion_http_response(request, reply)
    assert status == 200
    decoded = decode_promotion_reply(len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body)
    assert isinstance(decoded, PromotionReadReplyV2)
    cursor = promotion_next_cursor(decoded)
    assert cursor == _cursor()
    next_request = promotion_http_query(
        PROMOTION_READ_PATH, f"cursor={cursor}&limit=1".encode("ascii"), request_id="http-next"
    )
    assert next_request.query.cursor == cursor
    assert promotion_cursor_bytes(next_request.query) == canonical_bytes(
        {"cut": CUT, "after": AFTER}
    )


@pytest.mark.parametrize(
    ("detail", "code", "expected"),
    [
        ("CURSOR_CHANGED", PortalRefusalCode.UNAVAILABLE, 409),
        ("SOURCE_UNAVAILABLE", PortalRefusalCode.UNAVAILABLE, 503),
        ("LIMIT", PortalRefusalCode.LIMIT, 413),
        ("PEER_REFUSED", PortalRefusalCode.PEER_REFUSED, 403),
        ("BAD_REQUEST", PortalRefusalCode.BAD_REQUEST, 400),
    ],
)
def test_native_typed_refusals_keep_distinct_http_status(
    detail: str, code: PortalRefusalCode, expected: int
) -> None:
    request = _request()
    refusal = PromotionReadRefusedV2.model_validate(
        {
            "v": 2,
            "request_id": request.request_id,
            "verb": "refused",
            "request_verb": "promotion.catalogue",
            "code": code,
            "detail": detail,
        },
        strict=True,
    )
    status, body = promotion_http_response(request, refusal)
    assert status == expected
    assert body == encode_promotion_reply(refusal)[FRAME_HEADER_BYTES:]


def test_cross_request_binding_is_rejected_before_response_serialization() -> None:
    request = _request()
    reply = promotion_reply_from_bytes(request, _page())
    with pytest.raises(WireError, match="another request"):
        promotion_http_response(request.model_copy(update={"request_id": "other"}), reply)
    with pytest.raises(WireError, match="another request"):
        promotion_http_response(_request(limit=1), reply)


def test_whole_response_limit_returns_explicit_refusal_without_clipping_native_page() -> None:
    request = _request()
    native = _page(text="x" * (promotion_source_byte_budget(request) + 3 - len(_page(text=""))))
    reply = PromotionReadReplyV2(
        v=2,
        request_id=request.request_id,
        verb=request.verb,
        query=request.query,
        page_base64url=base64.urlsafe_b64encode(native).rstrip(b"=").decode("ascii"),
    )
    status, body = promotion_http_response(request, reply)
    assert status == 413
    assert len(body) <= MAX_FRAME_BYTES
    decoded = decode_promotion_reply(len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body)
    assert isinstance(decoded, PromotionReadRefusedV2)
    assert decoded.detail == "LIMIT"
    assert promotion_page_bytes(reply) == native
