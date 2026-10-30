"""Synthetic receiver DATA/cleanup and actual UID denial, never authenticated positive evidence."""

import asyncio
import dataclasses
import hashlib
import inspect
import json
import os
from pathlib import Path

import pytest

from tests.unit.brain.test_attest_output import output
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_runner import HOME, PINNED
from tests.unit.brain.test_wire import ACCOUNT, NONCE, STARTED_NS, TREE
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_wire import (
    BrainReason,
    CallCancel,
    CallOutcome,
    LinkFrame,
    LinkVerb,
    RunnerHello,
)
from trader_domain.clock import ManualClock
from trader_harness.supervisor.attest_client import ClientHeldError, encode_call_payload
from trader_harness.supervisor.attest_output import (
    AttestOutputError,
    CallKind,
    PreSpawnCode,
    PreSpawnFault,
    RunKind,
    decode_output,
    decode_prespawn,
    encode_output,
    encode_prespawn,
)
from trader_harness.supervisor.invocation import (
    InvocationSession,
    InvocationSessionError,
    InvocationTransport,
    context_of,
    refusal_result,
)
from trader_harness.supervisor.runner import AdmissionRefusal, RunnerScope


def hello() -> RunnerHello:
    return RunnerHello(
        provider_id=ProviderId.CLAUDE_CLI,
        cli_version="2.1.292",
        tree_sha256=TREE,
        start_nonce=NONCE,
    )


def transport() -> InvocationTransport:
    return InvocationTransport(
        Path("/run/trader-brain/brain.sock"),
        100,
        Path("/run/brain/attestd.sock"),
        100,
        Path("/run/brain/calls"),
        100,
        2,
    )


def session() -> InvocationSession:
    scope = RunnerScope(dataclasses.replace(PINNED, tree_sha256=TREE), ACCOUNT, HOME)
    return InvocationSession(scope, hello(), ManualClock(STARTED_NS), transport())


@pytest.mark.parametrize(
    "kind", [InvocationKind.FORECASTER, InvocationKind.PROBE, InvocationKind.BULL]
)
def test_adapter_keeps_original_request_schema_and_explicit_kind_without_aliases(
    kind: InvocationKind,
) -> None:
    native = invocation(kind=kind)
    context = context_of(native)
    assert context.request.model_dump_json() == native.request.model_dump_json()
    assert context.call_id == native.context.call_id
    assert context.call_id != native.request.request_id
    assert context.episode_id == native.context.episode_id
    assert context.schema_json == native.output_schema_json
    assert context.kind.value == kind.value
    assert context.probe_only == native.context.probe_only
    assert type(context.kind) is (CallKind if kind is InvocationKind.BULL else RunKind)
    encoded = json.loads(encode_call_payload(context, native.request))
    assert encoded["episode_id"] == native.context.episode_id
    assert encoded["body"]["schema_json"] == native.output_schema_json
    assert encoded["body"]["system_text"] == native.request.system_text
    assert encoded["body"]["user_text"] == native.request.user_text


@pytest.mark.parametrize(
    "kind", [RunKind.FORECASTER, RunKind.PROBE, RunKind.STATUS, RunKind.VERSION]
)
def test_null_episode_output_and_bound_refusal_roundtrip_only_for_nondiscussion_kind(
    kind: RunKind,
) -> None:
    native = dataclasses.replace(output(kind), episode_id=None)
    assert decode_output(encode_output(native)) == native
    fault = PreSpawnFault(
        "claude_cli", 1131, PreSpawnCode.NOT_SIGNED_IN, "call1", None, kind, "FORECASTER", "model1"
    )
    assert decode_prespawn(encode_prespawn(fault)) == fault


@pytest.mark.parametrize("kind", [*CallKind, RunKind.ADVISOR])
def test_null_episode_is_refused_for_attested_and_advisor_outputs_or_call_refusals(
    kind: CallKind | RunKind,
) -> None:
    with pytest.raises(AttestOutputError, match="requires its episode"):
        dataclasses.replace(output(kind), episode_id=None)
    with pytest.raises(AttestOutputError, match="requires its episode"):
        PreSpawnFault(
            "claude_cli", 1131, PreSpawnCode.NOT_SIGNED_IN, "call1", None, kind, "FINAL", "model1"
        )


def test_output_schema_digest_must_equal_the_bytes_supplied_in_the_same_context() -> None:
    context = context_of(invocation())
    assert context.schema_json is not None
    expected = hashlib.sha256(context.schema_json.encode("ascii")).hexdigest()
    native = dataclasses.replace(
        output(RunKind.FORECASTER),
        call_id=context.call_id,
        episode_id=None,
        schema_sha256=expected,
    )
    context.require_output(native)
    with pytest.raises(ClientHeldError, match="output schema differs"):
        context.require_output(dataclasses.replace(native, schema_sha256="f" * 64))


@pytest.mark.parametrize(
    "reason", [BrainReason.CANCELLED, BrainReason.TIMEOUT, BrainReason.SLOT_BUSY]
)
def test_local_abstain_uses_actual_clock_and_keeps_process_and_usage_facts_unknown(
    reason: BrainReason,
) -> None:
    clock = ManualClock(STARTED_NS)
    started = (clock.now_utc_ns(), clock.monotonic_ns())
    clock.advance_ns(2_000_000)
    result = refusal_result(
        invocation(), hello(), AdmissionRefusal(reason, "local_refusal"), clock, started
    )
    assert result.outcome is CallOutcome.ABSTAIN
    assert result.reason is reason
    assert result.output_json is result.output_sha256 is result.model_reported is None
    assert result.exit_code is result.signal is None
    assert result.stderr_sha256 is None
    assert set(result.usage.model_dump().values()) == {None}
    assert result.started_utc_ns == STARTED_NS
    assert result.received_utc_ns == clock.now_utc_ns()
    assert result.latency_ms == 2


def test_receiver_exposes_no_link_peer_ack_or_execution_injection() -> None:
    assert tuple(inspect.signature(InvocationSession).parameters) == (
        "scope",
        "hello",
        "clock",
        "transport",
    )


@pytest.mark.parametrize(
    "field",
    [
        "core_frame_timeout_ms",
        "attest_exchange_timeout_ms",
        "cancel_timeout_ms",
        "control_queue_size",
    ],
)
@pytest.mark.parametrize("value", [0, -1, True])
def test_transport_requires_explicit_native_positive_bounds(field: str, value: int) -> None:
    invalid = transport()
    object.__setattr__(invalid, field, value)
    with pytest.raises(InvocationSessionError, match="explicit positive"):
        invalid.__post_init__()


def test_preack_session_cannot_process_composite_cancel_or_legacy_work() -> None:
    async def run() -> None:
        receiver = session()
        native = invocation()
        frames = (
            LinkFrame(LinkVerb.CALL_INVOKE, native),
            LinkFrame(LinkVerb.CALL_REQUEST, native.request),
            LinkFrame(LinkVerb.CALL_CANCEL, CallCancel(request_id=native.request.request_id)),
        )
        for framed in frames:
            with pytest.raises(InvocationSessionError, match="authenticated invocation session"):
                await receiver._frame(framed)
        with pytest.raises(InvocationSessionError, match="authenticated unused invocation pump"):
            await receiver.run()
        await receiver.aclose()

    asyncio.run(run())


def test_actual_wrong_runner_uid_is_refused_before_any_core_connection() -> None:
    async def run() -> None:
        assert os.geteuid() != 1131
        receiver = session()
        with pytest.raises(InvocationSessionError, match="native runner uid required"):
            await receiver.connect()
        with pytest.raises(InvocationSessionError, match="already used"):
            await receiver.connect()
        await receiver.aclose()

    asyncio.run(run())


def test_closing_wakes_control_consumer_and_cancellation_matches_no_other_request() -> None:
    async def run() -> None:
        receiver = session()
        waiting = asyncio.create_task(receiver.next_control())
        assert not await receiver._cancel(invocation().request.request_id)
        assert receiver.last_refusal == "cancel_unmatched"
        await receiver.aclose()
        with pytest.raises(InvocationSessionError, match="session closed"):
            await waiting

    asyncio.run(run())


def test_bounded_task_cleanup_runs_finally_without_a_connected_or_fake_authenticated_link() -> None:
    async def run() -> None:
        receiver = session()
        entered, finished = asyncio.Event(), asyncio.Event()

        async def held() -> None:
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:
                finished.set()

        task = asyncio.create_task(held())
        await entered.wait()
        await receiver._stop(task)
        assert task.cancelled()
        assert finished.is_set()
        await receiver.aclose()

    asyncio.run(run())
