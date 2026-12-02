"""Local wire/lifetime controls; no native readiness or model inference evidence."""

import asyncio
import hashlib

import pytest

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import pack_ref_of
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainReason,
    CallOutcome,
    CallPurpose,
    CallUsage,
    RunnerHello,
)
from trader_domain.clock import ManualClock
from trader_harness.providers.local.backend import OwnedLocalBackend, _call_result
from trader_harness.providers.local.ollama import (
    LocalFailure,
    LocalLimits,
    LocalReply,
    OllamaAdapter,
)


def _hello() -> RunnerHello:
    return RunnerHello(
        provider_id=ProviderId.OLLAMA,
        cli_version="0.40.3",
        tree_sha256="a" * 64,
        start_nonce="b" * 32,
    )


def _request() -> BrainCallRequest:
    pack = "a" * 64
    return BrainCallRequest.model_validate(
        {
            "request_id": "req_" + "0" * 26,
            "cycle_id": "cyc_" + "0" * 26,
            "role": Role.FORECASTER,
            "purpose": CallPurpose.DECISION,
            "output_schema_id": "brain.forecast.v1",
            "pack_sha256": pack,
            "pack_ref": pack_ref_of(pack),
            "system_text": "unit system",
            "user_text": "unit user",
            "model_id": "llama3.2:3b",
            "account_id": "acc_" + "0" * 26,
            "deadline_utc_ns": 61_000_000_000,
        },
        strict=True,
    )


def _limits() -> LocalLimits:
    # Unit bounds only; production has no inferred/O3 defaults.
    return LocalLimits(2, 4096, 128, 60, 8192)


def test_reply_projection_hashes_answer_text_and_keeps_unknown_process_facts() -> None:
    request, hello = _request(), _hello()
    usage = CallUsage(
        input_tokens=2,
        cached_input_tokens=None,
        output_tokens=3,
        reasoning_tokens=None,
        cost_usd_estimate=None,
    )
    answer = '{"unit":true}'
    reply = LocalReply(request.model_id, answer, usage, "e" * 64)
    result = _call_result(request, hello, reply, (100, 200), (300, 400))
    assert result.outcome is CallOutcome.OK
    assert (result.request_id, result.account_id, result.model) == (
        request.request_id,
        request.account_id,
        request.model_id,
    )
    assert result.cli_version == hello.cli_version
    assert result.output_json == answer
    assert result.output_sha256 == hashlib.sha256(answer.encode()).hexdigest()
    assert result.output_sha256 != reply.response_sha256
    assert result.usage == usage
    assert (result.started_utc_ns, result.received_utc_ns) == (100, 300)
    assert (result.exit_code, result.signal, result.stderr_sha256) == (None, None, None)


@pytest.mark.parametrize("reason", [BrainReason.TIMEOUT, BrainReason.LOCKDOWN_VIOLATION])
def test_failure_projection_keeps_original_reason_without_answer_or_invented_usage(
    reason: BrainReason,
) -> None:
    result = _call_result(
        _request(), _hello(), LocalFailure(reason, "unit_failure"), (1, 2), (3, 4)
    )
    assert result.outcome is CallOutcome.ABSTAIN
    assert (result.reason, result.detail_code) == (reason, "unit_failure")
    assert (result.output_json, result.output_sha256, result.model_reported) == (None, None, None)
    assert all(value is None for value in result.usage.model_dump().values())
    assert result.lockdown_ok == (reason is not BrainReason.LOCKDOWN_VIOLATION)


def test_backend_keeps_cleanup_debt_outside_wire_and_refuses_reuse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def generate(_self: OllamaAdapter, _request: BrainCallRequest) -> LocalFailure:
        calls.append("generate")
        return LocalFailure(BrainReason.TIMEOUT, "unit_retirement", cleanup_failed=True)

    monkeypatch.setattr(OllamaAdapter, "generate", generate)

    async def scenario() -> None:
        owner = OwnedLocalBackend(_hello(), _limits(), ManualClock(1_000_000_000))
        first = await owner.execute(_request())
        assert (first.reason, first.detail_code) == (BrainReason.TIMEOUT, "unit_retirement")
        assert owner.cleanup_failed
        second = await owner.execute(_request())
        assert second.reason is BrainReason.DISABLED
        assert calls == ["generate"]
        with pytest.raises(RuntimeError) as refused:
            await owner.aclose()
        assert (type(refused.value), refused.value.args) == (
            RuntimeError,
            ("LOCAL_CLEANUP_UNCONFIRMED",),
        )
        assert owner.cleanup_failed

    asyncio.run(scenario())


def test_parent_cancels_and_awaits_original_call_before_backend_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cancellations: list[asyncio.CancelledError] = []

    async def scenario() -> None:
        entered = asyncio.Event()
        waiting = asyncio.Event()

        async def generate(_self: OllamaAdapter, _request: BrainCallRequest) -> LocalReply:
            entered.set()
            try:
                await waiting.wait()
            except asyncio.CancelledError as original:
                cancellations.append(original)
                raise
            raise AssertionError("unit call must be cancelled")

        monkeypatch.setattr(OllamaAdapter, "generate", generate)
        owner = OwnedLocalBackend(_hello(), _limits(), ManualClock(1_000_000_000))
        task = asyncio.create_task(owner.execute(_request()))
        await entered.wait()
        with pytest.raises(RuntimeError) as active:
            await owner.aclose()
        assert active.value.args == ("LOCAL_OPERATION_ACTIVE",)
        task.cancel("unit cancellation")
        with pytest.raises(asyncio.CancelledError) as cancelled:
            await task
        assert cancelled.value is cancellations[0]
        assert cancelled.value.args == ("unit cancellation",)
        await owner.aclose()
        assert not owner.cleanup_failed

    asyncio.run(scenario())


def test_parent_failure_and_cleanup_debt_remain_the_same_objects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def generate(_self: OllamaAdapter, _request: BrainCallRequest) -> LocalFailure:
        return LocalFailure(BrainReason.TIMEOUT, "unit_retirement", cleanup_failed=True)

    monkeypatch.setattr(OllamaAdapter, "generate", generate)

    async def scenario() -> None:
        owner = OwnedLocalBackend(_hello(), _limits(), ManualClock(1_000_000_000))
        await owner.execute(_request())
        primary = KeyboardInterrupt("unit parent cancellation")
        cause = ValueError("unit parent cause")
        primary.add_note("retained parent note")
        try:
            raise primary from cause
        except KeyboardInterrupt:
            with pytest.raises(BaseExceptionGroup) as retired:
                await owner.retire(primary)
        assert retired.value.exceptions[0] is primary
        assert primary.args == ("unit parent cancellation",)
        assert primary.__cause__ is cause
        assert primary.__notes__ == ["retained parent note"]
        assert retired.value.exceptions[1].args == ("LOCAL_CLEANUP_UNCONFIRMED",)
        with pytest.raises(BaseExceptionGroup) as repeated:
            await owner.aclose()
        assert repeated.value is retired.value
        assert owner.cleanup_failed

    asyncio.run(scenario())


def test_legacy_non_forecaster_request_is_refused_before_the_original_adapter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def forbidden(_self: OllamaAdapter, _request: BrainCallRequest) -> LocalFailure:
        raise AssertionError("the local backend only accepts the original FORECASTER request")

    monkeypatch.setattr(OllamaAdapter, "generate", forbidden)

    async def scenario() -> None:
        request = BrainCallRequest.model_validate(
            {**_request().model_dump(), "role": Role.SCREENER}, strict=True
        )
        owner = OwnedLocalBackend(_hello(), _limits(), ManualClock(1_000_000_000))
        try:
            with pytest.raises(ValueError, match="LOCAL_REQUEST"):
                await owner.execute(request)
        finally:
            await owner.aclose()

    asyncio.run(scenario())
