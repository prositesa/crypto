"""Component transport controls; synthetic envelopes prove no native source acceptance."""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES, MAX_FRAME_BYTES, WireError
from trader_domain.portal_promotion_wire import (
    PromotionQueryV2,
    PromotionReadReplyV2,
    PromotionReadRequestV2,
    decode_promotion_reply,
    decode_promotion_request,
    encode_promotion_reply,
    encode_promotion_request,
    promotion_cursor_bytes,
    promotion_next_cursor,
    promotion_page_bytes,
    promotion_reply_from_bytes,
    promotion_source_byte_budget,
    validate_promotion_response,
)

if TYPE_CHECKING:
    from collections.abc import Callable


CUT = {"database_name": "core.db", "sequence": 9, "row_hash": "a" * 64}
AFTER = {"registration_audit_sequence": 4, "version_id": "original-version"}


def _encoded(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _request(*, limit: int = 64, cursor: str | None = None) -> PromotionReadRequestV2:
    return PromotionReadRequestV2(
        v=2,
        request_id="promotion-component-1",
        verb="promotion.catalogue",
        query=PromotionQueryV2(limit=limit, cursor=cursor),
    )


def _page(*, has_more: bool = False, next_after: object = AFTER, text: str = "العربية") -> bytes:
    return canonical_bytes(
        {
            "cut": CUT,
            "items": [
                {
                    "registration": {"origin_stage": "LAB", "label": text},
                    "snapshot": {"state": None},
                    "latest_primary_assessment": None,
                    "state_origin": {"primary_version": "a-different-original-version"},
                    "origins": [{"exact_decimal": "0.000000000000000001"}],
                }
            ],
            "next_after": next_after,
            "has_more": has_more,
        }
    )


def test_component_envelope_preserves_exact_nested_bytes_without_invented_facts() -> None:
    request = _request()
    original = _page()
    reply = promotion_reply_from_bytes(request, original)
    assert promotion_page_bytes(reply) == original
    assert decode_promotion_reply(encode_promotion_reply(reply)) == reply
    assert decode_promotion_request(encode_promotion_request(request)) == request
    assert loads_strict(promotion_page_bytes(reply)) == loads_strict(original)
    assert set(reply.model_dump()) == {"v", "request_id", "verb", "query", "page_base64url"}


def test_next_uses_original_has_more_even_when_final_after_is_present() -> None:
    final = promotion_reply_from_bytes(_request(), _page(has_more=False))
    assert promotion_next_cursor(final) is None
    continuing = promotion_reply_from_bytes(_request(), _page(has_more=True))
    cursor = promotion_next_cursor(continuing)
    assert cursor is not None
    assert promotion_cursor_bytes(_request(cursor=cursor).query) == canonical_bytes(
        {"cut": CUT, "after": AFTER}
    )


def test_pinned_original_cut_with_null_after_retains_first_page_cursor() -> None:
    original = canonical_bytes({"cut": CUT, "after": None})
    request = _request(cursor=_encoded(original))
    assert promotion_cursor_bytes(request.query) == original
    reply = promotion_reply_from_bytes(request, _page())
    assert reply.query.cursor == request.query.cursor
    assert promotion_page_bytes(reply) == _page()


def test_exact_empty_page_retains_final_after_without_enabling_next() -> None:
    raw = canonical_bytes({"cut": CUT, "items": [], "next_after": AFTER, "has_more": False})
    reply = promotion_reply_from_bytes(_request(), raw)
    assert promotion_page_bytes(reply) == raw
    assert promotion_next_cursor(reply) is None


def test_source_budget_uses_independent_actual_reply_template_before_payload() -> None:
    for request in (
        _request(),
        _request(cursor=_encoded(canonical_bytes({"cut": CUT, "after": AFTER}))),
    ):
        template = {
            "v": 2,
            "request_id": request.request_id,
            "verb": request.verb,
            "query": request.query.model_dump(mode="python"),
            "page_base64url": "",
        }
        overhead = len(canonical_bytes(template))
        grant = promotion_source_byte_budget(request)
        assert grant == 3 * ((MAX_FRAME_BYTES - overhead) // 4)
        assert overhead + 4 * (grant // 3) <= MAX_FRAME_BYTES
        assert overhead + 4 * ((grant + 3) // 3) > MAX_FRAME_BYTES
    assert promotion_source_byte_budget(_request()) > promotion_source_byte_budget(
        _request(cursor=_encoded(canonical_bytes({"cut": CUT, "after": AFTER})))
    )


def test_source_allocation_and_complete_frame_bound_remain_independent() -> None:
    request = _request()
    raw = _page(text="x" * promotion_source_byte_budget(request))
    with pytest.raises(WireError, match="independent source allocation"):
        promotion_reply_from_bytes(request, raw)
    # Direct construction cannot bypass the final whole-frame check.
    native = _page(text="x" * (promotion_source_byte_budget(request) + 3 - len(_page(text=""))))
    reply = PromotionReadReplyV2(
        v=2,
        request_id=request.request_id,
        verb=request.verb,
        query=request.query,
        page_base64url=_encoded(native),
    )
    with pytest.raises(WireError, match="frame size"):
        encode_promotion_reply(reply)


@pytest.mark.parametrize("value", ["=", "e30=", "e30\n", "+w", "/w", "A", "Zh"])
def test_alias_padding_and_noncanonical_base64url_are_refused(value: str) -> None:
    with pytest.raises((ValidationError, WireError)):
        _request(cursor=value)


@pytest.mark.parametrize(
    "document",
    [
        b'{"cut":{},"after":{}}',
        b'{ "after":{},"cut":{}}',
        b'{"after":{},"cut":{},"grant":true}',
        b'{"after":{},"cut":{},"cut":{}}',
    ],
)
def test_cursor_retains_exact_canonical_document_shape(document: bytes) -> None:
    with pytest.raises((ValidationError, WireError)):
        _request(cursor=_encoded(document))


@pytest.mark.parametrize(("key", "value"), [("v", True), ("v", 1), ("v", "2"), ("extra", True)])
def test_request_shape_version_and_native_scalar_types_are_closed(key: str, value: object) -> None:
    body = _request().model_dump(mode="python")
    body[key] = value
    with pytest.raises(ValidationError):
        PromotionReadRequestV2.model_validate(body)


@pytest.mark.parametrize("limit", [True, 0, 65, "1"])
def test_requested_item_limit_is_native_and_bounded(limit: object) -> None:
    with pytest.raises(ValidationError):
        PromotionQueryV2.model_validate({"limit": limit, "cursor": None})


def test_changed_cut_item_limit_and_nonprogressing_continuation_refuse() -> None:
    request = _request(cursor=_encoded(canonical_bytes({"cut": {"other": 1}, "after": AFTER})))
    with pytest.raises(ValidationError):
        promotion_reply_from_bytes(request, _page())
    original = loads_strict(_page())
    assert isinstance(original, dict)
    original["items"] = [{}, {}]
    with pytest.raises(ValidationError):
        promotion_reply_from_bytes(_request(limit=1), canonical_bytes(original))
    original["items"] = []
    original["has_more"] = True
    with pytest.raises((ValidationError, WireError)):
        promotion_reply_from_bytes(_request(), canonical_bytes(original))


def test_reply_binding_checks_cursor_limit_request_id_and_exact_framing() -> None:
    request = _request()
    reply = promotion_reply_from_bytes(request, _page())
    for other in (
        _request(limit=1),
        request.model_copy(update={"request_id": "another-request"}),
        _request(cursor=_encoded(canonical_bytes({"cut": CUT, "after": AFTER}))),
    ):
        with pytest.raises(WireError, match="another request"):
            validate_promotion_response(other, reply)
    frame = encode_promotion_reply(reply)
    mutations: tuple[Callable[[bytes], bytes], ...] = (
        lambda data: data[:-1],
        lambda data: data + b"x",
        lambda data: (MAX_FRAME_BYTES + 1).to_bytes(FRAME_HEADER_BYTES, "big") + data[4:],
    )
    for mutate in mutations:
        with pytest.raises(WireError):
            decode_promotion_reply(mutate(frame))
