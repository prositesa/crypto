"""Synthetic context binding/denial; these models never prove native Core authentication."""

import hashlib

import pytest
from pydantic import ValidationError

from tests.unit.brain.test_wire import (
    NONCE,
    RECEIVED_NS,
    STARTED_NS,
    TREE,
    call_request,
    probe_request,
)
from trader_domain.brain_canary import canary_schema_bytes
from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import episode_id_of, request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind, invocation_id_of
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_wire import (
    LINK_VERBS_TO_CORE,
    LINK_VERBS_TO_RUNNER,
    BrainCallRequest,
    BrainInvocationV1,
    FrameError,
    InvocationMetadataV1,
    InvocationReplayGuard,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    decode_frame,
    encode_frame,
    request_sha256,
)

P = ProviderId.CLAUDE_CLI


def invocation(*, kind: InvocationKind = InvocationKind.FORECASTER) -> BrainInvocationV1:
    native = probe_request() if kind is InvocationKind.PROBE else call_request()
    episode = None
    if kind is InvocationKind.BULL:
        episode = episode_id_of(native.cycle_id, "BTCUSDT")
        native = call_request(
            role=Role.BULL,
            output_schema_id="brain.advisor.v1",
            request_id=request_id_of(episode, Role.BULL, P, 0, round_no=1),
        )
    schema = (
        canary_schema_bytes()
        if kind is InvocationKind.PROBE
        else schema_bytes(native.output_schema_id)
    )
    digest = request_sha256(native)
    context = InvocationMetadataV1(
        v=1,
        provider_id=P,
        runner_uid=1131,
        start_nonce=NONCE,
        call_id=invocation_id_of("a" * 64, digest, kind),
        episode_id=episode,
        kind=kind,
        probe_only=kind is InvocationKind.PROBE,
        request_sha256=digest,
        dispatch_record_hash="a" * 64,
        scope_record_hash=None if kind is InvocationKind.PROBE else "b" * 64,
        issued_utc_ns=STARTED_NS,
        deadline_utc_ns=native.deadline_utc_ns,
        output_schema_id=native.output_schema_id,
        schema_sha256=hashlib.sha256(schema).hexdigest(),
    )
    return BrainInvocationV1(
        context=context, request=native, output_schema_json=schema.decode("ascii")
    )


def guard() -> InvocationReplayGuard:
    return InvocationReplayGuard(
        RunnerHello(provider_id=P, cli_version="2.1.292", tree_sha256=TREE, start_nonce=NONCE),
        1131,
    )


def replace_context(source: BrainInvocationV1, **changes: object) -> BrainInvocationV1:
    body = source.model_dump(mode="python")
    context = source.context.model_dump(mode="python")
    context.update(changes)
    body["context"] = context
    return BrainInvocationV1.model_validate(body, strict=True)


def test_invocation_composite_is_additive_and_keeps_the_exact_native_request() -> None:
    source = invocation()
    framed = encode_frame(LinkFrame(LinkVerb.CALL_INVOKE, source))
    restored = decode_frame(framed, accept=LINK_VERBS_TO_RUNNER)
    assert restored == LinkFrame(LinkVerb.CALL_INVOKE, source)
    assert type(restored.body) is BrainInvocationV1
    assert restored.body.request == call_request()
    assert source.context.call_id.startswith("cal_")
    assert source.context.call_id != source.request.request_id
    assert source.context.episode_id is None
    old_verbs = LINK_VERBS_TO_RUNNER - {LinkVerb.CALL_INVOKE}
    with pytest.raises(FrameError):
        decode_frame(framed, accept=old_verbs)
    with pytest.raises(FrameError):
        decode_frame(framed, accept=LINK_VERBS_TO_CORE)


@pytest.mark.parametrize(
    "kind", [InvocationKind.FORECASTER, InvocationKind.PROBE, InvocationKind.BULL]
)
def test_explicit_invocation_kind_and_real_scope_are_not_guessed(kind: InvocationKind) -> None:
    source = invocation(kind=kind)
    assert guard().take(source, RECEIVED_NS) == source
    assert source.context.kind is kind
    assert source.context.probe_only == (kind is InvocationKind.PROBE)
    assert (source.context.episode_id is not None) == (kind is InvocationKind.BULL)
    with pytest.raises(ValidationError):
        replace_context(source, probe_only=not source.context.probe_only)


@pytest.mark.parametrize("changed", ["nonce", "provider", "before", "after"])
def test_receiver_refuses_wrong_session_or_stale_invocation(changed: str) -> None:
    source, now = invocation(), RECEIVED_NS
    if changed == "nonce":
        source = replace_context(source, start_nonce="f" * 32)
    elif changed == "provider":
        source = replace_context(source, provider_id=ProviderId.AGY_CLI, runner_uid=1132)
    elif changed == "before":
        now = source.context.issued_utc_ns - 1
    else:
        now = source.context.deadline_utc_ns + 1
    with pytest.raises(ValueError, match="binding, time or replay"):
        guard().take(source, now)


def test_receiver_consumes_once_per_request_even_with_a_second_durable_call_identity() -> None:
    source, receiver = invocation(), guard()
    receiver.take(source, RECEIVED_NS)
    with pytest.raises(ValueError, match="binding, time or replay"):
        receiver.take(source, RECEIVED_NS)
    second = replace_context(
        source,
        dispatch_record_hash="c" * 64,
        call_id=invocation_id_of("c" * 64, source.context.request_sha256, source.context.kind),
    )
    with pytest.raises(ValueError, match="binding, time or replay"):
        receiver.take(second, RECEIVED_NS)


@pytest.mark.parametrize("field", ["user_text", "account_id", "model_id", "deadline_utc_ns"])
def test_composite_refuses_request_digest_or_correlation_changes(field: str) -> None:
    source = invocation()
    body = source.model_dump(mode="python")
    native = source.request.model_dump(mode="python")
    native[field] = {
        "user_text": "A different prompt",
        "account_id": "acc_" + "1" * 26,
        "model_id": "claude-opus-4-5",
        "deadline_utc_ns": source.request.deadline_utc_ns - 1,
    }[field]
    body["request"] = native
    with pytest.raises(ValidationError):
        BrainInvocationV1.model_validate(body, strict=True)


@pytest.mark.parametrize("attack", ["bytes", "hash", "kind", "episode", "schema_id", "call_alias"])
def test_composite_refuses_schema_kind_scope_and_identity_changes(attack: str) -> None:
    source = invocation()
    if attack == "bytes":
        body = source.model_dump(mode="python")
        body["output_schema_json"] = '{"type":"object"}'
        with pytest.raises(ValidationError):
            BrainInvocationV1.model_validate(body, strict=True)
        return
    attacks: dict[str, dict[str, object]] = {
        "hash": {"schema_sha256": "f" * 64},
        "kind": {
            "kind": InvocationKind.BULL,
            "episode_id": episode_id_of(source.request.cycle_id, "BTCUSDT"),
            "output_schema_id": "brain.advisor.v1",
            "call_id": invocation_id_of(
                "a" * 64, source.context.request_sha256, InvocationKind.BULL
            ),
        },
        "episode": {"episode_id": episode_id_of(source.request.cycle_id, "BTCUSDT")},
        "schema_id": {"output_schema_id": "brain.decision.v1"},
        "call_alias": {"call_id": source.request.request_id},
    }
    with pytest.raises(ValidationError):
        replace_context(source, **attacks[attack])


def test_request_digest_rejects_mutation_and_intent_requires_native_types() -> None:
    native = BrainCallRequest.model_construct(**call_request().model_dump(mode="python"))
    object.__setattr__(native, "deadline_utc_ns", True)
    with pytest.raises(ValidationError):
        request_sha256(native)
    with pytest.raises(ValueError, match="probe kinds require explicit probe_only"):
        InvocationIntent(InvocationKind.FORECASTER, probe_only=True)


@pytest.mark.parametrize(
    ("field", "value"),
    [("v", True), ("v", "1"), ("v", 2), ("kind", "UNKNOWN"), ("probe_only", 1)],
)
def test_invocation_metadata_requires_exact_version_kind_and_native_boolean(
    field: str, value: object
) -> None:
    with pytest.raises(ValidationError):
        replace_context(invocation(), **{field: value})
