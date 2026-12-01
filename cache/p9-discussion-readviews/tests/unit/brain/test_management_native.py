"""Management native DATA adapters/schema gates; no CLI or peer-authentication claim."""

import json
from dataclasses import replace
from decimal import Decimal

import pytest

from tests.safebox.attestd import test_protocol as protocol_tests
from tests.unit.brain import test_attest_result as result_tests
from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import management_request_id_of
from trader_domain.brain_invocation import InvocationKind, invocation_id_of
from trader_domain.brain_management import (
    ManagementPositionV1,
    management_pack_of,
    management_scope_of,
    unknown_management_history,
    unknown_management_present,
)
from trader_domain.brain_management_context import management_system_text
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_wire import (
    BrainInvocationV1,
    CallOutcome,
    CallPurpose,
    InvocationMetadataV1,
    ManagementCallRequest,
    request_sha256,
)
from trader_domain.canonical_json import canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey
from trader_harness.supervisor.attest_client import (
    CallContext,
    ClientHeldError,
    encode_call_payload,
)
from trader_harness.supervisor.attest_output import AttestOutputError, CallKind, digest
from trader_harness.supervisor.attest_result import result_from_output
from trader_harness.supervisor.invocation import context_of
from trader_safebox import wire
from trader_safebox.attestd.protocol import ProtocolError, bind_call, decode_call


def invocation(*, model_id: str = "gpt-5.2") -> BrainInvocationV1:
    pack = management_pack_of(
        book=RiskBook.PAPER,
        producer_ref="unit:actual-producer-record",
        evidence_ref="unit:actual-exchange-observation",
        as_of_ns=STARTED_NS,
        positions=(
            ManagementPositionV1(
                trade_ref="trd_01JA0000000000000000000001",
                state_ver=7,
                instrument=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
                side=PositionDirection.LONG,
                quantity=Decimal(1),
                current_stop=Decimal(98),
                history=unknown_management_history(),
                present=unknown_management_present(),
            ),
        ),
    )
    scope = management_scope_of(
        pack,
        original_request_ref="unit:durable-review-request",
        deadline_utc_ns=STARTED_NS + 30 * NS_PER_S,
    )
    request = ManagementCallRequest(
        request_id=management_request_id_of(scope.review_id, ProviderId.CODEX_CLI),
        cycle_id=scope.review_id,
        role=Role.FINAL,
        purpose=CallPurpose.DECISION,
        output_schema_id="review.v2",
        pack_sha256=pack.pack_sha256,
        pack_ref=pack.pack_ref,
        system_text=management_system_text(pack.pack_ref),
        user_text=pack.document.decode("ascii"),
        model_id=model_id,
        account_id=ACCOUNT,
        deadline_utc_ns=scope.deadline_utc_ns,
        scope_kind="MANAGEMENT",
        scope=scope,
    )
    schema = schema_bytes("review.v2")
    request_digest = request_sha256(request)
    return BrainInvocationV1(
        request=request,
        output_schema_json=schema.decode("ascii"),
        context=InvocationMetadataV1(
            v=1,
            provider_id=ProviderId.CODEX_CLI,
            runner_uid=1133,
            start_nonce="0123456789abcdef0123456789abcdef",
            call_id=invocation_id_of("a" * 64, request_digest, InvocationKind.FINAL),
            episode_id=scope.episode_id,
            kind=InvocationKind.FINAL,
            probe_only=False,
            request_sha256=request_digest,
            dispatch_record_hash="a" * 64,
            scope_record_hash="b" * 64,
            issued_utc_ns=STARTED_NS,
            deadline_utc_ns=scope.deadline_utc_ns,
            output_schema_id="review.v2",
            schema_sha256=canonical_sha256(loads_strict(schema)),
        ),
    )


def test_actual_final_adapters_deliver_pack_reference_and_exact_management_data() -> None:
    frame = invocation(model_id=protocol_tests.request().model)
    assert isinstance(frame.request, ManagementCallRequest)
    context = context_of(frame)
    payload = encode_call_payload(context, frame.request)
    native = decode_call(payload)
    assert native.kind is wire.CallKind.FINAL
    assert native.episode_id == frame.request.scope.episode_id
    assert native.body.user_text == frame.request.user_text
    assert frame.request.pack_ref in native.body.system_text
    assert native.body.schema_json == frame.output_schema_json
    assert (
        bind_call(native, peer_uid=1133, profiles=protocol_tests.schema_table()).request == native
    )
    with pytest.raises(ProtocolError):
        bind_call(
            replace(native, kind=wire.CallKind.BULL, role="BULL"),
            peer_uid=1133,
            profiles=protocol_tests.schema_table(),
        )


def test_management_kind_and_episode_cannot_be_reinterpreted_at_attest_client() -> None:
    frame = invocation()
    assert isinstance(frame.request, ManagementCallRequest)
    with pytest.raises(ClientHeldError, match="management FINAL"):
        CallContext(
            ProviderId.CODEX_CLI,
            1133,
            frame.context.call_id,
            frame.context.episode_id,
            CallKind.BULL,
            frame.request,
        )
    with pytest.raises(ClientHeldError, match="management FINAL"):
        CallContext(
            ProviderId.CODEX_CLI,
            1133,
            frame.context.call_id,
            "foreign_episode",
            CallKind.FINAL,
            frame.request,
        )


def test_verified_management_output_returns_through_original_native_result_constructor() -> None:
    frame = invocation()
    assert isinstance(frame.request, ManagementCallRequest)
    answer = json.dumps(
        {"schema": "review.v2", "pack_ref": frame.request.pack_ref, "positions": []},
        separators=(",", ":"),
    )
    stream = "\n".join(
        json.dumps(event)
        for event in (
            {"type": "thread.started", "thread_id": "unit"},
            {"type": "turn.started"},
            {"type": "item.completed", "item": {"type": "agent_message", "text": answer}},
            {"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}},
        )
    ).encode()
    output = replace(
        result_tests.output(CallKind.FINAL),
        call_id=frame.context.call_id,
        episode_id=frame.context.episode_id,
        role="FINAL",
        stdout_bytes=len(stream),
        stdout_sha256=digest(stream),
        answer_sha256=digest(answer.encode()),
    )
    clock = ManualClock(STARTED_NS + 4 * NS_PER_S)
    result = result_from_output(frame.request, output, stream, b"", clock)
    assert result.outcome is CallOutcome.OK
    assert result.request_id == frame.request.request_id
    assert result.output_json == answer
    with pytest.raises(AttestOutputError, match="another invocation"):
        result_from_output(
            frame.request, replace(output, episode_id="foreign_episode"), stream, b"", clock
        )
