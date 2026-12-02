"""Actual shared transport lifetime with numeric wire frames and explicit serving owner."""

import asyncio
from dataclasses import replace
from typing import Final, cast

import pytest

from tests.unit.domain.test_chronos_forecast import RUNTIME, quantiles, request
from tests.unit.intel.test_model_client import CLEANUP, DEADLINE, PID, UID, WAIT_S, _run, _Writer
from trader.intel.chronos_client import ChronosClient
from trader.intel.model_client import ModelClientError
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.chronos_forecast import (
    MODEL_ID,
    MODEL_REVISION,
    ChronosForecast,
    ChronosRequest,
    ChronosWorkerReady,
    ForecastOutcome,
    ForecastStatus,
)
from trader_domain.clock import ManualClock

FRAME: Final = 65536


def ready() -> ChronosWorkerReady:
    return ChronosWorkerReady(
        model_id=MODEL_ID,
        model_revision=MODEL_REVISION,
        runtime_sha256=RUNTIME,
        worker_uid=UID,
        worker_pid=PID,
        max_request_bytes=FRAME,
        max_response_bytes=FRAME,
    )


def outcome(req: ChronosRequest, *, late: bool = False) -> ForecastOutcome:
    return ForecastOutcome(
        status=ForecastStatus.LATE if late else ForecastStatus.READY,
        request=req,
        observed_monotonic_ns=DEADLINE + 1 if late else 1,
        forecast=ChronosForecast(
            request=req, runtime_sha256=RUNTIME, move_quantiles=quantiles(req.horizon)
        ),
    )


class Connection:
    def __init__(self, *, capacity: int = 2) -> None:
        self.reader = asyncio.StreamReader(limit=FRAME)
        self.writer = _Writer()
        self.clock = ManualClock(100)
        self.clock.advance_ns(2)
        self.retirements: list[int] = []
        self.raced: ForecastOutcome | None = None
        self.refuse_retirement = False
        self.client = ChronosClient(
            self.reader,
            cast("asyncio.StreamWriter", self.writer),
            runtime_sha256=RUNTIME,
            worker_uid=UID,
            worker_pid=PID,
            clock=self.clock,
            max_request_bytes=FRAME,
            max_response_bytes=FRAME,
            retained_results=capacity,
            retire_worker=self.retire,
        )

    def feed(self, value: object) -> None:
        self.reader.feed_data(canonical_bytes(value) + b"\n")

    async def retire(self, deadline_ns: int) -> None:
        self.retirements.append(deadline_ns)
        if self.refuse_retirement:
            raise RuntimeError("physical worker remains owned")
        if self.raced is not None:
            self.feed(self.raced.to_record())
        self.reader.feed_eof()

    async def start(self) -> None:
        self.feed(ready().to_record())
        await self.client.start(deadline_ns=DEADLINE)


def test_numeric_client_sends_original_request_and_requires_retirement_before_ack() -> None:
    async def scenario() -> None:
        connection = Connection()
        await connection.start()
        req = replace(request(), deadline_monotonic_ns=DEADLINE)
        connection.feed(outcome(req).to_record())
        result = await connection.client.forecast(req)
        assert result.request == req
        assert ChronosRequest.from_record(loads_strict(connection.writer.frames[0][:-1])) == req
        with pytest.raises(ModelClientError, match="unretired"):
            connection.client.acknowledge(req.input_sha256)
        await connection.client.retire(req.input_sha256, deadline_ns=CLEANUP)
        audit = connection.client.completed(req.input_sha256)
        assert audit is not None
        assert audit.current
        connection.client.acknowledge(req.input_sha256)
        await connection.client.close(deadline_ns=CLEANUP)
        assert connection.retirements == [CLEANUP]
        assert connection.client.worker_retired

    _run(scenario())


def test_cancelled_numeric_waiter_retains_real_late_result_during_physical_retirement() -> None:
    async def scenario() -> None:
        connection = Connection()
        await connection.start()
        req = replace(request(), deadline_monotonic_ns=DEADLINE)
        task = asyncio.create_task(connection.client.forecast(req))
        await asyncio.wait_for(connection.writer.sent.wait(), WAIT_S)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        connection.clock.advance_ns(DEADLINE + 1 - connection.clock.monotonic_ns())
        connection.raced = outcome(req, late=True)
        await connection.client.retire(req.input_sha256, deadline_ns=CLEANUP)
        audit = connection.client.completed(req.input_sha256)
        assert audit is not None
        assert audit.outcome == connection.raced
        assert not audit.current
        assert connection.retirements == [CLEANUP]
        connection.client.acknowledge(req.input_sha256)

    _run(scenario())


def test_numeric_ready_rejects_a_foreign_actual_pid_and_original_expiry_sends_nothing() -> None:
    async def scenario() -> None:
        connection = Connection()
        connection.feed(replace(ready(), worker_pid=PID + 1).to_record())
        with pytest.raises(ModelClientError, match="identity"):
            await connection.client.start(deadline_ns=DEADLINE)
        await connection.client.close(deadline_ns=CLEANUP)
        other = Connection()
        await other.start()
        with pytest.raises(TimeoutError):
            await other.client.forecast(replace(request(), deadline_monotonic_ns=0))
        assert not other.writer.frames
        await other.client.close(deadline_ns=CLEANUP)

    _run(scenario())


def test_numeric_foreign_result_is_visible_fault_and_never_a_completed_forecast() -> None:
    async def scenario() -> None:
        connection = Connection()
        await connection.start()
        req = replace(request(), deadline_monotonic_ns=DEADLINE)
        connection.feed(outcome(replace(req, cycle_ref="other")).to_record())
        with pytest.raises(ValueError, match="another request"):
            await connection.client.forecast(req)
        await connection.client.close(deadline_ns=CLEANUP)
        assert connection.client.completed(req.input_sha256) is None
        assert connection.client.worker_retired
        assert req.input_sha256 in connection.client.retained_request_refs
        connection.client.acknowledge(req.input_sha256)

    _run(scenario())


def test_numeric_incomplete_eof_never_proves_physical_retirement() -> None:
    async def scenario() -> None:
        connection = Connection()
        await connection.start()
        req = replace(request(), deadline_monotonic_ns=DEADLINE)
        connection.reader.feed_eof()
        with pytest.raises(ModelClientError, match="complete frame"):
            await connection.client.forecast(req)
        connection.refuse_retirement = True
        with pytest.raises(RuntimeError, match="remains owned"):
            await connection.client.close(deadline_ns=CLEANUP)
        assert not connection.client.worker_retired
        assert req.input_sha256 in connection.client.retained_request_refs

    _run(scenario())
