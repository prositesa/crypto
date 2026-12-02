"""Synthetic paired-codec/input controls, never native peer, profile or inference proof."""

import asyncio
import hashlib
import json

import pytest

from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_wire import STARTED_NS
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_invocation import invocation_id_of
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV2,
    BrainReason,
    InvocationMetadataV2,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_harness.providers.local.ollama import LocalFailure, LocalLimits, OllamaAdapter, _body
from trader_harness.providers.local.rendered import LocalRenderError, decode_local_rendered
from trader_harness.supervisor.attest_client import encode_call_payload
from trader_harness.supervisor.invocation import context_of
from trader_safebox.attestd.local_render_protocol import (
    LocalRenderContext,
    LocalRenderReplyV1,
    LocalRenderRequestV1,
    encode_local_rendered,
)
from trader_safebox.attestd.protocol import CallRunV2, decode_call
from trader_safebox.attestd.render import RenderedPrompt

BOOT = "01234567-0123-0123-0123-0123456789ab"
DOMAIN = "kernel-global"
RUNNER_UID = UID_OF[ProviderId.OLLAMA] + 30


def source() -> tuple[BrainCallRequest, InvocationMetadataV2, bytes]:
    original = invocation()
    request = BrainCallRequest.model_validate(
        {**original.request.model_dump(mode="python"), "model_id": "llama3.2:3b"}, strict=True
    )
    digest = request_sha256(request)
    metadata = InvocationMetadataV2.model_validate(
        {
            **original.context.model_dump(mode="python"),
            "v": 2,
            "provider_id": ProviderId.OLLAMA,
            "runner_uid": RUNNER_UID,
            "request_sha256": digest,
            "call_id": invocation_id_of(
                original.context.dispatch_record_hash, digest, original.context.kind
            ),
            "expected_charter_sha256": hashlib.sha256(b"unit Charter").hexdigest(),
        },
        strict=True,
    )
    native = BrainInvocationV2(
        context=metadata, request=request, output_schema_json=original.output_schema_json
    )
    return request, metadata, encode_call_payload(context_of(native), request)


def encoded_reply(*, system_file: bool) -> bytes:
    request, metadata, payload = source()
    call = decode_call(payload)
    assert type(call) is CallRunV2
    envelope = LocalRenderRequestV1(
        call,
        request.account_id,
        metadata.start_nonce,
        metadata.request_sha256,
        metadata.dispatch_record_hash,
    )
    # Synthetic rendered DATA from the existing paired wire, not a native producer.
    system = b"unit Charter\n\n" + request.system_text.encode("utf-8")
    prompt = request.user_text.encode("utf-8")
    rendered = RenderedPrompt(
        charter_core=b"unit Charter",
        system=system,
        system_file=system_file,
        prompt=prompt if system_file else system + b"\n\n" + prompt,
        schema=schema_bytes(request.output_schema_id),
    )
    reply = LocalRenderReplyV1(
        RUNNER_UID,
        metadata.call_id,
        envelope.call_payload_sha256,
        request.model_id,
        request.output_schema_id,
        metadata.expected_charter_sha256,
        LocalRenderContext(
            request.account_id,
            metadata.start_nonce,
            metadata.request_sha256,
            metadata.dispatch_record_hash,
            "d" * 64,
            "e" * 64,
            BOOT,
            DOMAIN,
            100,
            200,
        ),
        rendered,
    )
    return encode_local_rendered(reply, envelope)


@pytest.mark.parametrize("system_file", [False, True])
def test_actual_paired_reply_uses_boolean_projection_without_double_system(
    system_file: bool,
) -> None:
    request, metadata, payload = source()
    before = request.model_dump_json()
    encoded = encoded_reply(system_file=system_file)
    rendered = decode_local_rendered(
        encoded,
        request=request,
        metadata=metadata,
        payload=payload,
        runner_uid=RUNNER_UID,
        now_mono_ns=150,
        native_domain=(BOOT, DOMAIN),
    )
    _wire_model, body = _body(request, LocalLimits(2, 4096, 128, 60, 8192), rendered)
    row = loads_strict(body)
    assert type(row) is dict
    assert row["system"] == (rendered.system if system_file else "")
    assert row["prompt"] == rendered.prompt
    assert row["format"] == loads_strict(schema_bytes(request.output_schema_id))
    assert row["model"] == "llama3.2:3b:local"
    assert rendered.start_nonce == metadata.start_nonce
    assert (rendered.issued_mono_ns, rendered.expires_mono_ns) == (100, 200)
    assert request.model_dump_json() == before
    assert request_sha256(request) == metadata.request_sha256


@pytest.mark.parametrize(
    "attack",
    [
        "duplicate",
        "extra",
        "output",
        "uid",
        "boolean_uid",
        "call_id",
        "nonce",
        "request",
        "dispatch",
        "schema",
        "charter",
        "window",
        "system_file",
        "expired",
        "domain",
        "model",
        "payload",
    ],
)
def test_unknown_or_changed_reply_refuses_without_input_projection(attack: str) -> None:
    request, metadata, payload = source()
    encoded = encoded_reply(system_file=True)
    value = json.loads(encoded)
    now, domain = 150, DOMAIN
    mutations: dict[str, tuple[str, str, object]] = {
        "extra": ("", "ready", True),
        "output": ("", "type", "call.output"),
        "uid": ("", "runner_uid", UID_OF[ProviderId.OLLAMA]),
        "boolean_uid": ("", "runner_uid", True),
        "call_id": ("", "call_id", "cal_" + "1" * 26),
        "nonce": ("context", "start_nonce", "f" * 32),
        "request": ("context", "request_sha256", "f" * 64),
        "dispatch": ("context", "dispatch_record_hash", "f" * 64),
        "schema": ("rendered", "schema", "{}"),
        "charter": ("rendered", "charter_core", "other Charter"),
        "window": ("context", "issued_mono_ns", True),
        "system_file": ("rendered", "system_file", "unit/system.txt"),
        "model": ("", "model", "other-model"),
    }
    if attack in mutations:
        section, field, changed = mutations[attack]
        if section:
            value[section][field] = changed
        else:
            value[field] = changed
    elif attack == "duplicate":
        encoded = encoded[:-1] + b',"version":"1"}'
    elif attack == "expired":
        now = 200
    elif attack == "domain":
        domain = "time:[1234]"
    else:
        payload += b" "
    if attack != "duplicate":
        encoded = canonical_bytes(value)
    with pytest.raises(LocalRenderError, match="LOCAL_RENDER_BINDING_REFUSED"):
        decode_local_rendered(
            encoded,
            request=request,
            metadata=metadata,
            payload=payload,
            runner_uid=RUNNER_UID,
            now_mono_ns=now,
            native_domain=(BOOT, domain),
        )


def test_expired_inputs_are_rechecked_before_adapter_exchange(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        request, metadata, payload = source()
        rendered = decode_local_rendered(
            encoded_reply(system_file=True),
            request=request,
            metadata=metadata,
            payload=payload,
            runner_uid=RUNNER_UID,
            now_mono_ns=150,
            native_domain=(BOOT, DOMAIN),
        )
        clock = ManualClock(STARTED_NS, 200)
        adapter = OllamaAdapter(LocalLimits(2, 4096, 128, 60, 8192), clock)

        async def exchange(*_args: object) -> LocalFailure:
            pytest.fail("expired rendered inputs must not reach HTTP exchange")

        monkeypatch.setattr(adapter, "_exchange", exchange)
        try:
            failure = await adapter.generate(request, rendered=rendered)
            assert failure == LocalFailure(BrainReason.INVALID_OUTPUT, "local_request")
        finally:
            await adapter.aclose()

    asyncio.run(run())
