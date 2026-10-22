"""New fake-byte-port boundary proof only; no production port or old-test credit."""

import hashlib
import json
import traceback
from collections.abc import Callable
from decimal import Decimal
from typing import cast

import pytest

from tests.unit.brain import framed_exchange_fixture as fixture
from tests.unit.brain.framed_exchange_fixture import exchange_prepared_frame_once
from tests.unit.brain.pack_builders import (
    ADVISOR,
    DECISION,
    FORECAST,
    call_request,
    changed,
    evidence_pack,
    text,
    valid_answer,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_context import PreparedGroundedContext, prepare_grounded_context
from trader_domain.brain_grounding import GroundingContractError
from trader_domain.brain_outputs import Abstain, Parsed, SchemaMode
from trader_domain.brain_pack import EvidencePack, SelfReview
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallPurpose,
    CallUsage,
    LinkFrame,
    LinkVerb,
    decode_frame,
    encode_frame,
)
from trader_domain.canonical_json import canonical_bytes

CANARY = "PUBLIC_SYNTHETIC_FRAME_PRIVATE_CANARY_01a16039"
OTHER_ACCOUNT = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
PROVIDER = ProviderId.CLAUDE_CLI


def originals(schema: str = FORECAST) -> tuple[BrainCallRequest, EvidencePack]:
    pack = evidence_pack()
    request = call_request(pack, schema).model_copy(
        update={"system_text": CANARY, "user_text": CANARY + "\n\u0627", "deadline_utc_ns": 200}
    )
    return request, pack


def prepared(request: BrainCallRequest, pack: EvidencePack) -> PreparedGroundedContext:
    return prepare_grounded_context(
        PROVIDER,
        request,
        pack,
        mode=SchemaMode.NATIVE,
        symbol=None if request.output_schema_id == FORECAST else "BTCUSDT",
    )


def result_for(request: BrainCallRequest, raw: str) -> BrainCallResult:
    return BrainCallResult(
        request_id=request.request_id,
        outcome=CallOutcome.OK,
        reason=None,
        detail_code=None,
        provider_id=PROVIDER,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=None,
        cli_version="1.0.0",
        output_json=raw,
        output_sha256=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        started_utc_ns=100,
        received_utc_ns=101,
        latency_ms=1,
        usage=CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        ),
        exit_code=0,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=True,
    )


def response(result: BrainCallResult) -> bytes:
    return encode_frame(LinkFrame(LinkVerb.CALL_RESULT, result))


def owned_frames_clean(error: BaseException, *private: object) -> None:
    tb = error.__traceback__
    found = False
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_code.co_filename == fixture.__file__:
            found = True
            assert frame.f_code.co_freevars == ()
            local = frame.f_locals
            assert CANARY not in repr(local)
            assert all(
                value is not offered
                for value in local.values()
                for offered in private
                if offered is not None
            )
            for key in (
                "prepared",
                "exchange_frame",
                "request",
                "view",
                "request_frame",
                "response_frame",
                "decoded",
                "result",
                "checked",
                "method",
                "error",
            ):
                assert key not in local or local[key] is None
        tb = tb.tb_next
    assert found


def refused(action: Callable[[], object], code: str, *private: object) -> GroundingContractError:
    with pytest.raises(GroundingContractError) as caught:
        action()
    error = caught.value
    assert type(error) is GroundingContractError
    assert error.code == code
    assert error.args == ("grounding contract refused: " + code,)
    assert error.__context__ is None
    assert error.__cause__ is None
    assert CANARY not in "".join(traceback.format_exception(error))
    owned_frames_clean(error, *private)
    return error


@pytest.mark.parametrize("schema", [FORECAST, ADVISOR, DECISION])
def test_original_roundtrip_uses_the_same_immutable_object_once_and_full_header_hash(
    schema: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = originals(schema)
    owner = prepared(request, pack)
    result = result_for(request, text(valid_answer(pack, schema)))
    returned = response(result)
    encoded: list[bytes] = []
    sent: list[bytes] = []
    copies: list[BrainCallRequest] = []
    original_copy = PreparedGroundedContext.outbound_request

    def copy_once(value: PreparedGroundedContext) -> BrainCallRequest:
        copied = original_copy(value)
        copies.append(copied)
        return copied

    def encode(frame: LinkFrame) -> bytes:
        raw = encode_frame(frame)
        encoded.append(raw)
        return raw

    def port(raw: bytes) -> bytes:
        sent.append(raw)
        assert type(raw) is bytes
        assert raw is encoded[0]
        assert decode_frame(raw, accept=frozenset({LinkVerb.CALL_REQUEST})).body == request
        return returned

    monkeypatch.setattr(PreparedGroundedContext, "outbound_request", copy_once)
    monkeypatch.setattr(fixture, "encode_frame", encode)
    answer = exchange_prepared_frame_once(owner, port)
    assert len(copies) == len(encoded) == len(sent) == 1
    assert copies[0] is not request
    assert answer.request_frame_sha256 == hashlib.sha256(sent[0]).hexdigest()
    assert answer.request_frame_sha256 != hashlib.sha256(sent[0][4:]).hexdigest()
    assert answer.response_frame_sha256 == hashlib.sha256(returned).hexdigest()
    assert answer.response_frame_sha256 != answer.request_frame_sha256
    assert answer.inspection == owner.inspection()
    assert answer.transport_result == result
    assert answer.transport_result is not result
    assert type(answer.checked_output) is Parsed
    assert answer.checked_output.schema_id.value == schema
    assert repr(answer) == "GroundedFrameExchange()"
    assert CANARY not in repr(answer)


@pytest.mark.parametrize("when", ["before_port", "inside_port"])
def test_mutating_original_caller_dtos_cannot_redirect_held_context(when: str) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    expected = owner.outbound_request()
    returned = response(result_for(request, text(valid_answer(pack, FORECAST))))
    sent: list[bytes] = []

    def mutate() -> None:
        object.__setattr__(request, "account_id", OTHER_ACCOUNT)
        object.__setattr__(request, "deadline_utc_ns", 1)
        object.__setattr__(request, "user_text", "changed offered text")
        object.__setattr__(pack.symbols[0].mark, "mark", Decimal(1))

    if when == "before_port":
        mutate()

    def port(raw: bytes) -> bytes:
        sent.append(raw)
        mutate()
        return returned

    answer = exchange_prepared_frame_once(owner, port)
    assert len(sent) == 1
    assert decode_frame(sent[0], accept=frozenset({LinkVerb.CALL_REQUEST})).body == expected
    assert type(answer.checked_output) is Parsed
    assert answer.transport_result.account_id == expected.account_id
    assert owner.outbound_request() == expected


@pytest.mark.parametrize("kind", ["transport_abstain", "parser_abstain", "parsed"])
def test_transport_and_parser_results_remain_distinct(kind: str) -> None:
    request, pack = originals()
    result = result_for(
        request, "{}" if kind == "parser_abstain" else text(valid_answer(pack, FORECAST))
    )
    if kind == "transport_abstain":
        result = result.model_copy(
            update={
                "outcome": CallOutcome.ABSTAIN,
                "reason": BrainReason.TIMEOUT,
                "output_json": None,
                "output_sha256": None,
            }
        )
    answer = exchange_prepared_frame_once(prepared(request, pack), lambda _raw: response(result))
    assert answer.transport_result.outcome is result.outcome
    if kind == "parsed":
        assert type(answer.checked_output) is Parsed
    else:
        assert type(answer.checked_output) is Abstain
        assert answer.checked_output.reason is (
            BrainReason.TIMEOUT if kind == "transport_abstain" else BrainReason.INVALID_OUTPUT
        )
        if kind == "transport_abstain":
            assert answer.checked_output.message == "transport abstained"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("request_id", "req_00000000000000000000000000", "IDENTITY"),
        ("provider_id", ProviderId.AGY_CLI, "IDENTITY"),
        ("account_id", OTHER_ACCOUNT, "IDENTITY"),
        ("model", "other-model", "IDENTITY"),
        ("received_utc_ns", 201, "CHRONOLOGY"),
    ],
)
def test_original_grounding_refuses_changed_identity_or_late_result(
    field: str, value: object, code: str
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    good = result_for(request, text(valid_answer(pack, FORECAST)))
    bad = response(good.model_copy(update={field: value}))
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        return bad

    refused(lambda: exchange_prepared_frame_once(owner, port), code, owner, port, bad)
    assert len(calls) == 1
    assert (
        type(exchange_prepared_frame_once(owner, lambda _raw: response(good)).checked_output)
        is Parsed
    )


def test_wrong_pack_reference_remains_a_real_parser_abstention() -> None:
    request, pack = originals()
    raw = text(changed(valid_answer(pack, FORECAST), "pack_hash", "pk_0000000000000000"))
    result = result_for(request, raw)
    answer = exchange_prepared_frame_once(prepared(request, pack), lambda _raw: response(result))
    assert answer.transport_result.outcome is CallOutcome.OK
    assert type(answer.checked_output) is Abstain
    assert answer.checked_output.reason is BrainReason.UNGROUNDED_OUTPUT


def test_probe_is_refused_by_original_preparation_with_no_port_call() -> None:
    request, pack = originals()
    probe = request.model_copy(
        update={"purpose": CallPurpose.PROBE, "pack_sha256": None, "pack_ref": None}
    )
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        raise AssertionError("no prepared PROBE owner exists")

    with pytest.raises(GroundingContractError, match="CONTEXT"):
        exchange_prepared_frame_once(prepared(probe, pack), port)
    assert calls == []


def test_probe_outbound_fault_injection_is_refused_before_port(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    probe = request.model_copy(
        update={"purpose": CallPurpose.PROBE, "pack_sha256": None, "pack_ref": None}
    )
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        raise AssertionError("original LinkFrame must refuse")

    monkeypatch.setattr(PreparedGroundedContext, "outbound_request", lambda _self: probe)
    refused(lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, probe)
    assert calls == []


def malformed_payload(payload: bytes, case: str) -> bytes:
    tree = json.loads(payload)
    if case == "wrong_version":
        tree["v"] = 2
    elif case == "extra_field":
        tree["body"]["extra"] = CANARY
    elif case == "bad_body":
        tree["body"]["received_utc_ns"] = True
    return canonical_bytes(tree)


@pytest.mark.parametrize(
    "case",
    [
        "short_header",
        "empty",
        "length_mismatch",
        "over_header",
        "over_bytes",
        "wrong_verb",
        "wrong_version",
        "noncanonical",
        "duplicate_keys",
        "extra_field",
        "bad_body",
    ],
)
def test_original_b1_refusals_are_closed_without_a_second_parser(
    case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    original = response(result_for(request, text(valid_answer(pack, FORECAST))))
    payload = original[4:]
    if case == "short_header":
        bad = b"\x00\x01"
    elif case == "empty":
        bad = b"\x00" * 4
    elif case == "length_mismatch":
        bad = (len(payload) + 1).to_bytes(4, "big") + payload
    elif case == "over_header":
        bad = (512 * 1024 + 1).to_bytes(4, "big")
    elif case == "over_bytes":
        bad = b"x" * (512 * 1024 + 5)
    elif case == "wrong_verb":
        bad = encode_frame(
            LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=request.request_id))
        )
    else:
        payload = malformed_payload(payload, case)
        if case == "noncanonical":
            payload = b" " + payload
        elif case == "duplicate_keys":
            payload = payload.replace(b'"v":1', b'"v":1,"v":1', 1)
        bad = len(payload).to_bytes(4, "big") + payload
    calls: list[bytes] = []
    decoded: list[bytes] = []

    def checked_decode(raw: bytes, *, accept: frozenset[LinkVerb]) -> LinkFrame:
        decoded.append(raw)
        assert case != "over_bytes", "oversize must refuse before decoder"
        return decode_frame(raw, accept=accept)

    monkeypatch.setattr(fixture, "decode_frame", checked_decode)

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        return bad

    refused(lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, bad)
    assert len(decoded) == (0 if case == "over_bytes" else 1)
    assert len(calls) == 1


@pytest.mark.parametrize("kind", ["bytearray", "memoryview", "bytes_subclass", "object"])
def test_response_types_are_refused_before_offered_protocols(kind: str) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    calls: list[str] = []

    class HostileBytes(bytes):
        def __len__(self) -> int:
            calls.append("len")
            raise AssertionError("no offered protocol")

    offered: object = {
        "bytearray": bytearray(b"test"),
        "memoryview": memoryview(b"test"),
        "bytes_subclass": HostileBytes(b"test"),
        "object": object(),
    }[kind]
    port_calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        port_calls.append(raw)
        return cast("bytes", offered)

    refused(lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, offered)
    assert len(port_calls) == 1
    assert calls == []


@pytest.mark.parametrize("bad", [None, 1, "port"])
def test_invalid_port_shape_refuses_before_outbound_copy(
    bad: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    copied: list[object] = []

    def forbidden(value: PreparedGroundedContext) -> BrainCallRequest:
        copied.append(value)
        raise AssertionError("invalid port must not copy")

    monkeypatch.setattr(PreparedGroundedContext, "outbound_request", forbidden)
    refused(
        lambda: exchange_prepared_frame_once(owner, cast("Callable[[bytes], bytes]", bad)),
        "INPUT",
        owner,
        bad,
    )
    assert copied == []


def test_wrong_owner_type_never_calls_port() -> None:
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        return b""

    wrong = object()
    refused(
        lambda: exchange_prepared_frame_once(cast("PreparedGroundedContext", wrong), port),
        "INPUT",
        wrong,
        port,
    )
    assert calls == []


def test_port_exception_is_one_call_fixed_failure_and_context_remains_reusable() -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    foreign = RuntimeError(CANARY)
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        raise foreign

    error = refused(
        lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, foreign
    )
    assert error.__traceback__ is not foreign.__traceback__
    assert len(calls) == 1
    result = result_for(request, text(valid_answer(pack, FORECAST)))
    assert (
        type(exchange_prepared_frame_once(owner, lambda _raw: response(result)).checked_output)
        is Parsed
    )


@pytest.mark.parametrize("control", [KeyboardInterrupt, SystemExit])
def test_process_control_identity_is_preserved_after_owned_cleanup(
    control: type[BaseException],
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    stop = control(CANARY)
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        raise stop

    with pytest.raises(control) as caught:
        exchange_prepared_frame_once(owner, port)
    assert caught.value is stop
    assert len(calls) == 1
    owned_frames_clean(stop, owner, port, request, pack)
    assert owner.outbound_request() == request


@pytest.mark.parametrize("where", ["encode_frame", "decode_frame", "_exchange_closed"])
def test_unexpected_owned_helper_failure_is_closed(
    where: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    result = result_for(request, text(valid_answer(pack, FORECAST)))
    calls: list[bytes] = []

    def fail(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError(CANARY)

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        return response(result)

    monkeypatch.setattr(fixture, where, fail)
    refused(lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, result)
    assert len(calls) == (1 if where == "decode_frame" else 0)


@pytest.mark.parametrize("method", ["outbound_request", "inspection", "validate_result"])
def test_canonical_method_failure_keeps_no_bound_method_alias(
    method: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    result = result_for(request, text(valid_answer(pack, FORECAST)))
    calls: list[bytes] = []

    def fail(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError(CANARY)

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        return response(result)

    with monkeypatch.context() as patch:
        patch.setattr(PreparedGroundedContext, method, fail)
        refused(
            lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, result
        )
    assert len(calls) == (1 if method == "validate_result" else 0)
    assert type(exchange_prepared_frame_once(owner, port).checked_output) is Parsed


def test_fullpack_and_frame_hashes_are_distinct_facts_not_market_delivery() -> None:
    request, pack = originals()
    review = SelfReview(
        invalid_outputs="INSUFFICIENT_DATA",
        late_answers="INSUFFICIENT_DATA",
        calibration="INSUFFICIENT_DATA",
        confident_misses="INSUFFICIENT_DATA",
        lessons="INSUFFICIENT_DATA",
    )
    other_pack = EvidencePack.seal(
        as_of_exch_ms=pack.as_of_exch_ms, symbols=pack.symbols, self_review=review
    )
    result = result_for(request, text(valid_answer(pack, FORECAST)))
    first = exchange_prepared_frame_once(prepared(request, pack), lambda _raw: response(result))
    second = exchange_prepared_frame_once(
        prepared(request, other_pack), lambda _raw: response(result)
    )
    assert first.inspection.market_pack_sha256 == second.inspection.market_pack_sha256
    assert (
        first.inspection.full_pack_canonical_sha256 != second.inspection.full_pack_canonical_sha256
    )
    assert first.request_frame_sha256 == second.request_frame_sha256
    assert first.response_frame_sha256 == second.response_frame_sha256
    changed_request = request.model_copy(update={"user_text": CANARY + " changed"})
    third = exchange_prepared_frame_once(
        prepared(changed_request, pack), lambda _raw: response(result)
    )
    assert third.request_frame_sha256 != first.request_frame_sha256
    assert third.inspection.market_pack_sha256 == first.inspection.market_pack_sha256
    changed_result = result.model_copy(update={"cli_version": "1.0.1"})
    fourth = exchange_prepared_frame_once(
        prepared(request, pack), lambda _raw: response(changed_result)
    )
    assert fourth.request_frame_sha256 == first.request_frame_sha256
    assert fourth.response_frame_sha256 != first.response_frame_sha256


@pytest.mark.parametrize("code", ["IDENTITY", "CHRONOLOGY", "CONTEXT", "INPUT"])
def test_port_cannot_donate_a_canonical_validation_failure(code: str) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    calls: list[bytes] = []
    donated = GroundingContractError(code)

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        raise donated

    error = refused(
        lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, donated
    )
    assert error is not donated
    assert len(calls) == 1


@pytest.mark.parametrize("value", [None, object()])
def test_unexpected_canonical_validation_return_is_not_a_checked_output(
    value: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, pack = originals()
    owner = prepared(request, pack)
    result = result_for(request, text(valid_answer(pack, FORECAST)))
    calls: list[bytes] = []

    def port(raw: bytes) -> bytes:
        calls.append(raw)
        return response(result)

    monkeypatch.setattr(PreparedGroundedContext, "validate_result", lambda _self, _result: value)
    refused(lambda: exchange_prepared_frame_once(owner, port), "UNAVAILABLE", owner, port, value)
    assert len(calls) == 1


def test_real_b2_range_failure_is_not_upgraded_to_parsed() -> None:
    request, pack = originals()
    raw = text(changed(valid_answer(pack, FORECAST), "forecasts.0.h1.up_pct", 101))
    result = result_for(request, raw)
    answer = exchange_prepared_frame_once(prepared(request, pack), lambda _raw: response(result))
    assert answer.transport_result.outcome is CallOutcome.OK
    assert type(answer.checked_output) is Abstain
    assert answer.checked_output.reason is BrainReason.INVALID_OUTPUT
