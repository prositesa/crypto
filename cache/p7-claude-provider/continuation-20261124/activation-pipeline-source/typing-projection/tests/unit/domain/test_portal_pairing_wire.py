"""Closed operator wire DATA, no native process or device authority."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

import pytest

from trader_domain.canonical_json import canonical_bytes
from trader_domain.portal_pairing_wire import (
    MAX_FRAME_BYTES,
    PairingWireError,
    PairReply,
    PairRequest,
    UnpairReply,
    UnpairRequest,
    decode_reply,
    decode_request,
    encode_reply,
    encode_request,
    payload_size,
)

if TYPE_CHECKING:
    from collections.abc import Callable

DIGEST = "a" * 64
CODE = "ABCDEFGH"


def _frame(value: object) -> bytes:
    if type(value) is dict and type(value.get("v")) is float:
        body = json.dumps(
            value, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    else:
        body = canonical_bytes(value)
    return len(body).to_bytes(4, "big") + body


def test_pair_request_and_private_reply_are_exact_canonical_roundtrips() -> None:
    selected = PairRequest(v=1, verb="pair")
    assert decode_request(encode_request(selected)) == selected
    reply = PairReply(v=1, verb="pair.result", code=CODE, issued_ms=1000, expires_ms=601000)
    encoded = encode_reply(reply)
    assert decode_reply(encoded) == reply
    assert CODE not in repr(reply)
    assert encoded[4:] == canonical_bytes(reply.model_dump(mode="json"))


@pytest.mark.parametrize("changed", [False, True])
def test_exact_digest_revocation_reports_only_original_change(changed: bool) -> None:
    selected = UnpairRequest(v=1, verb="unpair", device_digest=DIGEST)
    assert decode_request(encode_request(selected)) == selected
    reply = UnpairReply(v=1, verb="unpair.result", changed=changed)
    assert decode_reply(encode_reply(reply)) == reply


@pytest.mark.parametrize(
    "fields",
    [
        {"v": 1, "verb": "pair", "uid": 1003},
        {"v": 1, "verb": "pair", "authenticated": True},
        {"v": 1, "verb": "pair", "paired": True},
        {"v": 1, "verb": "pair", "code": CODE},
        {"v": 1, "verb": "brain.test"},
        {"v": 1, "verb": "unpair"},
        {"v": 1, "verb": "unpair", "device_digest": "A" * 64},
        {"v": 1, "verb": "unpair", "device_digest": "a" * 63},
        {"v": True, "verb": "pair"},
        {"v": 1.0, "verb": "pair"},
        {"v": "1", "verb": "pair"},
        {"v": 2, "verb": "pair"},
    ],
)
def test_foreign_authority_and_non_native_inputs_are_data_free_refusals(fields: object) -> None:
    frame = _frame(fields)
    with pytest.raises(PairingWireError) as refused:
        decode_request(frame)
    assert str(refused.value) == "PORTAL_PAIRING_FRAME_REFUSED"
    assert CODE not in repr(refused.value)


@pytest.mark.parametrize(
    "body",
    [
        b'{"verb":"pair","v":1}',
        b'{ "v":1,"verb":"pair"}',
        b'{"v":1,"v":1,"verb":"pair"}',
        b"[]",
        b"null",
        b"{",
        b"\xff",
    ],
)
def test_noncanonical_duplicate_or_invalid_json_is_refused(body: bytes) -> None:
    with pytest.raises(PairingWireError):
        decode_request(len(body).to_bytes(4, "big") + body)


@pytest.mark.parametrize(
    "frame",
    [
        b"",
        b"\x00" * 3,
        b"\x00" * 4,
        (MAX_FRAME_BYTES + 1).to_bytes(4, "big"),
        b"\x00\x00\x00\x02{}extra",
        b"\x00\x00\x00\x03{}",
    ],
)
def test_exact_length_and_cap_are_required(frame: bytes) -> None:
    with pytest.raises(PairingWireError):
        decode_request(frame)


def test_multiple_frames_and_cross_direction_verbs_are_refused() -> None:
    selected = PairRequest(v=1, verb="pair")
    framed = encode_request(selected)
    with pytest.raises(PairingWireError):
        decode_request(framed + framed)
    with pytest.raises(PairingWireError):
        decode_reply(framed)
    with pytest.raises(PairingWireError):
        decode_request(encode_reply(UnpairReply(v=1, verb="unpair.result", changed=False)))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("v", True),
        ("verb", "LIVE"),
        ("code", "PRIVATE-BAD-CODE"),
        ("issued_ms", -1),
        ("expires_ms", 999),
    ],
)
def test_bypass_constructed_reply_is_revalidated_before_private_serialization(
    field: str,
    value: object,
) -> None:
    values: dict[str, object] = {
        "v": 1,
        "verb": "pair.result",
        "code": CODE,
        "issued_ms": 1000,
        "expires_ms": 601000,
    }
    values[field] = value
    construct = cast("Callable[..., PairReply]", PairReply.model_construct)
    bypass = construct(**values)
    with pytest.raises(PairingWireError) as refused:
        encode_reply(bypass)
    assert CODE not in repr(refused.value)
    assert "PRIVATE-BAD-CODE" not in str(refused.value)


def test_encoder_rejects_wrong_model_type_and_header_boundary_is_exact() -> None:
    with pytest.raises(PairingWireError):
        encode_request(cast("PairRequest", {}))
    assert payload_size(MAX_FRAME_BYTES.to_bytes(4, "big")) == MAX_FRAME_BYTES


def test_portal_pairing_wire_pins_its_subject_constants() -> None:
    assert MAX_FRAME_BYTES == 1024
