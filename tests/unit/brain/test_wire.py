"""The link between core and the brain runners: messages, reasons and frames (brain plan task B1).

Every table here is typed in from the brain plan (task B1 and section 5.3), never read back from
``trader_domain.brain_wire``: a verb that moves to the other direction, a reason that changes its
effect or its no-trade code, a frame cap that moves by one byte (mutation M72) or a message that
can be spelled two ways fails here.
"""

import hashlib
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, Final

import pytest
from pydantic import ValidationError

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import cycle_id_of, episode_id_of, pack_ref_of, request_id_of
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    LINK_BODY_MODELS,
    LINK_VERBS_TO_CORE,
    LINK_VERBS_TO_RUNNER,
    MAX_FRAME_BYTES,
    MAX_FRAMES_PER_SECOND,
    MAX_OUTPUT_JSON_BYTES,
    MAX_SYSTEM_TEXT_BYTES,
    MAX_USER_TEXT_BYTES,
    WIRE_VERSION,
    AccountCheck,
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallPurpose,
    CallUsage,
    FrameError,
    FrameFault,
    InstallEvent,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    RunnerHello,
    SignInCancel,
    SignInCode,
    SignInEvent,
    SignInStart,
    SignInState,
    SignOut,
    StateEffect,
    WireModel,
    decode_frame,
    encode_frame,
    frame_length,
)
from trader_domain.canonical_json import canonical_bytes

BOUNDARY_MS: Final = 1_792_000_800_000
CYCLE: Final = cycle_id_of(BOUNDARY_MS)
EPISODE: Final = episode_id_of(CYCLE, "BTCUSDT")
REQUEST: Final = request_id_of(CYCLE, Role.FORECASTER, ProviderId.CLAUDE_CLI, 0)
ACCOUNT: Final = "acc_01JABCDEFGHJKMNPQRSTVWXYZ0"
SESSION: Final = "sgn_01JABCDEFGHJKMNPQRSTVWXYZ0"
PACK_SHA256: Final = hashlib.sha256(b"pack").hexdigest()
TREE: Final = hashlib.sha256(b"tree").hexdigest()
NONCE: Final = "0123456789abcdef0123456789abcdef"
ANSWER: Final = '{"schema_id":"brain.forecast.v1"}'
URL: Final = "https://login.example.test/device?state=abc"
STARTED_NS: Final = 1_792_000_820_000_000_000
RECEIVED_NS: Final = 1_792_000_824_000_000_000
TO_CORE: Final = LINK_VERBS_TO_CORE
TO_RUNNER: Final = LINK_VERBS_TO_RUNNER

# The golden frame of ``call.cancel`` for REQUEST: header 0x53 = 83 payload bytes.
CANCEL_FRAME: Final = (
    b"\x00\x00\x00\x53"
    b'{"body":{"request_id":"req_377HSCQFRBTABCTFQJX6FS2XXT"},"v":1,"verb":"call.cancel"}'
)

# Brain plan task B1: every reason, its effect on the provider book and its no-trade code.
REASONS: Final[Mapping[str, tuple[str, str]]] = {
    "PROV.DISABLED": ("NONE", "AI_UNAVAILABLE"),
    "PROV.TERMS_BLOCKED": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.NOT_SIGNED_IN": ("SIGN_IN_NEEDED", "AI_UNAVAILABLE"),
    "PROV.SIGN_IN_IN_PROGRESS": ("NONE", "AI_UNAVAILABLE"),
    "PROV.AUTH_METHOD_REFUSED": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.ACCOUNT_BLOCKED": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.QUOTA_EXHAUSTED": ("QUOTA", "AI_UNAVAILABLE"),
    "PROV.PACING_DEFERRED": ("NONE", "AI_UNAVAILABLE"),
    "PROV.SLOT_BUSY": ("NONE", "AI_UNAVAILABLE"),
    "PROV.SERVER_THROTTLED": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.OVERLOADED": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.TIMEOUT": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.CANCELLED": ("NONE", "AI_UNAVAILABLE"),
    "PROV.SPAWN_FAILED": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.VERSION_MISMATCH": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.MODEL_REJECTED": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.SANDBOX_UNAVAILABLE": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.NETWORK_UNREACHABLE": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.RESOURCE_LIMIT": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.DEADLINE_TOO_SHORT": ("NONE", "AI_UNAVAILABLE"),
    "PROV.CLI_ERROR": ("FAULT", "AI_UNAVAILABLE"),
    "PROV.LOCKDOWN_VIOLATION": ("DISABLE", "AI_UNAVAILABLE"),
    "PROV.OUTPUT_TOO_LARGE": ("NONE", "MALFORMED_AI_RESPONSE"),
    "PROV.INVALID_OUTPUT": ("NONE", "MALFORMED_AI_RESPONSE"),
    "PROV.AMBIGUOUS_OUTPUT": ("NONE", "MALFORMED_AI_RESPONSE"),
    "PROV.UNGROUNDED_OUTPUT": ("NONE", "MALFORMED_AI_RESPONSE"),
    "PROV.STALE_RESPONSE": ("NONE", "MALFORMED_AI_RESPONSE"),
    "PROV.SECRET_IN_PROMPT": ("NONE", "AI_UNAVAILABLE"),
    "PROV.PROMPT_TOO_LARGE": ("NONE", "AI_UNAVAILABLE"),
    "PROV.LATE": ("NONE", "AI_UNAVAILABLE"),
}


# --- builders -------------------------------------------------------------------------------------


def request_fields(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "request_id": REQUEST,
        "cycle_id": CYCLE,
        "role": Role.FORECASTER,
        "purpose": CallPurpose.DECISION,
        "output_schema_id": "brain.forecast.v1",
        "pack_sha256": PACK_SHA256,
        "pack_ref": pack_ref_of(PACK_SHA256),
        "system_text": "You are a forecaster.",
        "user_text": "Forecast BTCUSDT.",
        "model_id": "claude-sonnet-4-5",
        "account_id": ACCOUNT,
        "deadline_utc_ns": STARTED_NS + 150_000_000_000,
    }
    fields.update(changes)
    return fields


def call_request(**changes: object) -> BrainCallRequest:
    return BrainCallRequest.model_validate(request_fields(**changes))


def probe_request(**changes: object) -> BrainCallRequest:
    base: dict[str, object] = {
        "purpose": CallPurpose.PROBE,
        "output_schema_id": "brain.canary.v1",
        "pack_sha256": None,
        "pack_ref": None,
        "system_text": "",
        "user_text": "Answer with the echo.",
    }
    base.update(changes)
    return call_request(**base)


def usage(**changes: object) -> CallUsage:
    fields: dict[str, object] = {
        "input_tokens": 1200,
        "cached_input_tokens": 900,
        "output_tokens": 180,
        "reasoning_tokens": None,
        "cost_usd_estimate": Decimal("0.01200"),
    }
    fields.update(changes)
    return CallUsage.model_validate(fields)


def result_fields(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "request_id": REQUEST,
        "outcome": CallOutcome.OK,
        "reason": None,
        "detail_code": None,
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "model": "claude-sonnet-4-5",
        "model_reported": "claude-sonnet-4-5-20260901",
        "cli_version": "2.1.292",
        "output_json": ANSWER,
        "output_sha256": hashlib.sha256(ANSWER.encode("utf-8")).hexdigest(),
        "started_utc_ns": STARTED_NS,
        "received_utc_ns": RECEIVED_NS,
        "latency_ms": 4000,
        "usage": usage(),
        "exit_code": 0,
        "signal": None,
        "stderr_sha256": hashlib.sha256(b"").hexdigest(),
        "quota_until_utc_ns": None,
        "lockdown_ok": True,
    }
    fields.update(changes)
    return fields


def ok_result(**changes: object) -> BrainCallResult:
    return BrainCallResult.model_validate(result_fields(**changes))


def abstain_result(why: BrainReason, /, **changes: object) -> BrainCallResult:
    base: dict[str, object] = {
        "outcome": CallOutcome.ABSTAIN,
        "reason": why,
        "detail_code": "S10",
        "output_json": None,
        "output_sha256": None,
        "exit_code": 1,
        "lockdown_ok": why is not BrainReason.LOCKDOWN_VIOLATION,
    }
    base.update(changes)
    return ok_result(**base)


def signin_fields(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "session_id": SESSION,
        "provider_id": ProviderId.CLAUDE_CLI,
        "account_id": ACCOUNT,
        "state": SignInState.WAITING_USER,
        "url": URL,
        "user_code": None,
        "needs_paste": True,
        "expires_utc_ns": STARTED_NS + 900_000_000_000,
        "reason": None,
    }
    fields.update(changes)
    return fields


def status_fields(**changes: object) -> dict[str, object]:
    fields: dict[str, object] = {
        "provider_id": ProviderId.AGY_CLI,
        "account_id": ACCOUNT,
        "installed": True,
        "cli_version": "1.3.5",
        "tree_sha256": TREE,
        "version_ok": True,
        "signed_in": None,
        "auth_method": None,
        "reason": None,
        "observed_utc_ns": STARTED_NS,
    }
    fields.update(changes)
    return fields


def every_message() -> list[tuple[LinkVerb, WireModel]]:
    """One message of every verb (two of call.result), all valid."""
    return [
        (
            LinkVerb.HELLO,
            RunnerHello(
                provider_id=ProviderId.CLAUDE_CLI,
                cli_version="2.1.292",
                tree_sha256=TREE,
                start_nonce=NONCE,
            ),
        ),
        (LinkVerb.CALL_RESULT, ok_result()),
        (
            LinkVerb.CALL_RESULT,
            abstain_result(
                BrainReason.QUOTA_EXHAUSTED,
                quota_until_utc_ns=RECEIVED_NS + 3_600_000_000_000,
                usage=usage(cost_usd_estimate=None, input_tokens=None),
            ),
        ),
        (LinkVerb.SIGNIN_EVENT, SignInEvent.model_validate(signin_fields())),
        (LinkVerb.STATUS_REPORT, ProviderStatusReport.model_validate(status_fields())),
        (
            LinkVerb.INSTALL_EVENT,
            InstallEvent(
                provider_id=ProviderId.AGY_CLI,
                cli_version="1.3.5",
                tree_sha256=TREE,
                observed_utc_ns=STARTED_NS,
            ),
        ),
        (LinkVerb.CALL_REQUEST, call_request()),
        (LinkVerb.CALL_CANCEL, CallCancel(request_id=REQUEST)),
        (LinkVerb.SIGNIN_START, SignInStart(session_id=SESSION, account_id=ACCOUNT)),
        (LinkVerb.SIGNIN_CODE, SignInCode(session_id=SESSION, code="Abc-123_xyz~!#")),
        (LinkVerb.SIGNIN_CANCEL, SignInCancel(session_id=SESSION)),
        (LinkVerb.SIGNOUT, SignOut(account_id=ACCOUNT)),
        (LinkVerb.ACCOUNT_CHECK, AccountCheck(account_id=ACCOUNT)),
        (LinkVerb.PROBE_CANARY, probe_request()),
    ]


def framed(payload: bytes) -> bytes:
    return len(payload).to_bytes(FRAME_HEADER_BYTES, "big") + payload


def envelope(verb: object, body: object, version: object = WIRE_VERSION) -> bytes:
    return framed(canonical_bytes({"v": version, "verb": verb, "body": body}))


def fault_of(frame: bytes, accept: frozenset[LinkVerb]) -> FrameFault:
    with pytest.raises(FrameError) as caught:
        decode_frame(frame, accept=accept)
    return caught.value.fault


def body_of(message: WireModel) -> dict[str, object]:
    dumped: dict[str, object] = message.model_dump(mode="python")
    return dumped


def payload_of(verb: LinkVerb, message: WireModel) -> bytes:
    return encode_frame(LinkFrame(verb, message))[FRAME_HEADER_BYTES:]


# --- tables -------------------------------------------------------------------------------------


def test_the_link_constants_are_the_plan_values() -> None:
    assert WIRE_VERSION == 1
    assert FRAME_HEADER_BYTES == 4
    assert MAX_FRAME_BYTES == 512 * 1024 == 524_288
    assert MAX_FRAMES_PER_SECOND == 10
    assert MAX_SYSTEM_TEXT_BYTES == 32 * 1024
    assert MAX_USER_TEXT_BYTES == 96 * 1024
    assert MAX_OUTPUT_JSON_BYTES == 64 * 1024


def test_the_verb_tables_are_pinned() -> None:
    assert {verb.value for verb in TO_CORE} == {
        "hello",
        "call.result",
        "signin.event",
        "status.report",
        "install.event",
    }
    assert {verb.value for verb in TO_RUNNER} == {
        "call.request",
        "call.cancel",
        "signin.start",
        "signin.code",
        "signin.cancel",
        "signout",
        "account.check",
        "probe.canary",
        "call.invoke.v1",
        "call.invoke.v2",
    }
    assert not TO_CORE & TO_RUNNER
    assert set(LinkVerb) == TO_CORE | TO_RUNNER
    assert {verb.value: model.__name__ for verb, model in LINK_BODY_MODELS.items()} == {
        "hello": "RunnerHello",
        "call.result": "BrainCallResult",
        "signin.event": "SignInEvent",
        "status.report": "ProviderStatusReport",
        "install.event": "InstallEvent",
        "call.request": "BrainCallRequest",
        "call.cancel": "CallCancel",
        "signin.start": "SignInStart",
        "signin.code": "SignInCode",
        "signin.cancel": "SignInCancel",
        "signout": "SignOut",
        "account.check": "AccountCheck",
        "probe.canary": "BrainCallRequest",
        "call.invoke.v1": "BrainInvocationV1",
        "call.invoke.v2": "BrainInvocationV2",
    }


def test_the_reason_table_is_pinned_and_every_reason_has_an_effect_and_a_code() -> None:
    table = {reason.value: (reason.state_effect.value, reason.ntc_name) for reason in BrainReason}
    assert table == REASONS
    assert len(BrainReason) == 30
    # Mutation M31: a server throttle is never taken as QUOTA.
    assert BrainReason.SERVER_THROTTLED.state_effect is not StateEffect.QUOTA
    assert BrainReason.QUOTA_EXHAUSTED.state_effect is StateEffect.QUOTA


def test_the_other_vocabularies_are_pinned() -> None:
    assert [state.value for state in SignInState] == [
        "STARTING",
        "WAITING_USER",
        "CODE_SUBMITTED",
        "VERIFYING",
        "DONE_OK",
        "FAILED",
        "EXPIRED",
        "CANCELLED",
    ]
    assert {outcome.value for outcome in CallOutcome} == {"OK", "ABSTAIN"}
    assert {purpose.value for purpose in CallPurpose} == {"DECISION", "PROBE"}
    assert {effect.value for effect in StateEffect} == {
        "NONE",
        "FAULT",
        "QUOTA",
        "SIGN_IN_NEEDED",
        "DISABLE",
    }


def test_no_message_field_has_a_default() -> None:
    """Fail closed: a field a sender forgot is a refusal, never a silent default."""
    models: set[type[WireModel]] = {*LINK_BODY_MODELS.values(), CallUsage}
    for model in models:
        optional = [name for name, field in model.model_fields.items() if not field.is_required()]
        assert optional == [], model.__name__


# --- round trips and the frame layout -----------------------------------------------------------


@pytest.mark.parametrize(
    ("verb", "message"), every_message(), ids=[verb.value for verb, _ in every_message()]
)
def test_every_message_round_trips_through_its_frame(verb: LinkVerb, message: WireModel) -> None:
    accept = TO_CORE if verb in TO_CORE else TO_RUNNER
    frame = encode_frame(LinkFrame(verb, message))
    decoded = decode_frame(frame, accept=accept)
    assert decoded == LinkFrame(verb, message)
    assert type(decoded.body) is type(message)
    assert encode_frame(decoded) == frame


def test_the_golden_frame_of_a_cancel() -> None:
    frame = encode_frame(LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=REQUEST)))
    assert frame == CANCEL_FRAME
    assert frame_length(frame[:FRAME_HEADER_BYTES]) == len(frame) - FRAME_HEADER_BYTES


def test_the_payload_is_the_canonical_envelope() -> None:
    message = call_request()
    payload = payload_of(LinkVerb.CALL_REQUEST, message)
    expected = canonical_bytes({"v": 1, "verb": "call.request", "body": body_of(message)})
    assert payload == expected


def test_money_travels_as_canonical_decimal_text() -> None:
    message = ok_result(usage=usage(cost_usd_estimate=Decimal("0.01200")))
    payload = payload_of(LinkVerb.CALL_RESULT, message)
    assert b'"cost_usd_estimate":"0.012"' in payload
    decoded = decode_frame(framed(payload), accept=TO_CORE).body
    assert isinstance(decoded, BrainCallResult)
    assert decoded.usage.cost_usd_estimate == Decimal("0.012")


# --- the cap (mutation M72) ---------------------------------------------------------------------

_ESCAPED_CONTROL_BYTES: Final = 6  # chr(1) is written as the six bytes of a JSON escape


def _sized_request(payload_bytes: int) -> BrainCallRequest:
    """A valid call.request whose frame payload is exactly ``payload_bytes`` long."""
    probe = call_request(user_text="a")
    overhead = len(payload_of(LinkVerb.CALL_REQUEST, probe)) - 1
    controls, plain = divmod(payload_bytes - overhead, _ESCAPED_CONTROL_BYTES)
    return call_request(user_text=chr(1) * controls + "a" * plain)


def test_a_frame_of_exactly_512_kib_passes_and_one_byte_more_is_refused() -> None:
    at_cap = _sized_request(MAX_FRAME_BYTES)
    frame = encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, at_cap))
    assert len(frame) == FRAME_HEADER_BYTES + MAX_FRAME_BYTES
    assert decode_frame(frame, accept=TO_RUNNER).body == at_cap

    over = _sized_request(MAX_FRAME_BYTES + 1)
    with pytest.raises(FrameError) as caught:
        encode_frame(LinkFrame(LinkVerb.CALL_REQUEST, over))
    assert caught.value.fault is FrameFault.TOO_LARGE

    # The same message, framed by hand: refused from the header, before any parsing.
    payload = canonical_bytes({"v": 1, "verb": "call.request", "body": body_of(over)})
    assert len(payload) == MAX_FRAME_BYTES + 1
    assert fault_of(framed(payload), TO_RUNNER) is FrameFault.TOO_LARGE


def test_the_header_is_judged_before_the_payload() -> None:
    at_cap = MAX_FRAME_BYTES.to_bytes(FRAME_HEADER_BYTES, "big")
    over = (MAX_FRAME_BYTES + 1).to_bytes(FRAME_HEADER_BYTES, "big")
    assert frame_length(at_cap) == MAX_FRAME_BYTES
    cases = [
        (over, FrameFault.TOO_LARGE),
        (b"\xff\xff\xff\xff", FrameFault.TOO_LARGE),
        (b"\x00\x00\x00\x00", FrameFault.EMPTY),
        (b"\x00\x00\x01", FrameFault.TRUNCATED),
        (b"\x00\x00\x00\x00\x01", FrameFault.TRUNCATED),
    ]
    for header, fault in cases:
        with pytest.raises(FrameError) as caught:
            frame_length(header)
        assert caught.value.fault is fault, header
    # Junk of exactly the cap passes the size gate and fails as JSON; one byte more never parses.
    assert fault_of(at_cap + b"{" * MAX_FRAME_BYTES, TO_CORE) is FrameFault.NOT_JSON
    assert fault_of(over + b"{" * (MAX_FRAME_BYTES + 1), TO_CORE) is FrameFault.TOO_LARGE


# --- refusals of decode_frame -------------------------------------------------------------------

_HELLO: Final = RunnerHello(
    provider_id=ProviderId.CLAUDE_CLI, cli_version="2.1.292", tree_sha256=TREE, start_nonce=NONCE
)
_HELLO_BODY: Final = body_of(_HELLO)
_HELLO_PAYLOAD: Final = payload_of(LinkVerb.HELLO, _HELLO)


def _hello_with(**changes: object) -> dict[str, object]:
    body = dict(_HELLO_BODY)
    body.update(changes)
    return body


def _without(body: Mapping[str, object], key: str) -> dict[str, object]:
    return {name: value for name, value in body.items() if name != key}


def _result_payload_with(old: bytes, new: bytes) -> bytes:
    payload = payload_of(LinkVerb.CALL_RESULT, ok_result())
    assert payload.count(old) == 1
    return framed(payload.replace(old, new))


_REFUSED: Final[list[tuple[str, bytes, frozenset[LinkVerb], FrameFault]]] = [
    ("not JSON", framed(b"{"), TO_CORE, FrameFault.NOT_JSON),
    ("an array", framed(b"[]"), TO_CORE, FrameFault.NOT_OBJECT),
    ("a string", framed(b'"hello"'), TO_CORE, FrameFault.NOT_OBJECT),
    (
        "no body",
        framed(canonical_bytes({"v": 1, "verb": "hello"})),
        TO_CORE,
        FrameFault.BAD_ENVELOPE,
    ),
    (
        "an extra key",
        framed(canonical_bytes({"v": 1, "verb": "hello", "body": _HELLO_BODY, "id": 1})),
        TO_CORE,
        FrameFault.BAD_ENVELOPE,
    ),
    ("version 0", envelope("hello", _HELLO_BODY, version=0), TO_CORE, FrameFault.BAD_VERSION),
    ("version 2", envelope("hello", _HELLO_BODY, version=2), TO_CORE, FrameFault.BAD_VERSION),
    ("version true", envelope("hello", _HELLO_BODY, version=True), TO_CORE, FrameFault.BAD_VERSION),
    ("version text", envelope("hello", _HELLO_BODY, version="1"), TO_CORE, FrameFault.BAD_VERSION),
    ("version null", envelope("hello", _HELLO_BODY, version=None), TO_CORE, FrameFault.BAD_VERSION),
    (
        "version float",
        framed(_HELLO_PAYLOAD.replace(b'"v":1,', b'"v":1.0,')),
        TO_CORE,
        FrameFault.NOT_JSON,
    ),
    ("unknown verb", envelope("call.execute", {}), TO_CORE, FrameFault.UNKNOWN_VERB),
    ("verb in capitals", envelope("HELLO", _HELLO_BODY), TO_CORE, FrameFault.UNKNOWN_VERB),
    ("verb a number", envelope(5, _HELLO_BODY), TO_CORE, FrameFault.UNKNOWN_VERB),
    ("verb null", envelope(None, _HELLO_BODY), TO_CORE, FrameFault.UNKNOWN_VERB),
    ("hello sent to a runner", framed(_HELLO_PAYLOAD), TO_RUNNER, FrameFault.UNKNOWN_VERB),
    (
        "a request sent to core",
        framed(payload_of(LinkVerb.CALL_REQUEST, call_request())),
        TO_CORE,
        FrameFault.UNKNOWN_VERB,
    ),
    ("body an array", envelope("hello", []), TO_CORE, FrameFault.BODY_NOT_OBJECT),
    ("body a string", envelope("hello", "x"), TO_CORE, FrameFault.BODY_NOT_OBJECT),
    ("body null", envelope("hello", None), TO_CORE, FrameFault.BODY_NOT_OBJECT),
    ("extra body field", envelope("hello", _hello_with(pid=7)), TO_CORE, FrameFault.BAD_BODY),
    (
        "missing body field",
        envelope("hello", _without(_HELLO_BODY, "start_nonce")),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "unknown provider",
        envelope("hello", _hello_with(provider_id="claude")),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "version as a number",
        envelope("hello", _hello_with(cli_version=2)),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "nonce in capitals",
        envelope("hello", _hello_with(start_nonce=NONCE.upper())),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "a bool for an integer",
        _result_payload_with(b'"latency_ms":4000', b'"latency_ms":true'),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "text for an integer",
        _result_payload_with(b'"latency_ms":4000', b'"latency_ms":"4000"'),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "money as a JSON integer",
        _result_payload_with(b'"cost_usd_estimate":"0.012"', b'"cost_usd_estimate":1'),
        TO_CORE,
        FrameFault.BAD_BODY,
    ),
    (
        "money as a JSON float",
        _result_payload_with(b'"cost_usd_estimate":"0.012"', b'"cost_usd_estimate":0.012'),
        TO_CORE,
        FrameFault.NOT_JSON,
    ),
    (
        "NaN",
        _result_payload_with(b'"latency_ms":4000', b'"latency_ms":NaN'),
        TO_CORE,
        FrameFault.NOT_JSON,
    ),
    (
        "a duplicate key",
        _result_payload_with(b'"latency_ms":4000', b'"latency_ms":4000,"latency_ms":4000'),
        TO_CORE,
        FrameFault.NOT_JSON,
    ),
    ("a byte order mark", framed(b"\xef\xbb\xbf" + _HELLO_PAYLOAD), TO_CORE, FrameFault.NOT_JSON),
    (
        "ten thousand brackets",
        framed(b"[" * 10_000 + b"]" * 10_000),
        TO_CORE,
        FrameFault.NOT_JSON,
    ),
    (
        "white space",
        framed(_HELLO_PAYLOAD.replace(b'"v":1', b'"v": 1')),
        TO_CORE,
        FrameFault.NOT_CANONICAL,
    ),
    ("a trailing newline", framed(_HELLO_PAYLOAD + b"\n"), TO_CORE, FrameFault.NOT_CANONICAL),
    (
        "keys out of order",
        framed(b'{"v":1,' + _HELLO_PAYLOAD[1:].replace(b',"v":1', b"")),
        TO_CORE,
        FrameFault.NOT_CANONICAL,
    ),
    (
        "money not in canonical text",
        _result_payload_with(b'"cost_usd_estimate":"0.012"', b'"cost_usd_estimate":"0.0120"'),
        TO_CORE,
        FrameFault.NOT_CANONICAL,
    ),
]


@pytest.mark.parametrize(
    ("frame", "accept", "fault"),
    [case[1:] for case in _REFUSED],
    ids=[case[0] for case in _REFUSED],
)
def test_decode_frame_refuses(frame: bytes, accept: frozenset[LinkVerb], fault: FrameFault) -> None:
    assert fault_of(frame, accept) is fault


def test_a_request_holding_raw_utf8_text_is_not_canonical() -> None:
    message = call_request(user_text="price " + chr(0xE9) + chr(0x20AC))
    payload = payload_of(LinkVerb.CALL_REQUEST, message)
    escaped = b"price " + chr(0x5C).encode() + b"u00e9" + chr(0x5C).encode() + b"u20ac"
    assert escaped in payload
    raw = payload.replace(escaped, ("price " + chr(0xE9) + chr(0x20AC)).encode("utf-8"))
    assert fault_of(framed(raw), TO_RUNNER) is FrameFault.NOT_CANONICAL


def test_a_length_that_does_not_match_is_refused() -> None:
    frame = encode_frame(LinkFrame(LinkVerb.HELLO, _HELLO))
    assert fault_of(frame[:-1], TO_CORE) is FrameFault.LENGTH_MISMATCH
    assert fault_of(frame + b"}", TO_CORE) is FrameFault.LENGTH_MISMATCH
    assert fault_of(frame[:3], TO_CORE) is FrameFault.TRUNCATED
    assert fault_of(b"", TO_CORE) is FrameFault.TRUNCATED


def test_a_frame_must_carry_the_body_model_of_its_verb() -> None:
    wrong: list[tuple[Any, WireModel]] = [
        (LinkVerb.HELLO, CallCancel(request_id=REQUEST)),
        (LinkVerb.CALL_REQUEST, probe_request()),
        (LinkVerb.PROBE_CANARY, call_request()),
        ("hello", _HELLO),
    ]
    for verb, body in wrong:
        with pytest.raises(FrameError) as caught:
            LinkFrame(verb, body)
        assert caught.value.fault is FrameFault.BAD_BODY


def test_a_canary_sent_as_a_decision_call_is_refused_on_decode() -> None:
    payload = canonical_bytes({"v": 1, "verb": "call.request", "body": body_of(probe_request())})
    assert fault_of(framed(payload), TO_RUNNER) is FrameFault.BAD_BODY


# --- the call request ---------------------------------------------------------------------------

_E_ACUTE: Final = chr(0xE9)  # two bytes in UTF-8


def test_the_text_caps_count_utf8_bytes_at_the_boundary() -> None:
    widest_system = _E_ACUTE * (MAX_SYSTEM_TEXT_BYTES // 2)
    assert call_request(system_text=widest_system).system_text == widest_system
    assert len(call_request(user_text="u" * MAX_USER_TEXT_BYTES).user_text) == MAX_USER_TEXT_BYTES
    with pytest.raises(ValidationError):
        call_request(system_text=_E_ACUTE * (MAX_SYSTEM_TEXT_BYTES // 2) + "a")
    with pytest.raises(ValidationError):
        call_request(user_text="u" * (MAX_USER_TEXT_BYTES + 1))
    with pytest.raises(ValidationError):
        call_request(user_text=_E_ACUTE * (MAX_USER_TEXT_BYTES // 2) + "a")


_BAD_REQUESTS: Final[list[tuple[str, dict[str, object]]]] = [
    ("empty user text", {"user_text": ""}),
    ("NUL in the user text", {"user_text": "a" + chr(0) + "b"}),
    ("lone surrogate", {"user_text": "a" + chr(0xD800)}),
    ("NUL in the system text", {"system_text": chr(0)}),
    ("empty system text of a decision", {"system_text": ""}),
    ("decision without a digest", {"pack_sha256": None}),
    ("decision without a reference", {"pack_ref": None}),
    ("reference of another digest", {"pack_ref": "pk_" + "0" * 16}),
    ("digest in capitals", {"pack_sha256": PACK_SHA256.upper()}),
    ("schema id in capitals", {"output_schema_id": "Brain.Forecast.v1"}),
    ("schema id without a dot", {"output_schema_id": "brain"}),
    ("schema id with an empty part", {"output_schema_id": "brain..v1"}),
    ("negative deadline", {"deadline_utc_ns": -1}),
    ("deadline above int64", {"deadline_utc_ns": 2**63}),
    ("bool deadline", {"deadline_utc_ns": True}),
    ("episode as request id", {"request_id": EPISODE}),
    ("episode as cycle id", {"cycle_id": EPISODE}),
    ("account not a ULID", {"account_id": "acc_" + "I" * 26}),
    ("model with a space", {"model_id": "claude sonnet"}),
    ("role as text", {"role": "FORECASTER"}),
    ("unknown field", {"provider_id": ProviderId.CLAUDE_CLI}),
]


@pytest.mark.parametrize(
    "changes", [case[1] for case in _BAD_REQUESTS], ids=[case[0] for case in _BAD_REQUESTS]
)
def test_a_malformed_request_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        call_request(**changes)


def test_a_probe_carries_no_pack() -> None:
    assert probe_request().pack_sha256 is None
    with pytest.raises(ValidationError):
        probe_request(pack_sha256=PACK_SHA256, pack_ref=pack_ref_of(PACK_SHA256))
    with pytest.raises(ValidationError):
        probe_request(pack_ref=pack_ref_of(PACK_SHA256))


def test_messages_are_frozen() -> None:
    message = call_request()
    with pytest.raises(ValidationError):
        message.user_text = "changed"  # type: ignore[misc]


# --- the call result ----------------------------------------------------------------------------


def test_ok_and_abstain_results_are_consistent_by_construction() -> None:
    assert ok_result().reason is None
    quota = abstain_result(BrainReason.QUOTA_EXHAUSTED, quota_until_utc_ns=RECEIVED_NS + 1)
    assert quota.output_json is None
    lockdown = abstain_result(BrainReason.LOCKDOWN_VIOLATION, exit_code=None, signal=9)
    assert lockdown.lockdown_ok is False


_BIG_ANSWER: Final = '"' + "x" * (MAX_OUTPUT_JSON_BYTES - 2) + '"'


def _answer(text: str) -> dict[str, object]:
    return {"output_json": text, "output_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def test_the_answer_cap_holds_at_64_kib() -> None:
    assert ok_result(**_answer(_BIG_ANSWER)).output_json == _BIG_ANSWER
    with pytest.raises(ValidationError):
        ok_result(**_answer(_BIG_ANSWER + " "))


_BAD_RESULTS: Final[list[tuple[str, dict[str, object]]]] = [
    ("OK with a reason", {"reason": BrainReason.INVALID_OUTPUT}),
    ("OK without an answer", {"output_json": None, "output_sha256": None}),
    ("OK with a wrong digest", {"output_sha256": hashlib.sha256(b"other").hexdigest()}),
    ("OK without a digest", {"output_sha256": None}),
    ("OK with a broken lockdown", {"lockdown_ok": False}),
    ("OK with a quota time", {"quota_until_utc_ns": RECEIVED_NS}),
    ("empty answer", _answer("")),
    ("received before started", {"received_utc_ns": STARTED_NS - 1}),
    ("exit code and signal", {"signal": 9}),
    ("exit code 256", {"exit_code": 256}),
    ("signal 0", {"exit_code": None, "signal": 0}),
    ("bool latency", {"latency_ms": True}),
    ("negative latency", {"latency_ms": -1}),
    ("detail code with a space", {"detail_code": "exit 1"}),
    ("version with a space", {"cli_version": "2.1.292 beta"}),
    ("unknown field", {"stdout": "x"}),
    ("outcome as text", {"outcome": "OK"}),
]


@pytest.mark.parametrize(
    "changes", [case[1] for case in _BAD_RESULTS], ids=[case[0] for case in _BAD_RESULTS]
)
def test_a_malformed_ok_result_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ok_result(**changes)


_BAD_ABSTAINS: Final[list[tuple[str, BrainReason, dict[str, object]]]] = [
    ("no reason", BrainReason.TIMEOUT, {"reason": None}),
    ("an answer", BrainReason.INVALID_OUTPUT, _answer(ANSWER)),
    ("only a digest", BrainReason.CLI_ERROR, {"output_sha256": TREE}),
    (
        "lockdown reason with a clean lockdown",
        BrainReason.LOCKDOWN_VIOLATION,
        {"lockdown_ok": True},
    ),
    ("broken lockdown under another reason", BrainReason.TIMEOUT, {"lockdown_ok": False}),
    ("quota time on a timeout", BrainReason.TIMEOUT, {"quota_until_utc_ns": RECEIVED_NS}),
]


@pytest.mark.parametrize(
    ("reason", "changes"),
    [case[1:] for case in _BAD_ABSTAINS],
    ids=[case[0] for case in _BAD_ABSTAINS],
)
def test_a_malformed_abstain_result_is_refused(
    reason: BrainReason, changes: dict[str, object]
) -> None:
    with pytest.raises(ValidationError):
        abstain_result(reason, **changes)


@pytest.mark.parametrize(
    "cost",
    [
        pytest.param(0.5, id="float"),
        pytest.param(1, id="integer"),
        pytest.param(True, id="bool"),
        pytest.param(Decimal("-0.01"), id="negative"),
        pytest.param(Decimal("NaN"), id="NaN"),
        pytest.param("1e400", id="out of range"),
    ],
)
def test_money_is_a_finite_non_negative_decimal(cost: object) -> None:
    with pytest.raises(ValidationError):
        usage(cost_usd_estimate=cost)


# --- sign-in, status, hello ---------------------------------------------------------------------


def test_a_sign_in_event_shows_the_url_only_while_waiting() -> None:
    assert SignInEvent.model_validate(signin_fields()).url == URL
    device = signin_fields(needs_paste=False, user_code="ABCD-EFGH")
    assert SignInEvent.model_validate(device).user_code == "ABCD-EFGH"
    done = signin_fields(state=SignInState.DONE_OK, url=None, needs_paste=False)
    assert SignInEvent.model_validate(done).url is None
    failed = signin_fields(
        state=SignInState.FAILED, url=None, needs_paste=False, reason="URL_HOST_REFUSED"
    )
    assert SignInEvent.model_validate(failed).reason == "URL_HOST_REFUSED"


_BAD_SIGNINS: Final[list[tuple[str, dict[str, object]]]] = [
    ("waiting without a URL", {"url": None}),
    ("waiting with nothing to do", {"needs_paste": False}),
    ("done with a URL", {"state": SignInState.DONE_OK, "needs_paste": False}),
    ("cancelled asking for a paste", {"state": SignInState.CANCELLED, "url": None}),
    (
        "expired with a code",
        {"state": SignInState.EXPIRED, "url": None, "needs_paste": False, "user_code": "ABCD"},
    ),
    ("failed without a reason", {"state": SignInState.FAILED, "url": None, "needs_paste": False}),
    ("plain http", {"url": "http://login.example.test/device"}),
    ("javascript", {"url": "javascript:alert(1)"}),
    ("https without a host", {"url": "https:///device"}),
    ("white space in the URL", {"url": "https://login.example.test/a b"}),
    ("URL too long", {"url": "https://login.example.test/" + "a" * 2048}),
    ("short device code", {"user_code": "AB"}),
    ("device code with a space", {"user_code": "ABCD EFGH"}),
    ("session not a ULID", {"session_id": "sgn_short"}),
]


@pytest.mark.parametrize(
    "changes", [case[1] for case in _BAD_SIGNINS], ids=[case[0] for case in _BAD_SIGNINS]
)
def test_a_malformed_sign_in_event_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SignInEvent.model_validate(signin_fields(**changes))


_SECRET_CODE: Final = "Sx9-pasted-code"


def test_the_pasted_code_never_shows_in_repr_errors_or_frame_faults() -> None:
    message = SignInCode(session_id=SESSION, code=_SECRET_CODE)
    assert _SECRET_CODE not in repr(message)
    assert _SECRET_CODE not in str(message)
    bad_code = _SECRET_CODE + " with a space"
    with pytest.raises(ValidationError) as caught:
        SignInCode(session_id=SESSION, code=bad_code)
    assert _SECRET_CODE not in str(caught.value)
    frame = envelope("signin.code", {"session_id": SESSION, "code": bad_code})
    with pytest.raises(FrameError) as refused:
        decode_frame(frame, accept=TO_RUNNER)
    assert refused.value.fault is FrameFault.BAD_BODY
    assert _SECRET_CODE not in str(refused.value)
    assert refused.value.__cause__ is None


@pytest.mark.parametrize(
    "code",
    [
        pytest.param("short", id="seven characters"),
        pytest.param("x" * 2049, id="2049 characters"),
        pytest.param("tab" + chr(9) + "inside", id="a tab"),
        pytest.param("caf" + chr(0xE9) + "-code", id="not ASCII"),
    ],
)
def test_a_pasted_code_is_printable_ascii_of_8_to_2048_characters(code: str) -> None:
    assert SignInCode(session_id=SESSION, code="x" * 8).code == "x" * 8
    assert SignInCode(session_id=SESSION, code="x" * 2048).code == "x" * 2048
    with pytest.raises(ValidationError):
        SignInCode(session_id=SESSION, code=code)


_BAD_STATUS: Final[list[tuple[str, dict[str, object]]]] = [
    ("installed without a version", {"cli_version": None}),
    ("installed without a digest", {"tree_sha256": None}),
    ("not installed with a version", {"installed": False, "tree_sha256": None}),
    # Review BR-MUT-07 (W19): version_ok is None here, so only signed_in True is refused.
    (
        "not installed but signed in",
        {
            "installed": False,
            "cli_version": None,
            "tree_sha256": None,
            "version_ok": None,
            "signed_in": True,
        },
    ),
    (
        "not installed but version ok",
        {"installed": False, "cli_version": None, "tree_sha256": None},
    ),
    ("bool as text", {"installed": "true"}),
]


@pytest.mark.parametrize(
    "changes", [case[1] for case in _BAD_STATUS], ids=[case[0] for case in _BAD_STATUS]
)
def test_a_malformed_status_report_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProviderStatusReport.model_validate(status_fields(**changes))


def test_a_cli_that_is_not_installed_is_never_signed_in() -> None:
    """Review BR-MUT-07 (W19): UNKNOWN is never PASS; a missing CLI passes no check at all."""
    missing = {"installed": False, "cli_version": None, "tree_sha256": None, "version_ok": None}
    assert ProviderStatusReport.model_validate(status_fields(**missing)).signed_in is None
    with pytest.raises(ValidationError, match="not installed"):
        ProviderStatusReport.model_validate(status_fields(**missing, signed_in=True))
    with pytest.raises(ValidationError, match="not installed"):
        ProviderStatusReport.model_validate(status_fields(**{**missing, "version_ok": True}))


def test_a_missing_cli_reports_unknown_never_a_pass() -> None:
    missing = status_fields(
        installed=False,
        cli_version=None,
        tree_sha256=None,
        version_ok=None,
        signed_in=None,
        reason=BrainReason.SPAWN_FAILED,
    )
    report = ProviderStatusReport.model_validate(missing)
    assert report.version_ok is None
    assert report.signed_in is None
