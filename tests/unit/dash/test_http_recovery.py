"""Closed recovery HTTP selectors/projection and the original client's family decoder.

These are pure protocol DATA using the original L0 observation and V2 contracts.
No producer, paired ASGI handler, client, native peer or CoreServer admission is faked.
Actual server/factory/permission composition is separate and remains unqualified here.
"""

from __future__ import annotations

import base64
import json

import pytest

from tests.unit.domain.test_portal_recovery_wire import _known, _reply, _request, _row
from trader_dash.core import _read_response
from trader_dash.portal_recovery_http import (
    MAX_RECOVERY_QUERY_BYTES,
    RECOVERY_READ_PATH,
    recovery_cursor_token,
    recovery_http_query,
    recovery_http_response,
)
from trader_domain.admin_wire import PortalRefusalCode
from trader_domain.canonical_json import canonical_bytes
from trader_domain.health_wire import FRAME_HEADER_BYTES, WireError
from trader_domain.portal_account_wire import AccountReadRefusedV2, encode_account_reply
from trader_domain.portal_learning_wire import LearningReadRefusedV2, encode_learning_reply
from trader_domain.portal_recovery_wire import (
    RecoveryAuditCutV2,
    RecoveryCursorV2,
    RecoveryReadRefusedV2,
    RecoveryReadReplyV2,
    encode_recovery_reply,
    encode_recovery_request,
)
from trader_domain.recovery_record import RecoveryObservation

_CURSOR_BYTES = (
    b'{"after_audit_sequence":7,"after_outbox_sequence":11,"cut":'
    b'{"audit_sequence":9,"outbox_sequence":15,"row_hash":"' + b"a" * 64 + b'"}}'
)


def _cursor() -> RecoveryCursorV2:
    return RecoveryCursorV2(
        cut=RecoveryAuditCutV2(audit_sequence=9, row_hash="a" * 64, outbox_sequence=15),
        after_outbox_sequence=11,
        after_audit_sequence=7,
    )


def _token(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def test_closed_get_path_default_and_percent_encoded_native_limit_are_projected() -> None:
    assert RECOVERY_READ_PATH == "/api/v2/recovery/observations"
    assert recovery_http_query(b"", request_id="recovery-unit") == _request()
    assert recovery_http_query(b"%6cimit=%31", request_id="small-page") == _request(
        request_id="small-page", limit=1
    )
    assert recovery_cursor_token(None) is None


def test_cursor_token_retains_independent_native_bytes_and_allows_resource_reduction() -> None:
    cursor = _cursor()
    expected = _token(_CURSOR_BYTES)
    assert recovery_cursor_token(cursor) == expected
    decoded = base64.urlsafe_b64decode(expected + "=" * (-len(expected) % 4))
    assert decoded == _CURSOR_BYTES
    for limit in (1, 64):
        query = recovery_http_query(
            f"cursor={expected}&limit={limit}".encode("ascii"), request_id="continuation"
        )
        assert query == _request(request_id="continuation", limit=limit, cursor=cursor)


@pytest.mark.parametrize(
    "raw",
    [
        b"limit=0",
        b"limit=65",
        b"limit=-1",
        b"limit=01",
        b"limit=1.0",
        b"limit=true",
        b"limit=+1",
        b"limit=%00",
        b"limit=1&limit=2",
        b"limit=1&%6cimit=1",
        b"cursor=bad&cursor=bad",
        b"cursor=",
        b"cursor=%GG",
        b"cursor=%FF",
        b"cursor=abc=",
        b"cursor=abc+",
        b"cursor=abc/",
        b"cursor",
        b"limit",
        b"book=LIVE",
        b"book=PAPER",
        b"actor=HUMAN",
        b"request_id=caller",
        b"deadline_ns=1",
        b"epoch=opaque",
        b"limit=1&cursor=bad&extra=1",
        b"\xff",
        b"x" * (MAX_RECOVERY_QUERY_BYTES + 1),
    ],
)
def test_malformed_duplicate_unowned_and_oversized_raw_selectors_are_refused(raw: bytes) -> None:
    with pytest.raises(ValueError, match="PORTAL_RECOVERY_QUERY_REFUSED") as refused:
        recovery_http_query(raw, request_id="rejected-query")
    assert refused.value.args == ("PORTAL_RECOVERY_QUERY_REFUSED",)


@pytest.mark.parametrize(
    "raw",
    [
        b" " + _CURSOR_BYTES,
        _CURSOR_BYTES.replace(
            b'"after_audit_sequence":7', b'"after_audit_sequence":7,"after_audit_sequence":7'
        ),
        _CURSOR_BYTES.replace(b'"after_audit_sequence":7', b'"after_audit_sequence":true'),
        _CURSOR_BYTES.replace(b'"after_outbox_sequence":11', b'"after_outbox_sequence":16'),
        _CURSOR_BYTES.replace(b'"outbox_sequence":15', b'"outbox_sequence":9223372036854775808'),
        _CURSOR_BYTES.replace(b'"row_hash":"a', b'"row_hash":"A'),
        _CURSOR_BYTES[:-1] + b',"epoch":"opaque"}',
        _CURSOR_BYTES[:-1],
    ],
)
def test_cursor_json_must_be_closed_native_and_exactly_canonical(raw: bytes) -> None:
    with pytest.raises(ValueError, match="PORTAL_RECOVERY_QUERY_REFUSED") as refused:
        recovery_http_query(("cursor=" + _token(raw)).encode("ascii"), request_id="bad-cursor")
    assert refused.value.args == ("PORTAL_RECOVERY_QUERY_REFUSED",)


def test_original_client_decoder_and_http_projection_preserve_decimal_large_integer_and_nulls() -> (
    None
):
    request = _request()
    known = _known()
    unread = RecoveryObservation(recovery_id="unread original", power=None)
    rows = (_row(known), _row(unread, outbox=2))
    cut = _reply().cut
    cursor = RecoveryCursorV2(cut=cut, after_outbox_sequence=2, after_audit_sequence=1)
    original = _reply(rows, request=request, next_cursor=cursor)
    decoded = _read_response(request, encode_recovery_reply(original))
    assert isinstance(decoded, RecoveryReadReplyV2)
    status, raw = recovery_http_response(request, decoded)
    assert status == 200
    body = json.loads(raw)
    assert body["projection"] == "private-recovery/v2"
    assert body["next_cursor"] == recovery_cursor_token(cursor)
    data = body["data"]
    assert data["book"] == "PAPER"
    assert data["verb"] == "recovery.observations"
    assert data["request_id"] == request.request_id
    assert data["as_of_utc_ns"] == 100
    assert data["cut"] == cut.model_dump(mode="python")
    first, second = (row["observation"] for row in data["rows"])
    assert first["power"]["crashes_in_hour"] == 2**75 + 3
    assert first["outage"]["window"]["start_ms"] == 2**80 + 17
    assert first["outage"]["gap_events"][0]["fact"]["amount"] == "-0.000000000000000001"
    assert first["outage"]["positions_before"] is None
    assert first["outage"]["positions_after"] == []
    assert second["recovery_id"] == "unread original"
    assert second["power"] is None
    assert second["outage"] is None
    assert canonical_bytes(body) == raw
    assert decoded == original


@pytest.mark.parametrize(
    ("code", "detail", "status"),
    [
        (PortalRefusalCode.UNAVAILABLE, "SOURCE_UNAVAILABLE", 503),
        (PortalRefusalCode.UNAVAILABLE, "CURSOR_CHANGED", 409),
        (PortalRefusalCode.PEER_REFUSED, "PEER_REFUSED", 403),
        (PortalRefusalCode.LIMIT, "LIMIT", 413),
        (PortalRefusalCode.BAD_REQUEST, "BAD_REQUEST", 400),
    ],
)
def test_original_refusal_family_code_and_detail_have_distinct_http_status(
    code: PortalRefusalCode, detail: str, status: int
) -> None:
    request = _request()
    refusal = RecoveryReadRefusedV2.model_validate(
        {
            "v": 2,
            "request_id": request.request_id,
            "verb": "refused",
            "request_verb": "recovery.observations",
            "book": "PAPER",
            "code": code,
            "detail": detail,
        }
    )
    decoded = _read_response(request, encode_recovery_reply(refusal))
    assert isinstance(decoded, RecoveryReadRefusedV2)
    actual, raw = recovery_http_response(request, decoded)
    assert actual == status
    body = json.loads(raw)
    assert body["projection"] == "private-recovery/v2"
    assert body["next_cursor"] is None
    assert body["data"]["verb"] == "refused"
    assert body["data"]["request_verb"] == "recovery.observations"
    assert body["data"]["book"] == "PAPER"
    assert body["data"]["detail"] == detail
    assert body["data"]["code"] == code.value
    assert "rows" not in body["data"]


def test_http_and_actual_core_decoder_reject_foreign_request_or_query_correlation() -> None:
    original = _reply((_row(),))
    frame = encode_recovery_reply(original)
    for request in (_request(request_id="foreign"), _request(limit=1)):
        with pytest.raises(WireError):
            _read_response(request, frame)
        with pytest.raises(WireError):
            recovery_http_response(request, original)
    refusal = RecoveryReadRefusedV2(
        v=2,
        request_id=None,
        verb="refused",
        request_verb="recovery.observations",
        book="PAPER",
        code=PortalRefusalCode.BAD_REQUEST,
        detail="BAD_REQUEST",
    )
    with pytest.raises(WireError):
        _read_response(_request(), encode_recovery_reply(refusal))


def test_original_core_response_branch_refuses_foreign_families_and_malformed_known_family() -> (
    None
):
    request = _request()
    account = AccountReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        code=PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )
    learning = LearningReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        code=PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )
    malformed = {**_reply().model_dump(mode="python"), "extra": "must not fall back"}
    body = canonical_bytes(malformed)
    malformed_frame = len(body).to_bytes(FRAME_HEADER_BYTES, "big") + body
    for frame in (
        encode_account_reply(account),
        encode_learning_reply(learning),
        encode_recovery_request(request),
        malformed_frame,
        encode_recovery_reply(_reply()) + b"trailing",
    ):
        with pytest.raises(WireError):
            _read_response(request, frame)


def test_complete_http_wrapper_exact_edge_and_extra_byte_refuse_without_truncation() -> None:
    request = _request()

    def reply_for_size(size: int) -> RecoveryReadReplyV2:
        return _reply((_row(RecoveryObservation(recovery_id="x" * size, power=None)),))

    status, baseline = recovery_http_response(request, reply_for_size(1))
    assert status == 200
    size = 1 + 262144 - len(baseline)
    edge = reply_for_size(size)
    assert len(encode_recovery_reply(edge)) - FRAME_HEADER_BYTES < 262144
    status, body = recovery_http_response(request, edge)
    assert status == 200
    assert len(body) == 262144
    over = reply_for_size(size + 1)
    assert len(encode_recovery_reply(over)) - FRAME_HEADER_BYTES < 262144
    status, refused = recovery_http_response(request, over)
    assert status == 413
    result = json.loads(refused)
    assert result["data"]["verb"] == "refused"
    assert result["data"]["detail"] == "LIMIT"
    assert result["data"]["code"] == "LIMIT"
    assert "rows" not in result["data"]
    assert len(over.rows[0].observation.recovery_id) == size + 1
