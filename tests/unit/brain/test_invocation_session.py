"""Synthetic receiver DATA/cleanup and actual UID denial, never authenticated positive evidence."""

import asyncio
import dataclasses
import hashlib
import inspect
import json
import os
from pathlib import Path

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain.test_attest_output import output
from tests.unit.brain.test_invocation_wire import invocation
from tests.unit.brain.test_runner import HOME, PINNED
from tests.unit.brain.test_wire import ACCOUNT, NONCE, STARTED_NS, TREE
from tests.unit.brain.test_work_native_codec import frame as work_frame
from trader.agent.brain.prompts import compile_work_call
from trader_domain.brain_catalog import UID_OF, ProviderId
from trader_domain.brain_invocation import InvocationKind, OriginalCallWindowV1, invocation_id_of
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV2,
    BrainReason,
    CallCancel,
    CallOutcome,
    InvocationMetadataV2,
    LinkFrame,
    LinkVerb,
    NativeBrainInvocation,
    RunnerHello,
    WorkCallRequestV2,
    WorkCallResultV2,
    WorkInvocationV2,
    request_sha256,
)
from trader_domain.brain_work import WorkDefinitionV1, WorkItemV1, WorkScopeV1, work_id_of
from trader_domain.clock import ManualClock
from trader_harness.providers.local.backend import OwnedLocalBackend
from trader_harness.providers.local.ollama import LocalLimits
from trader_harness.supervisor.account_control import AccountOperationClient
from trader_harness.supervisor.attest_client import (
    AttestCallClient,
    ClientHeldError,
    encode_call_payload,
)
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
    _Active,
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
        "local_backend",
    )
    backend = inspect.signature(InvocationSession).parameters["local_backend"]
    assert backend.kind is inspect.Parameter.KEYWORD_ONLY
    assert backend.default is None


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


class _RetirementBackend:
    """Cleanup callbacks only; never a native constructor, peer or readiness input."""

    def __init__(self, work: asyncio.Task[None] | None = None) -> None:
        self.work = work
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.release.set()
        self.begun = self.retired = 0
        self.owner: asyncio.Task[object] | None = None
        self.failure: RuntimeError | None = None
        self.cause = ValueError("unit backend cause")

    def begin_close(self) -> None:
        self.begun += 1

    async def retire(self, primary: BaseException | None) -> None:
        assert primary is None
        assert self.work is None or self.work.done()
        self.retired += 1
        self.owner = asyncio.current_task()
        self.entered.set()
        await self.release.wait()
        if self.failure is not None:
            raise self.failure from self.cause

    async def aclose(self) -> None:
        raise AssertionError("a follower must join the original close completion")


def _assert_retired_handles(receiver: InvocationSession) -> None:
    assert receiver._active is None
    assert receiver._receive is None


def test_receive_stop_failure_still_joins_work_and_preserves_original(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        receiver = session()
        receiving, working, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def incoming() -> LinkFrame:
            receiving.set()
            await asyncio.Event().wait()
            raise AssertionError("unit receive must be cancelled")

        async def work() -> None:
            try:
                working.set()
                await asyncio.Event().wait()
            finally:
                finished.set()

        receive, active = asyncio.create_task(incoming()), asyncio.create_task(work())
        await receiving.wait()
        await working.wait()
        receiver._receive = receive
        receiver._active = _Active(invocation(), active, (STARTED_NS, 0))
        backend = _RetirementBackend(active)
        monkeypatch.setattr(receiver, "_local_backend", backend)
        stop = receiver._stop
        original = InvocationSessionError("unit receive stop")
        cause = ValueError("unit receive cause")
        calls: list[asyncio.Task[object]] = []

        async def stopping(task: asyncio.Task[object]) -> None:
            calls.append(task)
            await stop(task)
            if task is receive:
                raise original from cause

        monkeypatch.setattr(receiver, "_stop", stopping)
        with pytest.raises(InvocationSessionError) as caught:
            await receiver.aclose()
        assert caught.value is original
        assert caught.value.args == ("unit receive stop",)
        assert caught.value.__cause__ is cause
        assert calls == [receive, active]
        assert active.done()
        assert finished.is_set()
        _assert_retired_handles(receiver)
        assert (backend.begun, backend.retired) == (1, 1)
        with pytest.raises(InvocationSessionError) as repeated:
            await receiver.aclose()
        assert repeated.value is original
        assert backend.retired == 1

    asyncio.run(run())


def test_join_failure_retains_pending_work_and_skips_backend_retirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        receiver = session()
        entered, cancelled, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def work() -> None:
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()

        active = asyncio.create_task(work())
        await entered.wait()
        retained = _Active(invocation(), active, (STARTED_NS, 0))
        receiver._active = retained
        backend = _RetirementBackend(active)
        monkeypatch.setattr(receiver, "_local_backend", backend)
        original = InvocationSessionError("unit join failure")
        cause = ValueError("unit join cause")

        async def stopping(task: asyncio.Task[object]) -> None:
            assert task is active
            task.cancel()
            await cancelled.wait()
            raise original from cause

        monkeypatch.setattr(receiver, "_stop", stopping)
        try:
            with pytest.raises(BaseExceptionGroup) as caught:
                await receiver.aclose()
            assert caught.value.exceptions[0] is original
            assert original.args == ("unit join failure",)
            assert original.__cause__ is cause
            assert tuple(error.args for error in caught.value.exceptions[1:]) == (
                ("invocation retirement unconfirmed",),
            )
            assert receiver._active is retained
            assert not active.done()
            assert active in receiver._close_tasks
            assert (backend.begun, backend.retired) == (1, 0)
            with pytest.raises(BaseExceptionGroup) as repeated:
                await receiver.aclose()
            assert repeated.value is caught.value
            assert backend.retired == 0
        finally:
            release.set()
            await active

    asyncio.run(run())


def test_cancelled_close_parent_joins_work_before_retiring_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        receiver = session()
        entered, stopping, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def work() -> None:
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopping.set()
                await release.wait()

        active = asyncio.create_task(work())
        await entered.wait()
        receiver._active = _Active(invocation(), active, (STARTED_NS, 0))
        backend = _RetirementBackend(active)
        monkeypatch.setattr(receiver, "_local_backend", backend)
        parent = asyncio.create_task(receiver.aclose())
        await stopping.wait()
        parent.cancel("unit parent cancellation")
        assert not active.done()
        assert (backend.begun, backend.retired) == (1, 0)
        release.set()
        with pytest.raises(asyncio.CancelledError) as caught:
            await parent
        assert caught.value.args == ("unit parent cancellation",)
        assert active.cancelled()
        _assert_retired_handles(receiver)
        assert (backend.begun, backend.retired) == (1, 1)
        await receiver.aclose()
        with pytest.raises(InvocationSessionError, match="already used"):
            await receiver.connect()
        assert backend.retired == 1

    asyncio.run(run())


@pytest.mark.parametrize("failed", [False, True])
def test_completed_receive_result_or_error_is_retained_without_skipping_work(
    *, failed: bool
) -> None:
    async def run() -> None:
        receiver = session()
        frame = LinkFrame(
            LinkVerb.CALL_CANCEL, CallCancel(request_id=invocation().request.request_id)
        )
        original, cause = ValueError("unit receive failure"), RuntimeError("unit cause")

        async def incoming() -> LinkFrame:
            if failed:
                raise original from cause
            return frame

        async def work() -> None:
            return

        receive, active = asyncio.create_task(incoming()), asyncio.create_task(work())
        if failed:
            with pytest.raises(ValueError, match="unit receive failure") as observed:
                await receive
            assert observed.value is original
        else:
            assert await receive is frame
        await active
        receiver._receive = receive
        receiver._active = _Active(invocation(), active, (STARTED_NS, 0))
        if failed:
            with pytest.raises(ValueError, match="unit receive failure") as closed:
                await receiver.aclose()
            assert closed.value is original
            assert closed.value.args == ("unit receive failure",)
        else:
            await receiver.aclose()
        assert receiver._close_results[receive] is (original if failed else frame)
        assert receiver._close_results[active] is None
        if failed:
            assert original.__cause__ is cause
            assert receiver.last_refusal == "invocation_task_failed"
        _assert_retired_handles(receiver)

    asyncio.run(run())


@pytest.mark.parametrize("debt", [False, True])
def test_concurrent_close_and_cancelled_waiter_share_one_actual_completion(
    monkeypatch: pytest.MonkeyPatch, *, debt: bool
) -> None:
    async def run() -> None:
        receiver = session()
        backend = _RetirementBackend()
        backend.release.clear()
        original = RuntimeError("unit backend retirement")
        backend.failure = original if debt else None
        monkeypatch.setattr(receiver, "_local_backend", backend)
        first = asyncio.create_task(receiver.aclose())
        await backend.entered.wait()
        joined = asyncio.Event()

        async def follower() -> None:
            joined.set()
            await receiver.aclose()

        second = asyncio.create_task(follower())
        await joined.wait()
        first.cancel("unit close waiter")
        assert receiver._close_task is backend.owner
        assert backend.owner is not first
        assert backend.owner is not second
        assert backend.owner is not None
        assert not backend.owner.cancelled()
        assert (backend.begun, backend.retired) == (1, 1)
        backend.release.set()
        if debt:
            with pytest.raises(BaseExceptionGroup) as cancelled:
                await first
            assert type(cancelled.value.exceptions[0]) is asyncio.CancelledError
            assert cancelled.value.exceptions[0].args == ("unit close waiter",)
            assert cancelled.value.exceptions[1] is original
            with pytest.raises(RuntimeError) as observed:
                await second
            assert observed.value is original
            assert original.args == ("unit backend retirement",)
            assert original.__cause__ is backend.cause
            with pytest.raises(RuntimeError) as repeated:
                await receiver.aclose()
            assert repeated.value is original
        else:
            with pytest.raises(asyncio.CancelledError) as cancelled_only:
                await first
            assert cancelled_only.value.args == ("unit close waiter",)
            await second
            await receiver.aclose()
        assert backend.retired == 1

    asyncio.run(run())


def test_local_work_keeps_actual_v2_request_and_is_refused_without_native_authentication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative private boundary DATA only; no installed Ollama, Core ACK or READY claim."""

    async def run() -> None:
        original = work_frame()
        old_work = original.request.binding.definition.work
        work_scope = WorkScopeV1.model_validate(
            {
                **old_work.definition.scope.model_dump(mode="python"),
                "provider_id": ProviderId.OLLAMA,
            }
        )
        definition = WorkDefinitionV1.model_validate(
            {**old_work.definition.model_dump(mode="python"), "scope": work_scope}
        )
        work = WorkItemV1(v=1, work_id=work_id_of(definition), definition=definition)
        declared = original.context.work_declared_record_hash
        assert declared is not None
        request = compile_work_call(
            work,
            declared,
            packs.evidence_pack(),
            model_id="llama3.2:3b",
            output_schema_id=original.request.output_schema_id,
        )
        local_hello = RunnerHello(
            provider_id=ProviderId.OLLAMA,
            cli_version="0.40.3",
            tree_sha256=TREE,
            start_nonce=NONCE,
        )
        digest = request_sha256(request)
        context = InvocationMetadataV2.model_validate(
            {
                **original.context.model_dump(mode="python"),
                "provider_id": ProviderId.OLLAMA,
                "runner_uid": UID_OF[ProviderId.OLLAMA] + 30,
                "start_nonce": local_hello.start_nonce,
                "request_sha256": digest,
                "call_id": invocation_id_of(
                    original.context.dispatch_record_hash, digest, original.context.kind
                ),
            }
        )
        clock = ManualClock(STARTED_NS)
        boot, namespace = AccountOperationClient._native_domain()
        native = WorkInvocationV2(
            context=context,
            request=request,
            output_schema_json=original.output_schema_json,
            call_window=OriginalCallWindowV1(
                issued_mono_ns=clock.monotonic_ns(),
                expires_mono_ns=original.call_window.expires_mono_ns,
                boot_id=boot,
                time_namespace=namespace,
            ),
        )
        spec = dataclasses.replace(
            PINNED, provider=ProviderId.OLLAMA, version_pin="0.40.3", tree_sha256=TREE
        )
        receiver = InvocationSession(
            RunnerScope(spec, request.account_id, HOME), local_hello, clock, transport()
        )
        refusals: list[tuple[NativeBrainInvocation, BrainReason, str]] = []

        async def refuse(
            incoming: NativeBrainInvocation,
            reason: BrainReason,
            code: str,
            started: tuple[int, int],
        ) -> None:
            assert incoming is native
            result = refusal_result(
                incoming, local_hello, AdmissionRefusal(reason, code), clock, started
            )
            assert type(result) is WorkCallResultV2
            assert result.request_id == request.request_id
            assert result.request_id.startswith("req2_")
            assert result.context == context
            refusals.append((incoming, reason, code))

        monkeypatch.setattr(receiver, "_refuse", refuse)
        try:
            await receiver._work(native, (clock.now_utc_ns(), clock.monotonic_ns()))
            assert type(native.request) is WorkCallRequestV2
            assert (
                native.context.expected_charter_sha256 == original.context.expected_charter_sha256
            )
            assert refusals == [(native, BrainReason.DISABLED, "local_backend_unavailable")]
        finally:
            await receiver.aclose()

    asyncio.run(run())


def test_local_v2_forecaster_is_held_before_backend_without_original_charter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real V2/guard with synthetic Charter refusal DATA; no peer, readiness or HTTP claim."""

    async def run() -> None:
        original = invocation()
        request = original.request.model_copy(update={"model_id": "llama3.2:3b"})
        digest = request_sha256(request)
        context = InvocationMetadataV2.model_validate(
            {
                **original.context.model_dump(mode="python"),
                "v": 2,
                "provider_id": ProviderId.OLLAMA,
                "runner_uid": UID_OF[ProviderId.OLLAMA] + 30,
                "request_sha256": digest,
                "call_id": invocation_id_of(
                    original.context.dispatch_record_hash, digest, original.context.kind
                ),
                "expected_charter_sha256": hashlib.sha256(b"unit original charter").hexdigest(),
            }
        )
        native = BrainInvocationV2(
            context=context, request=request, output_schema_json=original.output_schema_json
        )
        local_hello = RunnerHello(
            provider_id=ProviderId.OLLAMA,
            cli_version="0.40.3",
            tree_sha256=TREE,
            start_nonce=NONCE,
        )
        clock = ManualClock(STARTED_NS)
        # Unit bounds only; production still requires the actual Settings5 producer.
        backend = OwnedLocalBackend(local_hello, LocalLimits(2, 4096, 128, 60, 8192), clock)
        spec = dataclasses.replace(
            PINNED,
            provider=ProviderId.OLLAMA,
            version_pin="0.40.3",
            tree_sha256=TREE,
            model_regex=r"llama3[.]2:3b",
        )
        receiver = InvocationSession(
            RunnerScope(spec, request.account_id, HOME),
            local_hello,
            clock,
            transport(),
            local_backend=backend,
        )
        sent: list[LinkFrame] = []

        async def execute(*_requests: object) -> BrainCallResult:
            pytest.fail("local V2 must not reach the backend or HTTP")

        async def send(frame: LinkFrame) -> None:
            sent.append(frame)

        async def render(
            _client: object, incoming: object, metadata: InvocationMetadataV2
        ) -> PreSpawnFault:
            assert incoming == request
            assert metadata == context
            return PreSpawnFault(
                ProviderId.OLLAMA.value,
                UID_OF[ProviderId.OLLAMA] + 30,
                PreSpawnCode.CHARTER_BINDING_REFUSED,
                context.call_id,
                context.episode_id,
                RunKind.FORECASTER,
                request.role.value,
                request.model_id,
            )

        monkeypatch.setattr(backend, "execute", execute)
        monkeypatch.setattr(backend, "execute_rendered", execute)
        monkeypatch.setattr(AttestCallClient, "render_local", render)
        monkeypatch.setattr(receiver._link, "send", send)
        try:
            accepted = receiver._guard.take(native, clock.now_utc_ns())
            assert accepted == native
            assert context_of(accepted).expected_charter_sha256 == context.expected_charter_sha256
            await receiver._work(accepted, (clock.now_utc_ns(), clock.monotonic_ns()))
            assert len(sent) == 1
            assert sent[0].verb is LinkVerb.CALL_RESULT
            result = sent[0].body
            assert type(result) is BrainCallResult
            assert result.request_id == request.request_id
            assert (result.outcome, result.reason, result.detail_code) == (
                CallOutcome.ABSTAIN,
                BrainReason.SANDBOX_UNAVAILABLE,
                "charter_binding_refused",
            )
            assert (result.output_json, result.output_sha256, result.exit_code) == (
                None,
                None,
                None,
            )
            with pytest.raises(ValueError, match="replay"):
                receiver._guard.take(native, clock.now_utc_ns())
        finally:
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
