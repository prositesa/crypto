"""Numeric Chronos facade using the original supervised model transport/lifetime.

No runtime is imported by Core. PID/UID and physical retirement are supplied by
its serving owner; completed results survive cancellation until retained/acknowledged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.intel.model_client import ModelClientError, _ModelTransport
from trader_domain.canonical_json import canonical_bytes
from trader_domain.chronos_forecast import (
    MODEL_ID,
    MODEL_REVISION,
    ChronosRequest,
    ChronosResultAudit,
    ChronosWorkerReady,
    ForecastOutcome,
)
from trader_domain.news_sentiment import ModelWorkerFault

if TYPE_CHECKING:
    import asyncio
    from collections.abc import Awaitable, Callable

    from trader_domain.clock import Clock


class ChronosClient(
    _ModelTransport[ChronosRequest, ForecastOutcome, ChronosResultAudit, ChronosWorkerReady]
):
    """One numeric request owner, with the same bounded retained-result and reaping rules."""

    def __init__(  # noqa: PLR0913 -- All serving identity and allocations are explicit.
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        *,
        runtime_sha256: str,
        worker_uid: int,
        worker_pid: int,
        clock: Clock,
        max_request_bytes: int,
        max_response_bytes: int,
        retained_results: int,
        retire_worker: Callable[[int], Awaitable[None]],
    ) -> None:
        super().__init__(
            reader,
            writer,
            runtime_sha256=runtime_sha256,
            worker_uid=worker_uid,
            worker_pid=worker_pid,
            clock=clock,
            max_request_bytes=max_request_bytes,
            max_response_bytes=max_response_bytes,
            retained_results=retained_results,
            retire_worker=retire_worker,
        )

    def _decode_ready(self, value: object) -> ChronosWorkerReady:
        return ChronosWorkerReady.from_record(value)

    def _check_ready(self, ready: ChronosWorkerReady) -> None:
        if (
            ready.model_id != MODEL_ID
            or ready.model_revision != MODEL_REVISION
            or ready.runtime_sha256 != self._runtime
            or ready.worker_uid != self._uid
            or ready.worker_pid != self._pid
            or ready.max_request_bytes != self._request_limit
            or ready.max_response_bytes != self._response_limit
        ):
            raise ModelClientError("numeric worker readiness differs from its serving identity")

    def _payload(self, request: ChronosRequest) -> bytes:
        payload = canonical_bytes(request.to_record())
        if len(payload) > self._request_limit:
            raise ValueError("numeric request exceeds its explicit byte bound")
        return payload

    def _response(self, request: ChronosRequest, value: object) -> ForecastOutcome:
        if isinstance(value, dict) and value.get("kind") == "news.sentiment.error.v1":
            fault = ModelWorkerFault.from_record(value)
            if fault.request_ref != request.input_sha256:
                raise ModelClientError("numeric worker error belongs to another request")
            raise ModelClientError(f"numeric worker failed: {fault.code}")
        outcome = ForecastOutcome.from_record(value, request=request)
        if outcome.forecast is not None and outcome.forecast.runtime_sha256 != self._runtime:
            raise ModelClientError("numeric worker response changed runtime identity")
        return outcome

    def _audit(self, request: ChronosRequest, response: ForecastOutcome) -> ChronosResultAudit:
        if response.request != request:
            raise ModelClientError("numeric worker outcome changed request")
        return ChronosResultAudit(
            outcome=response,
            returned_utc_ns=self._clock.now_utc_ns(),
            returned_monotonic_ns=self._clock.monotonic_ns(),
        )

    async def forecast(self, request: ChronosRequest) -> ForecastOutcome:
        return await self._send(
            request, request_ref=request.input_sha256, deadline_ns=request.deadline_monotonic_ns
        )
