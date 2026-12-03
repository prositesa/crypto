"""Synthetic closed-codec controls, never peer, profile, Charter or execution proof."""

import dataclasses
import hashlib
import json

import pytest

from trader_safebox.attestd.local_render_protocol import (
    LocalRenderContext,
    LocalRenderError,
    LocalRenderReplyV1,
    LocalRenderRequestV1,
    decode_local_render,
    encode_local_render,
    encode_local_rendered,
)
from trader_safebox.attestd.protocol import (
    CallBody,
    CallRunV2,
    ProtocolError,
    decode_request,
)
from trader_safebox.attestd.render import RenderedPrompt
from trader_safebox.attestd.spawn_profile import RunKind


def request() -> LocalRenderRequestV1:
    return LocalRenderRequestV1(
        CallRunV2(
            "cal_" + "0" * 26,
            None,
            RunKind.FORECASTER,
            "FORECASTER",
            "llama3.2:3b",
            CallBody("unit role", "unit user", "brain.forecast.v1", '{"type":"object"}'),
            hashlib.sha256(b"unit charter").hexdigest(),
        ),
        "acc_" + "0" * 26,
        "a" * 32,
        "b" * 64,
        "c" * 64,
    )


def reply() -> LocalRenderReplyV1:
    original = request()
    return LocalRenderReplyV1(
        1139,
        original.call.call_id,
        original.call_payload_sha256,
        original.call.model,
        "brain.forecast.v1",
        original.call.expected_charter_sha256,
        LocalRenderContext(
            original.account_id,
            original.start_nonce,
            original.request_sha256,
            original.dispatch_record_hash,
            "d" * 64,
            "e" * 64,
            "01234567-0123-0123-0123-0123456789ab",
            "kernel-global",
            100,
            200,
        ),
        RenderedPrompt(
            charter_core=b"unit charter",
            system=b"unit charter\n\nunit role",
            system_file=True,
            prompt=b"unit user",
            schema=b'{"type":"object"}',
        ),
    )


def test_request_round_trip_preserves_original_v2_payload_and_bindings() -> None:
    original = request()
    encoded = encode_local_render(original)
    assert decode_local_render(encoded) == original
    assert decode_local_render(encoded).call_payload_sha256 == original.call_payload_sha256
    assert json.loads(encoded)["call"]["expected_charter_sha256"] == (
        original.call.expected_charter_sha256
    )


@pytest.mark.parametrize("attack", ["extra", "duplicate", "v1", "output", "boolean_version"])
def test_request_discriminator_has_no_legacy_or_output_fallback(attack: str) -> None:
    encoded = encode_local_render(request())
    value = json.loads(encoded)
    if attack == "extra":
        value["ready"] = True
    elif attack == "duplicate":
        encoded = encoded[:-1] + b',"version":"1"}'
    elif attack == "v1":
        del value["call"]["expected_charter_sha256"]
        del value["call"]["version"]
    elif attack == "output":
        value["type"] = "call.output"
    else:
        value["version"] = True
    if attack != "duplicate":
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")
    with pytest.raises(LocalRenderError):
        decode_local_render(encoded)


@pytest.mark.parametrize(
    "changed", ["nonce", "request", "dispatch", "account", "charter", "schema", "uid"]
)
def test_reply_keeps_exact_context_and_rendered_input_bindings(changed: str) -> None:
    original = reply()
    if changed == "nonce":
        context = dataclasses.replace(original.context, start_nonce="f" * 32)
        original = dataclasses.replace(original, context=context)
    elif changed == "request":
        context = dataclasses.replace(original.context, request_sha256="f" * 64)
        original = dataclasses.replace(original, context=context)
    elif changed == "dispatch":
        context = dataclasses.replace(original.context, dispatch_record_hash="f" * 64)
        original = dataclasses.replace(original, context=context)
    elif changed == "account":
        context = dataclasses.replace(original.context, account_id="acc_" + "1" * 26)
        original = dataclasses.replace(original, context=context)
    elif changed == "uid":
        original = dataclasses.replace(original, runner_uid=1109)
    else:
        rendered = (
            dataclasses.replace(original.rendered, charter_core=b"other charter")
            if changed == "charter"
            else dataclasses.replace(original.rendered, schema=b"{}")
        )
        original = dataclasses.replace(original, rendered=rendered)
    with pytest.raises(LocalRenderError):
        original.require_request(request(), 1139)


def test_reply_is_rendered_data_and_retains_boolean_system_file() -> None:
    original = reply()
    original.require_request(request(), 1139)
    value = json.loads(encode_local_rendered(original, request()))
    assert value["type"] == "local.rendered"
    assert value["rendered"]["system_file"] is True
    assert value["context"]["expires_mono_ns"] == 200
    assert not ({"exit_code", "attest_frame", "usage", "completion", "retired"} & value.keys())


@pytest.mark.parametrize(
    ("marker", "message"),
    [
        (
            {"format": "account.operation.lookup.v1", "type": "local.render"},
            "invalid account metadata request",
        ),
        (
            {"account_operation_version": "invalid", "type": "local.render"},
            "invalid account operation request",
        ),
        ({"type": "local.render"}, "invalid local render request"),
    ],
)
def test_local_dispatch_preserves_original_metadata_precedence(
    marker: dict[str, object], message: str
) -> None:
    with pytest.raises(ProtocolError, match=message):
        decode_request(json.dumps(marker).encode("ascii"))
