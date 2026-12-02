"""Original source receipts through the numeric cycle and mandatory retain-before-ack."""

import asyncio
from dataclasses import replace

import pytest

from tests.unit.domain.test_chronos_forecast import request
from tests.unit.intel.test_chronos_client import Connection, outcome, ready
from tests.unit.intel.test_model_client import CLEANUP, DEADLINE, WAIT_S, _run
from trader.intel.chronos_client import ChronosClient
from trader.intel.chronos_cycle import (
    ChronosCycle,
    ChronosCycleBudget,
    ChronosSeries,
    ChronosUnavailable,
    RetainedChronosCycle,
)
from trader_domain.chronos_forecast import ChronosObservation, ForecastOutcome


def series() -> ChronosSeries:
    req = request()
    return ChronosSeries(
        key=req.key,
        family=req.family,
        timeframe=req.timeframe,
        context_length=len(req.context),
        horizon=req.horizon,
    )


class Ports:
    def __init__(self) -> None:
        self.connection = Connection()
        self.original = replace(request(), deadline_monotonic_ns=DEADLINE)
        self.rows: tuple[ChronosObservation, ...] | None = self.original.context
        self.answer = True
        self.calls: list[tuple[int, int, int, int]] = []
        self.retained: list[RetainedChronosCycle] = []
        self.retention_fails = False

    async def connect(self, *, deadline_ns: int, cleanup_deadline_ns: int) -> ChronosClient:
        assert (deadline_ns, cleanup_deadline_ns) == (DEADLINE, CLEANUP)
        self.connection.feed(ready().to_record())
        return self.connection.client

    async def observations(
        self,
        item: ChronosSeries,
        *,
        as_of_exch_ms: int,
        cutoff_utc_ns: int,
        deadline_ns: int,
        max_observations: int,
    ) -> tuple[ChronosObservation, ...] | None:
        assert item == series()
        self.calls.append((as_of_exch_ms, cutoff_utc_ns, deadline_ns, max_observations))
        if self.answer:
            self.connection.feed(outcome(self.original).to_record())
        return self.rows

    async def retain(self, record: RetainedChronosCycle) -> None:
        if record.connected:
            assert self.connection.client.worker_retired
        self.retained.append(record)
        for req in record.requests:
            assert req.input_sha256 in self.connection.client.retained_request_refs
        if self.retention_fails:
            raise RuntimeError("retention unavailable")

    def consumer(self) -> ChronosCycle:
        return ChronosCycle(
            self,
            self,
            self.connection.clock,
            budget=ChronosCycleBudget(max_series=2, max_source_observations=4, retained_cycles=1),
            retain=self.retain,
        )


async def process(consumer: ChronosCycle) -> RetainedChronosCycle:
    req = request()
    return await consumer.process(
        (series(),),
        cycle_ref=req.cycle_ref,
        as_of_exch_ms=req.as_of_exch_ms,
        cutoff_utc_ns=req.cutoff_utc_ns,
        deadline_ns=DEADLINE,
        cleanup_deadline_ns=CLEANUP,
    )


def test_numeric_cycle_preserves_original_candle_receipts_and_retains_before_transport_ack() -> (
    None
):
    async def scenario() -> None:
        ports = Ports()
        consumer = ports.consumer()
        record = await process(consumer)
        assert record.error is None
        assert record.cleanup_error is None
        assert record.requests == (ports.original,)
        assert record.requests[0].context == request().context
        assert len(record.current) == 1
        assert record.completed[0].outcome.request.input_sha256 == ports.original.input_sha256
        assert ports.retained == [record]
        assert not ports.connection.client.retained_request_refs
        assert consumer.retained(record.cycle_ref) is record
        with pytest.raises(RuntimeError, match="acknowledgement"):
            await process(consumer)
        consumer.acknowledge(record.cycle_ref)
        assert consumer.retained(record.cycle_ref) is None

    _run(scenario())


@pytest.mark.parametrize("missing", ["source", "worker"])
def test_absent_original_port_is_explicit_unavailable_without_any_inference(missing: str) -> None:
    async def scenario() -> None:
        ports = Ports()
        consumer = ChronosCycle(
            None if missing == "source" else ports,
            None if missing == "worker" else ports,
            ports.connection.clock,
            budget=ChronosCycleBudget(max_series=1, max_source_observations=4, retained_cycles=1),
            retain=ports.retain,
        )
        record = await process(consumer)
        assert record.unavailable[0].reason is (
            ChronosUnavailable.SOURCE if missing == "source" else ChronosUnavailable.WORKER
        )
        assert not record.requests
        assert not record.completed
        assert not record.connected
        assert not ports.calls
        assert not ports.connection.writer.frames

    _run(scenario())


def test_short_context_is_unknown_instead_of_flat_or_stamped_now_input() -> None:
    async def scenario() -> None:
        ports = Ports()
        ports.rows = ports.original.context[:-1]
        ports.answer = False
        record = await process(ports.consumer())
        assert record.unavailable[0].reason is ChronosUnavailable.CONTEXT
        assert not record.requests
        assert not ports.connection.writer.frames
        assert ports.connection.client.worker_retired

    _run(scenario())


def test_cancelled_cycle_finishes_physical_cleanup_and_retains_actual_late_forecast() -> None:
    async def scenario() -> None:
        ports = Ports()
        ports.answer = False
        consumer = ports.consumer()
        task = asyncio.create_task(process(consumer))
        await asyncio.wait_for(ports.connection.writer.sent.wait(), WAIT_S)
        ports.connection.clock.advance_ns(DEADLINE + 1 - ports.connection.clock.monotonic_ns())
        ports.connection.raced = outcome(ports.original, late=True)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        record = consumer.retained(ports.original.cycle_ref)
        assert record is not None
        assert isinstance(record.error, asyncio.CancelledError)
        assert record.worker_retired
        assert record.cleanup_error is None
        assert len(record.completed) == 1
        assert not record.current
        assert record.completed[0].outcome == ports.connection.raced
        assert not ports.connection.client.retained_request_refs

    _run(scenario())


def test_failed_mandatory_retention_keeps_completed_data_and_prevents_another_cycle() -> None:
    async def scenario() -> None:
        ports = Ports()
        ports.retention_fails = True
        consumer = ports.consumer()
        with pytest.raises(RuntimeError, match="retention unavailable"):
            await process(consumer)
        record = consumer.retained(ports.original.cycle_ref)
        assert record is not None
        assert len(record.completed) == 1
        assert ports.original.input_sha256 in ports.connection.client.retained_request_refs
        with pytest.raises(RuntimeError, match="debt"):
            await process(consumer)
        with pytest.raises(RuntimeError, match="not complete"):
            consumer.acknowledge(ports.original.cycle_ref)

    _run(scenario())


def test_source_observation_overflow_is_visible_and_closes_original_owned_worker() -> None:
    async def scenario() -> None:
        ports = Ports()
        ports.rows = (*ports.original.context, *ports.original.context)
        ports.answer = False
        consumer = ports.consumer()
        with pytest.raises(ValueError, match="bound"):
            await process(consumer)
        record = consumer.retained(ports.original.cycle_ref)
        assert record is not None
        assert isinstance(record.error, ValueError)
        assert record.worker_retired
        assert not record.requests

    _run(scenario())


@pytest.mark.parametrize("cancel_count", [1, 2])
def test_completed_response_same_quantum_cancel_stops_second_series_and_retains_once(
    cancel_count: int,
) -> None:
    async def scenario() -> None:
        class RacePorts(Ports):
            async def observations(
                self,
                item: ChronosSeries,
                *,
                as_of_exch_ms: int,
                cutoff_utc_ns: int,
                deadline_ns: int,
                max_observations: int,
            ) -> tuple[ChronosObservation, ...] | None:
                self.calls.append((as_of_exch_ms, cutoff_utc_ns, deadline_ns, max_observations))
                if len(self.calls) > 1:
                    # If later work incorrectly starts, let it finish so the
                    # regression fails directly instead of waiting for a timeout.
                    self.connection.feed(
                        outcome(replace(self.original, horizon=item.horizon)).to_record()
                    )
                return self.rows

        ports = RacePorts()
        consumer = ports.consumer()
        original = ports.original
        caller = asyncio.create_task(
            consumer.process(
                (series(), replace(series(), horizon=1)),
                cycle_ref=original.cycle_ref,
                as_of_exch_ms=original.as_of_exch_ms,
                cutoff_utc_ns=original.cutoff_utc_ns,
                deadline_ns=DEADLINE,
                cleanup_deadline_ns=CLEANUP,
            )
        )
        await asyncio.wait_for(ports.connection.writer.sent.wait(), WAIT_S)
        response_task = ports.connection.client._requests[original.input_sha256].task
        completions: list[ForecastOutcome] = []

        def completed_and_cancel(task: asyncio.Task[ForecastOutcome]) -> None:
            # This is the actual shared transport response task, not a facade
            # returning a canned result or a cancel-before-response control.
            completions.append(task.result())
            for _ in range(cancel_count):
                caller.cancel()

        response_task.add_done_callback(completed_and_cancel)
        expected = outcome(original)
        ports.connection.feed(expected.to_record())
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(caller, WAIT_S)
        record = consumer.retained(original.cycle_ref)
        assert record is not None
        assert completions == [expected]
        assert caller.cancelling() == cancel_count
        assert len(ports.calls) == 1
        assert len(ports.connection.writer.frames) == 1
        assert record.requests == (original,)
        assert len(record.completed) == 1
        assert record.completed[0].outcome == expected
        assert isinstance(record.error, asyncio.CancelledError)
        assert record.cleanup_error is None
        assert record.worker_retired
        assert not record.current
        assert (record.deadline_ns, record.cleanup_deadline_ns) == (DEADLINE, CLEANUP)
        assert ports.retained == [record]
        assert ports.connection.retirements == [CLEANUP]
        assert not ports.connection.client.retained_request_refs

    _run(scenario())


def test_prior_handled_cancellation_is_not_a_new_cycle_cancellation() -> None:
    async def scenario() -> None:
        owner = asyncio.current_task()
        assert owner is not None
        owner.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.Event().wait()
        assert owner.cancelling() == 1
        ports = Ports()
        record = await process(ports.consumer())
        assert record.error is None
        assert record.cleanup_error is None
        assert len(record.current) == 1
        assert ports.retained == [record]
        assert ports.connection.retirements == [CLEANUP]
        assert owner.cancelling() == 1

    _run(scenario())
