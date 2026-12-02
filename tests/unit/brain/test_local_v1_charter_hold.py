"""Genuine V1 DATA/guard refusal; no native ACK, readiness or installed profile claim."""

import asyncio
from dataclasses import replace

import pytest

from tests.unit.brain.test_invocation_session import transport
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_runner import HOME, PINNED
from tests.unit.brain.test_wire import NONCE, STARTED_NS, TREE
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_invocation import InvocationKind, invocation_id_of
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    CallOutcome,
    CallPurpose,
    InvocationMetadataV1,
    LinkFrame,
    LinkVerb,
    NativeBrainRequest,
    RunnerHello,
    encode_frame,
    request_sha256,
)
from trader_domain.clock import ManualClock
from trader_harness.providers.local.backend import OwnedLocalBackend
from trader_harness.providers.local.ollama import LocalFailure, LocalLimits, OllamaAdapter
from trader_harness.supervisor.invocation import InvocationSession
from trader_harness.supervisor.runner import RunnerScope


def local_invocation(kind: InvocationKind) -> BrainInvocationV1:
    original = invocation(kind=kind)
    request = BrainCallRequest.model_validate(
        {**original.request.model_dump(mode="python"), "model_id": "llama3.2:3b"}, strict=True
    )
    digest = request_sha256(request)
    context = InvocationMetadataV1.model_validate(
        {
            **original.context.model_dump(mode="python"),
            "provider_id": ProviderId.OLLAMA,
            "runner_uid": UID_OF[ProviderId.OLLAMA] + 30,
            "request_sha256": digest,
            "call_id": invocation_id_of(
                original.context.dispatch_record_hash, digest, original.context.kind
            ),
        },
        strict=True,
    )
    return BrainInvocationV1(
        context=context, request=request, output_schema_json=original.output_schema_json
    )


def local_hello() -> RunnerHello:
    return RunnerHello(
        provider_id=ProviderId.OLLAMA,
        cli_version="0.40.3",
        tree_sha256=TREE,
        start_nonce=NONCE,
    )


@pytest.mark.parametrize(
    ("kind", "purpose", "reason", "detail"),
    [
        (
            InvocationKind.FORECASTER,
            CallPurpose.DECISION,
            BrainReason.SANDBOX_UNAVAILABLE,
            "charter_binding_refused",
        ),
        (
            InvocationKind.PROBE,
            CallPurpose.PROBE,
            BrainReason.DISABLED,
            "local_backend_unavailable",
        ),
    ],
)
def test_original_v1_guard_then_decision_hold_preserves_probe_refusal_and_bytes(
    kind: InvocationKind,
    purpose: CallPurpose,
    reason: BrainReason,
    detail: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        native, clock, hello = local_invocation(kind), ManualClock(STARTED_NS), local_hello()
        assert native.request.purpose is purpose
        assert native.request.deadline_utc_ns > clock.now_utc_ns()
        original_bytes = encode_frame(LinkFrame(LinkVerb.CALL_INVOKE, native))
        # Existing synthetic Runner DATA only, never a SafeBox LaunchProfile/UID grant.
        spec = replace(
            PINNED,
            provider=ProviderId.OLLAMA,
            version_pin=hello.cli_version,
            tree_sha256=TREE,
            model_regex=r"llama3[.]2:3b",
        )
        backend = OwnedLocalBackend(hello, LocalLimits(2, 4096, 128, 60, 8192), clock)
        receiver = InvocationSession(
            RunnerScope(spec, native.request.account_id, HOME),
            hello,
            clock,
            transport(),
            local_backend=backend,
        )
        sent: list[LinkFrame] = []
        calls: list[NativeBrainRequest] = []

        async def backend_call(request: NativeBrainRequest) -> BrainCallResult:
            calls.append(request)
            raise AssertionError("V1 refusal must precede backend/HTTP")

        async def send(frame: LinkFrame) -> None:
            sent.append(frame)

        monkeypatch.setattr(backend, "execute", backend_call)
        monkeypatch.setattr(receiver._link, "send", send)
        try:
            accepted = receiver._guard.take(native, clock.now_utc_ns())
            assert accepted == native
            await receiver._work(accepted, (clock.now_utc_ns(), clock.monotonic_ns()))
            assert calls == []
            assert len(sent) == 1
            assert sent[0].verb is LinkVerb.CALL_RESULT
            result = sent[0].body
            assert type(result) is BrainCallResult
            assert (result.request_id, result.outcome, result.reason, result.detail_code) == (
                native.request.request_id,
                CallOutcome.ABSTAIN,
                reason,
                detail,
            )
            assert result.output_json is None
            assert result.exit_code is None
            assert encode_frame(LinkFrame(LinkVerb.CALL_INVOKE, native)) == original_bytes
            with pytest.raises(ValueError, match="replay"):
                receiver._guard.take(native, clock.now_utc_ns())
        finally:
            await receiver.aclose()

    asyncio.run(run())


def test_actual_backend_probe_keeps_original_unsupported_request_without_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Positive reachability of the actual backend, preserving adapter's existing refusal."""

    async def run() -> None:
        request = local_invocation(InvocationKind.PROBE).request
        assert type(request) is BrainCallRequest
        assert request.purpose is CallPurpose.PROBE
        clock = ManualClock(STARTED_NS)
        backend = OwnedLocalBackend(local_hello(), LocalLimits(2, 4096, 128, 60, 8192), clock)

        async def exchange(*_args: object, **_kwargs: object) -> LocalFailure:
            raise AssertionError("existing unsupported PROBE must not perform HTTP")

        monkeypatch.setattr(OllamaAdapter, "_exchange", exchange)
        try:
            result = await backend.execute(request)
            assert (result.outcome, result.reason, result.detail_code) == (
                CallOutcome.ABSTAIN,
                BrainReason.INVALID_OUTPUT,
                "local_request",
            )
            assert result.output_json is None
            assert result.exit_code is None
            assert not backend.cleanup_failed
        finally:
            await backend.aclose()

    asyncio.run(run())
