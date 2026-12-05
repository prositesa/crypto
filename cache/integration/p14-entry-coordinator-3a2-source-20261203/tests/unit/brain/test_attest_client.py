"""Authenticated-fault proposal controls; no native execution or acceptance yet.

Pure codec/normalizer cases prove no peer identity. The ordinary uid1000 pipe
checks only a genuine wrong-uid rejection. A positive uid1120 exchange and the
whole pipe->server->client->runner route require ROOT's later isolated Linux fixture;
no integer UID, _mint call, monkeypatched credentials or vendor fixture replaces it.
"""

import asyncio
import json
import os
from contextlib import suppress
from pathlib import Path
from typing import Final, cast

import pytest

from tests.unit.brain.test_runner import RUN, FakePort, _coordinator
from tests.unit.brain.test_wire import ACCOUNT, STARTED_NS, call_request, probe_request
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_cli import classify_attestd_tool_fault
from trader_domain.brain_wire import BrainCallRequest, BrainCallResult, BrainReason, CallOutcome
from trader_domain.clock import ManualClock
from trader_harness.supervisor import attest_client
from trader_harness.supervisor.attest_client import (
    AttestFaultClient,
    AuthenticatedCallFault,
    CallContext,
    CallKind,
    ClientHeldError,
    FaultReply,
    decode_fault_payload,
    encode_call_payload,
)
from trader_harness.supervisor.runner import AdmissionRefusal

FAULT: Final = (
    b'{"call_id":"call1","code":"TOOL_EVENT","episode_id":"episode1","kind":"FINAL",'
    b'"model":"grok-test","provider_id":"grok_cli","role":"FINAL","runner_uid":1134,'
    b'"type":"call.fault","version":"1"}'
)
CALL: Final = (
    b'{"body":{"system_text":"role","user_text":"user"},"call_id":"call1",'
    b'"episode_id":"episode1","kind":"FINAL","model":"grok-test","role":"FINAL"}'
)


def _runtime_is_receipt(value: object) -> bool:
    return isinstance(value, AuthenticatedCallFault)


def _same_identity(left: object, right: object) -> bool:
    return left is right


def context() -> CallContext:
    request = call_request(
        role=Role.FINAL,
        model_id="grok-test",
        system_text="role",
        user_text="user",
        output_schema_id="brain.decision.v1",
    )
    return CallContext(ProviderId.GROK_CLI, 1134, "call1", "episode1", CallKind.FINAL, request)


def _ordinary_request(ctx: CallContext) -> BrainCallRequest:
    request = ctx.request
    assert isinstance(request, BrainCallRequest)
    return request


def test_two_independent_literal_vectors_match_the_closed_wire_contract() -> None:
    ctx = context()
    assert encode_call_payload(ctx, _ordinary_request(ctx)) == CALL
    raw = decode_fault_payload(FAULT)
    assert type(raw) is FaultReply
    assert not _runtime_is_receipt(raw)
    ctx.require_fault(raw)
    assert raw.provider_id is ProviderId.GROK_CLI
    assert (raw.call_id, raw.episode_id, raw.runner_uid) == ("call1", "episode1", 1134)
    assert set(json.loads(CALL)) == {"call_id", "episode_id", "kind", "role", "model", "body"}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", 1),
        ("type", "call.result"),
        ("code", "SUCCESS"),
        ("runner_uid", True),
        ("runner_uid", "1134"),
        ("runner_uid", 1134.0),
        ("runner_uid", -1),
        ("kind", "PROBE"),
        ("role", "lower"),
        ("provider_id", "unknown"),
        ("model", None),
    ],
)
def test_untyped_or_unknown_fault_fields_do_not_decode(field: str, value: object) -> None:
    row = json.loads(FAULT)
    row[field] = value
    with pytest.raises(ClientHeldError):
        decode_fault_payload(json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii"))


@pytest.mark.parametrize("field", ["observed", "body", "answer_bytes", "attest", "cli_version"])
def test_extra_fault_fields_do_not_decode(field: str) -> None:
    row = json.loads(FAULT)
    row[field] = True
    with pytest.raises(ClientHeldError, match="missing or unknown"):
        decode_fault_payload(json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii"))


@pytest.mark.parametrize(
    "data",
    [
        FAULT + b"\n",
        FAULT.replace(b'"code":"TOOL_EVENT"', b'"code":"TOOL_EVENT","code":"TOOL_EVENT"'),
        b"[]",
        b"null",
        b"",
        b"\xff",
        b"{}",
    ],
)
def test_malformed_noncanonical_and_duplicate_responses_never_gain_authentication(
    data: bytes,
) -> None:
    with pytest.raises(ClientHeldError):
        decode_fault_payload(data)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("call_id", "old-call"),
        ("episode_id", "other-episode"),
        ("runner_uid", 1133),
        ("provider_id", "claude_cli"),
        ("kind", "RISK"),
        ("role", "RISK"),
        ("model", "other-model"),
    ],
)
def test_syntactically_valid_foreign_fault_is_not_bound(field: str, value: object) -> None:
    row = json.loads(FAULT)
    row[field] = value
    raw = decode_fault_payload(
        json.dumps(row, sort_keys=True, separators=(",", ":")).encode("ascii")
    )
    with pytest.raises(ClientHeldError, match="not bound"):
        context().require_fault(raw)


@pytest.mark.parametrize("field", ["user_text", "system_text", "account_id", "deadline_utc_ns"])
def test_full_original_request_binding_includes_fields_absent_from_fault_wire(field: str) -> None:
    ctx = context()
    changes: dict[str, object] = {
        "user_text": "other",
        "system_text": "other",
        "account_id": "acc_" + "0" * 26,
        "deadline_utc_ns": _ordinary_request(ctx).deadline_utc_ns + 1,
    }
    changed = _ordinary_request(ctx).model_copy(update={field: changes[field]})
    with pytest.raises(ClientHeldError, match="changed"):
        encode_call_payload(ctx, changed)


@pytest.mark.parametrize("field", ["call_id", "episode_id", "runner_uid"])
def test_mutating_a_frozen_context_does_not_rebind_it(field: str) -> None:
    ctx = context()
    object.__setattr__(ctx, field, 1133 if field == "runner_uid" else "changed")
    with pytest.raises(ClientHeldError, match="changed"):
        ctx.require(_ordinary_request(ctx))


def test_probe_is_not_silently_promoted_to_final_or_a_guessed_episode() -> None:
    with pytest.raises(ClientHeldError, match="PROBE invocation mapping"):
        CallContext(ProviderId.GROK_CLI, 1134, "probe", "episode", CallKind.FINAL, probe_request())


def test_raw_decoder_or_matching_integer_fields_cannot_construct_a_registered_receipt() -> None:
    ctx = context()
    with pytest.raises(ClientHeldError, match="authenticated exchange"):
        AuthenticatedCallFault()
    forged = object.__new__(AuthenticatedCallFault)
    object.__setattr__(forged, "_issuer", AttestFaultClient(ctx))
    object.__setattr__(forged, "_context", ctx)
    object.__setattr__(forged, "_fault", decode_fault_payload(FAULT))
    object.__setattr__(forged, "_peer", (1, 1120, 1, 1, 1))
    object.__setattr__(forged, "_consumed", False)
    with pytest.raises(ClientHeldError, match="invalid or consumed"):
        forged.consume_for(
            _ordinary_request(ctx), provider_id=ProviderId.GROK_CLI, account_id=ACCOUNT
        )


def test_missing_trusted_endpoint_stays_held_before_any_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def forbidden(path: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        calls.append(path)
        raise AssertionError("must not connect")

    assert _same_identity(vars(attest_client).get("asyncio"), asyncio)
    monkeypatch.setattr(asyncio, "open_unix_connection", forbidden)

    async def run() -> None:
        ctx = context()
        with pytest.raises(ClientHeldError, match="endpoint unavailable"):
            await AttestFaultClient(ctx).execute(_ordinary_request(ctx))
        assert calls == []

    asyncio.run(run())


def test_real_uid1000_cannot_impersonate_the_explicit_runner_context() -> None:
    async def run() -> None:
        assert os.geteuid() == 1000
        ctx = context()
        with pytest.raises(ClientHeldError, match="runner uid differs"):
            await AttestFaultClient(
                ctx,
                endpoint=Path("/run/brain/attestd.sock"),
                frame_timeout_ms=1000,
            ).execute(_ordinary_request(ctx))

    asyncio.run(run())


def test_real_kernel_uid1000_peer_is_refused_before_any_request_bytes(tmp_path: Path) -> None:
    async def run() -> None:
        assert os.geteuid() == 1000
        received: list[bytes] = []
        done = asyncio.Event()

        async def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                received.append(await reader.read())
            finally:
                writer.close()
                with suppress(ConnectionError):
                    await writer.wait_closed()
                done.set()

        path = tmp_path / "ordinary.sock"
        serving = await asyncio.start_unix_server(accept, path=str(path))
        async with serving:
            _reader, writer = await asyncio.open_unix_connection(str(path))
            try:
                with pytest.raises(ClientHeldError, match="privileged attestd peer required"):
                    attest_client._peer_stamp(writer)
            finally:
                writer.close()
                await writer.wait_closed()
            await done.wait()
        assert received == [b""]

    asyncio.run(run())


def test_normalizer_uses_existing_lockdown_priority_without_a_vendor_result() -> None:
    # Pure classifier evidence only: this does NOT prove an authenticated exchange.
    classified = classify_attestd_tool_fault(
        ProviderId.GROK_CLI,
        "TOOL_EVENT",
        now_utc=ManualClock(STARTED_NS).now_utc(),
    )
    assert classified.reason is BrainReason.LOCKDOWN_VIOLATION
    assert classified.detail_code == "tool_use:attestd_tool_event"
    assert classified.quota_until_utc_ns is None


@pytest.mark.parametrize("provider", [ProviderId.CLAUDE_CLI, ProviderId.CODEX_CLI])
def test_local_fault_code_is_not_a_new_tool_channel_for_other_providers(
    provider: ProviderId,
) -> None:
    with pytest.raises(ValueError, match="unsupported attestd tool fault"):
        classify_attestd_tool_fault(
            provider, "TOOL_EVENT", now_utc=ManualClock(STARTED_NS).now_utc()
        )


def test_raw_fault_view_returned_by_a_port_is_not_a_runner_refusal() -> None:
    class RawPort:
        async def execute(self, _request: BrainCallRequest) -> BrainCallResult:
            return cast("BrainCallResult", decode_fault_payload(FAULT))

    clock = ManualClock(STARTED_NS)
    # Existing fake-port/coordinator fixture only; no actual CLI or authentication claim.
    runner = _coordinator(clock, cast("FakePort", RawPort()))
    value = asyncio.run(runner.run(call_request(), run_dir=RUN))
    assert isinstance(value, AdmissionRefusal)
    assert (value.reason, value.detail_code) == (BrainReason.INVALID_OUTPUT, "result_type")


def test_old_successful_port_result_still_follows_its_unchanged_validation_path() -> None:
    clock = ManualClock(STARTED_NS)
    port = FakePort(clock)
    value = asyncio.run(_coordinator(clock, port).run(call_request(), run_dir=RUN))
    assert isinstance(value, BrainCallResult)
    assert value.outcome is CallOutcome.OK
    assert len(port.calls) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [("kind", "FINAL"), ("provider_id", "grok_cli"), ("runner_uid", 1134.0)],
)
def test_equal_scalar_values_cannot_replace_native_context_types(field: str, value: object) -> None:
    ctx = context()
    object.__setattr__(ctx, field, value)
    with pytest.raises(ClientHeldError, match="invalid"):
        ctx.require(_ordinary_request(ctx))


def test_uninitialized_receipt_or_issuer_is_a_data_free_refusal() -> None:
    ctx = context()
    forged = object.__new__(AuthenticatedCallFault)
    with pytest.raises(ClientHeldError, match="uninitialized fault issuer"):
        forged.consume_for(
            _ordinary_request(ctx), provider_id=ProviderId.GROK_CLI, account_id=ACCOUNT
        )
    object.__setattr__(forged, "_issuer", object.__new__(AttestFaultClient))
    with pytest.raises(ClientHeldError, match="invalid or consumed fault receipt"):
        forged.consume_for(
            _ordinary_request(ctx), provider_id=ProviderId.GROK_CLI, account_id=ACCOUNT
        )


def test_another_client_registry_cannot_own_a_receipt_with_a_different_issuer() -> None:
    # Negative forged-object control only, never a positive authentication fixture.
    ctx = context()
    issuer = AttestFaultClient(ctx)
    foreign = AttestFaultClient(ctx)
    forged = object.__new__(AuthenticatedCallFault)
    object.__setattr__(forged, "_issuer", issuer)
    foreign._receipts.add(forged)
    with pytest.raises(ClientHeldError, match="invalid or consumed fault receipt"):
        forged.consume_for(
            _ordinary_request(ctx), provider_id=ProviderId.GROK_CLI, account_id=ACCOUNT
        )
    with pytest.raises(ClientHeldError, match="uninitialized fault receipt"):
        foreign.consume_fault(
            forged, _ordinary_request(ctx), provider_id=ProviderId.GROK_CLI, account_id=ACCOUNT
        )
