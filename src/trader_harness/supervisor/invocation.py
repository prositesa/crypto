"""P6/B6 explicit invocation loop on one authenticated Core connection.

Brain AMENDMENT6 and SI4.7: the loop owns its real BrainLinkClient, including
the HELLO/nonce and deny-only replay guard. It never accepts injected peer/ACK
claims, guesses legacy identifiers, queues model work, switches accounts or
retries. Startup facts and sign-in/status/canary producers belong to composition.
"""

import asyncio
import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Final
from weakref import WeakKeyDictionary

from trader_domain.brain_catalog import UID_OF, ProviderId, Role
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_specs import ProviderSpec
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    CallCancel,
    CallOutcome,
    CallPurpose,
    CallUsage,
    InvocationMetadataV2,
    InvocationReplayGuard,
    LinkFrame,
    LinkVerb,
    NativeBrainInvocation,
    NativeBrainRequest,
    RunnerHello,
    WorkCallCancelV2,
    WorkCallResultV2,
    WorkInvocationV2,
    native_invocation,
)
from trader_domain.clock import NS_PER_S, Clock
from trader_harness.providers.local.backend import OwnedLocalBackend
from trader_harness.supervisor.account_control import AccountOperationClient
from trader_harness.supervisor.attest_client import (
    AttestCallClient,
    AuthenticatedCallFault,
    CallContext,
    ClientHeldError,
)
from trader_harness.supervisor.attest_output import CallKind, PreSpawnFault, RunKind
from trader_harness.supervisor.attest_result import ProbeOutput
from trader_harness.supervisor.link import BrainLinkClient
from trader_harness.supervisor.runner import AdmissionRefusal, BrainRunner, RunnerScope

_MS: Final = 1000
_LOCAL_KIND: Final[Mapping[InvocationKind, CallKind | RunKind]] = MappingProxyType(
    {
        InvocationKind.FORECASTER: RunKind.FORECASTER,
        InvocationKind.ADVISOR: RunKind.ADVISOR,
        InvocationKind.BULL: CallKind.BULL,
        InvocationKind.BEAR: CallKind.BEAR,
        InvocationKind.RISK: CallKind.RISK,
        InvocationKind.FINAL: CallKind.FINAL,
        InvocationKind.ARMING: CallKind.ARMING,
        InvocationKind.PROBE: RunKind.PROBE,
        InvocationKind.STATUS: RunKind.STATUS,
        InvocationKind.VERSION: RunKind.VERSION,
    }
)
_CONTROL_TO_RUNNER: Final = frozenset(
    {
        LinkVerb.SIGNIN_START,
        LinkVerb.SIGNIN_CODE,
        LinkVerb.SIGNIN_CANCEL,
        LinkVerb.SIGNOUT,
        LinkVerb.ACCOUNT_CHECK,
    }
)
_CONTROL_TO_CORE: Final = frozenset(
    {LinkVerb.SIGNIN_EVENT, LinkVerb.STATUS_REPORT, LinkVerb.INSTALL_EVENT}
)


class InvocationSessionError(RuntimeError):
    """Fixed local refusal; no request, relay code, output or foreign error text."""


@dataclass(frozen=True, slots=True)
class RunnerInstallation:
    """Installed provider only; no selected account or credential-binding claim.

    Each eventual account comes from the exact authenticated Core invocation,
    after Core's AccountBook admission and durable dispatch. A canary for an added
    account never latches that account for later calls or selects another one.
    """

    spec: ProviderSpec
    account_home: Path

    def __post_init__(self) -> None:
        if type(self.spec) is not ProviderSpec:
            raise InvocationSessionError("native installed provider required")
        expected = Path("/home/ai") / self.spec.provider.value.removesuffix("_cli")
        if self.account_home != expected:
            raise InvocationSessionError("fixed provider home required")


def _positive(value: object) -> int:
    if type(value) is not int or not 0 < value <= MAX_INT64:
        raise InvocationSessionError("explicit positive transport limits required")
    return value


def _absolute(value: object) -> Path:
    if not isinstance(value, Path) or not value.is_absolute():
        raise InvocationSessionError("absolute transport paths required")
    return value


@dataclass(frozen=True, slots=True)
class InvocationTransport:
    """Trusted composition settings; no frame may replace any of these fields."""

    core_endpoint: Path
    core_frame_timeout_ms: int
    attest_endpoint: Path
    attest_exchange_timeout_ms: int
    run_root: Path
    cancel_timeout_ms: int
    control_queue_size: int

    def __post_init__(self) -> None:
        for path in (self.core_endpoint, self.attest_endpoint, self.run_root):
            _absolute(path)
        for value in (
            self.core_frame_timeout_ms,
            self.attest_exchange_timeout_ms,
            self.cancel_timeout_ms,
            self.control_queue_size,
        ):
            _positive(value)


def context_of(invocation: NativeBrainInvocation) -> CallContext:
    """Pure DATA adapter, never authentication; production calls it only after receive/guard."""
    try:
        native = native_invocation(invocation)
    except ValueError:
        raise ClientHeldError("native composite invocation required") from None
    metadata = native.context
    return CallContext(
        provider_id=metadata.provider_id,
        runner_uid=metadata.runner_uid,
        call_id=metadata.call_id,
        episode_id=metadata.episode_id,
        kind=_LOCAL_KIND[metadata.kind],
        request=native.request,
        schema_json=native.output_schema_json,
        probe_only=metadata.probe_only,
        expected_charter_sha256=(
            native.context.expected_charter_sha256
            if isinstance(native, BrainInvocationV2 | WorkInvocationV2)
            else None
        ),
        executed_metadata=native.context if isinstance(native, WorkInvocationV2) else None,
        ordinary_window=(
            native.context.original_call_window if isinstance(native, BrainInvocationV2) else None
        ),
        arming_operation_record_hash=(
            native.context.arming_operation_record_hash
            if isinstance(native, BrainInvocationV2)
            else None
        ),
    )


def refusal_result(
    invocation: NativeBrainInvocation,
    hello: RunnerHello,
    refusal: AdmissionRefusal,
    clock: Clock,
    started: tuple[int, int],
) -> BrainCallResult:
    """A local ABSTAIN, with actual local times and unknown process/usage facts.

    Local admission time is not a claim that a CLI spawned. There is no exit,
    signal, output, stderr digest or estimated token/cost observation to invent.
    """
    now, mono = clock.now_utc_ns(), clock.monotonic_ns()
    if (
        type(now) is not int
        or type(mono) is not int
        or not started[0] <= now <= MAX_INT64
        or mono < started[1]
    ):
        raise InvocationSessionError("local refusal clock regressed")
    native = invocation.request
    result_type = WorkCallResultV2 if isinstance(invocation, WorkInvocationV2) else BrainCallResult
    work_fields = (
        {"scope_kind": "WORK", "context": invocation.context}
        if isinstance(invocation, WorkInvocationV2)
        else {}
    )
    return result_type.model_validate(
        dict(
            **work_fields,
            request_id=native.request_id,
            outcome=CallOutcome.ABSTAIN,
            reason=refusal.reason,
            detail_code=refusal.detail_code,
            provider_id=hello.provider_id,
            account_id=native.account_id,
            model=native.model_id,
            model_reported=None,
            cli_version=hello.cli_version,
            output_json=None,
            output_sha256=None,
            started_utc_ns=started[0],
            received_utc_ns=now,
            latency_ms=(mono - started[1]) // 1_000_000,
            usage=CallUsage(
                input_tokens=None,
                cached_input_tokens=None,
                output_tokens=None,
                reasoning_tokens=None,
                cost_usd_estimate=None,
            ),
            exit_code=None,
            signal=None,
            stderr_sha256=None,
            quota_until_utc_ns=None,
            lockdown_ok=refusal.reason is not BrainReason.LOCKDOWN_VIOLATION,
        ),
        strict=True,
    )


class _WorkPort:
    """STATUS/VERSION outputs never masquerade as BrainRunner work results."""

    def __init__(self, client: AttestCallClient) -> None:
        self._client = client

    async def execute(
        self, request: NativeBrainRequest
    ) -> BrainCallResult | AuthenticatedCallFault | PreSpawnFault:
        value = await self._client.execute(request)
        if isinstance(value, ProbeOutput):
            raise ClientHeldError("startup probe output cannot be a work result")
        return value


class _LocalPort:
    """Render through the original SafeBox transport before one owned local HTTP call."""

    def __init__(
        self,
        client: AttestCallClient,
        backend: OwnedLocalBackend,
        clock: Clock,
        metadata: InvocationMetadataV2,
    ) -> None:
        self._client, self._backend, self._clock, self._metadata = client, backend, clock, metadata

    async def execute(self, request: NativeBrainRequest) -> BrainCallResult | PreSpawnFault:
        if type(request) is not BrainCallRequest:
            raise ClientHeldError("local render request unavailable")
        rendered = await self._client.render_local(request, self._metadata)
        if isinstance(rendered, PreSpawnFault):
            return rendered
        domain = AccountOperationClient._native_domain()  # noqa: SLF001 -- Same actual domain recheck after the authenticated render exchange.
        if domain != (rendered.boot_id, rendered.time_namespace):
            raise ClientHeldError("local render clock domain changed")
        rendered.require_request(request, now_mono_ns=self._clock.monotonic_ns())
        remaining = rendered.expires_mono_ns - self._clock.monotonic_ns()
        if remaining <= 0:
            raise ClientHeldError("local render window expired")
        async with asyncio.timeout(remaining / NS_PER_S):
            return await self._backend.execute_rendered(request, rendered)


@dataclass(slots=True)
class _Active:
    invocation: NativeBrainInvocation
    task: asyncio.Task[None]
    started: tuple[int, int]
    reply_started: bool = False


class InvocationSession:
    """One fixed account, one native Core link, one reader and at most one work task.

    Ordinary tests can prove data checks and native wrong-UID denial. Positive
    Core authentication requires the real uid1001/runner controlled fixture.
    No test port, link implementation, peer uid or ACK flag is injectable here.
    """

    def __init__(
        self,
        scope: RunnerScope | RunnerInstallation,
        hello: RunnerHello,
        clock: Clock,
        transport: InvocationTransport,
        *,
        local_backend: OwnedLocalBackend | None = None,
    ) -> None:
        if type(scope) not in {RunnerScope, RunnerInstallation} or type(hello) is not RunnerHello:
            raise InvocationSessionError("native runner startup context required")
        if type(transport) is not InvocationTransport:
            raise InvocationSessionError("explicit invocation transport required")
        scope.__post_init__()
        transport.__post_init__()
        native = RunnerHello.model_validate_json(hello.model_dump_json(warnings="error"))
        if (scope.spec.provider, scope.spec.version_pin, scope.spec.tree_sha256) != (
            native.provider_id,
            native.cli_version,
            native.tree_sha256,
        ):
            raise InvocationSessionError("startup scope and measured hello differ")
        self._scope = (
            RunnerScope(replace(scope.spec), scope.account_id, scope.account_home)
            if type(scope) is RunnerScope
            else RunnerInstallation(replace(scope.spec), scope.account_home)
        )
        self._hello, self._clock, self._transport = native, clock, replace(transport)
        if local_backend is not None:
            if (
                type(local_backend) is not OwnedLocalBackend
                or native.provider_id is not ProviderId.OLLAMA
            ):
                raise InvocationSessionError("local backend provider refused")
            local_backend.require_scope(native, clock)
        self._local_backend = local_backend
        self._uid = UID_OF[native.provider_id] + 30
        self._link = BrainLinkClient(
            native,
            clock,
            frame_timeout_ms=transport.core_frame_timeout_ms,
            endpoint=transport.core_endpoint,
        )
        self._guard = InvocationReplayGuard(native, self._uid)
        self._controls: asyncio.Queue[LinkFrame | None] = asyncio.Queue(
            transport.control_queue_size
        )
        self._active: _Active | None = None
        self._receive: asyncio.Task[LinkFrame] | None = None
        self._close_task: asyncio.Task[None] | None = None
        self._close_tasks: tuple[asyncio.Task[object], ...] = ()
        self._close_results: dict[asyncio.Task[object], object] = {}
        self._close_cancel_token = object()
        self._cancel_requests: WeakKeyDictionary[
            asyncio.Task[object], tuple[object | None, int]
        ] = WeakKeyDictionary()
        self._close_error: BaseException | None = None
        self._connected = self._attempted = self._running = self._closed = False
        self.last_refusal: str | None = None

    async def connect(self) -> None:
        if self._attempted or self._closed:
            raise InvocationSessionError("invocation session already used")
        self._attempted = True
        if os.geteuid() != self._uid:
            raise InvocationSessionError("native runner uid required")
        await self._link.connect()
        self._connected = True

    def control_ready(self) -> bool:
        """Observe already received DATA without consuming or authenticating it.

        Queue.put_nowait leaves its item queued while a woken get task has not
        resumed. A consumer task.done() flag alone misses that scheduling window.
        """
        return not self._controls.empty()

    async def next_control(self) -> LinkFrame:
        """Bounded authenticated relay only; consumer must forget pasted codes promptly."""
        frame = await self._controls.get()
        if frame is None:
            self._controls.put_nowait(None)
            raise InvocationSessionError("invocation session closed")
        return frame

    async def send_control(self, frame: LinkFrame) -> None:
        if not self._connected or self._closed:
            raise InvocationSessionError("authenticated invocation session required")
        if type(frame) is not LinkFrame or frame.verb not in _CONTROL_TO_CORE:
            raise InvocationSessionError("control reply verb refused")
        await self._link.send(frame)

    async def run(self) -> None:
        """Sole native receive pump; no reconnect, work backlog or inferred legacy context."""
        if not self._connected or self._running or self._closed:
            raise InvocationSessionError("authenticated unused invocation pump required")
        self._running = True
        self._receive = asyncio.create_task(self._link.receive())
        try:
            while not self._closed:
                tasks: set[asyncio.Task[object]] = {self._receive}
                active = self._active
                if active is not None:
                    tasks.add(active.task)
                done, _pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                if active is not None and active.task in done:
                    await active.task
                    self._active = None
                if self._receive in done:
                    frame = self._receive.result()
                    self._receive = None
                    await self._frame(frame)
                    if not self._closed:
                        self._receive = asyncio.create_task(self._link.receive())
        finally:
            await self.aclose()

    async def _frame(self, frame: LinkFrame) -> None:
        if not self._connected or self._closed or not self._link.acknowledged:
            raise InvocationSessionError("authenticated invocation session required")
        if type(frame) is not LinkFrame:
            raise InvocationSessionError("native invocation frame required")
        frame.__post_init__()
        if (frame.verb, type(frame.body)) in (
            (LinkVerb.CALL_INVOKE, BrainInvocationV1),
            (LinkVerb.CALL_INVOKE_V2, BrainInvocationV2),
            (LinkVerb.WORK_INVOKE_V2, WorkInvocationV2),
        ):
            native = native_invocation(frame.body)
            if isinstance(native, WorkInvocationV2) or (
                isinstance(native, BrainInvocationV2)
                and native.context.original_call_window is not None
            ):
                boot, namespace = AccountOperationClient._native_domain()  # noqa: SLF001 -- Existing native identity measurement, no operation/custody reuse.
                invocation = self._guard.take(
                    native,
                    self._clock.now_utc_ns(),
                    now_mono_ns=self._clock.monotonic_ns(),
                    boot_id=boot,
                    time_namespace=namespace,
                )
            else:
                invocation = self._guard.take(native, self._clock.now_utc_ns())
            started = (self._clock.now_utc_ns(), self._clock.monotonic_ns())
            if self._active is not None:
                await self._refuse(invocation, BrainReason.SLOT_BUSY, "runner_slot_busy", started)
                return
            self._active = _Active(
                invocation, asyncio.create_task(self._work(invocation, started)), started
            )
        elif frame.verb is LinkVerb.CALL_CANCEL and type(frame.body) is CallCancel:
            await self._cancel(frame.body.request_id)
        elif frame.verb is LinkVerb.WORK_CANCEL_V2 and isinstance(frame.body, WorkCallCancelV2):
            active = self._active
            if (
                active is None
                or not isinstance(active.invocation, WorkInvocationV2)
                or active.invocation.request.request_id != frame.body.request_id
                or active.invocation.request.declaration_record_hash
                != frame.body.declaration_record_hash
                or active.invocation.context.call_id != frame.body.call_id
            ):
                raise InvocationSessionError("WORK cancellation binding refused")
            await self._cancel(frame.body.request_id)
        elif frame.verb in _CONTROL_TO_RUNNER:
            try:
                self._controls.put_nowait(frame)
            except asyncio.QueueFull:
                raise InvocationSessionError("control relay queue full") from None
        else:
            raise InvocationSessionError("legacy or unsupported invocation verb refused")

    async def _refuse(
        self,
        invocation: NativeBrainInvocation,
        reason: BrainReason,
        code: str,
        started: tuple[int, int],
    ) -> None:
        result = refusal_result(
            invocation, self._hello, AdmissionRefusal(reason, code), self._clock, started
        )
        self._mark_reply(invocation)
        await self._link.send(
            LinkFrame(
                LinkVerb.WORK_RESULT_V2
                if isinstance(invocation, WorkInvocationV2)
                else LinkVerb.CALL_RESULT,
                result,
            )
        )

    def _mark_reply(self, invocation: NativeBrainInvocation) -> None:
        active = self._active
        if active is not None and active.invocation is invocation:
            active.reply_started = True

    async def _work(self, invocation: NativeBrainInvocation, started: tuple[int, int]) -> None:
        kind = invocation.context.kind
        if kind in {InvocationKind.ADVISOR, InvocationKind.STATUS, InvocationKind.VERSION}:
            code = (
                "advisor_producer_unavailable"
                if kind is InvocationKind.ADVISOR
                else "startup_probe_owner_required"
            )
            await self._refuse(invocation, BrainReason.DISABLED, code, started)
            return
        request = invocation.request
        ordinary_window = (
            invocation.context.original_call_window
            if isinstance(invocation, BrainInvocationV2)
            else None
        )
        if isinstance(invocation, WorkInvocationV2) or ordinary_window is not None:
            boot, namespace = AccountOperationClient._native_domain()  # noqa: SLF001 -- Same actual native measurement before execution.
            window = (
                invocation.call_window
                if isinstance(invocation, WorkInvocationV2)
                else ordinary_window
            )
            if window is None:
                raise InvocationSessionError("original invocation window required")
            if (boot, namespace) != (
                window.boot_id,
                window.time_namespace,
            ) or self._clock.monotonic_ns() < window.issued_mono_ns:
                await self._refuse(
                    invocation, BrainReason.STALE_RESPONSE, "work_domain_changed", started
                )
                return
            remaining = window.expires_mono_ns - self._clock.monotonic_ns()
        else:
            remaining = request.deadline_utc_ns - self._clock.now_utc_ns()
        if remaining <= 0:
            await self._refuse(invocation, BrainReason.DEADLINE_TOO_SHORT, "deadline", started)
            return
        context = context_of(invocation)
        client: AttestCallClient | None = None
        execution: OwnedLocalBackend | _WorkPort | _LocalPort
        if self._hello.provider_id is ProviderId.OLLAMA:
            legacy_decision = (
                isinstance(invocation, BrainInvocationV1)
                and invocation.request.purpose is CallPurpose.DECISION
            )
            if (
                isinstance(invocation, WorkInvocationV2)
                or type(request) is not BrainCallRequest
                or kind is not InvocationKind.FORECASTER
                or request.role is not Role.FORECASTER
                or self._local_backend is None
                or legacy_decision
            ):
                await self._refuse(
                    invocation,
                    BrainReason.SANDBOX_UNAVAILABLE if legacy_decision else BrainReason.DISABLED,
                    "charter_binding_refused" if legacy_decision else "local_backend_unavailable",
                    started,
                )
                return
            execution = (
                _LocalPort(
                    AttestCallClient(
                        context,
                        self._clock,
                        endpoint=self._transport.attest_endpoint,
                        frame_timeout_ms=self._transport.attest_exchange_timeout_ms,
                        cancel_timeout_ms=self._transport.cancel_timeout_ms,
                        observed_cli_version=self._hello.cli_version,
                    ),
                    self._local_backend,
                    self._clock,
                    invocation.context,
                )
                if isinstance(invocation, BrainInvocationV2)
                else self._local_backend
            )
        else:
            client = AttestCallClient(
                context,
                self._clock,
                endpoint=self._transport.attest_endpoint,
                frame_timeout_ms=self._transport.attest_exchange_timeout_ms,
                cancel_timeout_ms=self._transport.cancel_timeout_ms,
                observed_cli_version=self._hello.cli_version,
            )
            execution = _WorkPort(client)
        runner = BrainRunner(
            self._call_scope(invocation),
            self._clock,
            execution,
            work_window=invocation.call_window
            if isinstance(invocation, WorkInvocationV2)
            else None,
            ordinary_window=ordinary_window,
        )
        try:
            async with asyncio.timeout(remaining / NS_PER_S):
                result = await runner.run(
                    request, run_dir=self._transport.run_root / context.call_id
                )
        except asyncio.CancelledError as error:
            result = self._cancelled_native_work(client, error)
        except TimeoutError:
            result = AdmissionRefusal(BrainReason.TIMEOUT, "invocation_deadline")
        result = self._retain_native_result(invocation, started, result, client)
        self._mark_reply(invocation)
        await self._link.send(
            LinkFrame(
                LinkVerb.WORK_RESULT_V2
                if isinstance(invocation, WorkInvocationV2)
                else LinkVerb.CALL_RESULT,
                result,
            )
        )

    def _cancelled_native_work(
        self, client: AttestCallClient | None, error: asyncio.CancelledError
    ) -> BrainCallResult | AdmissionRefusal:
        if client is not None and client.completed_result is not None:
            return client.completed_result
        if self._closed:
            raise error
        return AdmissionRefusal(BrainReason.CANCELLED, "core_cancelled")

    def _retain_native_result(
        self,
        invocation: NativeBrainInvocation,
        started: tuple[int, int],
        result: BrainCallResult | AdmissionRefusal,
        client: AttestCallClient | None,
    ) -> BrainCallResult:
        if client is None or client.native_completion is None:
            return (
                refusal_result(invocation, self._hello, result, self._clock, started)
                if isinstance(result, AdmissionRefusal)
                else result
            )
        if (
            isinstance(result, AdmissionRefusal)
            and result.reason
            in {
                BrainReason.LATE,
                BrainReason.STALE_RESPONSE,
                BrainReason.TIMEOUT,
                BrainReason.CANCELLED,
            }
            and client.completed_result is not None
        ):
            result = client.completed_result
        if isinstance(result, AdmissionRefusal):
            return client.refusal_with_completion(
                invocation.request, result.reason, result.detail_code
            )
        return BrainCallResult.model_validate(
            {**dict(result), "native_completion": client.native_completion}, strict=True
        )

    def _call_scope(self, invocation: NativeBrainInvocation) -> RunnerScope:
        """Internal DATA adapter reached only after native receive and the guard.

        This authenticates Core's requested account, not the official CLI login
        stored in HOME. SAFE_BOX's separate account-binding owner still proves
        that custody. Fixed-scope callers keep their original refusal semantics.
        """
        scope = self._scope
        if type(scope) is RunnerScope:
            return scope
        return RunnerScope(scope.spec, invocation.request.account_id, scope.account_home)

    async def _cancel(self, request_id: str) -> bool:
        active = self._active
        if active is None or active.invocation.request.request_id != request_id:
            self.last_refusal = "cancel_unmatched"
            return False
        await self._stop(active.task)
        if active.task.cancelled() and not active.reply_started and not self._closed:
            # Cancellation can win before a freshly created task first runs.
            # No reply started in that case; produce exactly one local refusal.
            await self._refuse(
                active.invocation, BrainReason.CANCELLED, "core_cancelled", active.started
            )
        self._active = None
        return True

    async def _stop(self, task: asyncio.Task[object]) -> None:
        if not task.done():
            pending = task.cancelling()
            if asyncio.current_task() is self._close_task:
                if not pending and task.cancel(self._close_cancel_token):
                    self._cancel_requests[task] = (self._close_cancel_token, task.cancelling())
            elif task.cancel() and not pending:
                # Preserve Core cancellation's original no-message behavior.
                self._cancel_requests[task] = (None, task.cancelling())
        done, _pending = await asyncio.wait({task}, timeout=self._transport.cancel_timeout_ms / _MS)
        if not done:
            raise InvocationSessionError("invocation cancellation did not finish")
        if not task.cancelled() and task.exception() is not None:
            # A finished failed task owns no further cleanup. The receive pump
            # observes its failure; shutdown must still stop the other task.
            self.last_refusal = "invocation_task_failed"

    async def aclose(self) -> None:
        if self._close_task is None:
            self._closed, self._connected = True, False
            if self._local_backend is not None:
                self._local_backend.begin_close()
            tasks: list[asyncio.Task[object]] = []
            if self._receive is not None:
                tasks.append(self._receive)
            if self._active is not None:
                tasks.append(self._active.task)
            self._close_tasks = tuple(tasks)

            # This child joins receive/work only, never a parent pump awaiting aclose.
            self._close_task = asyncio.create_task(self._retire_owned())
        await self._join_close(self._close_task)

    def _harvest_close_result(self, task: asyncio.Task[object]) -> BaseException | None:
        try:
            self._close_results[task] = task.result()
        except BaseException as failure:  # noqa: BLE001 -- Every completed failure remains visible.
            self._close_results[task] = failure
            request = self._cancel_requests.get(task)
            if isinstance(failure, asyncio.CancelledError) and request is not None:
                message, count = request
                expected = task.cancelling() == count and (
                    not failure.args
                    if message is None
                    else len(failure.args) == 1 and failure.args[0] is message
                )
                if expected:
                    return None
            return failure
        return None

    async def _retire_owned(self) -> None:
        errors: list[BaseException] = []
        for task in self._close_tasks:
            try:
                await self._stop(task)
            except BaseException as error:  # noqa: BLE001 -- Raised after every owned join.
                errors.append(error)
            if task.done():
                failure = self._harvest_close_result(task)
                if failure is not None:
                    errors.append(failure)
            else:
                errors.append(InvocationSessionError("invocation retirement unconfirmed"))
        work_retired = self._active is None or self._active.task.done()
        if self._local_backend is not None and work_retired:
            try:
                await self._local_backend.retire(None)
            except BaseException as error:  # noqa: BLE001 -- Retain independent backend debt.
                errors.append(error)
        try:
            async with asyncio.timeout(self._transport.cancel_timeout_ms / _MS):
                await self._link.aclose()
        except BaseException as error:  # noqa: BLE001 -- Raised with all earlier debt.
            errors.append(error)
        if self._receive is not None and self._receive.done():
            self._receive = None
        if self._active is not None and self._active.task.done():
            self._active = None
        while not self._controls.empty():
            self._controls.get_nowait()
        self._controls.put_nowait(None)
        errors = list({id(error): error for error in errors}.values())
        if errors:
            self._close_error = (
                errors[0]
                if len(errors) == 1
                else BaseExceptionGroup("invocation retirement", errors)
            )
            raise self._close_error

    async def _join_close(self, closing: asyncio.Task[None]) -> None:
        cancelled: asyncio.CancelledError | None = None
        while not closing.done():
            try:
                await asyncio.shield(closing)
            except asyncio.CancelledError as error:
                if closing.cancelled():
                    if self._close_error is None:
                        self._close_error = error
                    break
                if cancelled is None:
                    cancelled = error
            except BaseException as error:  # noqa: BLE001 -- Same owner failure for every waiter.
                self._close_error = error
                break
        if self._close_error is None:
            try:
                closing.result()
            except BaseException as error:  # noqa: BLE001 -- Retain even an owner cancellation.
                self._close_error = error
        if self._close_error is not None:
            if cancelled is not None:
                raise BaseExceptionGroup("invocation close waiter", [cancelled, self._close_error])
            raise self._close_error
        if cancelled is not None:
            raise cancelled
