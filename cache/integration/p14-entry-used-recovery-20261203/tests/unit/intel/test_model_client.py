"""Actual Core prefilter caller over bounded JSONL, with test-only stream/owner doubles."""

import asyncio
from collections.abc import Awaitable
from dataclasses import replace
from typing import Final, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_news_sentiment import item, model, observation, request
from trader.intel.model_client import ModelClient, ModelClientError
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.news_sentiment import (
    ClassificationRequest,
    LogitObservation,
    ModelWorkerReady,
    NewsBudget,
    NewsFilterStatus,
)

FRAME: Final = 16_384
UID: Final = 1000
PID: Final = 42
WAIT_S: Final = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
DEADLINE: Final = 2 * FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
CLEANUP: Final = 3 * FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
BUDGET: Final = NewsBudget(
    max_items=2,
    max_history_items=2,
    max_item_chars=1024,
    max_wire_bytes=FRAME,
    max_selected_items=2,
)


def _run(scenario: Awaitable[None]) -> None:
    async def bounded() -> None:
        await asyncio.wait_for(scenario, WAIT_S)

    asyncio.run(bounded())


class _Writer:
    """Explicit test-only writer; production supplies the real supervisor streams."""

    def __init__(self) -> None:
        self.frames: list[bytes] = []
        self.sent = asyncio.Event()
        self.closed = False

    def write(self, value: bytes) -> None:
        self.frames.append(value)
        self.sent.set()

    async def drain(self) -> None:
        return

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        return


def _ready() -> ModelWorkerReady:
    return ModelWorkerReady(
        model=model(),
        runtime_sha256=observation(request()).runtime_sha256,
        worker_uid=UID,
        worker_pid=PID,
        max_request_bytes=FRAME,
        max_response_bytes=FRAME,
    )


class _Connection:
    def __init__(self, *, capacity: int = 2) -> None:
        self.reader = asyncio.StreamReader(limit=FRAME)
        self.writer = _Writer()
        self.clock = ManualClock(100)
        self.retirements: list[int] = []
        self.raced: LogitObservation | None = None
        self.refuse_retirement = False
        self.client = ModelClient(
            self.reader,
            cast("asyncio.StreamWriter", self.writer),
            model=model(),
            runtime_sha256=_ready().runtime_sha256,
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
            raise RuntimeError("test owner has not confirmed physical retirement")
        if self.raced is not None:
            self.feed(self.raced.to_record())
        self.reader.feed_eof()

    async def start(self) -> None:
        self.feed(_ready().to_record())
        await self.client.start(deadline_ns=DEADLINE)


def test_client_jsonl_drives_the_existing_core_news_prefilter() -> None:
    async def scenario() -> None:
        connection = _Connection()
        await connection.start()
        req = replace(request(), deadline_ns=DEADLINE)
        answer = observation(req)
        connection.feed(answer.to_record())
        batch = await connection.client.prefilter(budget=BUDGET).process(
            [item()], as_of_utc_ns=100, deadline_ns=DEADLINE, cleanup_deadline_ns=CLEANUP
        )
        assert batch.state == "COMPLETE"
        assert batch.decisions[0].status is NewsFilterStatus.CLASSIFIED
        assert len(batch.delivery.items) == 1
        assert batch.completed[0].runtime_sha256 == answer.runtime_sha256
        sent = ClassificationRequest.from_record(loads_strict(connection.writer.frames[0][:-1]))
        assert sent == req
        assert sent.deadline_ns == DEADLINE
        assert connection.client.completed(req.request_ref) is not None
        assert not connection.retirements
        connection.client.acknowledge(req.request_ref)
        await connection.client.close(deadline_ns=CLEANUP)
        assert connection.retirements == [CLEANUP]

    _run(scenario())


def test_cancellation_retains_a_response_completed_during_physical_retirement() -> None:
    async def scenario() -> None:
        connection = _Connection()
        await connection.start()
        req = replace(request(), deadline_ns=DEADLINE)
        caller = asyncio.create_task(connection.client.classify(req))
        await asyncio.wait_for(connection.writer.sent.wait(), WAIT_S)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        connection.clock.advance_ns(DEADLINE + 1)
        connection.raced = observation(req)
        await connection.client.retire(req.request_ref, deadline_ns=CLEANUP)
        retained = connection.client.completed(req.request_ref)
        assert retained is not None
        assert retained.observation == connection.raced
        assert retained.returned_mono_ns == DEADLINE + 1
        assert connection.retirements == [CLEANUP]
        assert connection.writer.closed
        connection.client.acknowledge(req.request_ref)

    _run(scenario())


def test_retirement_refusal_stays_visible_and_does_not_acknowledge_work() -> None:
    async def scenario() -> None:
        connection = _Connection()
        await connection.start()
        req = replace(request(), deadline_ns=DEADLINE)
        caller = asyncio.create_task(connection.client.classify(req))
        await asyncio.wait_for(connection.writer.sent.wait(), WAIT_S)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        connection.refuse_retirement = True
        with pytest.raises(RuntimeError, match="physical retirement"):
            await connection.client.retire(req.request_ref, deadline_ns=CLEANUP)
        assert not connection.client.worker_retired
        with pytest.raises(ModelClientError, match="unretired"):
            connection.client.acknowledge(req.request_ref)
        connection.refuse_retirement = False
        await connection.client.retire(req.request_ref, deadline_ns=CLEANUP)

    _run(scenario())


def test_bounded_completed_collection_requires_ack_without_dropping_results() -> None:
    async def scenario() -> None:
        connection = _Connection(capacity=1)
        await connection.start()
        req = replace(request(), deadline_ns=DEADLINE)
        connection.feed(observation(req).to_record())
        await connection.client.classify(req)
        await connection.client.retire(req.request_ref, deadline_ns=CLEANUP)
        next_request = replace(req, item=replace(req.item, item_id="news:two", text="Second text"))
        with pytest.raises(ModelClientError, match="acknowledgement"):
            await connection.client.classify(next_request)
        assert connection.client.completed(req.request_ref) is not None
        connection.client.acknowledge(req.request_ref)
        connection.feed(observation(next_request).to_record())
        await connection.client.classify(next_request)
        await connection.client.retire(next_request.request_ref, deadline_ns=CLEANUP)
        await connection.client.close(deadline_ns=CLEANUP)

    _run(scenario())


@pytest.mark.parametrize(
    "field", ["worker_uid", "worker_pid", "runtime_sha256", "max_response_bytes"]
)
def test_readiness_must_match_the_original_supervisor_connection(field: str) -> None:
    async def scenario() -> None:
        connection = _Connection()
        ready = _ready().to_record()
        ready[field] = "5" * 64 if field == "runtime_sha256" else FRAME + 1
        connection.feed(ready)
        with pytest.raises(ModelClientError, match="readiness differs"):
            await connection.client.start(deadline_ns=DEADLINE)
        await connection.client.close(deadline_ns=CLEANUP)

    _run(scenario())


@pytest.mark.parametrize("fault", ["wrong_runtime", "wrong_request", "unknown_field"])
def test_response_binding_and_shape_errors_are_visible_before_reuse(fault: str) -> None:
    async def scenario() -> None:
        connection = _Connection()
        await connection.start()
        req = replace(request(), deadline_ns=DEADLINE)
        record = observation(req).to_record()
        if fault == "wrong_runtime":
            record["runtime_sha256"] = "5" * 64
        elif fault == "wrong_request":
            record["request_ref"] = "5" * 64
        else:
            record["extra"] = True
        connection.feed(record)
        with pytest.raises((ModelClientError, ValueError)):
            await connection.client.classify(req)
        await connection.client.retire(req.request_ref, deadline_ns=CLEANUP)
        assert connection.client.completed(req.request_ref) is None
        assert connection.retirements == [CLEANUP]

    _run(scenario())


def test_strict_shared_codecs_preserve_unicode_and_original_records() -> None:
    req = replace(request(), item=replace(item(), text="خبر — revenue unchanged"))
    wire = canonical_bytes(req.to_record())
    assert ClassificationRequest.from_record(loads_strict(wire)) == req
    assert LogitObservation.from_record(
        loads_strict(canonical_bytes(observation(req).to_record()))
    ) == observation(req)
    with pytest.raises(ValueError, match="exactly"):
        ClassificationRequest.from_record({**req.to_record(), "extra": True})
    with pytest.raises(CanonicalJsonError):
        loads_strict(b'{"item":1,"item":2}')
