"""Closed R7 wire grammar: no argv/uid/path/authority field, no raw-output reply."""

import json
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_server import request
from tests.safebox.attestd.test_signin import TEST_CODE
from tests.safebox.attestd.test_slots import profiles
from trader_safebox.attestd.protocol import (
    MAX_SIGNIN_BYTES,
    ProtocolError,
    SignInCancel,
    SignInCode,
    SignInStart,
    decode_relay,
    decode_request,
    decode_signin,
    encode_call,
    encode_relay,
    encode_signin,
)
from trader_safebox.attestd.signin import RelayEvent, RelayReason, RelayState, SignInError

SID = "a1b2c3d4"


@pytest.mark.parametrize(
    "value", [SignInStart("account1"), SignInCode(SID, TEST_CODE), SignInCancel(SID)]
)
def test_each_signin_verb_has_one_exact_canonical_form(
    value: SignInStart | SignInCode | SignInCancel,
) -> None:
    raw = encode_signin(value)
    assert decode_signin(raw) == value
    assert decode_request(raw) == value
    assert len(raw) < MAX_SIGNIN_BYTES
    assert raw == json.dumps(json.loads(raw), sort_keys=True, separators=(",", ":")).encode()
    if isinstance(value, SignInCode):
        assert TEST_CODE not in repr(value)


def test_adding_the_relay_does_not_change_or_wrap_existing_call_run_bytes() -> None:
    value = request(profiles().profiles[0])
    assert decode_request(encode_call(value)) == value


@pytest.mark.parametrize(
    "field",
    [
        "provider",
        "provider_id",
        "runner_uid",
        "pid",
        "argv",
        "uid",
        "home",
        "path",
        "env",
        "release_verified",
        "key",
        "timeout_ms",
    ],
)
def test_no_caller_can_choose_helper_or_authority_inputs(field: str) -> None:
    row = json.loads(encode_signin(SignInStart("account1")))
    row[field] = "foreign"
    raw = json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ProtocolError, match="missing or unknown"):
        decode_signin(raw)


@pytest.mark.parametrize(
    "raw",
    [
        b'{"account_id":"a","type":"signin.start","type":"signin.start"}',
        b'{"type":"signin.start","account_id":"a"}',
        b'{"account_id":1,"type":"signin.start"}',
        b'{"account_id":"../a","type":"signin.start"}',
        b'{"account_id":"/home/ai/foreign","type":"signin.start"}',
        b'{"type":"signin.poll","session_id":"a"}',
        b'{"type":"signin.menu","session_id":"a","key":"1"}',
        b'{"type":"signin.code","session_id":"a","code":"abcdefgh\\r"}',
        b"[]",
        b"null",
        b"{}",
        b"\xff",
        b"x" * (MAX_SIGNIN_BYTES + 1),
    ],
)
def test_ambiguous_or_noncanonical_requests_are_refused_without_echoing_input(raw: bytes) -> None:
    with pytest.raises(ProtocolError) as error:
        decode_signin(raw)
    assert raw.decode(errors="replace") not in str(error.value)


@pytest.mark.parametrize("state", list(RelayState))
def test_relay_events_round_trip_with_only_the_closed_fields(state: RelayState) -> None:
    if state is RelayState.WAITING_USER:
        event = RelayEvent(SID, state, "https://claude.ai/auth", needs_paste=True)
    else:
        event = RelayEvent(
            SID, state, reason=RelayReason.CLI_ERROR if state is RelayState.FAILED else None
        )
    raw = encode_relay(event)
    assert decode_relay(raw) == event
    assert set(json.loads(raw)) == {
        "type",
        "version",
        "session_id",
        "state",
        "url",
        "needs_paste",
        "user_code",
        "reason",
    }
    row = json.loads(raw)
    row["raw_output"] = "synthetic"
    with pytest.raises(ProtocolError, match="missing or unknown"):
        decode_relay(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("state", "DONE_OK"),
        ("reason", "arbitrary secret text"),
        ("needs_paste", 1),
        ("url", "http://claude.ai/auth"),
        ("user_code", "a" * 33),
    ],
)
def test_untrusted_relay_decoder_never_accepts_arbitrary_state_reason_or_secret_fields(
    field: str, value: object
) -> None:
    row = json.loads(encode_relay(RelayEvent(SID, RelayState.STARTING)))
    row[field] = value
    with pytest.raises(ProtocolError):
        decode_relay(json.dumps(row, sort_keys=True, separators=(",", ":")).encode())


def test_terminal_events_can_never_carry_a_url_or_code() -> None:
    for state in (RelayState.VERIFYING, RelayState.CANCELLED, RelayState.EXPIRED):
        with pytest.raises(SignInError, match="challenge outside"):
            replace(RelayEvent(SID, state), url="https://claude.ai/auth")
