"""The reply frame of gate.write and the generic v1 request of root.sock (SI5 conn.py)."""

import json

import pytest

from tests.safebox.gate.test_conn import golden
from trader_domain import guard_wire
from trader_safebox import wire
from trader_safebox.codes import GuardCode, RefusalKind
from trader_safebox.gate.conn import (
    REPLY_CAP_BYTES,
    FrameError,
    Request,
    decode_request,
    encode_answer,
    encode_reply,
)


def outcome(body: str = "{}") -> wire.GateOutcome:
    return wire.GateOutcome(
        request_id="R1",
        outcome=wire.GateOutcomeKind.SENT,
        sent=wire.SentAnswer(status=200, rate_headers={}, body=body, sign_ts=1),
        refusal=None,
        not_ready=None,
        fault_phase=None,
    )


def test_a_reply_is_the_canonical_outer_the_core_mirror_decodes() -> None:
    frame = encode_reply(outcome())
    length = int.from_bytes(frame[:4], "big")
    body = frame[4:]
    assert length == len(body)
    outer = json.loads(body)
    assert set(outer) == {"payload", "v", "verb"}
    assert (outer["v"], outer["verb"]) == (1, "gate.write")
    payload = json.dumps(outer["payload"], sort_keys=True, separators=(",", ":")).encode()
    mirrored = guard_wire.decode(guard_wire.GateOutcome, payload)
    assert mirrored.request_id == "R1"
    assert body == b'{"payload":' + wire.encode(outcome()) + b',"v":1,"verb":"gate.write"}'


def test_a_reply_over_the_cap_is_never_sent() -> None:
    with pytest.raises(FrameError, match="cap"):
        encode_reply(outcome("x" * REPLY_CAP_BYTES))
    with pytest.raises(FrameError):
        encode_reply("not an outcome")  # type: ignore[arg-type]


def test_a_refusal_reply_carries_no_retry_for_categorical_kinds() -> None:
    refused = wire.GateOutcome(
        request_id="R2",
        outcome=wire.GateOutcomeKind.REFUSED,
        sent=None,
        refusal=wire.GateRefusal(
            code=GuardCode.ALLOWLIST, kind=RefusalKind.CATEGORICAL, retry_after_ms=None
        ),
        not_ready=None,
        fault_phase=None,
    )
    assert b'"retry_after_ms":null' in encode_reply(refused)


def test_generic_requests_decode_only_the_canonical_outer() -> None:
    assert decode_request(b'{"payload":{"a":[1,"b"]},"v":1,"verb":"pair.list"}') == Request(
        "pair.list", {"a": [1, "b"]}
    )
    assert decode_request(golden()).verb == "gate.write"


@pytest.mark.parametrize(
    "body",
    [
        b'{"payload":{},"v":true,"verb":"init"}',
        b'{"payload":{},"v":2,"verb":"init"}',
        b'{"payload":{},"v":1,"verb":"init","peer":"root"}',
        b'{"payload":[],"v":1,"verb":"init"}',
        b'{"payload":{},"v":1,"verb":"INIT"}',
        b'{"payload":{},"v":1,"verb":"init;rm"}',
        b'{"payload":{},"v":1,"verb":"' + b"a" * 40 + b'"}',
        b'{"payload":{"x":1.5},"v":1,"verb":"init"}',
        b'{"payload":{"x":NaN},"v":1,"verb":"init"}',
        b'{"payload":{"x":1,"x":2},"v":1,"verb":"init"}',
        b'{ "payload":{},"v":1,"verb":"init"}',
        b'{"v":1,"verb":"init","payload":{}}',
        b'{"payload":{"t":"\xc3\xa9"},"v":1,"verb":"init"}',
        b"",
        b"[]",
    ],
)
def test_generic_request_shapes_are_refused(body: bytes) -> None:
    with pytest.raises(FrameError, match="invalid request frame"):
        decode_request(body)


def test_answers_are_framed_canonical_and_capped() -> None:
    frame = encode_answer("pair.list", {"pending": [], "count": 0})
    assert frame[4:] == b'{"payload":{"count":0,"pending":[]},"v":1,"verb":"pair.list"}'
    with pytest.raises(FrameError):
        encode_answer("pair.list", {"x": float("nan")})
    with pytest.raises(FrameError):
        encode_answer("pair.list", {"x": "y" * REPLY_CAP_BYTES})
