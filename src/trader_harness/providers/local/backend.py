"""Owned local execution behind native runner admission, never a readiness producer.

The parent InvocationSession owns the call task: cancel and await it before aclose.
Composition must supply actual observed HELLO metadata and explicitly produced
LocalLimits. Constructing this owner grants no profile, health, canary or admission.
"""

import asyncio
import hashlib

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallUsage,
    NativeBrainRequest,
    RunnerHello,
)
from trader_domain.clock import NS_PER_MS, Clock
from trader_harness.providers.local.ollama import (
    LocalFailure,
    LocalLimits,
    LocalReply,
    OllamaAdapter,
)
from trader_harness.providers.local.rendered import LocalRenderedInputs


def _call_result(
    request: BrainCallRequest,
    hello: RunnerHello,
    answer: LocalReply | LocalFailure,
    started: tuple[int, int],
    received: tuple[int, int],
) -> BrainCallResult:
    """Project untrusted answer DATA; Core still owns OutputCheck and the ledger."""
    if received[0] < started[0] or received[1] < started[1]:
        raise ValueError("LOCAL_RESULT_CLOCK")
    reason: BrainReason | None = None
    detail: str | None = None
    output: str | None = None
    digest: str | None = None
    reported: str | None = None
    if isinstance(answer, LocalReply):
        outcome = CallOutcome.OK
        output = answer.answer_json
        digest = hashlib.sha256(output.encode("utf-8")).hexdigest()
        reported = answer.model_reported
        usage = answer.usage
    else:
        outcome = CallOutcome.ABSTAIN
        reason, detail = answer.reason, answer.detail_code
        usage = CallUsage(
            input_tokens=None,
            cached_input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cost_usd_estimate=None,
        )
    return BrainCallResult(
        request_id=request.request_id,
        outcome=outcome,
        reason=reason,
        detail_code=detail,
        provider_id=hello.provider_id,
        account_id=request.account_id,
        model=request.model_id,
        model_reported=reported,
        cli_version=hello.cli_version,
        output_json=output,
        output_sha256=digest,
        started_utc_ns=started[0],
        received_utc_ns=received[0],
        latency_ms=(received[1] - started[1]) // NS_PER_MS,
        usage=usage,
        exit_code=None,
        signal=None,
        stderr_sha256=None,
        quota_until_utc_ns=None,
        lockdown_ok=reason is not BrainReason.LOCKDOWN_VIOLATION,
    )


class OwnedLocalBackend:
    """One adapter and its retained debt; no task, queue or synthetic health lease."""

    def __init__(self, hello: RunnerHello, limits: LocalLimits, clock: Clock) -> None:
        if type(hello) is not RunnerHello or type(limits) is not LocalLimits:
            raise ValueError("LOCAL_BACKEND_INPUT")
        native = RunnerHello.model_validate_json(hello.model_dump_json(warnings="error"))
        if native.provider_id is not ProviderId.OLLAMA:
            raise ValueError("LOCAL_BACKEND_PROVIDER")
        self._hello, self._clock = native, clock
        self._adapter = OllamaAdapter(limits, clock)
        self._active: asyncio.Task[object] | None = None
        self._retirement: BaseException | None = None
        self._closing = self._closed = self._debt = False

    def require_scope(self, hello: RunnerHello, clock: Clock) -> None:
        if hello != self._hello or clock is not self._clock:
            raise ValueError("LOCAL_BACKEND_SCOPE")

    @property
    def cleanup_failed(self) -> bool:
        return self._debt or self._adapter.cleanup_failed

    def _stamp(self) -> tuple[int, int]:
        values = self._clock.now_utc_ns(), self._clock.monotonic_ns()
        if any(type(value) is not int or not 0 <= value <= MAX_INT64 for value in values):
            raise ValueError("LOCAL_CLOCK")
        return values

    async def execute(self, request: NativeBrainRequest) -> BrainCallResult:
        return await self._execute(request, None)

    async def execute_rendered(
        self, request: BrainCallRequest, rendered: LocalRenderedInputs
    ) -> BrainCallResult:
        rendered.require_request(request, now_mono_ns=self._clock.monotonic_ns())
        if rendered.start_nonce != self._hello.start_nonce:
            raise ValueError("LOCAL_RENDER_SCOPE")
        return await self._execute(request, rendered)

    async def _execute(
        self, request: NativeBrainRequest, rendered: LocalRenderedInputs | None
    ) -> BrainCallResult:
        if type(request) is not BrainCallRequest or request.role is not Role.FORECASTER:
            raise ValueError("LOCAL_REQUEST")
        started = self._stamp()
        if self._closing or self._closed or self.cleanup_failed:
            failure = LocalFailure(BrainReason.DISABLED, "local_backend_unavailable")
            return _call_result(request, self._hello, failure, started, self._stamp())
        if self._active is not None:
            failure = LocalFailure(BrainReason.SLOT_BUSY, "local_in_flight")
            return _call_result(request, self._hello, failure, started, self._stamp())
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("LOCAL_TASK_OWNER_REQUIRED")
        self._active = task
        try:
            answer = (
                await self._adapter.generate(request)
                if rendered is None
                else await self._adapter.generate(request, rendered=rendered)
            )
            if isinstance(answer, LocalFailure):
                self._debt = self._debt or answer.cleanup_failed
            return _call_result(request, self._hello, answer, started, self._stamp())
        finally:
            self._debt = self.cleanup_failed
            self._active = None

    def begin_close(self) -> None:
        self._closing = True

    async def aclose(self) -> None:
        self.begin_close()
        if self._retirement is not None:
            raise self._retirement
        if self._active is not None:
            raise RuntimeError("LOCAL_OPERATION_ACTIVE")
        if self._closed and not self.cleanup_failed:
            return
        try:
            await self._adapter.aclose()
        except BaseException as error:
            self._debt = True
            self._retirement = error
            raise
        if self.cleanup_failed:
            self._retirement = RuntimeError("LOCAL_CLEANUP_UNCONFIRMED")
            raise self._retirement
        self._closed = True

    async def retire(self, primary: BaseException | None) -> None:
        """The parent retains its first failure alongside any close debt."""
        try:
            await self.aclose()
        except BaseException as cleanup:
            if primary is not None:
                self._retirement = BaseExceptionGroup(
                    "local backend retirement", [primary, cleanup]
                )
                raise self._retirement from cleanup
            raise
